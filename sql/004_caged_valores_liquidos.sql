-- =============================================================================
-- 004_caged_valores_liquidos.sql: admissões/desligamentos podem ser negativos
-- =============================================================================
-- Os valores do CAGED são LÍQUIDOS: MOV + FOR (fora do prazo) − EXC (exclusões).
-- Em casos raros, uma exclusão aparece repetida em dois arquivos EXC mensais
-- (ex.: CAGEDEXC202608 e CAGEDEXC202609) e é subtraída duas vezes, deixando a
-- célula (competência × município × subclasse) com −1.
--
-- Verificado em 30/11/2026: a série oficial "com ajustes" do MTE (Tabela 7.1)
-- TAMBÉM subtrai as duas vezes. Subtraindo tudo, batemos com ela em 57 de 57
-- meses; removendo as repetições, 15 meses deixam de bater. Por isso mantemos o
-- valor líquido, mesmo negativo, e expomos esses casos na view de qualidade.

ALTER TABLE fato_emprego_mensal
    DROP CONSTRAINT fato_emprego_mensal_admissoes_check,
    DROP CONSTRAINT fato_emprego_mensal_desligamentos_check,
    DROP CONSTRAINT fato_emprego_mensal_soma_salario_admissao_check;

ALTER TABLE qualidade_emprego_sem_subclasse
    DROP CONSTRAINT qualidade_emprego_sem_subclasse_admissoes_check,
    DROP CONSTRAINT qualidade_emprego_sem_subclasse_desligamentos_check;

COMMENT ON COLUMN fato_emprego_mensal.admissoes IS
    'Admissões líquidas (MOV + FOR − EXC). Pode ser negativa em casos raros: exclusão repetida em dois arquivos EXC, que o MTE também subtrai duas vezes. Ver vw_qualidade_caged_negativos';
COMMENT ON COLUMN fato_emprego_mensal.desligamentos IS
    'Desligamentos líquidos (MOV + FOR − EXC). Pode ser negativo em casos raros: exclusão repetida em dois arquivos EXC, que o MTE também subtrai duas vezes. Ver vw_qualidade_caged_negativos';
COMMENT ON COLUMN fato_emprego_mensal.soma_salario_admissao IS
    'Soma líquida dos salários das admissões (MOV + FOR − EXC); dividir por admissoes para obter a média. Pode ser negativa nos mesmos casos raros das admissões';
COMMENT ON COLUMN qualidade_emprego_sem_subclasse.admissoes IS
    'Admissões líquidas (MOV + FOR − EXC); pode ser negativa em casos raros (ver vw_qualidade_caged_negativos)';
COMMENT ON COLUMN qualidade_emprego_sem_subclasse.desligamentos IS
    'Desligamentos líquidos (MOV + FOR − EXC); pode ser negativo em casos raros (ver vw_qualidade_caged_negativos)';


-- -----------------------------------------------------------------------------
-- Células com algum valor negativo, das duas tabelas do CAGED
-- -----------------------------------------------------------------------------
CREATE VIEW vw_qualidade_caged_negativos AS
SELECT 'fato_emprego_mensal' AS tabela, competencia, cod_municipio,
       subclasse::text AS subclasse, admissoes, desligamentos, saldo, soma_salario_admissao
FROM fato_emprego_mensal
WHERE admissoes < 0 OR desligamentos < 0 OR soma_salario_admissao < 0
UNION ALL
SELECT 'qualidade_emprego_sem_subclasse', competencia, cod_municipio,
       subclasse_original, admissoes, desligamentos, saldo, NULL
FROM qualidade_emprego_sem_subclasse
WHERE admissoes < 0 OR desligamentos < 0
ORDER BY competencia, cod_municipio, subclasse;

COMMENT ON VIEW vw_qualidade_caged_negativos IS
    'Células do CAGED com admissões, desligamentos ou soma de salários negativos (exclusões repetidas nos arquivos EXC do MTE); esperado: poucas ou nenhuma';
