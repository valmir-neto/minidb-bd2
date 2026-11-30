import os
import tempfile
import unittest

from sql.executor import Executor, ErroExecucao
from sql.parser import analisa_sql, ErroSintatico
from sql.tokenizador import tokeniza

OPERADORES = {
    "=": lambda a, b: a == b,
    "<>": lambda a, b: a != b,
    "<": lambda a, b: a < b,
    "<=": lambda a, b: a <= b,
    ">": lambda a, b: a > b,
    ">=": lambda a, b: a >= b,
}


class TestTokenizadorOperadores(unittest.TestCase):
    def test_operadores_de_comparacao(self):
        for operador in ("=", "<", ">", "<=", ">=", "<>", "!="):
            tokens = tokeniza(f"id {operador} 1")
            self.assertEqual(tokens[1], ("SIMBOLO", operador))

    def test_numero_negativo(self):
        self.assertEqual(tokeniza("-5")[0], ("NUMERO", -5))
        self.assertEqual(tokeniza("id > -12")[2], ("NUMERO", -12))

    def test_sinal_sozinho_continua_invalido(self):
        from sql.tokenizador import ErroLexico
        with self.assertRaises(ErroLexico):
            tokeniza("id - x")

    def test_operador_de_dois_caracteres_nao_se_divide(self):
        tokens = tokeniza("id<=1")
        self.assertEqual(
            tokens, [("NOME", "id"), ("SIMBOLO", "<="), ("NUMERO", 1), ("FIM", None)]
        )


class TestParserWhere(unittest.TestCase):
    def test_cada_operador(self):
        for operador in ("=", "<>", "<", "<=", ">", ">="):
            comando = analisa_sql(f"SELECT * FROM aluno WHERE id {operador} 5;")
            self.assertEqual(comando["where"], ("id", operador, 5))

    def test_diferente_estilo_c_vira_diamante(self):
        comando = analisa_sql("SELECT * FROM aluno WHERE id != 5;")
        self.assertEqual(comando["where"], ("id", "<>", 5))

    def test_texto(self):
        comando = analisa_sql("SELECT * FROM aluno WHERE nome >= 'Ana';")
        self.assertEqual(comando["where"], ("nome", ">=", "Ana"))

    def test_sem_operador(self):
        with self.assertRaises(ErroSintatico):
            analisa_sql("SELECT * FROM aluno WHERE id 5;")

    def test_sem_valor(self):
        with self.assertRaises(ErroSintatico):
            analisa_sql("SELECT * FROM aluno WHERE id >;")


