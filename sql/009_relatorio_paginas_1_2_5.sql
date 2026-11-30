-- =============================================================================
-- 009_relatorio_paginas_1_2_5.sql: views das páginas 1 (contexto), 2 (choque)
-- e 5 (CLT × estatutários) do relatório. Só SQL; o Power BI só visualiza.
-- =============================================================================
-- Convenções:
-- - admissões, desligamentos e saldo do RS vêm de vw_emprego_rs_mensal, a série
--   idêntica à oficial do MTE (57/57 meses);
-- - o estoque mensal vem de relatorio.mv_estoque_clt_mensal (reconstruído);
-- - RAIS sempre sem vínculos abandonados; "tipo CLT" = dim_grupo_vinculo.tipo_clt.


-- =============================================================================
-- Página 1: contexto (emprego no RS antes da enchente)
-- =============================================================================
CREATE VIEW relatorio.vw_contexto_mensal AS
WITH estoque AS (
    SELECT competencia, sum(estoque_clt)::numeric AS estoque_clt
    FROM relatorio.mv_estoque_clt_mensal GROUP BY 1
)
SELECT e.competencia,
       e.estoque_clt,
       o.admissoes, o.desligamentos, o.saldo,
       round(100 * (e.estoque_clt / lag(e.estoque_clt, 12) OVER (ORDER BY e.competencia) - 1), 2) AS var_12m_pct
FROM estoque e
JOIN vw_emprego_rs_mensal o USING (competencia);

COMMENT ON VIEW relatorio.vw_contexto_mensal IS
    'RS por mês: estoque CLT no fim do mês (reconstruído) e fluxos oficiais do CAGED; var_12m_pct = variação do estoque contra o mesmo mês do ano anterior (%), que anula a sazonalidade';


CREATE VIEW relatorio.vw_perfil_setorial_2023 AS
SELECT c.secao::text AS secao, c.desc_secao,
       sum(f.vinculos) FILTER (WHERE g.tipo_clt)::bigint AS vinculos_clt,
       sum(f.vinculos)::bigint AS vinculos_total,
       round(100.0 * sum(f.vinculos) FILTER (WHERE g.tipo_clt)
             / sum(sum(f.vinculos) FILTER (WHERE g.tipo_clt)) OVER (), 2) AS pct_clt_rs,
       round(100.0 * sum(f.vinculos) / sum(sum(f.vinculos)) OVER (), 2) AS pct_total_rs
FROM fato_estoque_rais_pdet f
JOIN dim_grupo_vinculo g ON g.grupo = f.grupo_vinculo
JOIN dim_cnae c USING (subclasse)
WHERE f.ano = 2023
GROUP BY c.secao, c.desc_secao;

COMMENT ON VIEW relatorio.vw_perfil_setorial_2023 IS
    'Composição setorial do emprego em 31/12/2023 (RAIS, sem abandonados): vínculos tipo CLT e totais (inclui estatutários) por seção CNAE';


CREATE VIEW relatorio.vw_mapa_municipios AS
WITH rais AS (
    SELECT f.cod_municipio,
           sum(f.vinculos) FILTER (WHERE g.tipo_clt)::bigint AS vinculos_clt_2023,
           sum(f.vinculos)::bigint AS vinculos_total_2023
    FROM fato_estoque_rais_pdet f
    JOIN dim_grupo_vinculo g ON g.grupo = f.grupo_vinculo
    WHERE f.ano = 2023
    GROUP BY 1
)
SELECT m.cod_ibge, m.nome, m.latitude, m.longitude,
       m.regiao_imediata, m.regiao_intermediaria,
       m.grupo_exposicao, m.grupo_exposicao_corte5,
       m.pct_vinc_mancha, m.pct_vinc_nao_localizados, m.pct_pop_mancha,
       m.decreto_estadual, m.calamidade_set2023,
       COALESCE(r.vinculos_clt_2023, 0) AS vinculos_clt_2023,
       COALESCE(r.vinculos_total_2023, 0) AS vinculos_total_2023
FROM dim_municipio m
LEFT JOIN rais r ON r.cod_municipio = m.cod_ibge
WHERE NOT m.ignorado;

COMMENT ON VIEW relatorio.vw_mapa_municipios IS
    'Um ponto por sede municipal: grupo de exposição, % dos empregos na mancha (Ipea; piso), % da população na mancha (IBGE), decreto e emprego RAIS 2023';


-- =============================================================================
-- Página 2: o choque (saldo mensal)
-- =============================================================================
CREATE VIEW relatorio.vw_saldo_mensal_rs AS
WITH base AS (
    SELECT competencia, admissoes, desligamentos, saldo FROM vw_emprego_rs_mensal
),
esperado AS (   -- referência sazonal: média do mesmo mês em 2022 e 2023
    SELECT extract(month FROM competencia) AS mes, round(avg(saldo), 1) AS saldo_esperado
    FROM base
    WHERE competencia BETWEEN DATE '2022-01-01' AND DATE '2023-12-01'
    GROUP BY 1
)
SELECT b.competencia, b.admissoes, b.desligamentos, b.saldo,
       e.saldo_esperado,
       b.saldo - e.saldo_esperado AS desvio,
       CASE WHEN b.competencia >= DATE '2024-05-01' THEN
           sum(b.saldo - e.saldo_esperado) FILTER (WHERE b.competencia >= DATE '2024-05-01')
               OVER (ORDER BY b.competencia)
       END AS desvio_acumulado,
       b.competencia IN (DATE '2024-05-01', DATE '2024-06-01') AS destaque
