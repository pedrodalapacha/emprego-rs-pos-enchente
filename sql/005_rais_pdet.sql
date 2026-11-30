-- =============================================================================
-- 005_rais_pdet.sql: RAIS Vínculos do PDET 2023-2025
-- =============================================================================
-- Série PRINCIPAL de estoque: 2023 a 2025, toda do PDET no formato novo
-- (processamento via eSocial). A RAIS do portal RS (fato_estoque_rais,
-- 2022-2023) fica só como referência. Motivo e diferenças: README.

-- -----------------------------------------------------------------------------
-- Grupos de tipo de vínculo (dicionário oficial da RAIS, layout 2020)
-- -----------------------------------------------------------------------------
-- Tabela pequena em vez de CHECK: o Power BI lê o nome legível e a marcação
-- "tipo_clt" daqui, e a regra fica num lugar só.
CREATE TABLE dim_grupo_vinculo (
    grupo         text       PRIMARY KEY,
    descricao     text       NOT NULL,
    tipo_clt      boolean    NOT NULL,
    codigos_rais  smallint[] NOT NULL,
    ordem         smallint   NOT NULL UNIQUE
);

COMMENT ON TABLE  dim_grupo_vinculo IS 'Grupos de "Tipo Vínculo" da RAIS; tipo_clt = comparável ao Novo CAGED';
COMMENT ON COLUMN dim_grupo_vinculo.tipo_clt IS 'true = entra na comparação com o CAGED (CLT, aprendiz e temporário). Avulso e diretor ficam fora: não são vínculo CLT';

INSERT INTO dim_grupo_vinculo (grupo, descricao, tipo_clt, codigos_rais, ordem) VALUES
    ('clt_indeterminado', 'CLT por prazo indeterminado',       true,  '{10,15,20,25}', 1),
    ('clt_determinado',   'CLT por prazo determinado',         true,  '{60,65,70,75}', 2),
    ('aprendiz',          'Aprendiz',                          true,  '{55}',          3),
    ('temporario',        'Temporário (Lei 6.019)',            true,  '{50}',          4),
    ('avulso',            'Trabalhador avulso',                false, '{40}',          5),
    ('estatutario',       'Servidor estatutário',              false, '{30,31,35}',    6),
    ('outros_publicos',   'Contratos de órgãos públicos',      false, '{90,95,96,97}', 7),
    ('diretor',           'Diretor sem vínculo empregatício',  false, '{80}',          8),
    ('ignorado',          'Ignorado / fora do dicionário',     false, '{-1,999}',      9);


-- -----------------------------------------------------------------------------
-- Estoque em 31/12 por ano × município × subclasse × grupo
-- -----------------------------------------------------------------------------
CREATE TABLE fato_estoque_rais_pdet (
    ano                   smallint NOT NULL CHECK (ano BETWEEN 2023 AND 2100),
    cod_municipio         integer  NOT NULL REFERENCES dim_municipio (cod_ibge),
    subclasse             char(7)  NOT NULL REFERENCES dim_cnae (subclasse),
    grupo_vinculo         text     NOT NULL REFERENCES dim_grupo_vinculo (grupo),
    vinculos              integer  NOT NULL CHECK (vinculos >= 0),
    vinculos_abandonados  integer  NOT NULL CHECK (vinculos_abandonados >= 0),
    PRIMARY KEY (ano, cod_municipio, subclasse, grupo_vinculo),
    -- Linha só existe se houver algum vínculo (evita zeros inúteis).
    CHECK (vinculos + vinculos_abandonados > 0)
);

COMMENT ON TABLE  fato_estoque_rais_pdet IS 'Vínculos ativos em 31/12 (RAIS Vínculos do PDET, formato novo), RS; série principal de estoque a partir de 2023';
COMMENT ON COLUMN fato_estoque_rais_pdet.vinculos IS 'Vínculos ativos em 31/12, SEM os abandonados';
COMMENT ON COLUMN fato_estoque_rais_pdet.vinculos_abandonados IS 'Vínculos marcados como abandonados (Ind Vínculo Abandonado = 1); o MTE recomenda excluir; as views excluem por padrão';