class TestExecutorWhere(unittest.TestCase):
    def setUp(self):
        self.pasta = tempfile.TemporaryDirectory()
        self.caminho = os.path.join(self.pasta.name, "dados.db")
        self.executor = Executor(self.caminho)

    def tearDown(self):
        self.pasta.cleanup()

    def linhas(self, sql):
        resultado = self.executor.executar(sql).splitlines()
        return sorted(resultado[:-1]), resultado[-1]

    def popula_aluno(self, quantidade=50):
        # As duas colunas INT recebem índices B+ independentes.
        self.executor.executar("CREATE TABLE aluno (id INT, nota INT, nome CHAR(20));")
        for i in range(quantidade):
            self.executor.executar(f"INSERT INTO aluno VALUES ({i}, {i}, 'n{i}');")

    # ---- resultados corretos ------------------------------------------------

    def test_operadores_em_colunas_int_indexadas_dao_resultado_correto(self):
        self.popula_aluno()
        for operador, compara in OPERADORES.items():
            # "<>" não vira faixa contínua de chaves, então usa varredura sequencial.
            plano_esperado = (
                "Filtro(VarreduraSequencial)" if operador == "<>"
                else "Filtro(VarreduraPorIndice)"
            )
            for valor in (-1, 0, 1, 24, 25, 49, 50, 99):
                esperado = sorted(
                    f"{i}|{i}|n{i}" for i in range(50) if compara(i, valor)
                )
                com_indice, _ = self.linhas(
                    f"SELECT * FROM aluno WHERE id {operador} {valor};"
                )
                self.assertEqual(self.executor.ultimo_plano, plano_esperado)
                segunda_coluna_indexada, _ = self.linhas(
                    f"SELECT * FROM aluno WHERE nota {operador} {valor};"
                )
                self.assertEqual(self.executor.ultimo_plano, plano_esperado)
                self.assertEqual(com_indice, esperado, f"id {operador} {valor}")
                self.assertEqual(
                    segunda_coluna_indexada, esperado,
                    f"nota {operador} {valor}"
                )

    def test_contagem_singular_e_plural(self):
        self.popula_aluno(5)
        self.assertEqual(self.linhas("SELECT * FROM aluno WHERE id >= 4;")[1], "(1 linha)")
        self.assertEqual(self.linhas("SELECT * FROM aluno WHERE id >= 3;")[1], "(2 linhas)")
        self.assertEqual(self.linhas("SELECT * FROM aluno WHERE id > 99;")[1], "(0 linhas)")

    def test_comparacao_de_texto(self):
        self.popula_aluno(5)
        linhas, total = self.linhas("SELECT * FROM aluno WHERE nome > 'n2';")
        self.assertEqual(linhas, ["3|3|n3", "4|4|n4"])
        self.assertEqual(total, "(2 linhas)")

    def test_chaves_repetidas(self):
        self.executor.executar("CREATE TABLE nota (aluno INT, valor INT);")
        for valor in (10, 20, 30):
            self.executor.executar(f"INSERT INTO nota VALUES (5, {valor});")
        self.executor.executar("INSERT INTO nota VALUES (6, 99);")
        linhas, total = self.linhas("SELECT * FROM nota WHERE aluno = 5;")
        self.assertEqual(linhas, ["5|10", "5|20", "5|30"])
        self.assertEqual(total, "(3 linhas)")

    def test_numeros_negativos(self):
        self.executor.executar("CREATE TABLE temp (id INT, nome CHAR(10));")
        for valor in (-10, -1, 0, 5):
            self.executor.executar(f"INSERT INTO temp VALUES ({valor}, 'x');")
        linhas, total = self.linhas("SELECT * FROM temp WHERE id < 0;")
        self.assertEqual(linhas, sorted(["-1|x", "-10|x"]))
        self.assertEqual(total, "(2 linhas)")
        self.assertEqual(self.linhas("SELECT * FROM temp WHERE id > -2;")[1], "(3 linhas)")
        self.assertEqual(self.linhas("SELECT * FROM temp WHERE id = -10;")[0], ["-10|x"])

    # ---- escolha da varredura ----------------------------------------------

    def test_plano_usa_indice_na_coluna_indexada(self):
        self.popula_aluno(10)
        for operador in ("=", "<", "<=", ">", ">="):
            self.executor.executar(f"SELECT * FROM aluno WHERE id {operador} 3;")
            self.assertEqual(self.executor.ultimo_plano, "Filtro(VarreduraPorIndice)")

    def test_plano_sequencial_quando_nao_ha_indice_utilizavel(self):
        self.popula_aluno(10)
        for consulta in (
            "SELECT * FROM aluno WHERE id <> 3;",    # <> não vira faixa de chaves
            "SELECT * FROM aluno WHERE nome = 'n3';",
        ):
            self.executor.executar(consulta)
            self.assertEqual(self.executor.ultimo_plano, "Filtro(VarreduraSequencial)")

    def test_select_sem_where_e_sequencial(self):
        self.popula_aluno(3)
        self.executor.executar("SELECT * FROM aluno;")
        self.assertEqual(self.executor.ultimo_plano, "VarreduraSequencial")

    def test_tabela_sem_coluna_int_funciona_sem_indice(self):
        self.executor.executar("CREATE TABLE cidade (nome CHAR(20));")
        self.executor.executar("INSERT INTO cidade VALUES ('Belem');")
        self.executor.executar("INSERT INTO cidade VALUES ('Manaus');")
        linhas, _ = self.linhas("SELECT * FROM cidade WHERE nome = 'Manaus';")
        self.assertEqual(linhas, ["Manaus"])
        self.assertEqual(self.executor.ultimo_plano, "Filtro(VarreduraSequencial)")
        self.assertFalse(os.path.exists(f"{self.caminho}.indices"))

    # ---- persistência e robustez do índice ---------------------------------

    def test_indice_persiste_ao_reabrir(self):
        self.popula_aluno(30)
        outro = Executor(self.caminho)
        resultado = outro.executar("SELECT * FROM aluno WHERE id = 17;")
        self.assertEqual(resultado, "17|17|n17\n(1 linha)")
        self.assertEqual(outro.ultimo_plano, "Filtro(VarreduraPorIndice)")

    def test_insert_depois_de_reabrir_continua_indexado(self):
        self.popula_aluno(5)
        outro = Executor(self.caminho)
        outro.executar("INSERT INTO aluno VALUES (100, 100, 'novo');")
        self.assertEqual(
            outro.executar("SELECT * FROM aluno WHERE id = 100;"),
            "100|100|novo\n(1 linha)"
        )
        self.assertEqual(outro.ultimo_plano, "Filtro(VarreduraPorIndice)")

    def test_indice_ausente_e_reconstruido_automaticamente(self):
        self.popula_aluno(10)
        caminho_indice = self.executor.gerenciador_indices._caminho_indice(
            "aluno", "id"
        )
        os.remove(caminho_indice)
        outro = Executor(self.caminho)
        resultado = outro.executar("SELECT * FROM aluno WHERE id = 4;")
        self.assertEqual(resultado, "4|4|n4\n(1 linha)")
        self.assertEqual(outro.ultimo_plano, "Filtro(VarreduraPorIndice)")

    def test_chave_repetida_demais_e_recusada_sem_deixar_tabela_e_indice_divergirem(self):
        self.executor.executar("CREATE TABLE r (k INT, v INT);")
        inseridas = 0
        with self.assertRaises(ErroExecucao):
            for i in range(2000):
                self.executor.executar(f"INSERT INTO r VALUES (7, {i});")
                inseridas += 1
        self.assertGreater(inseridas, 100)
        tabela = self.executor.executar("SELECT * FROM r;").splitlines()[-1]
        indice = self.executor.executar("SELECT * FROM r WHERE k = 7;").splitlines()[-1]
        self.assertEqual(tabela, f"({inseridas} linhas)")
        self.assertEqual(indice, tabela)

    # ---- validações ---------------------------------------------------------

    def test_validacoes_do_where(self):
        self.popula_aluno(3)
        with self.assertRaises(ErroExecucao):
            self.executor.executar("SELECT * FROM aluno WHERE idade > 20;")
        with self.assertRaises(ErroExecucao):
            self.executor.executar("SELECT * FROM aluno WHERE id > 'um';")
        with self.assertRaises(ErroExecucao):
            self.executor.executar("SELECT * FROM aluno WHERE nome < 5;")


if __name__ == "__main__":
    unittest.main()
