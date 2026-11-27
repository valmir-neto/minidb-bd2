import json
import struct

from storage.page import PAGE_SIZE, CABECALHO_SIZE

PAGINA_CATALOGO = 1
TAMANHO_NOME = 32
TAMANHO_COLUNAS = 200
TAMANHO_REGISTRO = 236


class ErroCatalogo(Exception):
    pass


class Catalogo:
    def __init__(self, arquivo):
        self.arquivo = arquivo
        # A página 0 já é reservada para metadados.
        # A página 1 será utilizada pelo catálogo.
        if self.arquivo.page_count() == 1:
            self.arquivo.aloca()

    def _codifica_texto(self, texto, tamanho):
        if not isinstance(texto, str):
            raise ErroCatalogo("Os campos de texto do catálogo devem ser strings")
        dados = texto.encode("utf-8")
        if len(dados) > tamanho:
            raise ErroCatalogo(f"Texto excede o limite de {tamanho} bytes")
        return dados.ljust(tamanho, b"\\x00")

    def _decodifica_texto(self, dados):
        try:
            return dados.rstrip(b"\\x00").decode("utf-8")
        except UnicodeDecodeError as erro:
            raise ErroCatalogo("Texto inválido armazenado no catálogo") from erro

    def _serializa(self, nome, primeira_pagina, colunas):
        nome_bytes = self._codifica_texto(nome, TAMANHO_NOME)
        if not isinstance(primeira_pagina, int) or isinstance(primeira_pagina, bool) or not 0 <= primeira_pagina <= 2 ** 32 - 1:
            raise ErroCatalogo("Número da primeira página inválido")
        try:
            colunas_texto = json.dumps(colunas, ensure_ascii=False)
        except (TypeError, ValueError) as erro:
            raise ErroCatalogo("Definição de colunas inválida") from erro
        colunas_bytes = self._codifica_texto(colunas_texto, TAMANHO_COLUNAS)
        pagina_bytes = struct.pack("<I", primeira_pagina)
        return nome_bytes + pagina_bytes + colunas_bytes

    def _desserializa(self, dados):
        if not isinstance(dados, (bytes, bytearray)) or len(dados) != TAMANHO_REGISTRO:
            raise ErroCatalogo("Registro de catálogo com tamanho inválido")
        nome = self._decodifica_texto(dados[:TAMANHO_NOME])
        primeira_pagina = struct.unpack("<I", dados[32:36])[0]
        colunas_texto = self._decodifica_texto(dados[36:236])
        try:
            colunas = json.loads(colunas_texto)
        except (json.JSONDecodeError, TypeError) as erro:
            raise ErroCatalogo("Definição de colunas corrompida no catálogo") from erro
        if not isinstance(colunas, list):
            raise ErroCatalogo("Definição de colunas inválida no catálogo")
        return {
            "nome": nome,
            "primeira_pagina": primeira_pagina,
            "colunas": colunas
        }

    def listar_tabelas(self):
        pagina = self.arquivo.le_pagina(PAGINA_CATALOGO)
        tabelas = []
        for slot in range(pagina.quantidade_registros()):
            dados = pagina.le_registro(slot, TAMANHO_REGISTRO)
            tabelas.append(self._desserializa(dados))
        return tabelas

    def buscar_tabela(self, nome):
        for tabela in self.listar_tabelas():
            if tabela["nome"] == nome:
                return tabela
        return None

    def criar_tabela(self, nome, colunas):
        if not isinstance(nome, str) or not nome.strip():
            raise ErroCatalogo("O nome da tabela não pode ser vazio")
        if not isinstance(colunas, (list, tuple)) or not colunas:
            raise ErroCatalogo("A tabela precisa ter pelo menos uma coluna")

        colunas_validadas = []
        for coluna in colunas:
            if not isinstance(coluna, (list, tuple)) or len(coluna) != 3:
                raise ErroCatalogo("Cada coluna deve conter nome, tipo e tamanho")
            nome_coluna, tipo, tamanho = coluna
            if not isinstance(nome_coluna, str) or not nome_coluna.strip():
                raise ErroCatalogo("O nome da coluna não pode ser vazio")
            if tipo not in ("INT", "CHAR"):
                raise ErroCatalogo(f"Tipo inválido para a coluna '{nome_coluna}'")
            if not isinstance(tamanho, int) or isinstance(tamanho, bool) or tamanho <= 0:
                raise ErroCatalogo(f"Tamanho inválido para a coluna '{nome_coluna}'")
            if tipo == "INT" and tamanho != 4:
                raise ErroCatalogo("Colunas INT devem possuir tamanho 4")
            colunas_validadas.append((nome_coluna, tipo, tamanho))

        if self.buscar_tabela(nome) is not None:
            raise ErroCatalogo(f"Tabela '{nome}' já existe")

        nomes = [coluna[0] for coluna in colunas_validadas]
        if len(nomes) != len(set(nomes)):
            raise ErroCatalogo("Existem colunas com nomes repetidos")

        tamanho_linha = sum(coluna[2] for coluna in colunas_validadas)
        if tamanho_linha > PAGE_SIZE - CABECALHO_SIZE:
            raise ErroCatalogo("O registro não cabe em uma página")

        # Valida os metadados antes de alocar a página.
        self._serializa(nome, 0, colunas_validadas)
        pagina_catalogo = self.arquivo.le_pagina(PAGINA_CATALOGO)
        if pagina_catalogo.quantidade_registros() >= pagina_catalogo.capacidade(TAMANHO_REGISTRO):
            raise ErroCatalogo("O catálogo está cheio")

        primeira_pagina = self.arquivo.aloca()
        dados = self._serializa(nome, primeira_pagina, colunas_validadas)
        pagina_catalogo.insere_registro(dados)
        self.arquivo.escreve_pagina(PAGINA_CATALOGO, pagina_catalogo.le())
        self.arquivo.sync()
        return primeira_pagina
