"""Testes do esquema "relatorio" (migração 008): permissões e invariantes do estoque reconstruído."""

import psycopg
import pytest

pytestmark = pytest.mark.integracao


def test_papel_de_leitura_le_relatorio_mas_nao_public(conn):
    with conn.transaction(force_rollback=True):
        conn.execute("SET LOCAL ROLE relatorio_leitura")
        assert conn.execute("SELECT count(*) FROM relatorio.vw_conferencia_estoque").fetchone()[0] > 0
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            with conn.transaction():
                conn.execute("SELECT 1 FROM public.fato_emprego_mensal LIMIT 1")


def test_papel_de_leitura_nao_escreve(conn):
    with conn.transaction(force_rollback=True):
        conn.execute("SET LOCAL ROLE relatorio_leitura")
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            with conn.transaction():
                conn.execute("CREATE VIEW relatorio.vw_invasora AS SELECT 1")


def test_estoque_de_dez2023_e_exatamente_a_ancora_rais(conn):
    # Por construção, dezembro/2023 reproduz a RAIS tipo CLT de 2023.
    linha = conn.execute(
        "SELECT estoque_reconstruido, estoque_rais FROM relatorio.vw_conferencia_estoque"
        " WHERE nivel = 'RS' AND ano = 2023"
    ).fetchone()
    assert linha[0] == linha[1] > 0


def test_pagina2_saldo_e_o_oficial(conn):
    diferentes = conn.execute(
        "SELECT count(*) FROM relatorio.vw_saldo_mensal_rs s JOIN vw_emprego_rs_mensal o USING (competencia)"
        " WHERE s.saldo <> o.saldo OR s.admissoes <> o.admissoes"
    ).fetchone()[0]
    assert diferentes == 0


def test_pagina2_desvio_acumulado_comeca_em_maio_2024(conn):
    linhas = dict(conn.execute(
        "SELECT competencia::text, desvio_acumulado FROM relatorio.vw_saldo_mensal_rs"
        " WHERE competencia IN ('2024-04-01', '2024-05-01')"
    ).fetchall())
    assert linhas["2024-04-01"] is None
    assert linhas["2024-05-01"] == conn.execute(
        "SELECT desvio FROM relatorio.vw_saldo_mensal_rs WHERE competencia = '2024-05-01'"
    ).fetchone()[0]


def test_pagina5_total_clt_bate_com_a_rais(conn):
    por_ano = conn.execute(
        """
        SELECT v.ano, v.vinculos, (SELECT sum(f.vinculos) FROM fato_estoque_rais_pdet f
                                   JOIN dim_grupo_vinculo g ON g.grupo = f.grupo_vinculo AND g.tipo_clt
                                   WHERE f.ano = v.ano)
        FROM relatorio.vw_rais_tipo_vinculo v WHERE v.grupo_exposicao = 'todos' AND v.categoria = 'tipo_clt'
        """
    ).fetchall()
    assert len(por_ano) == 3 and all(v == r for _, v, r in por_ano)


def test_pagina1_mapa_tem_os_497_com_coordenada(conn):
    assert conn.execute(
        "SELECT count(*), count(latitude) FROM relatorio.vw_mapa_municipios"
    ).fetchone() == (497, 497)


def test_saldo_da_mv_bate_com_o_caged_por_mes(conn):
    # A mv só deixa de fora o "Ignorado (RS)" (0 células) e a subclasse 9999999 (sem seção).
    diferentes = conn.execute(
        """
        WITH mv AS (SELECT competencia, sum(saldo) AS s FROM relatorio.mv_estoque_clt_mensal GROUP BY 1),
             caged AS (SELECT competencia, sum(saldo) AS s FROM fato_emprego_mensal GROUP BY 1)
        SELECT count(*) FROM mv JOIN caged USING (competencia) WHERE mv.s <> caged.s
        """
    ).fetchone()[0]
    assert diferentes == 0
