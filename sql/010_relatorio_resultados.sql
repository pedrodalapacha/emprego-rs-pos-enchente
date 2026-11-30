-- =============================================================================
-- 010_relatorio_resultados.sql: tabelas de resultados das páginas 3 e 4
-- =============================================================================
-- Preenchidas por scripts/estimar_efeitos.py (Python), lidas pelo Power BI.
-- Cada execução apaga e regrava tudo (res_execucao guarda quando e como rodou).

CREATE TABLE relatorio.res_execucao (
    executado_em          timestamptz PRIMARY KEY DEFAULT now(),
    repeticoes_bootstrap  integer NOT NULL,
    segundos              double precision,
    observacao            text
);
COMMENT ON TABLE relatorio.res_execucao IS
    'Quando a estimação rodou, quantas repetições teve cada bootstrap (WCR e por município) e quanto tempo levou';


-- -----------------------------------------------------------------------------
-- Página 4: atingidos × sem exposição direta
-- -----------------------------------------------------------------------------
CREATE TABLE relatorio.res_especificacoes (
    especificacao   text PRIMARY KEY,
    ordem           smallint NOT NULL UNIQUE,
    descricao       text NOT NULL,
    variavel_grupo  text NOT NULL,
    controle        text NOT NULL,
    amostra         text NOT NULL,
    ponderacao      boolean NOT NULL,
    estoque         char(1) NOT NULL CHECK (estoque IN ('A', 'B')),
    dessazonalizado boolean NOT NULL,
    lado_a_lado     boolean NOT NULL,
    n_municipios    integer NOT NULL
);
COMMENT ON TABLE relatorio.res_especificacoes IS
    'Versões do modelo da página 4: principal, estoque ajustado à RAIS (B, mostrado lado a lado) e testes de robustez';
COMMENT ON COLUMN relatorio.res_especificacoes.estoque IS
    'A = estoque ancorado só em dez/2023 (principal); B = ajustado à RAIS de dez/2024 e dez/2025 (diferença distribuída em linha reta no ano)';
COMMENT ON COLUMN relatorio.res_especificacoes.dessazonalizado IS
    'true = índice de cada município sem a sua sazonalidade (perfil fixo de jan/2022 a abr/2024); false = índice bruto (mantido por transparência)';

CREATE TABLE relatorio.res_estudo_evento (
    especificacao          text NOT NULL REFERENCES relatorio.res_especificacoes,
    grupo                  text NOT NULL,
    competencia            date NOT NULL,
    meses_desde_choque     smallint NOT NULL,
    coef                   double precision NOT NULL,
    ep                     double precision NOT NULL,
    ic95_inf               double precision NOT NULL,
    ic95_sup               double precision NOT NULL,
    p_valor                double precision,
    empregos_equivalentes  double precision NOT NULL,
    ic95_inf_boot          double precision,
    ic95_sup_boot          double precision,
    PRIMARY KEY (especificacao, grupo, competencia)
);
COMMENT ON TABLE relatorio.res_estudo_evento IS
    'Estudo de evento: coef = pontos do índice de emprego CLT (abr/2024 = 100) do grupo acima (+) ou abaixo (−) do controle, '
    'em relação a abr/2024. Use ic95_*_boot (bootstrap por município, 999 reamostragens); '
    'ic95_inf/sup analíticos ficam só para comparação (estreitos demais com poucos municípios tratados)';
COMMENT ON COLUMN relatorio.res_estudo_evento.empregos_equivalentes IS
    'coef/100 × estoque CLT do grupo em abr/2024 (na versão contínua: × soma de intensidade × estoque)';

CREATE TABLE relatorio.res_did (
    especificacao          text NOT NULL REFERENCES relatorio.res_especificacoes,
    grupo                  text NOT NULL,
    janela                 text NOT NULL,
    ordem_janela           smallint NOT NULL,
    coef                   double precision NOT NULL,
    ep                     double precision NOT NULL,
    ic95_inf               double precision NOT NULL,
    ic95_sup               double precision NOT NULL,
    p_valor                double precision NOT NULL,
    p_valor_wcr            double precision,
    empregos_equivalentes  double precision NOT NULL,
    n_municipios           integer NOT NULL,
    ic95_inf_boot          double precision,
    ic95_sup_boot          double precision,
    pior_caso_pts          double precision,
    pior_caso_empregos     double precision,
    PRIMARY KEY (especificacao, grupo, janela)
);
COMMENT ON TABLE relatorio.res_did IS
    'Diferença em diferenças: efeito médio por janela (mai-dez/2024, 2025, jan-set/2026). '
    'p_valor_wcr (bootstrap wild cluster restrito, pesos de Webb) e ic95_*_boot (bootstrap por município) são os confiáveis; '
    'p_valor e ic95 analíticos só para comparação';
