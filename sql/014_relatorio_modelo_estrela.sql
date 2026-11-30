-- =============================================================================
-- 014_relatorio_modelo_estrela.sql: camada de apresentação para o Power BI
-- =============================================================================
-- Modelo em estrela por cima das views e tabelas já existentes (vw_*, res_*,
-- tb_*), que não mudam. O Power BI importa SÓ estas views:
--   d_*  dimensões compartilhadas (chaves simples + colunas de exibição)
--   f_*  fatos, com as MESMAS chaves das dimensões
--   t_*  textos e tabelas de referência (sem relacionamento)
-- Convenções de chave: competencia (date, dia 1), cod_municipio (IBGE, 7 dígitos),
-- secao (A-U), grupo_exposicao, especificacao, chave_grupo_estimacao, categoria.
-- Dados anuais da RAIS (estoque em 31/12) usam competencia = dezembro do ano.
-- Detalhes de uso em docs/powerbi_modelo.md.


-- =============================================================================
-- Dimensões
-- =============================================================================
CREATE VIEW relatorio.d_calendario AS
SELECT m::date AS competencia,
       extract(year FROM m)::int AS ano,
       extract(month FROM m)::int AS mes,
       (ARRAY['jan', 'fev', 'mar', 'abr', 'mai', 'jun', 'jul', 'ago', 'set', 'out', 'nov', 'dez'])
           [extract(month FROM m)::int] || '/' || extract(year FROM m)::int AS rotulo_mes,
       (extract(year FROM m) * 100 + extract(month FROM m))::int AS ordem,
       extract(year FROM m)::int || '-T' || extract(quarter FROM m)::int AS trimestre,
       CASE WHEN m < DATE '2024-04-01' THEN 'antes da enchente'
            WHEN m = DATE '2024-04-01' THEN 'referência (abr/2024)'
            WHEN m <= DATE '2024-06-01' THEN 'choque (mai-jun/2024)'
            ELSE 'depois do choque' END AS periodo,
       CASE WHEN m < DATE '2024-04-01' THEN 1 WHEN m = DATE '2024-04-01' THEN 2
            WHEN m <= DATE '2024-06-01' THEN 3 ELSE 4 END AS ordem_periodo,
       ((extract(year FROM m) - 2024) * 12 + extract(month FROM m) - 4)::int AS meses_desde_choque,
       extract(month FROM m) = 12 AS fim_de_ano
FROM generate_series(DATE '2022-01-01', (SELECT max(competencia) FROM fato_emprego_mensal), INTERVAL '1 month') AS m;

COMMENT ON VIEW relatorio.d_calendario IS
    'Dimensão de meses, de jan/2022 até o último mês do CAGED carregado (cresce sozinha). Chave: competencia (dia 1). '
    'Dados anuais da RAIS usam o mês de dezembro';


CREATE VIEW relatorio.d_municipio AS
SELECT m.cod_ibge AS cod_municipio, m.nome,
       m.regiao_imediata, m.regiao_intermediaria, m.latitude, m.longitude,
       m.grupo_exposicao,
       CASE m.decreto_estadual WHEN 'calamidade' THEN 'Calamidade' WHEN 'emergencia' THEN 'Emergência'
                               ELSE 'Sem decreto' END AS decreto_estadual,
       m.calamidade_set2023, m.pct_vinc_mancha, m.pct_vinc_nao_localizados, m.pct_pop_mancha
FROM dim_municipio m
WHERE NOT m.ignorado;

COMMENT ON VIEW relatorio.d_municipio IS
    'Dimensão dos 497 municípios do RS (sem o "Ignorado (RS)"). Chave: cod_municipio (IBGE, 7 dígitos). '
    'grupo_exposicao liga com d_grupo_exposicao (definição principal)';


