-- =============================================================================
-- 007_cnae_origem_concla.sql: nova origem na dim_cnae
-- =============================================================================
-- A subclasse 8630505 aparece nos microdados (CAGED: 134 células de jun/2022 a
-- set/2026; RAIS: 229 vínculos em 2023-2025), mas não está na API do IBGE nem
-- no layout do CAGED. Ela existe na estrutura ORIGINAL da CNAE 2.0 (CONCLA,
-- nov/2006): "Atividade odontológica sem recursos para realização de
-- procedimentos cirúrgicos". Nas versões seguintes, as duas subclasses
-- odontológicas foram unidas em 8630504 "Atividade odontológica"; daí o buraco
-- no 05 da classe 86305.
--
-- A migração só amplia a regra de origem. A linha em si é gravada pelo
-- carregador da CNAE (cnae.py), a única fonte da dim_cnae.

ALTER TABLE dim_cnae DROP CONSTRAINT dim_cnae_origem_check;

ALTER TABLE dim_cnae ADD CONSTRAINT dim_cnae_origem_check
    CHECK (origem IN ('IBGE', 'CAGED_LEGADO', 'CNAE20_ORIGINAL'));

-- A regra que já existe continua valendo para a origem nova:
--   dim_cnae_legado_nao_vigente: origem = 'IBGE' OR NOT vigente
-- ou seja, uma subclasse CNAE20_ORIGINAL é obrigatoriamente vigente = false.

COMMENT ON COLUMN dim_cnae.origem IS
    'IBGE = API de CNAE do IBGE (vigente); CAGED_LEGADO = só no layout do Novo CAGED; '
    'CNAE20_ORIGINAL = subclasse da CNAE 2.0 original (CONCLA, 2006), extinta, que ainda aparece nos microdados';
