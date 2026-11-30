import hashlib
import os
import struct

from buffer.arvore_b_plus_indice import ArvoreBPlusIndice
from buffer.cache import Cache
from storage.data_file import DataFile


class GerenciadorIndices:
    """Administra um arquivo de índice B+ para cada coluna INT de uma tabela."""

    def __init__(self, nome_arquivo, arquivo_dados):
        self.nome_arquivo = nome_arquivo
        self.arquivo_dados = arquivo_dados
        self.pasta_indices = nome_arquivo + ".indices"
        self.recursos = {}
        self.indices = {}

    def _chave_indice(self, nome_tabela, nome_coluna):
        return nome_tabela, nome_coluna

    def _caminho_indice(self, nome_tabela, nome_coluna):
        identificador = f"{nome_tabela}\\0{nome_coluna}".encode("utf-8")
        resumo = hashlib.sha256(identificador).hexdigest()[:20]
        return os.path.join(self.pasta_indices, f"indice_{resumo}.db")

    def _abre_indice(self, nome_tabela, nome_coluna):
        chave = self._chave_indice(nome_tabela, nome_coluna)
        if chave in self.indices:
            return self.indices[chave]

        os.makedirs(self.pasta_indices, exist_ok=True)
        caminho = self._caminho_indice(nome_tabela, nome_coluna)
        arquivo_indice_existia = os.path.exists(caminho)

        arquivo_indice = DataFile(caminho)
        cache = Cache(arquivo_indice, capacidade=16)
        arvore = ArvoreBPlusIndice(cache=cache, ordem=3)

        if arquivo_indice_existia:
            arvore.carregar_metadados()
        else:
            arvore.inicializar_indice()

        self.recursos[chave] = (arquivo_indice, cache)
        self.indices[chave] = arvore

        return arvore

    def abrir_indices_existentes(self, tabelas):
        """Abre os índices persistidos ou reconstrói os arquivos ausentes."""
        for tabela in tabelas:
            for nome_coluna, tipo, _ in tabela["colunas"]:
                if tipo == "INT":
                    caminho = self._caminho_indice(tabela["nome"], nome_coluna)
                    existe = os.path.exists(caminho)
                    arvore = self._abre_indice(tabela["nome"], nome_coluna)
                    if not existe:
                        self.reconstruir_indice_tabela(
                            tabela, nome_coluna, arvore
                        )

    def criar_indices_tabela(self, tabela):
        """Cria índices vazios para todas as colunas INT recém-criadas."""
        for nome_coluna, tipo, _ in tabela["colunas"]:
            if tipo == "INT":
                self._abre_indice(tabela["nome"], nome_coluna)

    def reconstruir_indice_tabela(self, tabela, nome_coluna, arvore):
        """Preenche um índice ausente percorrendo os registros já armazenados."""
        colunas = tabela["colunas"]
        posicao_coluna = next(
            i for i, coluna in enumerate(colunas) if coluna[0] == nome_coluna
        )
        deslocamento = sum(coluna[2] for coluna in colunas[:posicao_coluna])
        tamanho_registro = sum(coluna[2] for coluna in colunas)

        numero_pagina = tabela["primeira_pagina"]
        while numero_pagina != 0:
            pagina = self.arquivo_dados.le_pagina(numero_pagina)
            quantidade = pagina.quantidade_registros()

            for slot in range(quantidade):
                dados = pagina.le_registro(slot, tamanho_registro)
                valor = struct.unpack_from("<i", dados, deslocamento)[0]
                arvore.inserir(valor, (numero_pagina, slot))

            numero_pagina = struct.unpack("<I", pagina.dados[4:8])[0]

        arvore.cache.descarrega()

    def obter_indice(self, nome_tabela, nome_coluna):
        return self.indices.get(
            self._chave_indice(nome_tabela, nome_coluna)
        )

    def validar_insercao(self, tabela, valores):
        """Confere previamente se os valores cabem nos índices correspondentes."""
        for posicao, (nome_coluna, tipo, _) in enumerate(tabela["colunas"]):
            if tipo == "INT":
                arvore = self.obter_indice(tabela["nome"], nome_coluna)
                if arvore is not None:
                    arvore.validar_insercao(valores[posicao])

    def inserir(self, tabela, valores, rid):
        """Atualiza todos os índices INT depois da gravação do registro."""
        for posicao, (nome_coluna, tipo, _) in enumerate(tabela["colunas"]):
            if tipo == "INT":
                arvore = self.obter_indice(tabela["nome"], nome_coluna)
                if arvore is None:
                    raise RuntimeError(
                        f"Índice não inicializado para {tabela['nome']}.{nome_coluna}"
                    )
                arvore.inserir(valores[posicao], rid)
                arvore.cache.descarrega()

