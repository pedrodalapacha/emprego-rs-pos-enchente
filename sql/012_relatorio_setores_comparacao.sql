-- =============================================================================
-- 012_relatorio_setores_comparacao.sql: página 3 — regra do episódio e
-- comparação descritiva grupo alto × sem exposição direta, por seção
-- =============================================================================

COMMENT ON TABLE relatorio.res_setor_recuperacao IS
    'Por seção, o EPISÓDIO de queda do choque: começa no primeiro mês com gap < 0 entre mai/2024 e dez/2024 '
    '(sem isso, sem_queda = "sem queda no choque", mesmo que a seção caia depois); queda máxima e mês do mínimo só dentro '
    'do episódio; recuperação = gap >= 0 por 3 meses seguidos (mai/2024 = 1). amostra_pequena = estoque de abr/2024 < 1.000. '
    'Na especificação sem_enchente_set2023, o perfil sazonal também é recalculado sem os 20 municípios';
COMMENT ON COLUMN relatorio.res_setor_recuperacao.sem_queda IS
    'true = sem queda no choque: nenhum gap negativo entre mai e dez/2024';


-- Resumo por seção: grupo alto ao lado do grupo sem exposição direta.
CREATE VIEW relatorio.vw_setor_alto_vs_controle AS
SELECT a.especificacao, a.secao, a.desc_secao,
       a.estoque_abr24 AS estoque_abr24_alto, c.estoque_abr24 AS estoque_abr24_controle,
       (a.amostra_pequena OR c.amostra_pequena) AS amostra_pequena,
       a.sem_queda AS sem_queda_no_choque_alto, c.sem_queda AS sem_queda_no_choque_controle,
       a.queda_max_pts AS queda_max_alto, c.queda_max_pts AS queda_max_controle,
       a.queda_max_pts - c.queda_max_pts AS diferenca_queda_pts,
       a.mes_do_minimo AS mes_do_minimo_alto, c.mes_do_minimo AS mes_do_minimo_controle,
       a.meses_ate_recuperar AS meses_ate_recuperar_alto, c.meses_ate_recuperar AS meses_ate_recuperar_controle,
       a.recuperado AS recuperado_alto, c.recuperado AS recuperado_controle,
       'Comparação descritiva, não causal: cada seção é comparada com a própria sazonalidade; '
       'a diferença entre grupos não isola o efeito da enchente (para isso, ver a página 4)' AS rotulo
FROM relatorio.res_setor_recuperacao a
JOIN relatorio.res_setor_recuperacao c
  ON c.especificacao = a.especificacao AND c.secao = a.secao AND c.grupo_exposicao = 'sem_exposicao_direta'
WHERE a.grupo_exposicao = 'alto';

COMMENT ON VIEW relatorio.vw_setor_alto_vs_controle IS
    'Página 3: queda máxima e meses até recuperar por seção, grupo alto × sem exposição direta. '
    'diferenca_queda_pts = queda do alto − queda do controle. COMPARAÇÃO DESCRITIVA, NÃO CAUSAL';


-- Série mensal por seção: gap do alto, do controle e a diferença.
CREATE VIEW relatorio.vw_setor_gap_alto_vs_controle AS
SELECT a.especificacao, a.secao, a.competencia,
       a.gap_sazonal AS gap_alto, c.gap_sazonal AS gap_controle,
       a.gap_sazonal - c.gap_sazonal AS diferenca_gap,
       'Comparação descritiva, não causal' AS rotulo
FROM relatorio.res_setor_mensal a
JOIN relatorio.res_setor_mensal c
  ON c.especificacao = a.especificacao AND c.secao = a.secao AND c.competencia = a.competencia
 AND c.grupo_exposicao = 'sem_exposicao_direta'
WHERE a.grupo_exposicao = 'alto';

COMMENT ON VIEW relatorio.vw_setor_gap_alto_vs_controle IS
    'Página 3: gap sazonal mensal por seção, grupo alto × sem exposição direta e a diferença. COMPARAÇÃO DESCRITIVA, NÃO CAUSAL';

GRANT SELECT ON ALL TABLES IN SCHEMA relatorio TO relatorio_leitura;
