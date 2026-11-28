-- =============================================================================
-- 003_cnae_qualidade.sql: preparação para o Novo CAGED (Fase 2)
-- =============================================================================

-- -----------------------------------------------------------------------------
-- dim_cnae: marcar subclasses antigas que o CAGED ainda usa
-- -----------------------------------------------------------------------------
-- O layout do Novo CAGED lista 24 subclasses que não existem mais na CNAE
-- vigente do IBGE (ex.: 4713001 "Lojas de Departamentos (Desativado)").
-- Elas entram na dimensão com a hierarquia da classe (que ainda existe) e com
-- vigente = false, para nenhuma movimentação se perder.
ALTER TABLE dim_cnae
    ADD COLUMN vigente boolean NOT NULL DEFAULT true,
    ADD COLUMN origem  text    NOT NULL DEFAULT 'IBGE'
        CHECK (origem IN ('IBGE', 'CAGED_LEGADO')),
    ADD CONSTRAINT dim_cnae_legado_nao_vigente
        CHECK (origem = 'IBGE' OR NOT vigente);

COMMENT ON COLUMN dim_cnae.vigente IS 'false = subclasse extinta, mantida porque aparece nos microdados do CAGED';
COMMENT ON COLUMN dim_cnae.origem  IS 'IBGE = API de CNAE do IBGE; CAGED_LEGADO = só no layout do Novo CAGED';


-- -----------------------------------------------------------------------------
-- dim_municipio: linha especial para "RS-Ignorado" do CAGED (código 439999)
-- -----------------------------------------------------------------------------
-- O CAGED registra algumas movimentações do RS sem município. Elas precisam
-- entrar nos totais do estado (para bater com o número oficial), mas NUNCA nas
-- análises por município. A coluna "ignorado" deixa isso explícito:
--     WHERE NOT m.ignorado
ALTER TABLE dim_municipio
    ADD COLUMN ignorado boolean NOT NULL DEFAULT false,
    -- Um município "ignorado" não pode receber grupo de tratamento.
    ADD CONSTRAINT dim_municipio_ignorado_sem_grupo
        CHECK (NOT ignorado OR (grupo IS NULL AND pct_pop_atingida IS NULL));

COMMENT ON COLUMN dim_municipio.ignorado IS 'true = não é um município real (ex.: "RS-Ignorado" do CAGED); excluir das análises por município';

-- 4399999 / 10 = 439999, exatamente o código "Rs-Ignorado" do layout do CAGED.
INSERT INTO dim_municipio (cod_ibge, nome, ignorado)
VALUES (4399999, 'Ignorado (RS)', true);


-- -----------------------------------------------------------------------------
-- Movimentações sem subclasse válida (ex.: 9999999 "Não identificado")
-- -----------------------------------------------------------------------------
-- 9999999 NÃO entra na dim_cnae: pela regra de hierarquia cairia na divisão 99
-- (Organismos Internacionais, seção U) e contaria num setor real. Essas linhas
-- ficam aqui, fora da tabela fato, mas entram nos totais do RS (view abaixo).
CREATE TABLE qualidade_emprego_sem_subclasse (
    competencia         date    NOT NULL CHECK (extract(day FROM competencia) = 1),
    cod_municipio       integer NOT NULL REFERENCES dim_municipio (cod_ibge),
    subclasse_original  text    NOT NULL,
    admissoes           integer NOT NULL DEFAULT 0 CHECK (admissoes >= 0),
    desligamentos       integer NOT NULL DEFAULT 0 CHECK (desligamentos >= 0),
    saldo               integer GENERATED ALWAYS AS (admissoes - desligamentos) STORED,
    PRIMARY KEY (competencia, cod_municipio, subclasse_original)
);

COMMENT ON TABLE qualidade_emprego_sem_subclasse IS 'Movimentações do CAGED/RS com subclasse fora da dim_cnae (ex.: 9999999); entram só nos totais estaduais';


-- -----------------------------------------------------------------------------
-- Totais mensais do RS: com setor (fato) + sem setor (qualidade)
-- É ESTA view que deve bater com o saldo oficial do CAGED para o RS.
-- -----------------------------------------------------------------------------
CREATE VIEW vw_emprego_rs_mensal AS
WITH com_setor AS (
    SELECT competencia, sum(admissoes) AS adm, sum(desligamentos) AS desl
    FROM fato_emprego_mensal
    GROUP BY competencia
),
sem_setor AS (
    SELECT competencia, sum(admissoes) AS adm, sum(desligamentos) AS desl
    FROM qualidade_emprego_sem_subclasse
    GROUP BY competencia
)
SELECT
    competencia,
    COALESCE(c.adm, 0) + COALESCE(s.adm, 0)                         AS admissoes,
    COALESCE(c.desl, 0) + COALESCE(s.desl, 0)                       AS desligamentos,
    COALESCE(c.adm - c.desl, 0) + COALESCE(s.adm - s.desl, 0)       AS saldo,
    COALESCE(s.adm - s.desl, 0)                                     AS saldo_sem_subclasse
FROM com_setor c
FULL JOIN sem_setor s USING (competencia);

COMMENT ON VIEW vw_emprego_rs_mensal IS 'Admissões, desligamentos e saldo do RS por competência, incluindo movimentações sem subclasse válida';
