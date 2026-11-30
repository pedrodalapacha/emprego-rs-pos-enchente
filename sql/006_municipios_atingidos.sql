-- =============================================================================
-- 006_municipios_atingidos.sql: exposição à enchente de 2024
-- =============================================================================
-- Definição principal (decidida na Fase 3): % dos vínculos formais dentro da
-- mancha de inundação (Ipea, Nota Técnica nº 01), em três grupos:
--   alto (>= 10%) / baixo (> 0 e < 10%) / sem_exposicao_direta (0 ou sem decreto)
-- Robustez: corte de 5%, intensidade contínua, % da população na mancha (IBGE),
-- decreto estadual 57.626 e exclusão dos municípios da enchente de set/2023.
-- A lista federal (Portaria MIDR 1.802/2024) não pôde ser obtida automaticamente.
--
-- Nomes, coordenadas e regiões passam a vir do IBGE (Localidades 2022 / API de
-- localidades), um único critério para os 497: coordenada da SEDE municipal.

-- -----------------------------------------------------------------------------
-- Sai: colunas da Fase 0 que nunca foram preenchidas e mudaram de definição
-- -----------------------------------------------------------------------------
ALTER TABLE dim_municipio
    DROP CONSTRAINT dim_municipio_ignorado_sem_grupo,
    DROP COLUMN grupo,              -- era "Portaria 1.802"; virou decreto_estadual + grupo_exposicao
    DROP COLUMN pct_pop_atingida,   -- virou pop_mancha / pct_pop_mancha (IBGE, mesma base do Ipea)
    DROP COLUMN mesorregiao;        -- vazia; o IBGE substituiu mesorregiões por regiões geográficas (2017)

-- -----------------------------------------------------------------------------
-- Entra
-- -----------------------------------------------------------------------------
ALTER TABLE dim_municipio
    -- Regiões geográficas do IBGE (2017): úteis para mapas e efeitos fixos regionais.
    ADD COLUMN cod_regiao_imediata       integer,
    ADD COLUMN regiao_imediata           text,
    ADD COLUMN cod_regiao_intermediaria  integer,
    ADD COLUMN regiao_intermediaria      text,

    -- Decreto estadual 57.626 (21/05/2024): 78 calamidade, 340 emergência, 79 sem decreto.
    ADD COLUMN decreto_estadual   text CHECK (decreto_estadual IN ('calamidade', 'emergencia', 'sem_decreto')),
    -- Decreto estadual 57.197 (set/2023): 20 municípios em calamidade na enchente ANTERIOR.
    ADD COLUMN calamidade_set2023 boolean NOT NULL DEFAULT false,

    -- IBGE, mancha_v3 (INPE/ANA): população dentro da mancha × população do Censo 2022.
    ADD COLUMN pop_mancha         integer CHECK (pop_mancha >= 0),
    ADD COLUMN pop_censo2022      integer CHECK (pop_censo2022 > 0),
    ADD COLUMN pct_pop_mancha     numeric(7, 4)
        GENERATED ALWAYS AS (round(100.0 * pop_mancha / pop_censo2022, 4)) STORED,

    -- Ipea NT 01: % dos vínculos formais (eSocial, abr/2024) dentro da mancha.
    -- Só existe para os 418 municípios com decreto (NULL = não avaliado pelo Ipea).
    ADD COLUMN pct_vinc_mancha          numeric(5, 1) CHECK (pct_vinc_mancha BETWEEN 0 AND 100),
    -- % dos vínculos cujo endereço o Ipea não localizou: o pct_vinc_mancha é um piso.
    ADD COLUMN pct_vinc_nao_localizados numeric(5, 1) CHECK (pct_vinc_nao_localizados BETWEEN 0 AND 100),

    -- Grupos calculados pelo próprio banco: não tem como ficarem inconsistentes com o %.
    ADD COLUMN grupo_exposicao text GENERATED ALWAYS AS (
        CASE WHEN ignorado THEN NULL
             WHEN pct_vinc_mancha >= 10 THEN 'alto'
             WHEN pct_vinc_mancha > 0   THEN 'baixo'
             ELSE 'sem_exposicao_direta' END) STORED,
    ADD COLUMN grupo_exposicao_corte5 text GENERATED ALWAYS AS (
        CASE WHEN ignorado THEN NULL
             WHEN pct_vinc_mancha >= 5 THEN 'alto'
             WHEN pct_vinc_mancha > 0  THEN 'baixo'
             ELSE 'sem_exposicao_direta' END) STORED,

    -- Regras de coerência
    ADD CONSTRAINT dim_municipio_ignorado_sem_exposicao CHECK (
        NOT ignorado OR (decreto_estadual IS NULL AND pop_mancha IS NULL AND pct_vinc_mancha IS NULL)),
    -- O Ipea avaliou exatamente os municípios com decreto.
    ADD CONSTRAINT dim_municipio_ipea_so_com_decreto CHECK (
        ignorado OR decreto_estadual IS NULL OR (pct_vinc_mancha IS NULL) = (decreto_estadual = 'sem_decreto'));

COMMENT ON TABLE  dim_municipio IS 'Municípios do RS: códigos, nomes e sedes (IBGE), regiões geográficas e exposição à enchente de 2024 (Fase 3)';
COMMENT ON COLUMN dim_municipio.nome IS 'Nome oficial (IBGE, API de localidades / Localidades 2022)';
COMMENT ON COLUMN dim_municipio.latitude  IS 'Latitude da sede municipal (IBGE, Localidades 2022)';
COMMENT ON COLUMN dim_municipio.longitude IS 'Longitude da sede municipal (IBGE, Localidades 2022)';
COMMENT ON COLUMN dim_municipio.decreto_estadual IS 'Decreto RS 57.626 de 21/05/2024. A lista federal (Portaria MIDR 1.802/2024) não pôde ser obtida automaticamente';
COMMENT ON COLUMN dim_municipio.calamidade_set2023 IS 'Em calamidade na enchente de set/2023 (Decreto RS 57.197): excluir no teste de robustez';
COMMENT ON COLUMN dim_municipio.pop_mancha IS 'Pessoas dentro da mancha de inundação mancha_v3 (IBGE/INPE/ANA, 26/06/2024); 0 = fora da planilha do IBGE';
COMMENT ON COLUMN dim_municipio.pct_vinc_mancha IS 'Ipea, Nota Técnica nº 01: % dos vínculos formais privados (eSocial, abr/2024) dentro da mancha; NULL = sem decreto, não avaliado';
COMMENT ON COLUMN dim_municipio.pct_vinc_nao_localizados IS 'Ipea: % dos vínculos sem endereço localizado; pct_vinc_mancha é um piso';
COMMENT ON COLUMN dim_municipio.grupo_exposicao IS 'Definição PRINCIPAL: alto (>= 10% dos vínculos na mancha), baixo (> 0), sem_exposicao_direta (0 ou sem decreto)';
COMMENT ON COLUMN dim_municipio.grupo_exposicao_corte5 IS 'Robustez: mesmo critério com corte de 5%';
