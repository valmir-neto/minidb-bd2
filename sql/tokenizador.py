PALAVRAS_RESERVADAS = {
    "CREATE", "TABLE", "INSERT", "INTO", "VALUES",
    "SELECT", "FROM", "WHERE", "INT", "CHAR"
}


class ErroLexico(Exception):
    pass


def tokeniza(sql):
    if not isinstance(sql, str):
        raise ErroLexico("O comando SQL deve ser um texto")

    tokens = []
    posicao = 0
    operadores = ("<=", ">=", "<>", "!=", "=", "<", ">")

    while posicao < len(sql):
        caractere = sql[posicao]

        if caractere.isspace():
            posicao += 1
            continue

        if caractere.isalpha() or caractere == "_":
            inicio = posicao
            while posicao < len(sql) and (
                sql[posicao].isalnum() or sql[posicao] == "_"
            ):
                posicao += 1

            palavra = sql[inicio:posicao]
            if palavra.upper() in PALAVRAS_RESERVADAS:
                tokens.append(("PALAVRA", palavra.upper()))
            else:
                tokens.append(("NOME", palavra))
            continue

        if caractere.isdigit() or (
            caractere == "-"
            and posicao + 1 < len(sql)
            and sql[posicao + 1].isdigit()
        ):
            inicio = posicao
            if caractere == "-":
                posicao += 1
            while posicao < len(sql) and sql[posicao].isdigit():
                posicao += 1
            tokens.append(("NUMERO", int(sql[inicio:posicao])))
            continue

        if caractere == "'":
            posicao += 1
            texto = ""
            while posicao < len(sql):
                if sql[posicao] == "'":
                    if posicao + 1 < len(sql) and sql[posicao + 1] == "'":
                        texto += "'"
                        posicao += 2
                        continue
                    break
                texto += sql[posicao]
                posicao += 1

            if posicao >= len(sql):
                raise ErroLexico("Texto sem aspas de fechamento")

            tokens.append(("TEXTO", texto))
            posicao += 1
            continue

        operador_encontrado = None
        for operador in operadores:
            if sql.startswith(operador, posicao):
                operador_encontrado = operador
                break

        if operador_encontrado is not None:
            tokens.append(("SIMBOLO", operador_encontrado))
            posicao += len(operador_encontrado)
            continue

        if caractere in "(),;*":
            tokens.append(("SIMBOLO", caractere))
            posicao += 1
            continue

        raise ErroLexico(f"Caractere inválido: {caractere!r}")

    tokens.append(("FIM", None))
    return tokens
