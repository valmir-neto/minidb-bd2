CREATE TABLE aluno (id INT, nome CHAR(20));
INSERT INTO aluno VALUES (1, 'Valmir');
INSERT INTO aluno VALUES (2, 'Anderson');
INSERT INTO aluno VALUES (2, 'Ana');

SELECT * FROM aluno;
SELECT * FROM aluno WHERE id = 2;
SELECT * FROM aluno WHERE id >= 2;
SELECT * FROM aluno WHERE nome = 'Valmir';
<<<<<<< Updated upstream
SELECT * FROM aluno WHERE id <> 2;
=======
SELECT * FROM aluno WHERE id <> 2;
>>>>>>> Stashed changes
