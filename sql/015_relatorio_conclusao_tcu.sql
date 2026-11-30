-- =============================================================================
-- 015_relatorio_conclusao_tcu.sql: texto da conclusão 8 (Apoio Financeiro)
-- =============================================================================
-- A conclusão 8 dizia só "exigência de manter os vínculos". O relatório do TCU
-- (TC 008.813/2024-8) detalha a contrapartida: manter o empregado por pelo
-- menos quatro meses (os dois do benefício e os dois seguintes). O texto passa
-- a dizer isso, como o README.
--
-- CREATE OR REPLACE: as colunas não mudam, então t_conclusoes (migração 014),
-- que depende desta view, continua válida. O resto da view é igual ao da 011.

CREATE OR REPLACE VIEW relatorio.vw_conclusoes AS
WITH choque AS (
    SELECT sum(saldo) AS saldo FROM vw_emprego_rs_mensal
    WHERE competencia IN (DATE '2024-05-01', DATE '2024-06-01')
),
evento AS (
    SELECT min(coef) FILTER (WHERE competencia IN ('2024-05-01', '2024-06-01')) AS pior,
           max(coef) FILTER (WHERE competencia IN ('2024-05-01', '2024-06-01')) AS melhor,
           bool_and(ic95_sup_boot < 0) FILTER (WHERE competencia IN ('2024-05-01', '2024-06-01')) AS signif,
           max(coef) FILTER (WHERE competencia = '2024-10-01') AS outubro,
           bool_and(ic95_inf_boot <= 0 AND ic95_sup_boot >= 0)
               FILTER (WHERE competencia BETWEEN '2024-10-01' AND '2026-09-01') AS sem_efeito_depois
    FROM relatorio.res_estudo_evento WHERE especificacao = 'principal' AND grupo = 'alto'
),
did AS (
    SELECT string_agg(janela || ': ' || relatorio.fmt(coef::numeric, 2) || ' ponto (p = ' ||
                      relatorio.fmt(p_valor_wcr::numeric, 2) || ')', '; ' ORDER BY ordem_janela) AS texto,
           bool_and(p_valor_wcr >= 0.05) AS nenhuma_signif,
           max(pior_caso_pts) FILTER (WHERE janela = 'mai-dez/2024') AS pior_pts,
           max(pior_caso_empregos) FILTER (WHERE janela = 'mai-dez/2024') AS pior_empregos
    FROM relatorio.res_did WHERE especificacao = 'principal' AND grupo = 'alto'
),
comparacao AS (
    SELECT bool_and(mesma_conclusao) AS iguais FROM relatorio.vw_did_principal_vs_ajustado
),
falham AS (   -- versões de robustez que falham nas pré-tendências (sem_dessazonalizar é tratada à parte)
    SELECT string_agg(DISTINCT especificacao, ', ') AS lista
    FROM relatorio.vw_pretendencias_resumo
    WHERE NOT passa_pretendencias AND grupo NOT IN ('baixo', 'emergencia') AND especificacao <> 'sem_dessazonalizar'
),
baixo AS (
    SELECT max(p_conjunto_pre_wcr) FILTER (WHERE especificacao = 'principal') AS p_placebo_pre
    FROM relatorio.res_placebo WHERE grupo = 'baixo'
)
SELECT 1 AS ordem, 'Choque estadual' AS titulo,
       'Em maio e junho de 2024, o Rio Grande do Sul fechou ' || relatorio.fmt(-choque.saldo) ||
       ' empregos formais a mais do que abriu (saldo oficial do CAGED: ' || relatorio.fmt(choque.saldo) || ').' AS texto
FROM choque
UNION ALL
SELECT 2, 'Perda relativa adicional nos municípios mais expostos',
       'Nos municípios com 10% ou mais dos empregos na mancha (grupo alto), o emprego CLT caiu ' ||
       relatorio.fmt(-evento.melhor::numeric, 1) || ' a ' || relatorio.fmt(-evento.pior::numeric, 1) ||
       ' ponto a mais do que no grupo sem exposição direta em maio e junho de 2024' ||
       CASE WHEN evento.signif THEN ' (intervalo de 95% sem o zero)' ELSE '' END ||
       '. A diferença se dissipou até outubro de 2024 (' || relatorio.fmt(evento.outubro::numeric, 2) || ' ponto)' ||
       CASE WHEN evento.sem_efeito_depois THEN ' e não voltou a aparecer até setembro de 2026.' ELSE '.' END
FROM evento
UNION ALL
SELECT 3, 'Efeito médio por janela',
       'Na média de cada janela, o efeito é pequeno' ||
       CASE WHEN did.nenhuma_signif THEN ' e não significativo' ELSE '' END || ': ' || did.texto || '.'
FROM did
UNION ALL
SELECT 4, 'Incerteza',
       'Os dados não permitem descartar perdas relativas de até ' || relatorio.fmt(-did.pior_pts::numeric, 1) ||
       ' pontos (cerca de ' || relatorio.fmt(-did.pior_empregos::numeric / 1000, 0) ||
       ' mil empregos) entre maio e dezembro de 2024. Isso é o limite do intervalo de confiança, não uma estimativa.'
FROM did
UNION ALL
SELECT 5, 'Estoque ajustado à RAIS',
       CASE WHEN comparacao.iguais
            THEN 'A versão com o estoque ajustado à RAIS de dezembro chega às mesmas conclusões em todas as janelas.'
            ELSE 'ATENÇÃO: a versão com o estoque ajustado à RAIS chega a conclusões diferentes em pelo menos uma janela (ver página 4).' END
FROM comparacao
UNION ALL
SELECT 6, 'Especificações que não sustentam conclusões',
       'As versões ' || falham.lista || ' falham no teste de pré-tendências: os grupos já evoluíam de forma diferente antes ' ||
       'da enchente. Por isso não sustentam conclusões, mesmo quando mostram efeitos grandes. A versão sem remover a ' ||
       'sazonalidade de cada município também falha, pela diferença de sazonalidade entre os grupos.'
FROM falham
UNION ALL
SELECT 7, 'Grupo baixo: só descritivo',
       'O grupo de exposição baixa (de 0 a 10% dos empregos na mancha) falha no teste de pré-tendências, inclusive no placebo de maio/2023 ' ||
       '(p = ' || relatorio.fmt(baixo.p_placebo_pre::numeric, 3) || '). Os números dele são apenas descritivos.'
FROM baixo
UNION ALL
SELECT 8, 'Hipótese: Apoio Financeiro (MP 1.230/2024)',
       'Uma explicação compatível com o momento da recuperação é o Apoio Financeiro federal (MP 1.230/2024): duas parcelas de ' ||
       'R$ 1.412 em julho e agosto de 2024 para trabalhadores de estabelecimentos na mancha de inundação, com adesão do empregador ' ||
       'e manutenção dos vínculos por pelo menos quatro meses (dois de benefício e dois seguintes), segundo o TCU. ' ||
       'Cerca de 100 mil trabalhadores receberam. Não há dados por município para testar essa hipótese; ela não entra no modelo.';


COMMENT ON VIEW relatorio.vw_conclusoes IS
    'Conclusões em texto, na ordem do relatório, montadas a partir dos resultados (atualizam junto com a estimação)';
