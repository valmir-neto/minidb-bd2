import os
import random
import tempfile
import unittest

from buffer.arvore_b_plus_indice import ArvoreBPlusIndice
from buffer.cache import Cache
from storage.data_file import DataFile


class TestBuscarIntervalo(unittest.TestCase):
    def setUp(self):
        self.pasta = tempfile.TemporaryDirectory()
        arquivo = DataFile(os.path.join(self.pasta.name, "idx.db"))
        # Ordem 3 força muitas divisões, então o intervalo atravessa várias folhas.
        self.arvore = ArvoreBPlusIndice(Cache(arquivo, 8), ordem=3)
        self.arvore.inicializar_indice()

    def tearDown(self):
        self.pasta.cleanup()

    def insere(self, chaves):
        for posicao, chave in enumerate(chaves):
            self.arvore.inserir(chave, (1, posicao))

    def chaves_do_intervalo(self, minimo=None, maximo=None):
        return [chave for chave, _ in self.arvore.buscar_intervalo(minimo, maximo)]

    def test_arvore_vazia(self):
        self.assertEqual(self.chaves_do_intervalo(), [])

    def test_intervalo_fechado(self):
        self.insere(range(100))
        self.assertEqual(self.chaves_do_intervalo(10, 20), list(range(10, 21)))

    def test_sem_limites_devolve_tudo_em_ordem(self):
        chaves = list(range(200))
        random.Random(1).shuffle(chaves)
        self.insere(chaves)
        self.assertEqual(self.chaves_do_intervalo(), list(range(200)))

    def test_somente_minimo_ou_somente_maximo(self):
        self.insere(range(50))
        self.assertEqual(self.chaves_do_intervalo(minimo=45), [45, 46, 47, 48, 49])
        self.assertEqual(self.chaves_do_intervalo(maximo=3), [0, 1, 2, 3])

    def test_limites_fora_da_faixa(self):
        self.insere(range(10, 20))
        self.assertEqual(self.chaves_do_intervalo(0, 5), [])
        self.assertEqual(self.chaves_do_intervalo(100, 200), [])
        self.assertEqual(self.chaves_do_intervalo(0, 1000), list(range(10, 20)))

    def test_limites_que_nao_sao_chaves_existentes(self):
        self.insere(range(0, 100, 10))
        self.assertEqual(self.chaves_do_intervalo(15, 55), [20, 30, 40, 50])

    def test_chave_unica(self):
        self.insere(range(30))
        self.assertEqual(self.chaves_do_intervalo(7, 7), [7])

    def test_chaves_repetidas_devolvem_todos_os_rids(self):
        self.arvore.inserir(5, (1, 0))
        self.arvore.inserir(5, (1, 1))
        self.arvore.inserir(6, (2, 0))
        self.assertEqual(
            list(self.arvore.buscar_intervalo(5, 6)),
            [(5, (1, 0)), (5, (1, 1)), (6, (2, 0))]
        )

    def test_confere_com_forca_bruta(self):
        aleatorio = random.Random(42)
        chaves = aleatorio.sample(range(-500, 500), 300)
        self.insere(chaves)
        for _ in range(50):
            a, b = sorted(aleatorio.sample(range(-600, 600), 2))
            esperado = sorted(c for c in chaves if a <= c <= b)
            self.assertEqual(self.chaves_do_intervalo(a, b), esperado)


if __name__ == "__main__":
    unittest.main()
