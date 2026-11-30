import struct
from storage.page import PAGE_SIZE


class No:
    def __init__(self, eh_folha=True):
        self.eh_folha = eh_folha
        self.chaves = []
        self.valores = []
        self.filhos = []
        self.proximo = None


"""Versão da árvore B+ preparada para armazenar nós em páginas."""
class ArvoreBPlusIndice:

    TIPO_FOLHA = 0
    TIPO_INTERNO = 1
    SEM_PROXIMA = 0
    PAGINA_METADADOS = 1
    SEM_RAIZ = 0
    MARCA_INDICE = b"BPT2"

    def __init__(self, cache, ordem=3):
        if not isinstance(ordem, int) or isinstance(ordem, bool) or ordem < 3:
            raise ValueError("A ordem da árvore deve ser um inteiro maior ou igual a 3")
        self.cache = cache
        self.ordem = ordem
        self.raiz = None

    @staticmethod
    def _valida_inteiro(valor, minimo, maximo, descricao):
        if not isinstance(valor, int) or isinstance(valor, bool):
            raise ValueError(f"{descricao} deve ser um número inteiro")
        if valor < minimo or valor > maximo:
            raise ValueError(f"{descricao} está fora do intervalo permitido")

    def _valida_no(self, no):
        if not isinstance(no, No):
            raise ValueError("O objeto informado não é um nó da árvore B+")
        if not isinstance(no.eh_folha, bool):
            raise ValueError("O tipo do nó é inválido")
        if not isinstance(no.chaves, list):
            raise ValueError("As chaves do nó devem estar em uma lista")

        for chave in no.chaves:
            self._valida_inteiro(chave, -(2 ** 63), 2 ** 63 - 1, "A chave")
        if no.chaves != sorted(no.chaves) or len(no.chaves) != len(set(no.chaves)):
            raise ValueError("As chaves do nó devem estar ordenadas e sem repetição")

        if no.eh_folha:
            if len(no.valores) != len(no.chaves):
                raise ValueError("A folha deve possuir um valor para cada chave")
            if no.filhos:
                raise ValueError("Um nó folha não pode possuir filhos")
            if no.proximo is not None:
                self._valida_inteiro(no.proximo, 0, 2 ** 32 - 1, "A página da próxima folha")
            
            #acrescentando a validação para cada valor ser uma lista de RIDs
            tamanho = 3 + 8 * len(no.chaves) + 4
            for lista_rids in no.valores:
                if not isinstance(lista_rids, list) or not lista_rids:
                    raise ValueError("Cada chave deve possuir uma lista de RIDs")
                if len(lista_rids) > 2 ** 16 - 1:
                    raise ValueError("A quantidade de RIDs por chave é muito grande")
                tamanho += 2
                for rid in lista_rids:
                    if not isinstance(rid, (tuple, list)) or len(rid) != 2:
                        raise ValueError("Cada RID deve conter página e slot")
                    self._valida_inteiro(rid[0], 0, 2 ** 32 - 1, "A página do registro")
                    self._valida_inteiro(rid[1], 0, 2 ** 32 - 1, "O slot do registro")
                    tamanho += 8
        else:
            if len(no.filhos) != len(no.chaves) + 1:
                raise ValueError("Um nó interno deve possuir uma quantidade de filhos igual a chaves + 1")
            if no.valores or no.proximo is not None:
                raise ValueError("Um nó interno não pode possuir valores de folha ou próxima folha")
            for filho in no.filhos:
                self._valida_inteiro(filho, 0, 2 ** 32 - 1, "O número da página filha")
            tamanho = 3 + 8 * len(no.chaves) + 4 * len(no.filhos)

        if tamanho > PAGE_SIZE:
            raise ValueError("O nó não cabe na página")

    def serializar_no(self, no):
        self._valida_no(no)
        dados = bytearray(PAGE_SIZE)
        tipo = self.TIPO_FOLHA if no.eh_folha else self.TIPO_INTERNO
        quantidade = len(no.chaves)
        struct.pack_into("<BH", dados, 0, tipo, quantidade)
        posicao = 3

        for chave in no.chaves:
            struct.pack_into("<q", dados, posicao, chave)
            posicao += 8
        
        #para nós folha, armazenar a próxima página e os valores (listas de RIDs)
        if no.eh_folha:
            proximo = self.SEM_PROXIMA if no.proximo is None else no.proximo
            struct.pack_into("<I", dados, posicao, proximo)
            posicao += 4
            for lista_rids in no.valores:
                quantidade_rids = len(lista_rids)
                struct.pack_into("<H", dados, posicao, quantidade_rids)
                posicao += 2
                for pagina, slot in lista_rids:
                    struct.pack_into("<II", dados, posicao, pagina, slot)
                    posicao += 8
        else:
            for filho in no.filhos:
                struct.pack_into("<I", dados, posicao, filho)
                posicao += 4
        return bytes(dados)

    #agora a desserialização também precisa lidar com listas de RIDs para cada chave
    def desserializar_no(self, dados):
        if not isinstance(dados, (bytes, bytearray)) or len(dados) != PAGE_SIZE:
            raise ValueError("A página tem tamanho inválido")
        tipo, quantidade = struct.unpack_from("<BH", dados, 0)
        if tipo not in (self.TIPO_FOLHA, self.TIPO_INTERNO):
            raise ValueError("Tipo de nó inválido")
        if tipo == self.TIPO_FOLHA:
            tamanho_minimo = 3 + 8 * quantidade + 4 + 2 * quantidade
            if tamanho_minimo > PAGE_SIZE:
                raise ValueError("Quantidade de chaves inválida para o tamanho da página")       
        
        no = No(eh_folha=(tipo == self.TIPO_FOLHA))
        posicao = 3
        for _ in range(quantidade):
            no.chaves.append(struct.unpack_from("<q", dados, posicao)[0])
            posicao += 8
        if no.eh_folha:
            proximo = struct.unpack_from("<I", dados, posicao)[0]
            posicao += 4
            no.proximo = None if proximo == self.SEM_PROXIMA else proximo
            for _ in range(quantidade):
                if posicao + 2 > PAGE_SIZE:
                    raise ValueError("Dados da folha incompletos")
                quantidade_rids = struct.unpack_from("<H", dados, posicao)[0]
                posicao += 2
                if quantidade_rids == 0:
                    raise ValueError("Uma chave deve possuir pelo menos um RID")
                if posicao + quantidade_rids * 8 > PAGE_SIZE:
                    raise ValueError("Dados dos RIDs incompletos")
                lista_rids = []
                for _ in range(quantidade_rids):
                    pagina, slot = struct.unpack_from("<II", dados, posicao)
                    lista_rids.append((pagina, slot))
                    posicao += 8
                no.valores.append(lista_rids)
        else:
            tamanho_necessario = 3 + 8 * quantidade + 4 * (quantidade + 1)
            if tamanho_necessario > PAGE_SIZE:
                raise ValueError("Quantidade de chaves inválida para o tamanho da página")
            for _ in range(quantidade + 1):
                no.filhos.append(struct.unpack_from("<I", dados, posicao)[0])
                posicao += 4
        self._valida_no(no)
        return no
    
    def salvar_no(self, numero_pagina, no):
        pagina = self.cache.fixa(numero_pagina)
        try:
            pagina.escreve(self.serializar_no(no))
            self.cache.solta(numero_pagina, sujou=True)
        except Exception:
            if self.cache.fixada.get(numero_pagina, 0) > 0:
                self.cache.solta(numero_pagina)
            raise

    def carregar_no(self, numero_pagina):
        pagina = self.cache.fixa(numero_pagina)
        try:
            return self.desserializar_no(pagina.le())
        finally:
            self.cache.solta(numero_pagina)

    """Cria a página de metadados e a primeira raiz."""
    def inicializar_indice(self):
        arquivo = self.cache.pager
        pagina_metadados = arquivo.aloca()
        if pagina_metadados != self.PAGINA_METADADOS:
            raise RuntimeError("Número inesperado para a página de metadados")
        numero_raiz = arquivo.aloca()
        self.salvar_no(numero_raiz, No(eh_folha=True))
        self.raiz = numero_raiz
        self.salvar_metadados(numero_raiz)
        self.cache.descarrega()

    """Grava a identificação do índice e o número da raiz."""
    def salvar_metadados(self, numero_raiz):
        self._valida_inteiro(numero_raiz, 1, 2 ** 32 - 1, "O número da raiz")
        pagina = self.cache.fixa(self.PAGINA_METADADOS)
        try:
            dados = bytearray(PAGE_SIZE)
            dados[:4] = self.MARCA_INDICE
            struct.pack_into("<I", dados, 4, numero_raiz)
            pagina.escreve(bytes(dados))
            self.cache.solta(self.PAGINA_METADADOS, sujou=True)
        except Exception:
            if self.cache.fixada.get(self.PAGINA_METADADOS, 0) > 0:
                self.cache.solta(self.PAGINA_METADADOS)
            raise

    """Recupera o número da raiz a partir do arquivo de índice."""
    def carregar_metadados(self):
        pagina = self.cache.fixa(self.PAGINA_METADADOS)
        try:
            dados = pagina.le()
            if dados[:4] != self.MARCA_INDICE:
                raise ValueError("Arquivo não contém metadados de índice B+")
            self.raiz = struct.unpack_from("<I", dados, 4)[0]
            if self.raiz == self.SEM_RAIZ:
                raise ValueError("O índice não possui raiz cadastrada")
            if self.raiz >= self.cache.pager.page_count():
                raise ValueError("A página da raiz não existe no arquivo")
            return self.raiz
        finally:
            self.cache.solta(self.PAGINA_METADADOS)

    def buscar(self, chave):
        if self.raiz is None:
            return None
        numero_pagina = self.raiz
        while True:
            no = self.carregar_no(numero_pagina)
            if not no.eh_folha:
                indice = 0
                while indice < len(no.chaves) and chave >= no.chaves[indice]:
                    indice += 1
                numero_pagina = no.filhos[indice]
            else:
                for indice, chave_atual in enumerate(no.chaves):
                    if chave_atual == chave:
                        #devolve uma cópia da lista de RIDs para evitar alterações externas
                        return list(no.valores[indice])
                    if chave_atual > chave:
                        return None
                return None

    def encontrar_folha(self, chave):
        if self.raiz is None:
            return None
        numero_pagina = self.raiz
        while True:
            no = self.carregar_no(numero_pagina)
            if no.eh_folha:
                return numero_pagina, no
            indice = 0
            while indice < len(no.chaves) and chave >= no.chaves[indice]:
                indice += 1
            numero_pagina = no.filhos[indice]
    def buscar_intervalo(self, minimo=None, maximo=None):
        """Percorre as folhas e retorna (chave, RID) dentro do intervalo fechado."""
        if self.raiz is None:
            return

        if minimo is not None and maximo is not None and minimo > maximo:
            return

        if minimo is None:
            numero_pagina = self.raiz
            while True:
                no = self.carregar_no(numero_pagina)
                if no.eh_folha:
                    break
                numero_pagina = no.filhos[0]
        else:
            resultado = self.encontrar_folha(minimo)
            if resultado is None:
                return
            numero_pagina, no = resultado

        while True:
            if minimo is None:
                no = self.carregar_no(numero_pagina)

            for chave, lista_rids in zip(no.chaves, no.valores):
                if minimo is not None and chave < minimo:
                    continue
                if maximo is not None and chave > maximo:
                    return
                for rid in lista_rids:
                    yield chave, rid

            if no.proximo is None:
                return
            numero_pagina = no.proximo
            no = self.carregar_no(numero_pagina)

    def validar_insercao(self, chave):
        """Verifica se uma chave repetida ainda cabe na página folha."""
        numero_pagina, folha = self.encontrar_folha(chave)
        if chave not in folha.chaves:
            return

        indice = folha.chaves.index(chave)
        tamanho_atual = (
            3 + 8 * len(folha.chaves) + 4 + 2 * len(folha.chaves)
            + 8 * sum(len(rids) for rids in folha.valores)
        )
        if tamanho_atual + 8 > PAGE_SIZE:
            raise ValueError("Não há espaço na página para mais um RID desta chave")

    def inserir(self, chave, valor):
        if self.raiz is None:
            raise RuntimeError("A árvore não foi inicializada")
        self._valida_inteiro(chave, -(2 ** 63), 2 ** 63 - 1, "A chave")
        if not isinstance(valor, (tuple, list)) or len(valor) != 2:
            raise ValueError("O valor deve conter página e slot")
        self._valida_inteiro(valor[0], 0, 2 ** 32 - 1, "A página do registro")
        self._valida_inteiro(valor[1], 0, 2 ** 32 - 1, "O slot do registro")

        self.validar_insercao(chave)
        numero_pagina, folha = self.encontrar_folha(chave)
        if chave in folha.chaves:
            indice = folha.chaves.index(chave)
            if tuple(valor) not in folha.valores[indice]:
                folha.valores[indice].append(tuple(valor))
            self.salvar_no(numero_pagina, folha)
            return
        indice = 0
        while indice < len(folha.chaves) and chave > folha.chaves[indice]:
            indice += 1
        folha.chaves.insert(indice, chave)
        folha.valores.insert(indice, [tuple(valor)]) #agora será uma lista de RIDs
        if len(folha.chaves) >= self.ordem:
            self._dividir_folha(numero_pagina, folha)
        else:
            self.salvar_no(numero_pagina, folha)

    def _encontrar_pai(self, numero_filho):
        if self.raiz is None or numero_filho == self.raiz:
            return None
        pendentes = [self.raiz]
        while pendentes:
            numero_pagina = pendentes.pop()
            no = self.carregar_no(numero_pagina)
            if no.eh_folha:
                continue
            if numero_filho in no.filhos:
                return numero_pagina, no
            pendentes.extend(no.filhos)
        raise ValueError("Nó filho não encontrado na árvore")

    def _inserir_no_pai(self, numero_esquerdo, chave, numero_direito):
        if numero_esquerdo == self.raiz:
            nova_raiz = No(eh_folha=False)
            nova_raiz.chaves = [chave]
            nova_raiz.filhos = [numero_esquerdo, numero_direito]
            numero_nova_raiz = self.cache.pager.aloca()
            self.salvar_no(numero_nova_raiz, nova_raiz)
            self.raiz = numero_nova_raiz
            self.salvar_metadados(numero_nova_raiz)
            return

        resultado = self._encontrar_pai(numero_esquerdo)
        if resultado is None:
            raise ValueError("Não foi possível encontrar o nó pai")
        numero_pai, no_pai = resultado
        indice = no_pai.filhos.index(numero_esquerdo)
        indice = 0
        while indice < len(no_pai.chaves) and no_pai.chaves[indice] < chave:
            indice += 1
        no_pai.chaves.insert(indice, chave)
        no_pai.filhos.insert(indice + 1, numero_direito)
        if len(no_pai.chaves) >= self.ordem:
            self._dividir_interno(numero_pai, no_pai)
        else:
            self.salvar_no(numero_pai, no_pai)

    def _dividir_folha(self, numero_pagina, folha):
        meio = len(folha.chaves) // 2
        nova_folha = No(eh_folha=True)
        nova_folha.chaves = folha.chaves[meio:]
        nova_folha.valores = folha.valores[meio:]
        folha.chaves = folha.chaves[:meio]
        folha.valores = folha.valores[:meio]
        numero_nova_pagina = self.cache.pager.aloca()
        nova_folha.proximo = folha.proximo
        folha.proximo = numero_nova_pagina
        self.salvar_no(numero_pagina, folha)
        self.salvar_no(numero_nova_pagina, nova_folha)
        self._inserir_no_pai(numero_pagina, nova_folha.chaves[0], numero_nova_pagina)

    def _dividir_interno(self, numero_pagina, no):
        meio = len(no.chaves) // 2
        chave_promovida = no.chaves[meio]
        novo_no = No(eh_folha=False)
        novo_no.chaves = no.chaves[meio + 1:]
        novo_no.filhos = no.filhos[meio + 1:]
        no.chaves = no.chaves[:meio]
        no.filhos = no.filhos[:meio + 1]
        numero_novo_no = self.cache.pager.aloca()
        self.salvar_no(numero_pagina, no)
        self.salvar_no(numero_novo_no, novo_no)
        self._inserir_no_pai(numero_pagina, chave_promovida, numero_novo_no)
