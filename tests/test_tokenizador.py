import unittest

from sql.tokenizador import tokeniza, ErroLexico


class TestTokenizador(unittest.TestCase):
    def test_comando_nao_textual(self):
        for sql in (None, 10, ["SELECT"]):
            with self.subTest(sql=sql):
                with self.assertRaises(ErroLexico):
                    tokeniza(sql)