CREATE VIEW relatorio.d_grupo_exposicao AS
SELECT *
FROM (VALUES
    ('todos', 'Todos os municípios', 'Todos', 0, true,
     'Soma de todos os municípios'),
    ('alto', 'Alto (≥ 10% dos empregos na mancha)', 'Alto', 1, false,
     '10% ou mais dos empregos formais dentro da mancha de inundação (Ipea, Nota Técnica nº 01)'),
    ('baixo', 'Baixo (mais de 0% e menos de 10% dos empregos na mancha)', 'Baixo', 2, false,
     'Algum emprego formal dentro da mancha, mas menos de 10%'),
    ('sem_exposicao_direta', 'Sem exposição direta', 'Sem exposição direta', 3, false,
     'Nenhum emprego formal dentro da mancha, ou município sem decreto (não avaliado pelo Ipea)')
) AS g (grupo_exposicao, rotulo, rotulo_curto, ordem, e_total, definicao);

COMMENT ON VIEW relatorio.d_grupo_exposicao IS
    'Classificação do município pela DEFINIÇÃO PRINCIPAL (corte de 10%). Liga com d_municipio e com os fatos descritivos '
    'que usam essa definição (páginas 2, 3 e 5). Não usar com os resultados de estimação: para eles, d_grupo_estimacao';


CREATE VIEW relatorio.d_especificacao AS
SELECT e.especificacao,
       CASE e.especificacao
           WHEN 'principal' THEN 'Principal'
           WHEN 'estoque_ajustado_rais' THEN 'Estoque ajustado à RAIS'
           WHEN 'sem_dessazonalizar' THEN 'Sem remover a sazonalidade'
           WHEN 'corte_5' THEN 'Corte de 5%'
           WHEN 'intensidade_continua' THEN 'Intensidade contínua'
           WHEN 'populacao_mancha' THEN 'População na mancha'
           WHEN 'decreto' THEN 'Decreto estadual'
           WHEN 'sem_porto_alegre' THEN 'Sem Porto Alegre'
           WHEN 'sem_enchente_set2023' THEN 'Sem a enchente de set/2023'
           WHEN 'controle_sem_decreto' THEN 'Controle: 79 sem decreto'
           WHEN 'sem_ponderacao' THEN 'Sem ponderação'
           ELSE e.especificacao END AS rotulo_curto,
       e.descricao, e.ordem,
       (e.especificacao = 'principal') AS principal,
       e.lado_a_lado, e.estoque, e.dessazonalizado, e.ponderacao, e.amostra, e.controle, e.n_municipios,
       -- Sustenta conclusões: os grupos tratados (exceto "baixo" e "emergência", só descritivos) passam nas pré-tendências.
       COALESCE((SELECT bool_and(p.passa_pretendencias) FROM relatorio.vw_pretendencias_resumo p
                 WHERE p.especificacao = e.especificacao AND p.grupo NOT IN ('baixo', 'emergencia')), false)
           AS sustenta_conclusoes
FROM relatorio.res_especificacoes e;

COMMENT ON VIEW relatorio.d_especificacao IS
    'Versões do modelo (principal, estoque ajustado à RAIS e testes de robustez). Chave: especificacao. '
    'sustenta_conclusoes = os grupos tratados passam no teste de pré-tendências (bootstrap WCR)';


