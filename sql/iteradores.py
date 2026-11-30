import struct


class VarreduraSequencial:
    """Percorre os registros de uma tabela, página por página."""

    def __init__(self, arquivo, tabela, colunas, desserializa):
        self.arquivo = arquivo
        self.tabela = tabela
        self.colunas = colunas
        self.desserializa = desserializa
        self.tamanho_registro = sum(coluna[2] for coluna in colunas)
        self.numero_pagina = None
        self.pagina = None
        self.slot = 0

    def abrir(self):
        self.numero_pagina = self.tabela["primeira_pagina"]
        self.pagina = None
        self.slot = 0

    def proximo(self):
        while self.numero_pagina != 0:
            if self.pagina is None:
                self.pagina = self.arquivo.le_pagina(self.numero_pagina)
                self.slot = 0

            quantidade = self.pagina.quantidade_registros()

            if self.slot < quantidade:
                dados = self.pagina.le_registro(
                    self.slot, self.tamanho_registro
                )
                self.slot += 1
                return self.desserializa(self.colunas, dados)

            self.numero_pagina = struct.unpack(
                "<I", self.pagina.dados[4:8]
            )[0]
            self.pagina = None

        return None

    def fechar(self):
        self.numero_pagina = None
        self.pagina = None
        self.slot = 0


class VarreduraPorIndice:
    """Busca no índice os RIDs candidatos e lê os registros correspondentes."""

    def __init__(
        self, arquivo, arvore, colunas, desserializa, operador, valor
    ):
        self.arquivo = arquivo
        self.arvore = arvore
        self.colunas = colunas
        self.desserializa = desserializa
        self.operador = operador
        self.valor = valor
        self.tamanho_registro = sum(coluna[2] for coluna in colunas)
        self.registros = []
        self.posicao = 0

    def abrir(self):
        if self.operador == "=":
            rids = self.arvore.buscar(self.valor) or []
            self.registros = list(rids)
        else:
            minimo = None
            maximo = None

            if self.operador == ">":
                minimo = self.valor + 1
            elif self.operador == ">=":
                minimo = self.valor
            elif self.operador == "<":
                maximo = self.valor - 1
            elif self.operador == "<=":
                maximo = self.valor
            else:
                raise ValueError("Operador não pode ser usado na varredura por índice")

            self.registros = [
                rid for _, rid in self.arvore.buscar_intervalo(minimo, maximo)
            ]

        self.posicao = 0

    def proximo(self):
        if self.posicao >= len(self.registros):
            return None

        numero_pagina, slot = self.registros[self.posicao]
        self.posicao += 1

        pagina = self.arquivo.le_pagina(numero_pagina)
        dados = pagina.le_registro(slot, self.tamanho_registro)
        return self.desserializa(self.colunas, dados)

    def fechar(self):
        self.registros = []
        self.posicao = 0


class Filtro:
    """Retorna somente os registros que satisfazem uma condição."""

    def __init__(self, iterador, colunas, condicao):
        self.iterador = iterador
        self.nomes_colunas = [coluna[0] for coluna in colunas]
        self.coluna, self.operador, self.valor = condicao

    def abrir(self):
        self.iterador.abrir()

    def proximo(self):
        while True:
            linha = self.iterador.proximo()

            if linha is None:
                return None

            registro = dict(zip(self.nomes_colunas, linha))
            valor_registro = registro[self.coluna]

            if self.operador == "=" and valor_registro == self.valor:
                return linha
            if self.operador == "<>" and valor_registro != self.valor:
                return linha
            if self.operador == "<" and valor_registro < self.valor:
                return linha
            if self.operador == "<=" and valor_registro <= self.valor:
                return linha
            if self.operador == ">" and valor_registro > self.valor:
                return linha
            if self.operador == ">=" and valor_registro >= self.valor:
                return linha

    def fechar(self):
        self.iterador.fechar()