FROM base b
JOIN esperado e ON e.mes = extract(month FROM b.competencia);

COMMENT ON VIEW relatorio.vw_saldo_mensal_rs IS
    'Saldo mensal do RS (oficial). saldo_esperado = média do mesmo mês em 2022-2023; desvio = saldo - esperado; desvio_acumulado = soma dos desvios desde mai/2024; destaque = mai e jun/2024';


CREATE VIEW relatorio.vw_saldo_mensal_grupo AS
WITH g AS (
    SELECT e.competencia, m.grupo_exposicao,
           sum(e.admissoes)::numeric AS admissoes, sum(e.desligamentos)::numeric AS desligamentos,
           sum(e.saldo)::numeric AS saldo, sum(e.estoque_clt)::numeric AS estoque_clt
    FROM relatorio.mv_estoque_clt_mensal e
    JOIN dim_municipio m ON m.cod_ibge = e.cod_municipio
    GROUP BY 1, 2
)
SELECT competencia, grupo_exposicao, admissoes, desligamentos, saldo,
       estoque_clt - saldo AS estoque_mes_anterior,   -- por construção do estoque reconstruído
       round(100 * saldo / (estoque_clt - saldo), 3) AS taxa_saldo_pct,
       round(100 * admissoes / (estoque_clt - saldo), 3) AS taxa_adm_pct,
       round(100 * desligamentos / (estoque_clt - saldo), 3) AS taxa_desl_pct
FROM g;

COMMENT ON VIEW relatorio.vw_saldo_mensal_grupo IS
    'Fluxos do CAGED por grupo de exposição; taxas = % do estoque CLT do mês anterior, comparáveis entre grupos de tamanhos diferentes';


-- =============================================================================
-- Página 5: CLT × estatutários (RAIS 2023-2025)
-- =============================================================================
CREATE VIEW relatorio.vw_rais_tipo_vinculo AS
WITH base AS (
    SELECT f.ano, m.grupo_exposicao,
           CASE WHEN g.tipo_clt THEN 'tipo_clt'
                WHEN g.grupo = 'estatutario' THEN 'estatutario'
                WHEN g.grupo = 'outros_publicos' THEN 'outros_publicos'
                ELSE 'demais' END AS categoria,
           f.vinculos
    FROM fato_estoque_rais_pdet f
    JOIN dim_grupo_vinculo g ON g.grupo = f.grupo_vinculo
    JOIN dim_municipio m ON m.cod_ibge = f.cod_municipio
),
agregado AS (
    SELECT ano, COALESCE(grupo_exposicao, 'todos') AS grupo_exposicao, categoria, sum(vinculos)::bigint AS vinculos
    FROM base
    GROUP BY GROUPING SETS ((ano, grupo_exposicao, categoria), (ano, categoria))
)
SELECT ano, grupo_exposicao, categoria, vinculos,
       vinculos - lag(vinculos) OVER w AS var_abs,
       round(100.0 * (vinculos::numeric / lag(vinculos) OVER w - 1), 2) AS var_pct,
       round(100.0 * vinculos / first_value(vinculos) OVER w, 2) AS indice_2023
FROM agregado
WINDOW w AS (PARTITION BY grupo_exposicao, categoria ORDER BY ano);

COMMENT ON VIEW relatorio.vw_rais_tipo_vinculo IS
    'RAIS 31/12 (sem abandonados) por ano, grupo de exposição (e "todos") e categoria: tipo_clt (CLT, aprendiz, temporário), estatutario, outros_publicos, demais (avulso, diretor, ignorado). indice_2023 = 100 em 2023';


CREATE VIEW relatorio.vw_rais_did_anual AS
SELECT t.categoria, t.ano, t.grupo_exposicao AS grupo,
       round(t.indice_2023 - 100, 2) AS var_pct_grupo,
       round(c.indice_2023 - 100, 2) AS var_pct_controle,
       round(t.indice_2023 - c.indice_2023, 2) AS diferenca_pp
FROM relatorio.vw_rais_tipo_vinculo t
JOIN relatorio.vw_rais_tipo_vinculo c
  ON c.categoria = t.categoria AND c.ano = t.ano AND c.grupo_exposicao = 'sem_exposicao_direta'
WHERE t.grupo_exposicao IN ('alto', 'baixo') AND t.ano > 2023;

COMMENT ON VIEW relatorio.vw_rais_did_anual IS
    'Diferença em diferenças anual (descritiva, 3 pontos): variação % desde 2023 no grupo menos a do grupo sem exposição direta, em pontos percentuais';

GRANT SELECT ON ALL TABLES IN SCHEMA relatorio TO relatorio_leitura;
