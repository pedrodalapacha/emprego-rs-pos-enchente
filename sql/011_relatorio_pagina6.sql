-- =============================================================================
-- 011_relatorio_pagina6.sql: página 6 (metodologia e qualidade dos dados),
-- conclusões em texto e apoio à página 4
-- =============================================================================
-- Os textos das conclusões são MONTADOS a partir das tabelas de resultado:
-- se a estimação rodar de novo, o texto acompanha os números.

-- Formata número no padrão brasileiro (1.234,5). O banco usa locale en_US.
CREATE FUNCTION relatorio.fmt(valor numeric, casas integer DEFAULT 0) RETURNS text
LANGUAGE sql IMMUTABLE AS $$
    SELECT translate(
        to_char(round(valor, casas), 'FM999G999G999G990' || CASE WHEN casas > 0 THEN 'D' || repeat('0', casas) ELSE '' END),
        ',.', '.,')
$$;
COMMENT ON FUNCTION relatorio.fmt IS 'Número no padrão brasileiro (ponto no milhar, vírgula decimal)';


-- -----------------------------------------------------------------------------
-- Validação do CAGED contra a série oficial (gravada por scripts/validar_caged.py)
-- -----------------------------------------------------------------------------
CREATE TABLE relatorio.tb_validacao_caged (
    competencia             date PRIMARY KEY,
    admissoes               bigint NOT NULL,
    desligamentos           bigint NOT NULL,
    saldo                   bigint NOT NULL,
    admissoes_oficial       bigint NOT NULL,
    desligamentos_oficial   bigint NOT NULL,
    saldo_oficial           bigint NOT NULL,
    dif_admissoes           bigint NOT NULL,
    dif_desligamentos       bigint NOT NULL,
    dif_saldo               bigint NOT NULL
);
COMMENT ON TABLE relatorio.tb_validacao_caged IS
    'CAGED do projeto × série oficial "com ajustes" do MTE (Tabela 7.1, edição set/2026), RS, mês a mês';


-- -----------------------------------------------------------------------------
-- Fontes
-- -----------------------------------------------------------------------------
CREATE TABLE relatorio.tb_fontes (
    ordem             smallint PRIMARY KEY,
    fonte             text NOT NULL,
    uso               text NOT NULL,
    periodo           text NOT NULL,
    edicao_ou_acesso  text NOT NULL,
    observacao        text
);
COMMENT ON TABLE relatorio.tb_fontes IS 'Fontes de dados do projeto, para a página 6';

INSERT INTO relatorio.tb_fontes VALUES
    (1, 'Novo CAGED, microdados (MTE/PDET)', 'Admissões, desligamentos e saldo mensais (MOV + FOR − EXC)', 'jan/2022 a set/2026',
        'Arquivos baixados em 30/11/2026', 'Bate com a série oficial em 57 de 57 meses'),
    (2, 'Novo CAGED, série "com ajustes" (MTE, Tabela 7.1)', 'Validação do saldo do RS', 'jan/2022 a set/2026', 'Edição de setembro de 2026', NULL),
    (3, 'RAIS Vínculos, microdados (MTE/PDET)', 'Estoque em 31/12 por município, setor e tipo de vínculo (série principal)', '2023 a 2025',
        'Formato novo (eSocial), regerado em mai/2026', '2022 só existe no formato antigo; vínculos abandonados excluídos'),
    (4, 'RAIS agregada (portal dados.rs.gov.br, dee-5474)', 'Referência de estoque', '2022 e 2023', 'Acesso em 27/11/2026',
        'Não misturada com a série do PDET'),
    (5, 'CNAE 2.x (API do IBGE; estrutura da CNAE 2.0 da CONCLA)', 'Hierarquia de setores', 'vigente + subclasses extintas', 'Acesso em 28 e 30/11/2026',
        '8630505 vem da CNAE 2.0 original (2006)'),
    (6, 'Ipea, Nota Técnica nº 01 (2024)', '% dos empregos formais dentro da mancha de inundação (definição de exposição)', 'abr/2024 (eSocial)',
        'PDF, tabela A.1', 'Piso: parte dos endereços não foi localizada'),
    (7, 'IBGE, mancha de inundação mancha_v3 (INPE/ANA)', 'População dentro da mancha (robustez)', 'enchente de abr-mai/2024', 'Planilha de 26/06/2024', NULL),
    (8, 'Decretos RS 57.626/2024 e 57.197/2023', 'Calamidade e emergência em 2024; calamidade na enchente de set/2023', '2023 e 2024',
        'Listas no portal do governo do RS', 'A lista federal (Portaria MIDR 1.802/2024) não pôde ser obtida automaticamente'),
    (9, 'IBGE, Localidades 2022 e API de localidades', 'Nomes oficiais, sedes municipais e regiões geográficas', '2022', 'Acesso em 30/11/2026', NULL),
    (10, 'Medida Provisória nº 1.230/2024 (Apoio Financeiro)', 'Contexto da hipótese sobre a recuperação (não entra no modelo)', 'jul e ago/2024',
        'Texto legal e comunicados do MTE', 'Sem dados por município');


