-- =============================================================================
-- 001_schema.sql: schema inicial (Fase 0)
-- =============================================================================
-- Aplicado por: uv run python scripts/aplicar_sql.py
-- Cada arquivo sql/NNN_*.sql roda UMA vez e fica registrado em schema_migrations.
-- Mudanças futuras NÃO editam este arquivo: viram 002_..., 003_... etc.
--
-- Sobre índices: aqui só existem os índices criados automaticamente pelas
-- PRIMARY KEY e UNIQUE. Índices secundários (ex.: por município + competência,
-- ou nas colunas de chave estrangeira) ficam de fora DE PROPÓSITO, para medir
-- o antes/depois com EXPLAIN ANALYZE na Fase 6.
-- =============================================================================


-- -----------------------------------------------------------------------------
-- dim_municipio: os 497 municípios do RS
-- -----------------------------------------------------------------------------
CREATE TABLE dim_municipio (
    -- Código IBGE de 7 dígitos (6 dígitos + 1 dígito verificador). RS = 43xxxxx.
    cod_ibge          integer PRIMARY KEY
                      CHECK (cod_ibge BETWEEN 4300000 AND 4399999),
    -- Código de 6 dígitos (sem o verificador), calculado automaticamente.
    -- Bases do Ministério do Trabalho costumam usar este formato (confirmar no
    -- layout do Novo CAGED na Fase 2).
    cod_ibge6         integer GENERATED ALWAYS AS (cod_ibge / 10) STORED UNIQUE,
    -- Código de município da Receita Federal (tabela TOM/SIAFI), usado no CNPJ.
    -- Preenchido na Fase 5 com uma tabela de conversão.
    cod_receita       integer UNIQUE CHECK (cod_receita > 0),
    nome              text NOT NULL,
    mesorregiao       text,
    -- Grupo de tratamento da diferença em diferenças (preenchido na Fase 3).
    grupo             text CHECK (grupo IN ('calamidade', 'emergencia', 'nao_atingido')),
    -- Percentual da população atingida (Nota Técnica do IPEA, Fase 3).
    pct_pop_atingida  numeric(5, 2) CHECK (pct_pop_atingida BETWEEN 0 AND 100)
);

COMMENT ON TABLE  dim_municipio IS 'Municípios do RS com códigos IBGE/Receita e grupo de impacto da enchente de 2024';
COMMENT ON COLUMN dim_municipio.cod_ibge6 IS 'Código IBGE sem dígito verificador (cod_ibge / 10)';
COMMENT ON COLUMN dim_municipio.grupo IS 'calamidade / emergencia / nao_atingido (Portaria MIDR 1.802/2024; Fase 3)';
COMMENT ON COLUMN dim_municipio.pct_pop_atingida IS 'Percentual da população atingida, 0 a 100 (Nota Técnica IPEA; Fase 3)';


-- -----------------------------------------------------------------------------
-- dim_cnae: hierarquia CNAE 2.x, uma linha por subclasse
-- Tabela "achatada" (desnormalizada): cada linha já traz classe, grupo, divisão
-- e seção. São ~1.300 linhas, então a repetição não pesa e as consultas ficam
-- simples (sem 4 joins).
-- -----------------------------------------------------------------------------
CREATE TABLE dim_cnae (
    subclasse       char(7) PRIMARY KEY CHECK (subclasse ~ '^[0-9]{7}$'),
    desc_subclasse  text    NOT NULL,
    classe          char(5) NOT NULL CHECK (classe  ~ '^[0-9]{5}$'),
    desc_classe     text    NOT NULL,
    grupo           char(3) NOT NULL CHECK (grupo   ~ '^[0-9]{3}$'),
    desc_grupo      text    NOT NULL,
    divisao         char(2) NOT NULL CHECK (divisao ~ '^[0-9]{2}$'),
    desc_divisao    text    NOT NULL,
    secao           char(1) NOT NULL CHECK (secao   ~ '^[A-U]$'),
    desc_secao      text    NOT NULL,
    -- Garante que a hierarquia é coerente: 0111301 -> classe 01113 -> grupo 011 -> divisão 01
    CONSTRAINT dim_cnae_hierarquia_coerente CHECK (
        left(subclasse, 5) = classe
        AND left(classe, 3) = grupo
        AND left(grupo, 2) = divisao
    )
);

