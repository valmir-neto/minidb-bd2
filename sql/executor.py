import struct

from sql.parser import analisa_sql
from sql.catalogo import Catalogo
from sql.gerenciador_indices import GerenciadorIndices
from sql.iteradores import (VarreduraSequencial,VarreduraPorIndice,Filtro,)
from storage.data_file import DataFile


class ErroExecucao(Exception):
    pass


class Executor:
    def __init__(self, nome_arquivo):
        self.nome_arquivo = nome_arquivo
        self.arquivo = DataFile(nome_arquivo)
        self.catalogo = Catalogo(self.arquivo)
        self.gerenciador_indices = GerenciadorIndices(
            nome_arquivo, self.arquivo
        )
        self.gerenciador_indices.abrir_indices_existentes(
            self.catalogo.listar_tabelas()
        )
        self.ultimo_plano = None

    def executar(self, sql):
        comando = analisa_sql(sql)

        if comando["op"] == "CREATE":
            return self.criar_tabela(comando)

        if comando["op"] == "INSERT":
            return self.inserir(comando)

        if comando["op"] == "SELECT":
            return self.selecionar(comando)

        raise ErroExecucao("Operação não suportada")

    def criar_tabela(self, comando):
        self.catalogo.criar_tabela(
            comando["tabela"],
            comando["colunas"]
        )
        tabela = self.catalogo.buscar_tabela(comando["tabela"])
        self.gerenciador_indices.criar_indices_tabela(tabela)
        return "OK"

    def _serializa_registro(self, colunas, valores):
        if len(colunas) != len(valores):
            raise ErroExecucao("Quantidade de valores diferente das colunas")

        dados = bytearray()

        for coluna, valor in zip(colunas, valores):
            nome, tipo, tamanho = coluna

            if tipo == "INT":
                if type(valor) is not int:
                    raise ErroExecucao(f"A coluna '{nome}' exige um inteiro")

                try:
                    dados.extend(struct.pack("<i", valor))
                except struct.error:
                    raise ErroExecucao(f"Inteiro fora do intervalo: {valor}")

            elif tipo == "CHAR":
                if not isinstance(valor, str):
                    raise ErroExecucao(f"A coluna '{nome}' exige texto")

                texto = valor.encode("utf-8")
                if len(texto) > tamanho:
                    raise ErroExecucao(f"Texto excede CHAR({tamanho})")

                dados.extend(texto.ljust(tamanho, b"\x00"))

            else:
                raise ErroExecucao(f"Tipo desconhecido: {tipo}")

        return bytes(dados)

    def _desserializa_registro(self, colunas, dados):
        valores = []
        posicao = 0

        for nome, tipo, tamanho in colunas:
            trecho = dados[posicao:posicao + tamanho]

            if tipo == "INT":
                valor = struct.unpack("<i", trecho)[0]
            elif tipo == "CHAR":
                valor = trecho.rstrip(b"\x00").decode("utf-8")
            else:
                raise ErroExecucao(f"Tipo desconhecido: {tipo}")

            valores.append(valor)
            posicao += tamanho

        return valores

    def _proxima_pagina(self, pagina):
        return struct.unpack("<I", pagina.dados[4:8])[0]

    def _define_proxima_pagina(self, pagina, numero):
        pagina.dados[4:8] = struct.pack("<I", numero)

    def inserir(self, comando):
        tabela = self.catalogo.buscar_tabela(comando["tabela"])
        if tabela is None:
            raise ErroExecucao("Tabela inexistente")

        colunas = tabela["colunas"]
        valores = comando["valores"]

        # A serialização valida tipos, quantidade e limites antes de gravar.
        dados = self._serializa_registro(colunas, valores)

        # Evita gravar uma linha que não possa ser representada nos índices.
        try:
            self.gerenciador_indices.validar_insercao(tabela, valores)
        except (ValueError, RuntimeError) as erro:
            raise ErroExecucao(str(erro)) from erro

        numero = tabela["primeira_pagina"]

        while True:
            pagina = self.arquivo.le_pagina(numero)

            if pagina.quantidade_registros() < pagina.capacidade(len(dados)):
                slot = pagina.insere_registro(dados)
                self.arquivo.escreve_pagina(numero, pagina.le())
                self.arquivo.sync()

                try:
                    self.gerenciador_indices.inserir(
                        tabela, valores, (numero, slot)
                    )
                except Exception as erro:
                    raise ErroExecucao(
                        "O registro foi gravado, mas houve falha ao atualizar "
                        "um índice. O índice precisa ser reconstruído."
                    ) from erro

                return "OK 1"

            proxima = self._proxima_pagina(pagina)

            if proxima != 0:
                numero = proxima
                continue

            nova_pagina = self.arquivo.aloca()
            self._define_proxima_pagina(pagina, nova_pagina)
            self.arquivo.escreve_pagina(numero, pagina.le())
            numero = nova_pagina

    def _valida_condicao(self, colunas, condicao):
        if condicao is None:
            return None

        nome_coluna, operador, valor = condicao
        definicao = next(
            (coluna for coluna in colunas if coluna[0] == nome_coluna),
            None
        )

        if definicao is None:
            raise ErroExecucao(f"Coluna inexistente: '{nome_coluna}'")

        tipo = definicao[1]

        if tipo == "INT" and type(valor) is not int:
            raise ErroExecucao(
                f"A condição da coluna '{nome_coluna}' exige um inteiro"
            )

        if tipo == "CHAR" and not isinstance(valor, str):
            raise ErroExecucao(
                f"A condição da coluna '{nome_coluna}' exige texto"
            )

        return definicao

    def _executa_iterador(self, iterador):
        linhas = []
        iterador.abrir()

        try:
            while True:
                linha = iterador.proximo()
                if linha is None:
                    break
                linhas.append(linha)
        finally:
            iterador.fechar()

        resultado = [
            "|".join(str(valor) for valor in linha)
            for linha in linhas
        ]

        quantidade = len(linhas)
        palavra = "linha" if quantidade == 1 else "linhas"
        resultado.append(f"({quantidade} {palavra})")
        return "\n".join(resultado)

    def selecionar(self, comando):
        tabela = self.catalogo.buscar_tabela(comando["tabela"])
        if tabela is None:
            raise ErroExecucao("Tabela inexistente")

        if comando["colunas"] != ["*"]:
            raise ErroExecucao("Nesta etapa, use SELECT *")

        colunas = tabela["colunas"]
        condicao = comando["where"]
        definicao_condicao = self._valida_condicao(colunas, condicao)

        if condicao is None:
            iterador = VarreduraSequencial(
                self.arquivo,
                tabela,
                colunas,
                self._desserializa_registro
            )
            self.ultimo_plano = "VarreduraSequencial"
            return self._executa_iterador(iterador)

        nome_coluna, operador, valor = condicao
        tipo = definicao_condicao[1]
        arvore = None

        if tipo == "INT" and operador in ("=", "<", "<=", ">", ">="):
            arvore = self.gerenciador_indices.obter_indice(
                tabela["nome"], nome_coluna
            )

        if arvore is not None:
            iterador = VarreduraPorIndice(
                self.arquivo,
                arvore,
                colunas,
                self._desserializa_registro,
                operador,
                valor
            )
            self.ultimo_plano = "Filtro(VarreduraPorIndice)"
        else:
            iterador = VarreduraSequencial(
                self.arquivo,
                tabela,
                colunas,
                self._desserializa_registro
            )
            self.ultimo_plano = "Filtro(VarreduraSequencial)"

        iterador = Filtro(iterador, colunas, condicao)
        return self._executa_iterador(iterador)