COMMENT ON COLUMN relatorio.res_did.pior_caso_pts IS
    'Limite inferior do IC 95% do bootstrap por município: a maior perda relativa compatível com os dados ("no máximo X pontos")';
COMMENT ON COLUMN relatorio.res_did.pior_caso_empregos IS
    'pior_caso_pts / 100 × estoque CLT do grupo em abr/2024 ("no máximo Y empregos")';

CREATE TABLE relatorio.res_pretendencia (
    especificacao          text NOT NULL REFERENCES relatorio.res_especificacoes,
    grupo                  text NOT NULL,
    dif_tendencia_pts_ano  double precision NOT NULL,
    ep_tendencia           double precision NOT NULL,
    p_tendencia            double precision NOT NULL,
    p_tendencia_wcr        double precision,
    p_conjunto_pre         double precision NOT NULL,
    p_conjunto_pre_wcr     double precision,
    n_coef_pre             smallint NOT NULL,
    PRIMARY KEY (especificacao, grupo)
);
COMMENT ON TABLE relatorio.res_pretendencia IS
    'Validade do desenho: diferença de tendência antes da enchente (pontos/ano) e teste conjunto de que todos os coeficientes pré = 0. '
    'Use os p-valores _wcr: em painel sintético sem tendência, o F analítico dos 27 coeficientes rejeitou 80% das vezes a 5%; o WCR, 2%';


-- B lado a lado com a principal (decisão de 30/11/2026: o estoque A tende a subestimar a perda do grupo alto).
CREATE VIEW relatorio.vw_evento_principal_vs_ajustado AS
SELECT a.grupo, a.competencia, a.meses_desde_choque,
       a.coef AS coef_principal, a.ic95_inf_boot AS ic95_inf_principal, a.ic95_sup_boot AS ic95_sup_principal,
       b.coef AS coef_ajustado_rais, b.ic95_inf_boot AS ic95_inf_ajustado_rais, b.ic95_sup_boot AS ic95_sup_ajustado_rais,
       b.coef - a.coef AS diferenca
FROM relatorio.res_estudo_evento a
JOIN relatorio.res_estudo_evento b
  ON b.grupo = a.grupo AND b.competencia = a.competencia AND b.especificacao = 'estoque_ajustado_rais'
WHERE a.especificacao = 'principal';

CREATE VIEW relatorio.vw_did_principal_vs_ajustado AS
SELECT a.grupo, a.janela, a.ordem_janela,
       a.coef AS coef_principal, a.p_valor_wcr AS p_wcr_principal, a.empregos_equivalentes AS empregos_principal,
       a.pior_caso_pts AS pior_caso_pts_principal, a.pior_caso_empregos AS pior_caso_empregos_principal,
       b.coef AS coef_ajustado_rais, b.p_valor_wcr AS p_wcr_ajustado_rais, b.empregos_equivalentes AS empregos_ajustado_rais,
       b.pior_caso_pts AS pior_caso_pts_ajustado_rais, b.pior_caso_empregos AS pior_caso_empregos_ajustado_rais,
       b.coef - a.coef AS diferenca,
       -- Mesma conclusão: as duas sem significância a 5% (WCR), OU as duas significativas com o mesmo sinal.
       (   (a.p_valor_wcr >= 0.05 AND b.p_valor_wcr >= 0.05)
        OR (a.p_valor_wcr < 0.05 AND b.p_valor_wcr < 0.05 AND sign(a.coef) = sign(b.coef))) AS mesma_conclusao
FROM relatorio.res_did a
JOIN relatorio.res_did b
  ON b.grupo = a.grupo AND b.janela = a.janela AND b.especificacao = 'estoque_ajustado_rais'
WHERE a.especificacao = 'principal';