-- -----------------------------------------------------------------------------
-- Resumo de qualidade dos dados
-- -----------------------------------------------------------------------------
CREATE VIEW relatorio.vw_resumo_qualidade AS
SELECT 1 AS ordem, 'CAGED: meses idênticos à série oficial' AS item,
       count(*) FILTER (WHERE dif_saldo = 0 AND dif_admissoes = 0 AND dif_desligamentos = 0) || ' de ' || count(*) AS valor,
       'Admissões, desligamentos e saldo do RS, jan/2022 a set/2026' AS observacao
FROM relatorio.tb_validacao_caged
UNION ALL
SELECT 2, 'CAGED: células com valor negativo', count(*)::text,
       'Exclusões repetidas nos arquivos do MTE, que a série oficial também subtrai (ver vw_qualidade_caged_negativos)'
FROM vw_qualidade_caged_negativos
UNION ALL
SELECT 3, 'CAGED: células sem setor (subclasse 9999999)', count(*)::text, 'Entram só nos totais do estado'
FROM qualidade_emprego_sem_subclasse
UNION ALL
SELECT 4, 'RAIS: vínculos abandonados excluídos (2023 / 2024 / 2025)',
       string_agg(relatorio.fmt(v), ' / ' ORDER BY ano), 'Recomendação do MTE; ficam em coluna própria'
FROM (SELECT ano, sum(vinculos_abandonados) AS v FROM fato_estoque_rais_pdet GROUP BY ano) a
UNION ALL
SELECT 5, 'RAIS 2023: PDET × portal RS (com / sem abandonados)',
       relatorio.fmt(100.0 * (sum(pdet_com_abandonados) / sum(portal) - 1), 2) || '% / ' ||
       relatorio.fmt(100.0 * (sum(pdet_sem_abandonados) / sum(portal) - 1), 2) || '%',
       'Por município e seção; as duas séries não são misturadas'
FROM vw_comparacao_rais_2023   -- criada na migração 005, no esquema public
UNION ALL
SELECT 6, 'Estoque CLT reconstruído × RAIS em dezembro (RS, 2024 / 2025)',
       string_agg(relatorio.fmt(100.0 * (estoque_reconstruido / estoque_rais - 1), 2) || '%', ' / ' ORDER BY ano),
       'Âncora RAIS 2023 + saldo do CAGED; 2024 e 2025 não entram na conta'
FROM relatorio.vw_conferencia_estoque WHERE nivel = 'RS' AND ano > 2023
UNION ALL
SELECT 7, 'Idem, grupo alto × sem exposição direta (2024)',
       string_agg(relatorio.fmt(100.0 * (estoque_reconstruido / estoque_rais - 1), 2) || '%', ' × ' ORDER BY chave),
       'O estoque A tende a subestimar a perda do grupo alto em 2024; por isso a versão B (ajustada à RAIS) aparece lado a lado'
FROM relatorio.vw_conferencia_estoque WHERE nivel = 'grupo_exposicao' AND ano = 2024 AND chave IN ('alto', 'sem_exposicao_direta')
UNION ALL
SELECT 8, 'Ipea: % dos vínculos não localizados (mediana / percentil 90, 418 municípios)',
       relatorio.fmt(percentile_cont(0.5) WITHIN GROUP (ORDER BY pct_vinc_nao_localizados)::numeric, 1) || '% / ' ||
       relatorio.fmt(percentile_cont(0.9) WITHIN GROUP (ORDER BY pct_vinc_nao_localizados)::numeric, 1) || '%',
       'A exposição medida pelo Ipea é um piso'