CREATE VIEW relatorio.d_grupo_estimacao AS
WITH pares AS (
    SELECT DISTINCT especificacao, grupo FROM relatorio.res_estudo_evento
    UNION SELECT DISTINCT especificacao, grupo FROM relatorio.res_did
    UNION SELECT DISTINCT especificacao, grupo FROM relatorio.res_pretendencia
    UNION SELECT DISTINCT especificacao, grupo FROM relatorio.res_placebo
)
SELECT p.especificacao || '|' || p.grupo AS chave_grupo_estimacao,
       p.especificacao, p.grupo,
       CASE
           WHEN e.variavel_grupo = 'grupo_exposicao' AND p.grupo = 'alto' THEN 'Alto (≥ 10% dos empregos na mancha)'
           WHEN e.variavel_grupo = 'grupo_exposicao' AND p.grupo = 'baixo' THEN 'Baixo (mais de 0% e menos de 10% dos empregos na mancha)'
           WHEN e.variavel_grupo = 'grupo_exposicao_corte5' AND p.grupo = 'alto' THEN 'Alto (≥ 5% dos empregos na mancha)'
           WHEN e.variavel_grupo = 'grupo_exposicao_corte5' AND p.grupo = 'baixo' THEN 'Baixo (mais de 0% e menos de 5% dos empregos na mancha)'
           WHEN e.variavel_grupo = 'grupo_populacao' AND p.grupo = 'alto' THEN 'Alto (≥ 5% da população na mancha)'
           WHEN e.variavel_grupo = 'grupo_populacao' AND p.grupo = 'baixo' THEN 'Baixo (mais de 0% e menos de 5% da população na mancha)'
           WHEN p.grupo = 'calamidade' THEN 'Calamidade (Decreto RS 57.626)'
           WHEN p.grupo = 'emergencia' THEN 'Emergência (Decreto RS 57.626)'
           WHEN p.grupo = 'intensidade' THEN '+10 p.p. de empregos na mancha (intensidade contínua)'
           ELSE p.grupo END AS rotulo,
       CASE p.grupo WHEN 'alto' THEN 'Alto' WHEN 'baixo' THEN 'Baixo' WHEN 'calamidade' THEN 'Calamidade'
                    WHEN 'emergencia' THEN 'Emergência' WHEN 'intensidade' THEN 'Intensidade' ELSE p.grupo END AS rotulo_curto,
       e.controle AS comparado_com,
       e.ordem * 10 + CASE WHEN p.grupo IN ('alto', 'calamidade', 'intensidade') THEN 1 ELSE 2 END AS ordem
FROM pares p
JOIN relatorio.res_especificacoes e USING (especificacao);

COMMENT ON VIEW relatorio.d_grupo_estimacao IS
    'Grupo tratado de cada especificação (resultados da estimação, páginas 4 e 6). Chave: chave_grupo_estimacao = especificacao|grupo. '
    'O rótulo é específico da especificação ("Alto" na principal = ≥ 10%; no corte_5 = ≥ 5%). Usar junto com d_especificacao';


CREATE VIEW relatorio.d_secao AS
SELECT s.secao, s.desc_secao, r.rotulo_curto, ascii(s.secao) - 64 AS ordem
FROM (SELECT DISTINCT secao::text AS secao, desc_secao FROM dim_cnae) s
JOIN (VALUES
    ('A', 'Agropecuária'), ('B', 'Indústrias extrativas'), ('C', 'Indústria de transformação'),
    ('D', 'Eletricidade e gás'), ('E', 'Água, esgoto e resíduos'), ('F', 'Construção'), ('G', 'Comércio'),
    ('H', 'Transporte e armazenagem'), ('I', 'Alojamento e alimentação'), ('J', 'Informação e comunicação'),
    ('K', 'Atividades financeiras'), ('L', 'Atividades imobiliárias'), ('M', 'Atividades profissionais e científicas'),
    ('N', 'Atividades administrativas'), ('O', 'Administração pública'), ('P', 'Educação'), ('Q', 'Saúde'),
    ('R', 'Artes, cultura e esporte'), ('S', 'Outros serviços'), ('T', 'Serviços domésticos'),
    ('U', 'Organismos internacionais')
) AS r (secao, rotulo_curto) USING (secao);

COMMENT ON VIEW relatorio.d_secao IS
    'Seções da CNAE 2.0 (A a U) com rótulo curto para gráficos. Chave: secao. '
    'Na Fase 5, o subsetor CNAE do BNDES começa pela letra da seção e liga aqui';


CREATE VIEW relatorio.d_categoria_vinculo AS
SELECT *
FROM (VALUES
    ('tipo_clt', 'Tipo CLT', 1, 'CLT por prazo indeterminado ou determinado, aprendiz e temporário'),
    ('estatutario', 'Estatutários', 2, 'Servidores estatutários'),
    ('outros_publicos', 'Outros vínculos públicos', 3, 'Contratos de órgãos públicos (códigos 90 a 97)'),
    ('demais', 'Demais', 4, 'Avulso, diretor e ignorado')
) AS c (categoria, rotulo, ordem, definicao);

COMMENT ON VIEW relatorio.d_categoria_vinculo IS 'Categorias de tipo de vínculo da RAIS (página 5). Chave: categoria';


