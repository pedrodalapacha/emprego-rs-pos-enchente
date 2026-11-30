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