COMMENT ON VIEW relatorio.vw_did_principal_vs_ajustado IS
    'Principal (estoque A) × estoque ajustado à RAIS (B), por grupo e janela; mesma_conclusao = as duas sem significância a 5% (WCR) '
    'ou as duas significativas com o mesmo sinal; pior_caso = limite inferior do IC do bootstrap por município';


-- -----------------------------------------------------------------------------
-- Placebo fora da amostra (enchente falsa em mai/2023)
-- -----------------------------------------------------------------------------
-- Sazonalidade estimada só com jan/2022-abr/2023; índice abr/2023 = 100; amostra até abr/2024.
-- Responde: o desenho (com a dessazonalização) inventa efeito onde não houve enchente?
CREATE TABLE relatorio.res_placebo (
    especificacao        text NOT NULL REFERENCES relatorio.res_especificacoes,
    grupo                text NOT NULL,
    coef                 double precision NOT NULL,
    p_valor_wcr          double precision,
    ic95_inf_boot        double precision,
    ic95_sup_boot        double precision,
    p_conjunto_pre_wcr   double precision,
    p_conjunto_pos_wcr   double precision,
    n_municipios         integer NOT NULL,
    PRIMARY KEY (especificacao, grupo)
);
COMMENT ON TABLE relatorio.res_placebo IS
    'Placebo: "efeito" médio de mai/2023 a abr/2024 de uma enchente falsa em mai/2023 (deve ser ~0). '
    'p_conjunto_pos_wcr = teste de que todos os coeficientes depois da data falsa são zero';

CREATE TABLE relatorio.res_placebo_evento (
    especificacao        text NOT NULL REFERENCES relatorio.res_especificacoes,
    grupo                text NOT NULL,
    competencia          date NOT NULL,
    meses_desde_choque   smallint NOT NULL,
    coef                 double precision NOT NULL,
    ic95_inf_boot        double precision,
    ic95_sup_boot        double precision,
    PRIMARY KEY (especificacao, grupo, competencia)
);
COMMENT ON TABLE relatorio.res_placebo_evento IS 'Estudo de evento do placebo (enchente falsa em mai/2023), para o gráfico da página 6';


-- -----------------------------------------------------------------------------
-- Página 3: setores (queda e recuperação, descontada a sazonalidade)
-- -----------------------------------------------------------------------------
CREATE TABLE relatorio.res_setor_mensal (
    especificacao     text NOT NULL CHECK (especificacao IN ('principal', 'sem_enchente_set2023')),
    grupo_exposicao   text NOT NULL,          -- 'todos', 'alto', 'baixo', 'sem_exposicao_direta'
    secao             text NOT NULL,
    competencia       date NOT NULL,
    estoque_clt       double precision NOT NULL,
    indice            double precision,
    indice_esperado   double precision,
    gap_sazonal       double precision,
    PRIMARY KEY (especificacao, grupo_exposicao, secao, competencia)
);
COMMENT ON TABLE relatorio.res_setor_mensal IS
    'De abr/2024 em diante: índice (abr/2024 = 100), índice esperado só pela sazonalidade pré-enchente (perfil fixo de jan/2022 a abr/2024, '
    'sem o crescimento médio) e gap_sazonal = índice − esperado, em pontos';

CREATE TABLE relatorio.res_setor_recuperacao (
    especificacao                text NOT NULL CHECK (especificacao IN ('principal', 'sem_enchente_set2023')),
    grupo_exposicao              text NOT NULL,
    secao                        text NOT NULL,
    desc_secao                   text NOT NULL,
    estoque_abr24                double precision NOT NULL,
    amostra_pequena              boolean NOT NULL,
    sem_queda                    boolean,
    queda_max_pts                double precision,
    mes_do_minimo                date,
    mes_inicio_queda             date,
    meses_ate_recuperar          smallint,
    recuperado                   boolean,
    empregos_perdidos_no_minimo  double precision,
    PRIMARY KEY (especificacao, grupo_exposicao, secao)
);
COMMENT ON TABLE relatorio.res_setor_recuperacao IS
    'Por seção: maior queda do gap sazonal, início da queda e meses até recuperar (gap >= 0 por 3 meses seguidos; mai/2024 = 1). '
    'amostra_pequena = estoque de abr/2024 < 1.000 (série ruidosa). Na especificação sem_enchente_set2023, o perfil sazonal também é recalculado sem os 20 municípios';

GRANT SELECT ON ALL TABLES IN SCHEMA relatorio TO relatorio_leitura;
