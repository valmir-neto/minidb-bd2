from collections import OrderedDict


class Cache:
    def __init__(self, pager, capacidade=16):
        if not isinstance(capacidade, int) or isinstance(capacidade, bool) or capacidade <= 0:
            raise ValueError("A capacidade do cache deve ser um inteiro positivo")

        self.pager = pager
        self.capacidade = capacidade

        self.frames = {}
        self.suja = set()
        self.fixada = {}
        self.uso = OrderedDict()

        self.acertos = 0
        self.faltas = 0

    # Reserva uma página para uso.
    def fixa(self, numero):
        if not isinstance(numero, int) or isinstance(numero, bool) or numero < 0:
            raise ValueError("O número da página deve ser um inteiro não negativo")

        if numero in self.frames:
            self.acertos += 1
            self.uso.move_to_end(numero)
        else:
            self.faltas += 1

            if len(self.frames) >= self.capacidade:
                self._expulsa()

            pagina = self.pager.le_pagina(numero)
            self.frames[numero] = pagina
            self.uso[numero] = True

        self.fixada[numero] = self.fixada.get(numero, 0) + 1
        return self.frames[numero]

    # Libera uma página que estava sendo usada pelo cache.
    def solta(self, numero, sujou=False):
        if numero not in self.frames:
            raise ValueError("A página não está no cache")

        if self.fixada.get(numero, 0) <= 0:
            raise ValueError("A página não está fixada")

        if sujou:
            self.suja.add(numero)

        self.fixada[numero] -= 1

    # Expulsa a página menos recentemente usada que não esteja fixada.
    def _expulsa(self):
        for numero in list(self.uso):
            if self.fixada.get(numero, 0) == 0:
                if numero in self.suja:
                    self.pager.escreve_pagina(numero, self.frames[numero].le())
                    self.suja.remove(numero)

                del self.frames[numero]
                del self.uso[numero]
                self.fixada.pop(numero, None)
                return

        raise RuntimeError("Todas as páginas estão fixadas para expulsar")

    # Grava todas as páginas sujas no disco.
    def descarrega(self):
        for numero in list(self.suja):
            if numero not in self.frames:
                raise RuntimeError("Página suja não encontrada nos frames do cache")
            self.pager.escreve_pagina(numero, self.frames[numero].le())

        self.pager.sync()
        self.suja.clear()