-- =============================================================================
-- Fatos — página 1 (contexto)
-- =============================================================================
CREATE VIEW relatorio.f_contexto_mensal AS
SELECT competencia, estoque_clt, admissoes, desligamentos, saldo, var_12m_pct
FROM relatorio.vw_contexto_mensal;
COMMENT ON VIEW relatorio.f_contexto_mensal IS
    'RS por mês: estoque CLT (reconstruído), fluxos oficiais do CAGED e variação em 12 meses (%). Chave: competencia';

CREATE VIEW relatorio.f_rais_vinculos AS
SELECT make_date(f.ano::int, 12, 1) AS competencia, f.cod_municipio, c.secao::text AS secao,
       CASE WHEN g.tipo_clt THEN 'tipo_clt' WHEN g.grupo = 'estatutario' THEN 'estatutario'
            WHEN g.grupo = 'outros_publicos' THEN 'outros_publicos' ELSE 'demais' END AS categoria,
       sum(f.vinculos)::bigint AS vinculos, sum(f.vinculos_abandonados)::bigint AS vinculos_abandonados
FROM fato_estoque_rais_pdet f
JOIN dim_grupo_vinculo g ON g.grupo = f.grupo_vinculo
JOIN dim_cnae c USING (subclasse)
GROUP BY 1, 2, 3, 4;
COMMENT ON VIEW relatorio.f_rais_vinculos IS
    'RAIS (PDET) em 31/12 por município × seção × categoria de vínculo; competencia = dezembro do ano. '
    'vinculos já exclui os abandonados (coluna própria)';


-- =============================================================================
-- Fatos — página 2 (choque)
-- =============================================================================
CREATE VIEW relatorio.f_saldo_rs AS
SELECT competencia, admissoes, desligamentos, saldo, saldo_esperado, desvio, desvio_acumulado, destaque
FROM relatorio.vw_saldo_mensal_rs;
COMMENT ON VIEW relatorio.f_saldo_rs IS
    'Saldo mensal oficial do RS, saldo esperado (média do mês em 2022-2023), desvio e desvio acumulado desde mai/2024';

CREATE VIEW relatorio.f_saldo_grupo AS
SELECT competencia, grupo_exposicao, admissoes, desligamentos, saldo, estoque_mes_anterior,
       taxa_saldo_pct, taxa_adm_pct, taxa_desl_pct
FROM relatorio.vw_saldo_mensal_grupo;
COMMENT ON VIEW relatorio.f_saldo_grupo IS
    'Fluxos do CAGED por grupo de exposição (definição principal); taxas em % do estoque do mês anterior';


-- =============================================================================
-- Fatos — página 3 (setores; descritivo)
-- =============================================================================
CREATE VIEW relatorio.f_setor_mensal AS
SELECT especificacao, grupo_exposicao, secao, competencia, estoque_clt, indice, indice_esperado, gap_sazonal
FROM relatorio.res_setor_mensal;
COMMENT ON VIEW relatorio.f_setor_mensal IS
    'Por seção e grupo de exposição, de abr/2024 em diante: índice, índice esperado só pela sazonalidade e gap (pontos)';

CREATE VIEW relatorio.f_setor_recuperacao AS
SELECT especificacao, grupo_exposicao, secao, estoque_abr24, amostra_pequena, sem_queda AS sem_queda_no_choque,
       queda_max_pts, mes_do_minimo, mes_inicio_queda, meses_ate_recuperar, recuperado, empregos_perdidos_no_minimo
FROM relatorio.res_setor_recuperacao;
COMMENT ON VIEW relatorio.f_setor_recuperacao IS
    'Episódio de queda por seção e grupo: queda máxima, meses até recuperar (regra do episódio, ver README)';

CREATE VIEW relatorio.f_setor_alto_vs_controle AS
SELECT especificacao, secao, estoque_abr24_alto, estoque_abr24_controle, amostra_pequena,
       sem_queda_no_choque_alto, sem_queda_no_choque_controle, queda_max_alto, queda_max_controle, diferenca_queda_pts,
       mes_do_minimo_alto, mes_do_minimo_controle, meses_ate_recuperar_alto, meses_ate_recuperar_controle,
       recuperado_alto, recuperado_controle, rotulo
