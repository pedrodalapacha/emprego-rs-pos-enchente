-- =============================================================================
-- 013_relatorio_dicionario.sql: dicionário de dados do esquema relatorio
-- =============================================================================
-- Lido direto do catálogo do PostgreSQL: lista cada view/tabela do relatório e
-- suas colunas, com o tipo e o COMMENT. Não precisa de manutenção: qualquer
-- objeto novo aparece sozinho. Referência para montar o Power BI (Fase 7).

CREATE VIEW relatorio.vw_dicionario AS
SELECT c.relname AS objeto,
       CASE c.relkind WHEN 'v' THEN 'view' WHEN 'm' THEN 'materialized view' WHEN 'r' THEN 'tabela' END AS tipo,
       obj_description(c.oid, 'pg_class') AS descricao_objeto,
       a.attnum AS posicao,
       a.attname AS coluna,
       format_type(a.atttypid, a.atttypmod) AS tipo_dado,
       col_description(c.oid, a.attnum) AS descricao_coluna
FROM pg_class c
JOIN pg_namespace n ON n.oid = c.relnamespace AND n.nspname = 'relatorio'
JOIN pg_attribute a ON a.attrelid = c.oid AND a.attnum > 0 AND NOT a.attisdropped
WHERE c.relkind IN ('v', 'm', 'r')
ORDER BY c.relname, a.attnum;

COMMENT ON VIEW relatorio.vw_dicionario IS
    'Dicionário de dados do esquema relatorio (objetos, colunas, tipos e descrições), lido do catálogo do PostgreSQL';

-- Faltava na migração 010 (achado pelo teste "todo objeto do relatório tem descrição").
COMMENT ON VIEW relatorio.vw_evento_principal_vs_ajustado IS
    'Página 4: estudo de evento mensal da versão principal (estoque A) ao lado da ajustada à RAIS (B), com IC do bootstrap por município';

GRANT SELECT ON ALL TABLES IN SCHEMA relatorio TO relatorio_leitura;
