-- =============================================================================
-- 008_relatorio_estoque.sql: esquema do relatório (Power BI) e estoque CLT mensal
-- =============================================================================
-- O Power BI lê SÓ o esquema "relatorio". Os cálculos ficam aqui (SQL) e nas
-- tabelas res_* que o Python grava (Fase 4); o relatório só visualiza.

CREATE SCHEMA relatorio;
COMMENT ON SCHEMA relatorio IS 'Views e tabelas prontas para o relatório em Power BI (Fase 4); leitura pelo papel relatorio_leitura';

-- Papel de GRUPO, sem login: concede leitura do esquema relatorio e nada mais.
-- O usuário de login do Power BI é criado por scripts/criar_usuario_leitura.py,
-- com a senha do .env (senha nunca entra no Git nem nas migrações).
DO $$
BEGIN
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'relatorio_leitura') THEN
        CREATE ROLE relatorio_leitura NOLOGIN;
    END IF;
END $$;

REVOKE ALL ON SCHEMA public FROM relatorio_leitura;
GRANT USAGE ON SCHEMA relatorio TO relatorio_leitura;
-- Vale para tudo o que for criado no esquema daqui em diante (views das páginas).
ALTER DEFAULT PRIVILEGES IN SCHEMA relatorio GRANT SELECT ON TABLES TO relatorio_leitura;


-- -----------------------------------------------------------------------------
-- Estoque CLT mensal reconstruído, por município × seção CNAE
-- -----------------------------------------------------------------------------
-- O CAGED dá fluxos (saldo); a RAIS dá o estoque só em 31/12. Reconstruímos o
-- estoque mensal ancorado em dez/2023 (último dezembro antes da enchente):
--
--   estoque(t) = RAIS_CLT(31/12/2023)
--              + [ soma do saldo CAGED até t  -  soma do saldo CAGED até dez/2023 ]
--
-- Para t < dez/2023 o colchete é negativo (volta no tempo); para t > dez/2023,
-- positivo. RAIS_CLT = grupos "tipo CLT" da dim_grupo_vinculo, sem abandonados.
-- RAIS 2024 e 2025 NÃO entram na conta: servem para conferir o método
-- (vw_conferencia_estoque).
-- Fora daqui: subclasse 9999999 e o município "Ignorado (RS)" (sem setor ou
-- sem município); entram só nos totais estaduais de vw_emprego_rs_mensal.
CREATE MATERIALIZED VIEW relatorio.mv_estoque_clt_mensal AS
WITH ancora AS (
    SELECT f.cod_municipio, c.secao, sum(f.vinculos)::bigint AS estoque_dez23
    FROM fato_estoque_rais_pdet f
    JOIN dim_grupo_vinculo g ON g.grupo = f.grupo_vinculo AND g.tipo_clt
    JOIN dim_cnae c USING (subclasse)
    WHERE f.ano = 2023
    GROUP BY 1, 2
),
saldo AS (
    SELECT e.competencia, e.cod_municipio, c.secao, sum(e.saldo)::bigint AS saldo,
           sum(e.admissoes)::bigint AS admissoes, sum(e.desligamentos)::bigint AS desligamentos
    FROM fato_emprego_mensal e
    JOIN dim_cnae c USING (subclasse)
    JOIN dim_municipio m ON m.cod_ibge = e.cod_municipio AND NOT m.ignorado
    GROUP BY 1, 2, 3
),
celulas AS (   -- toda combinação município × seção que aparece na RAIS ou no CAGED
    SELECT cod_municipio, secao FROM ancora
    UNION
    SELECT DISTINCT cod_municipio, secao FROM saldo
),
meses AS (
    SELECT DISTINCT competencia FROM fato_emprego_mensal
),
grade AS (
    SELECT m.competencia, c.cod_municipio, c.secao,
           COALESCE(s.saldo, 0) AS saldo, COALESCE(s.admissoes, 0) AS admissoes,
           COALESCE(s.desligamentos, 0) AS desligamentos
    FROM meses m CROSS JOIN celulas c
    LEFT JOIN saldo s USING (competencia, cod_municipio, secao)
),
acumulado AS (
    SELECT g.*,
           sum(saldo) OVER w AS saldo_acumulado,
           sum(saldo) FILTER (WHERE competencia <= DATE '2023-12-01')
               OVER (PARTITION BY cod_municipio, secao) AS saldo_acumulado_dez23
    FROM grade g
    WINDOW w AS (PARTITION BY cod_municipio, secao ORDER BY competencia)
)
SELECT a.competencia, a.cod_municipio, a.secao, a.admissoes, a.desligamentos, a.saldo,
       COALESCE(an.estoque_dez23, 0) + a.saldo_acumulado - a.saldo_acumulado_dez23 AS estoque_clt
FROM acumulado a
LEFT JOIN ancora an USING (cod_municipio, secao);