FROM relatorio.vw_setor_alto_vs_controle;
COMMENT ON VIEW relatorio.f_setor_alto_vs_controle IS
    'Por seção: grupo alto × sem exposição direta e a diferença de queda. COMPARAÇÃO DESCRITIVA, NÃO CAUSAL';

CREATE VIEW relatorio.f_setor_gap_comparacao AS
SELECT especificacao, secao, competencia, gap_alto, gap_controle, diferenca_gap, rotulo
FROM relatorio.vw_setor_gap_alto_vs_controle;
COMMENT ON VIEW relatorio.f_setor_gap_comparacao IS
    'Gap sazonal mensal por seção, alto × sem exposição direta. COMPARAÇÃO DESCRITIVA, NÃO CAUSAL';


-- =============================================================================
-- Fatos — página 4 (estimação) e página 6 (validade)
-- =============================================================================
CREATE VIEW relatorio.f_estudo_evento AS
SELECT especificacao, especificacao || '|' || grupo AS chave_grupo_estimacao, competencia, meses_desde_choque,
       coef, ic95_inf_boot, ic95_sup_boot, empregos_equivalentes,
       (ic95_sup_boot < 0 OR ic95_inf_boot > 0) AS ic_exclui_zero,
       ic95_inf AS ic95_inf_analitico, ic95_sup AS ic95_sup_analitico
FROM relatorio.res_estudo_evento;
COMMENT ON VIEW relatorio.f_estudo_evento IS
    'Estudo de evento mensal: coef = pontos do índice de emprego CLT (abr/2024 = 100) acima/abaixo do controle. '
    'Use ic95_*_boot (bootstrap por município); os analíticos ficam ocultos, só para comparação';

CREATE VIEW relatorio.f_did AS
SELECT especificacao, especificacao || '|' || grupo AS chave_grupo_estimacao, janela, ordem_janela,
       coef, p_valor_wcr, (p_valor_wcr < 0.05) AS significativo_5pct, ic95_inf_boot, ic95_sup_boot,
       pior_caso_pts, pior_caso_empregos, empregos_equivalentes, n_municipios
FROM relatorio.res_did;
COMMENT ON VIEW relatorio.f_did IS
    'Diferença em diferenças por janela; pior_caso = limite inferior do IC do bootstrap (incerteza, não estimativa)';

CREATE VIEW relatorio.f_did_principal_vs_ajustado AS
SELECT 'principal|' || grupo AS chave_grupo_estimacao, janela, ordem_janela,
       coef_principal, p_wcr_principal, pior_caso_pts_principal, pior_caso_empregos_principal,
       coef_ajustado_rais, p_wcr_ajustado_rais, pior_caso_pts_ajustado_rais, pior_caso_empregos_ajustado_rais,
       diferenca, mesma_conclusao
FROM relatorio.vw_did_principal_vs_ajustado;
COMMENT ON VIEW relatorio.f_did_principal_vs_ajustado IS
    'Principal (estoque A) × ajustado à RAIS (B) lado a lado, por janela; chave_grupo_estimacao aponta para a principal';

CREATE VIEW relatorio.f_pretendencias AS
SELECT especificacao, especificacao || '|' || grupo AS chave_grupo_estimacao,
       dif_tendencia_pts_ano, p_tendencia_wcr, p_conjunto_pre_wcr, passa_pretendencias,
       efeito_mai_dez_2024, p_efeito_wcr, ic95_inf_boot, ic95_sup_boot
FROM relatorio.vw_pretendencias_resumo;
COMMENT ON VIEW relatorio.f_pretendencias IS
    'Pré-tendências por especificação e grupo tratado (bootstrap WCR) e o efeito de mai-dez/2024';

CREATE VIEW relatorio.f_placebo AS
SELECT p.especificacao, p.especificacao || '|' || p.grupo AS chave_grupo_estimacao,
       p.coef, p.p_valor_wcr, p.ic95_inf_boot, p.ic95_sup_boot, p.p_conjunto_pre_wcr, p.p_conjunto_pos_wcr, p.n_municipios
FROM relatorio.res_placebo p;
COMMENT ON VIEW relatorio.f_placebo IS
    'Placebo: "efeito" médio de mai/2023 a abr/2024 de uma enchente falsa em mai/2023 (deve ser ~0)';