FROM dim_municipio WHERE pct_vinc_nao_localizados IS NOT NULL
UNION ALL
SELECT 9, 'Municípios sem decreto com população na mancha',
       count(*) FILTER (WHERE pop_mancha > 0) || ' de ' || count(*) || ' (máx. ' ||
       relatorio.fmt(max(pct_pop_mancha), 1) || '%)',
       'O controle "79 sem decreto" também não é totalmente livre da enchente'
FROM dim_municipio WHERE decreto_estadual = 'sem_decreto'
UNION ALL
SELECT 10, 'Células município × seção com estoque reconstruído negativo em algum mês',
       count(DISTINCT (cod_municipio, secao))::text || ' de ' ||
       (SELECT count(DISTINCT (cod_municipio, secao)) FROM relatorio.mv_estoque_clt_mensal),
       'Células pequenas em que CAGED e RAIS divergem; não usadas isoladamente'
FROM relatorio.mv_estoque_clt_mensal WHERE estoque_clt < 0;

COMMENT ON VIEW relatorio.vw_resumo_qualidade IS 'Página 6: indicadores de qualidade dos dados (item, valor, observação)';


-- -----------------------------------------------------------------------------
-- Pré-tendências: quais especificações sustentam conclusões
-- -----------------------------------------------------------------------------
CREATE VIEW relatorio.vw_pretendencias_resumo AS
SELECT e.ordem, p.especificacao, e.descricao, p.grupo,
       p.dif_tendencia_pts_ano, p.p_tendencia_wcr, p.p_conjunto_pre_wcr,
       (p.p_conjunto_pre_wcr >= 0.05 AND p.p_tendencia_wcr >= 0.05) AS passa_pretendencias,
       d.coef AS efeito_mai_dez_2024, d.p_valor_wcr AS p_efeito_wcr, d.ic95_inf_boot, d.ic95_sup_boot
FROM relatorio.res_pretendencia p
JOIN relatorio.res_especificacoes e USING (especificacao)
LEFT JOIN relatorio.res_did d ON d.especificacao = p.especificacao AND d.grupo = p.grupo AND d.janela = 'mai-dez/2024';

COMMENT ON VIEW relatorio.vw_pretendencias_resumo IS
    'Por especificação e grupo: passa_pretendencias = teste conjunto pré e tendência linear sem rejeitar a 5% (bootstrap WCR). '
    'Especificações que não passam não sustentam conclusões, mesmo com efeito grande';


-- -----------------------------------------------------------------------------
-- Apoio à página 4: estudo de evento principal com o período marcado
-- -----------------------------------------------------------------------------
CREATE VIEW relatorio.vw_estudo_evento_principal AS
SELECT r.especificacao, r.grupo, r.competencia, r.meses_desde_choque, r.coef,
       r.ic95_inf_boot, r.ic95_sup_boot, r.empregos_equivalentes,
       CASE WHEN r.competencia < DATE '2024-04-01' THEN 'antes da enchente'
            WHEN r.competencia = DATE '2024-04-01' THEN 'referência (abr/2024)'
            WHEN r.competencia <= DATE '2024-06-01' THEN 'choque (mai-jun/2024)'
            ELSE 'depois' END AS periodo,
       (r.ic95_sup_boot < 0 OR r.ic95_inf_boot > 0) AS ic_exclui_zero,
       (r.grupo = 'baixo') AS so_descritivo
FROM relatorio.res_estudo_evento r
WHERE r.especificacao IN ('principal', 'estoque_ajustado_rais');

COMMENT ON VIEW relatorio.vw_estudo_evento_principal IS
    'Página 4 (gráfico principal): estudo de evento mensal, principal e ajustado à RAIS, com IC do bootstrap por município. '
    'so_descritivo = grupo baixo, que falha nas pré-tendências inclusive no placebo';


-- -----------------------------------------------------------------------------
-- Conclusões em texto, na ordem definida para o relatório e o README
-- -----------------------------------------------------------------------------
CREATE VIEW relatorio.vw_conclusoes AS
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
       'e exigência de manter os vínculos. Cerca de 100 mil trabalhadores receberam. Não há dados por município para testar essa ' ||
       'hipótese; ela não entra no modelo.';

COMMENT ON VIEW relatorio.vw_conclusoes IS
    'Conclusões em texto, na ordem do relatório, montadas a partir dos resultados (atualizam junto com a estimação)';

GRANT SELECT ON ALL TABLES IN SCHEMA relatorio TO relatorio_leitura;