CREATE UNIQUE INDEX ON relatorio.mv_estoque_clt_mensal (competencia, cod_municipio, secao);
COMMENT ON MATERIALIZED VIEW relatorio.mv_estoque_clt_mensal IS
    'Estoque CLT no fim de cada mês por município × seção: RAIS tipo CLT de 31/12/2023 + saldo acumulado do CAGED. '
    'Atualizar com REFRESH MATERIALIZED VIEW depois de recarregar CAGED/RAIS';
COMMENT ON COLUMN relatorio.mv_estoque_clt_mensal.estoque_clt IS
    'Vínculos CLT no fim do mês (reconstruído). Pode ser negativo em células pequenas: diferença entre CAGED e RAIS; ver vw_conferencia_estoque';


-- -----------------------------------------------------------------------------
-- Conferência do método: estoque reconstruído em dezembro × RAIS do mesmo ano
-- -----------------------------------------------------------------------------
-- 2023 bate por construção (é a âncora). 2024 e 2025 são o teste de verdade.
CREATE VIEW relatorio.vw_conferencia_estoque AS
WITH reconstruido AS (
    SELECT extract(year FROM e.competencia)::int AS ano, e.cod_municipio, e.secao, e.estoque_clt
    FROM relatorio.mv_estoque_clt_mensal e
    WHERE extract(month FROM e.competencia) = 12
),
rais AS (
    SELECT f.ano, f.cod_municipio, c.secao, sum(f.vinculos)::bigint AS estoque_rais
    FROM fato_estoque_rais_pdet f
    JOIN dim_grupo_vinculo g ON g.grupo = f.grupo_vinculo AND g.tipo_clt
    JOIN dim_cnae c USING (subclasse)
    GROUP BY 1, 2, 3
),
celula AS (
    SELECT COALESCE(r.ano, a.ano) AS ano, COALESCE(r.cod_municipio, a.cod_municipio) AS cod_municipio,
           COALESCE(r.secao, a.secao) AS secao,
           COALESCE(r.estoque_clt, 0) AS reconstruido, COALESCE(a.estoque_rais, 0) AS rais
    FROM reconstruido r
    FULL JOIN rais a USING (ano, cod_municipio, secao)
    -- Só anos com RAIS do PDET (2023 em diante); 2022 não tem com o que conferir.
    WHERE COALESCE(r.ano, a.ano) IN (SELECT DISTINCT ano FROM rais)
)
SELECT c.ano, 'RS' AS nivel, 'RS' AS chave, 'Rio Grande do Sul' AS descricao,
       sum(c.reconstruido) AS estoque_reconstruido, sum(c.rais) AS estoque_rais
FROM celula c GROUP BY c.ano
UNION ALL
SELECT c.ano, 'grupo_exposicao', m.grupo_exposicao, m.grupo_exposicao, sum(c.reconstruido), sum(c.rais)
FROM celula c JOIN dim_municipio m ON m.cod_ibge = c.cod_municipio GROUP BY c.ano, m.grupo_exposicao
UNION ALL
SELECT c.ano, 'secao', c.secao::text, min(s.desc_secao), sum(c.reconstruido), sum(c.rais)
FROM celula c JOIN (SELECT DISTINCT secao, desc_secao FROM dim_cnae) s ON s.secao = c.secao
GROUP BY c.ano, c.secao;

COMMENT ON VIEW relatorio.vw_conferencia_estoque IS
    'Estoque CLT reconstruído em dezembro (âncora RAIS 2023 + saldo CAGED) × RAIS tipo CLT do mesmo ano, por RS, grupo de exposição e seção';

-- Mesma conferência por município (distribuição do erro do método).
CREATE VIEW relatorio.vw_conferencia_estoque_municipio AS
SELECT extract(year FROM e.competencia)::int AS ano, e.cod_municipio, m.nome, m.grupo_exposicao,
       sum(e.estoque_clt) AS estoque_reconstruido,
       COALESCE(max(r.estoque_rais), 0) AS estoque_rais
FROM relatorio.mv_estoque_clt_mensal e
JOIN dim_municipio m ON m.cod_ibge = e.cod_municipio
LEFT JOIN (
    SELECT f.ano, f.cod_municipio, sum(f.vinculos)::bigint AS estoque_rais
    FROM fato_estoque_rais_pdet f JOIN dim_grupo_vinculo g ON g.grupo = f.grupo_vinculo AND g.tipo_clt
    GROUP BY 1, 2
) r ON r.ano = extract(year FROM e.competencia) AND r.cod_municipio = e.cod_municipio
WHERE extract(month FROM e.competencia) = 12
  AND extract(year FROM e.competencia) IN (SELECT DISTINCT ano FROM fato_estoque_rais_pdet)
GROUP BY 1, 2, 3, 4;

COMMENT ON VIEW relatorio.vw_conferencia_estoque_municipio IS
    'Estoque CLT reconstruído em dezembro × RAIS tipo CLT, por município (para medir a dispersão do erro do método)';

-- Por segurança, GRANT explícito sobre o que já existe no esquema (o ALTER
-- DEFAULT PRIVILEGES só cobre objetos criados depois dele, pelo mesmo papel).
GRANT SELECT ON ALL TABLES IN SCHEMA relatorio TO relatorio_leitura;