CREATE VIEW relatorio.f_placebo_evento AS
SELECT especificacao, especificacao || '|' || grupo AS chave_grupo_estimacao, competencia,
       meses_desde_choque AS meses_desde_data_falsa, coef, ic95_inf_boot, ic95_sup_boot
FROM relatorio.res_placebo_evento;
COMMENT ON VIEW relatorio.f_placebo_evento IS
    'Estudo de evento do placebo (data falsa: mai/2023; referência abr/2023 = 0)';


-- =============================================================================
-- Fatos — página 5 (CLT × estatutários)
-- =============================================================================
CREATE VIEW relatorio.f_rais_tipo_vinculo AS
SELECT make_date(ano, 12, 1) AS competencia, grupo_exposicao, categoria, vinculos, var_abs, var_pct, indice_2023
FROM relatorio.vw_rais_tipo_vinculo;
COMMENT ON VIEW relatorio.f_rais_tipo_vinculo IS
    'RAIS por ano (competencia = dezembro), grupo de exposição (e "todos") e categoria; indice_2023 = 100 em 2023';

CREATE VIEW relatorio.f_rais_did_anual AS
SELECT make_date(ano, 12, 1) AS competencia, grupo AS grupo_exposicao, categoria,
       var_pct_grupo, var_pct_controle, diferenca_pp
FROM relatorio.vw_rais_did_anual;
COMMENT ON VIEW relatorio.f_rais_did_anual IS
    'Diferença em diferenças anual da RAIS (descritiva, 3 pontos no tempo), grupo × sem exposição direta, em p.p.';


-- =============================================================================
-- Fatos e textos — página 6 (metodologia e qualidade)
-- =============================================================================
CREATE VIEW relatorio.f_validacao_caged AS
SELECT competencia, admissoes, desligamentos, saldo, admissoes_oficial, desligamentos_oficial, saldo_oficial,
       dif_admissoes, dif_desligamentos, dif_saldo
FROM relatorio.tb_validacao_caged;
COMMENT ON VIEW relatorio.f_validacao_caged IS 'CAGED do projeto × série oficial do MTE, mês a mês (57 de 57 idênticos)';

CREATE VIEW relatorio.f_conferencia_estoque AS
SELECT make_date(ano, 12, 1) AS competencia, nivel, chave, descricao, estoque_reconstruido, estoque_rais,
       estoque_reconstruido - estoque_rais AS diferenca,
       round(100.0 * (estoque_reconstruido / NULLIF(estoque_rais, 0) - 1), 2) AS diferenca_pct
FROM relatorio.vw_conferencia_estoque;
COMMENT ON VIEW relatorio.f_conferencia_estoque IS
    'Estoque CLT reconstruído × RAIS em dezembro, por nível (RS, grupo de exposição, seção). Filtrar por nivel';

CREATE VIEW relatorio.t_conclusoes AS
SELECT ordem, titulo, texto FROM relatorio.vw_conclusoes;
COMMENT ON VIEW relatorio.t_conclusoes IS 'Conclusões em texto, na ordem do relatório (montadas a partir dos resultados)';

CREATE VIEW relatorio.t_resumo_qualidade AS
SELECT ordem, item, valor, observacao FROM relatorio.vw_resumo_qualidade;
COMMENT ON VIEW relatorio.t_resumo_qualidade IS 'Indicadores de qualidade dos dados (item, valor, observação)';

CREATE VIEW relatorio.t_fontes AS
SELECT ordem, fonte, uso, periodo, edicao_ou_acesso, observacao FROM relatorio.tb_fontes;
COMMENT ON VIEW relatorio.t_fontes IS 'Fontes de dados do projeto';

CREATE VIEW relatorio.t_execucao AS
SELECT executado_em, repeticoes_bootstrap, segundos, observacao
FROM relatorio.res_execucao
ORDER BY executado_em DESC
LIMIT 1;
COMMENT ON VIEW relatorio.t_execucao IS 'Última execução da estimação (quando, quantas repetições do bootstrap)';

GRANT SELECT ON ALL TABLES IN SCHEMA relatorio TO relatorio_leitura;
