# MiniDB — Banco de Dados 2

Mini sistema gerenciador de banco de dados desenvolvido em Python para a disciplina de Banco de Dados 2.

## Objetivo

Implementar um pequeno SGBD do zero, com armazenamento persistente, estruturas de índice e execução de um subconjunto de comandos SQL.

## Funcionalidades

- [x] **M1 — Armazenamento:** páginas de 4096 bytes e arquivo de dados.
- [x] **M2 — Cache de páginas (Buffer Pool):** páginas em memória, controle de páginas fixadas e sujas e política de substituição LRU.
- [x] **M3 — Árvore B+:** busca, inserção, divisão de nós e persistência em páginas.
- [x] **M4 — Analisador SQL e catálogo:** tokenização, análise dos comandos, catálogo persistente e execução de CREATE TABLE, INSERT INTO e SELECT.
- [x] **Executor e filtro:** execução de WHERE com modelo de iteradores, varredura sequencial e varredura por índice.

## Comandos SQL suportados

O MiniDB permite criar tabelas com colunas dos tipos INT e CHAR, inserir registros e consultar os dados.

Exemplo:

```sql
CREATE TABLE aluno (id INT, nome CHAR(20));
INSERT INTO aluno VALUES (1, 'Valmir');
INSERT INTO aluno VALUES (2, 'Anderson');

SELECT * FROM aluno;
```

### Exemplo de consultas com WHERE

```sql
SELECT * FROM aluno WHERE id = 1;
SELECT * FROM aluno WHERE id >= 2;
SELECT * FROM aluno WHERE nome = 'Valmir';
```

São reconhecidos os operadores:

- Igualdade: =
- Diferença: <> e !=
- Comparações: <, <=, > e >=

O executor utiliza varredura por índice para condições compatíveis em colunas INT. Para isso, cria automaticamente um índice B+ para cada coluna desse tipo e atualiza os índices durante as inserções. As colunas CHAR são consultadas por varredura sequencial.

## Como executar

O MiniDB utiliza Python e recebe comandos SQL pela entrada padrão do terminal.

### Executar os testes automatizados

Na raiz do repositório:

```bash
python -m unittest discover -s tests -p "test_*.py" -v
```

### Executar comandos SQL

O repositório inclui o arquivo `consultas.sql` com um roteiro de demonstração da Parte 2. Ele cria uma tabela, insere registros (incluindo uma chave repetida) e executa consultas que demonstram igualdade e intervalo em coluna INT, filtro em coluna CHAR e diferença com varredura sequencial.

Execute o roteiro usando um arquivo de banco novo:

No PowerShell:

```powershell
Get-Content consultas.sql | python minidb.py demonstracao.db
```

No CMD:

```cmd
python minidb.py demonstracao.db < consultas.sql
```

Para repetir a demonstração do zero, remova o arquivo `demonstracao.db` e a pasta de índices correspondente antes de executar novamente, ou escolha outro nome de banco.

### Resultado de exemplo

Para os comandos de criação, inserção e SELECT * apresentados acima, a saída esperada é:

```text
OK
OK 1
OK 1
1|Valmir
2|Anderson
(2 linhas)
```

Os registros são armazenados no arquivo de dados .db. Os índices B+ são persistidos em arquivos separados, dentro da pasta associada ao banco de dados.

## Testes

Os testes automatizados cobrem os módulos de armazenamento, cache, árvore B+, analisador SQL, catálogo, executor e filtros. Na Parte 2, também verificam operadores de comparação, resultados das consultas, escolha entre varredura sequencial e por índice, chaves repetidas e persistência e reconstrução dos índices.

Para executar todos os testes, utilize o comando apresentado na seção Como executar.

## Limitações atuais

- As consultas retornam todas as colunas; nesta etapa, utilize SELECT *.
- Os índices são criados automaticamente somente para colunas INT; colunas CHAR utilizam varredura sequencial.
- O operador de diferença (<> ou !=) utiliza varredura sequencial.
- A gravação do registro e a atualização dos índices não são uma operação atômica única. Se ocorrer uma falha durante a atualização, o índice poderá precisar ser reconstruído.
- Esta implementação não deve ser considerada um sistema completo de transações e recuperação de falhas.

## Linguagem

- Python

## Equipe

- Valmir Ferreira
- Anderson Silva