COMMENT ON TABLE dim_cnae IS 'CNAE 2.x (IBGE/CONCLA): subclasse -> classe -> grupo -> divisão -> seção';


-- -----------------------------------------------------------------------------
-- fato_emprego_mensal: Novo CAGED agregado (Fase 2)
-- -----------------------------------------------------------------------------
CREATE TABLE fato_emprego_mensal (
    -- Competência sempre no dia 1 do mês (ex.: 2024-05-01 = maio de 2024).
    competencia            date    NOT NULL
                           CHECK (extract(day FROM competencia) = 1
                                  AND competencia >= DATE '2020-01-01'),
    cod_municipio          integer NOT NULL REFERENCES dim_municipio (cod_ibge),
    subclasse              char(7) NOT NULL REFERENCES dim_cnae (subclasse),
    admissoes              integer NOT NULL DEFAULT 0 CHECK (admissoes >= 0),
    desligamentos          integer NOT NULL DEFAULT 0 CHECK (desligamentos >= 0),
    -- Coluna gerada: o banco calcula sozinho, não tem como ficar inconsistente.
    saldo                  integer GENERATED ALWAYS AS (admissoes - desligamentos) STORED,
    -- Guardamos a SOMA dos salários de admissão, não a média: média de médias
    -- dá resultado errado quando agregamos (por setor, por grupo...).
    -- Média = soma_salario_admissao / admissoes, calculada numa view.
    soma_salario_admissao  numeric(16, 2) CHECK (soma_salario_admissao >= 0),
    PRIMARY KEY (competencia, cod_municipio, subclasse)
);

COMMENT ON TABLE  fato_emprego_mensal IS 'Movimentações do Novo CAGED no RS por competência, município e subclasse CNAE (já com ajustes FOR/EXC)';
COMMENT ON COLUMN fato_emprego_mensal.soma_salario_admissao IS 'Soma dos salários das admissões; dividir por admissoes para obter a média';


-- -----------------------------------------------------------------------------
-- fato_estoque_rais: vínculos ativos em 31/12 (RAIS agregada, portal RS; Fase 1)
-- ESTRUTURA PROVISÓRIA: as colunas reais do conjunto dee-5474 ainda não foram
-- inspecionadas. Na Fase 1 ajustamos com uma nova migração (002_...).
-- -----------------------------------------------------------------------------
CREATE TABLE fato_estoque_rais (
    id             bigint   GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    ano            smallint NOT NULL CHECK (ano BETWEEN 2000 AND 2100),
    -- NULL = total do estado (quando a fonte não abre por município).
    cod_municipio  integer  REFERENCES dim_municipio (cod_ibge),
    -- Seção CNAE (A a U). NULL = todas as seções.
    -- Não é chave estrangeira porque dim_cnae tem uma linha por subclasse.
    secao          char(1)  CHECK (secao ~ '^[A-U]$'),
    vinculos       integer  NOT NULL CHECK (vinculos >= 0),
    -- NULLS NOT DISTINCT: dois NULLs contam como "iguais", então também não
    -- deixa duplicar a linha de total estadual.
    CONSTRAINT fato_estoque_rais_recorte_unico
        UNIQUE NULLS NOT DISTINCT (ano, cod_municipio, secao)
);

COMMENT ON TABLE fato_estoque_rais IS 'Estoque anual de vínculos ativos (RAIS), por recorte; estrutura a confirmar na Fase 1';


-- -----------------------------------------------------------------------------
-- fato_empresas_mensal: aberturas e baixas de estabelecimentos (CNPJ; Fase 5)
-- -----------------------------------------------------------------------------
CREATE TABLE fato_empresas_mensal (
    competencia    date    NOT NULL
                   CHECK (extract(day FROM competencia) = 1),
    cod_municipio  integer NOT NULL REFERENCES dim_municipio (cod_ibge),
    -- CNAE fiscal principal do estabelecimento (subclasse, 7 dígitos).
    subclasse      char(7) NOT NULL REFERENCES dim_cnae (subclasse),
    aberturas      integer NOT NULL DEFAULT 0 CHECK (aberturas >= 0),
    baixas         integer NOT NULL DEFAULT 0 CHECK (baixas >= 0),
    PRIMARY KEY (competencia, cod_municipio, subclasse)
);

COMMENT ON TABLE fato_empresas_mensal IS 'Aberturas (início de atividade) e baixas de estabelecimentos no RS, por mês, município e CNAE principal';
