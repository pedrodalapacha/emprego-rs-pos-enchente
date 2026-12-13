-- =============================================================================
-- 016_indices_desempenho.sql: índices secundários (Fase 6)
-- =============================================================================
-- Só entram aqui os índices com ganho MEDIDO com EXPLAIN (ANALYZE, BUFFERS).
-- Planos e tempos em docs/desempenho/; para repetir: scripts/medir_desempenho.py.
--
-- As consultas do relatório somam tabelas inteiras, e nesse caso ler a tabela
-- toda (Seq Scan) já é o melhor plano. Índice só compensa onde a consulta usa
-- uma fração pequena das linhas. Por isso os dois são PARCIAIS (com WHERE):
-- guardam só as linhas que interessam e ocupam pouco espaço.
--
-- Testados e descartados, sem ganho: município + competência, subclasse e
-- cobertura por competência no CAGED; subclasse e cobertura na RAIS; município
-- + seção e estoque negativo no estoque mensal. Detalhes no README (Fase 6).

-- Ajuda t_resumo_qualidade (via vw_qualidade_caged_negativos): acha as poucas
-- células negativas sem ler as 1,47 milhão de linhas do CAGED.
-- O WHERE precisa ser igual ao da view para o PostgreSQL usar o índice.
CREATE INDEX IF NOT EXISTS ix_fato_emprego_mensal_negativos
    ON fato_emprego_mensal (competencia, cod_municipio, subclasse)
    WHERE admissoes < 0 OR desligamentos < 0 OR soma_salario_admissao < 0;

COMMENT ON INDEX ix_fato_emprego_mensal_negativos IS
    'Células negativas do CAGED (vw_qualidade_caged_negativos, t_resumo_qualidade)';

-- Ajuda f_conferencia_estoque e t_resumo_qualidade (via vw_conferencia_estoque):
-- só os meses de dezembro, 7% das linhas. INCLUDE traz o estoque junto, e a
-- consulta nem precisa abrir a materialized view (Index Only Scan).
CREATE INDEX IF NOT EXISTS ix_mv_estoque_clt_mensal_dezembro
    ON relatorio.mv_estoque_clt_mensal (competencia, cod_municipio, secao) INCLUDE (estoque_clt)
    WHERE extract(month FROM competencia) = 12;

COMMENT ON INDEX relatorio.ix_mv_estoque_clt_mensal_dezembro IS
    'Estoque CLT de dezembro (vw_conferencia_estoque: f_conferencia_estoque, t_resumo_qualidade)';