-- Mesma regra do CAGED: subclasse fora da dim_cnae (ex.: 8630505) não se perde.
CREATE TABLE qualidade_estoque_rais_sem_subclasse (
    ano                   smallint NOT NULL CHECK (ano BETWEEN 2023 AND 2100),
    cod_municipio         integer  NOT NULL REFERENCES dim_municipio (cod_ibge),
    subclasse_original    text     NOT NULL,
    grupo_vinculo         text     NOT NULL REFERENCES dim_grupo_vinculo (grupo),
    vinculos              integer  NOT NULL CHECK (vinculos >= 0),
    vinculos_abandonados  integer  NOT NULL CHECK (vinculos_abandonados >= 0),
    PRIMARY KEY (ano, cod_municipio, subclasse_original, grupo_vinculo)
);

COMMENT ON TABLE qualidade_estoque_rais_sem_subclasse IS 'Vínculos RAIS/PDET do RS com subclasse fora da dim_cnae; entram só nos totais estaduais';

COMMENT ON TABLE fato_estoque_rais IS 'REFERÊNCIA: vínculos ativos em 31/12 do portal RS (dee-5474), 2022-2023. A série principal é fato_estoque_rais_pdet (2023+); ver README';


-- -----------------------------------------------------------------------------
-- Totais do RS por ano e grupo (fato + qualidade), sem abandonados por padrão
-- -----------------------------------------------------------------------------
CREATE VIEW vw_estoque_rais_pdet_rs AS
WITH tudo AS (
    SELECT ano, grupo_vinculo, vinculos, vinculos_abandonados FROM fato_estoque_rais_pdet
    UNION ALL
    SELECT ano, grupo_vinculo, vinculos, vinculos_abandonados FROM qualidade_estoque_rais_sem_subclasse
)
SELECT
    t.ano,
    g.grupo                             AS grupo_vinculo,
    g.descricao,
    g.tipo_clt,
    sum(t.vinculos)::bigint             AS vinculos,
    sum(t.vinculos_abandonados)::bigint AS vinculos_abandonados
FROM tudo t
JOIN dim_grupo_vinculo g ON g.grupo = t.grupo_vinculo
GROUP BY t.ano, g.grupo, g.descricao, g.tipo_clt, g.ordem
ORDER BY t.ano, g.ordem;

COMMENT ON VIEW vw_estoque_rais_pdet_rs IS 'Estoque RAIS/PDET do RS por ano e grupo de vínculo; "vinculos" já exclui os abandonados';


-- -----------------------------------------------------------------------------
-- Comparação 2023: portal RS × PDET, por município e seção
-- -----------------------------------------------------------------------------
-- Usa só a fato do PDET (por seção); as 78 linhas de 8630505 (2023) ficam fora,
-- como já ficam fora do portal, que também é por seção.
CREATE VIEW vw_comparacao_rais_2023 AS
WITH pdet AS (
    SELECT f.cod_municipio, c.secao::text AS secao,
           sum(f.vinculos)::bigint                          AS sem_abandonados,
           sum(f.vinculos + f.vinculos_abandonados)::bigint AS com_abandonados
    FROM fato_estoque_rais_pdet f
    JOIN dim_cnae c USING (subclasse)
    WHERE f.ano = 2023
    GROUP BY f.cod_municipio, c.secao
)
SELECT
    COALESCE(p.cod_municipio, r.cod_municipio)   AS cod_municipio,
    COALESCE(p.secao, r.secao)                   AS secao,
    COALESCE(r.vinculos, 0)                      AS portal,
    COALESCE(p.com_abandonados, 0)               AS pdet_com_abandonados,
    COALESCE(p.sem_abandonados, 0)               AS pdet_sem_abandonados,
    COALESCE(p.com_abandonados, 0) - COALESCE(r.vinculos, 0) AS dif_com_abandonados,
    COALESCE(p.sem_abandonados, 0) - COALESCE(r.vinculos, 0) AS dif_sem_abandonados
FROM pdet p
FULL JOIN (SELECT cod_municipio, secao::text AS secao, vinculos
           FROM fato_estoque_rais WHERE ano = 2023) r
       ON r.cod_municipio = p.cod_municipio AND r.secao = p.secao;

COMMENT ON VIEW vw_comparacao_rais_2023 IS 'RAIS 2023 por município e seção: portal RS (referência) × PDET (série principal), com e sem vínculos abandonados';
