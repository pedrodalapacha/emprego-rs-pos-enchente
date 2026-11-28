-- =============================================================================
-- 002_rais_definitiva.sql: estrutura definitiva da RAIS do portal RS (Fase 1)
-- =============================================================================
-- Fonte: dados.rs.gov.br, conjunto dee-5474 ("Emprego - 2022 em diante - Número
-- de Vínculos Empregatícios - Ativos - CNAE 2.0 Seção"). São 21 CSVs (um por
-- seção CNAE, A a U), cada um com os 497 municípios e uma coluna por ano.
-- Conferido em 27/11/2026: os arquivos trazem só 2022 e 2023.
-- =============================================================================

-- O CSV traz as coordenadas de cada município: guardamos para os mapas.
-- Limites aproximados do RS, só para barrar erro grosseiro (ex.: sinal trocado).
ALTER TABLE dim_municipio
    ADD COLUMN latitude  numeric(9, 6) CHECK (latitude  BETWEEN -34 AND -27),
    ADD COLUMN longitude numeric(9, 6) CHECK (longitude BETWEEN -58 AND -49);

COMMENT ON COLUMN dim_municipio.latitude  IS 'Latitude da sede municipal (fonte: CSV do portal RS, dee-5474)';
COMMENT ON COLUMN dim_municipio.longitude IS 'Longitude da sede municipal (fonte: CSV do portal RS, dee-5474)';


-- A versão provisória (001) aceitava município/seção nulos para guardar totais.
-- Os dados vêm sempre por município E seção, e os totais saem de uma view;
-- então recriamos a tabela, agora mais rígida. Ela estava vazia.
DROP TABLE fato_estoque_rais;

CREATE TABLE fato_estoque_rais (
    -- Ano de referência: estoque de vínculos ativos em 31/12 desse ano.
    ano            smallint NOT NULL CHECK (ano BETWEEN 2000 AND 2100),
    cod_municipio  integer  NOT NULL REFERENCES dim_municipio (cod_ibge),
    -- Seção CNAE 2.0 (A a U). Não é FK porque dim_cnae tem uma linha por subclasse.
    secao          char(1)  NOT NULL CHECK (secao ~ '^[A-U]$'),
    vinculos       integer  NOT NULL CHECK (vinculos >= 0),
    PRIMARY KEY (ano, cod_municipio, secao)
);

COMMENT ON TABLE fato_estoque_rais IS 'Vínculos ativos em 31/12 por ano, município e seção CNAE (RAIS, via portal RS dee-5474)';


-- Totais do RS por ano e seção, mais o total geral de cada ano.
-- GROUPING SETS calcula os dois níveis numa única passada pela tabela.
CREATE VIEW vw_estoque_rais_rs AS
SELECT
    ano,
    COALESCE(secao::text, 'TOTAL') AS secao,
    sum(vinculos)::bigint          AS vinculos,
    count(*) FILTER (WHERE vinculos > 0) AS municipios_com_vinculos
FROM fato_estoque_rais
GROUP BY GROUPING SETS ((ano, secao), (ano));

COMMENT ON VIEW vw_estoque_rais_rs IS 'Estoque RAIS do RS por ano e seção; secao = TOTAL traz a soma de todas as seções';
