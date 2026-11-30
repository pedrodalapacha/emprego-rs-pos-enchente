"""Testes do modelo em estrela do relatório (migração 014): chaves e integridade referencial.

Garantem, no banco, o que o Power BI espera: cada dimensão tem chave única e
toda chave usada num fato existe na dimensão correspondente (senão o Power BI
mostraria linhas "(Em branco)" sem avisar).
"""

import pytest

pytestmark = pytest.mark.integracao

DIMENSOES = {
    "d_calendario": "competencia",
    "d_municipio": "cod_municipio",
    "d_grupo_exposicao": "grupo_exposicao",
    "d_grupo_estimacao": "chave_grupo_estimacao",
    "d_especificacao": "especificacao",
    "d_secao": "secao",
    "d_categoria_vinculo": "categoria",
}

# (fato, coluna no fato, dimensão). A coluna da dimensão é a chave em DIMENSOES.
RELACOES = [
    ("f_contexto_mensal", "competencia", "d_calendario"),
    ("f_rais_vinculos", "competencia", "d_calendario"),
    ("f_rais_vinculos", "cod_municipio", "d_municipio"),
    ("f_rais_vinculos", "secao", "d_secao"),
    ("f_rais_vinculos", "categoria", "d_categoria_vinculo"),
    ("f_saldo_rs", "competencia", "d_calendario"),
    ("f_saldo_grupo", "competencia", "d_calendario"),
    ("f_saldo_grupo", "grupo_exposicao", "d_grupo_exposicao"),
    ("f_setor_mensal", "especificacao", "d_especificacao"),
    ("f_setor_mensal", "grupo_exposicao", "d_grupo_exposicao"),
    ("f_setor_mensal", "secao", "d_secao"),
    ("f_setor_mensal", "competencia", "d_calendario"),
    ("f_setor_recuperacao", "especificacao", "d_especificacao"),
    ("f_setor_recuperacao", "grupo_exposicao", "d_grupo_exposicao"),
    ("f_setor_recuperacao", "secao", "d_secao"),
    ("f_setor_alto_vs_controle", "especificacao", "d_especificacao"),
    ("f_setor_alto_vs_controle", "secao", "d_secao"),
    ("f_setor_gap_comparacao", "especificacao", "d_especificacao"),
    ("f_setor_gap_comparacao", "secao", "d_secao"),
    ("f_setor_gap_comparacao", "competencia", "d_calendario"),
    ("f_estudo_evento", "especificacao", "d_especificacao"),
    ("f_estudo_evento", "chave_grupo_estimacao", "d_grupo_estimacao"),
    ("f_estudo_evento", "competencia", "d_calendario"),
    ("f_did", "especificacao", "d_especificacao"),
    ("f_did", "chave_grupo_estimacao", "d_grupo_estimacao"),
    ("f_did_principal_vs_ajustado", "chave_grupo_estimacao", "d_grupo_estimacao"),
    ("f_pretendencias", "especificacao", "d_especificacao"),
    ("f_pretendencias", "chave_grupo_estimacao", "d_grupo_estimacao"),
    ("f_placebo", "especificacao", "d_especificacao"),
    ("f_placebo", "chave_grupo_estimacao", "d_grupo_estimacao"),
    ("f_placebo_evento", "especificacao", "d_especificacao"),
    ("f_placebo_evento", "chave_grupo_estimacao", "d_grupo_estimacao"),
    ("f_placebo_evento", "competencia", "d_calendario"),
    ("f_rais_tipo_vinculo", "competencia", "d_calendario"),
    ("f_rais_tipo_vinculo", "grupo_exposicao", "d_grupo_exposicao"),
    ("f_rais_tipo_vinculo", "categoria", "d_categoria_vinculo"),
    ("f_rais_did_anual", "competencia", "d_calendario"),
    ("f_rais_did_anual", "grupo_exposicao", "d_grupo_exposicao"),
    ("f_rais_did_anual", "categoria", "d_categoria_vinculo"),
    ("f_validacao_caged", "competencia", "d_calendario"),
    ("f_conferencia_estoque", "competencia", "d_calendario"),
    ("d_municipio", "grupo_exposicao", "d_grupo_exposicao"),   # floco: d_grupo_exposicao -> d_municipio
]


@pytest.mark.parametrize("dimensao, chave", DIMENSOES.items())
def test_chave_da_dimensao_e_unica_e_nao_nula(conn, dimensao, chave):
    total, distintos, nulos = conn.execute(
        f"SELECT count(*), count(DISTINCT {chave}), count(*) FILTER (WHERE {chave} IS NULL) FROM relatorio.{dimensao}"
    ).fetchone()
    assert (distintos, nulos) == (total, 0)


@pytest.mark.parametrize("fato, coluna, dimensao", RELACOES, ids=[f"{f}.{c}" for f, c, _ in RELACOES])
def test_toda_chave_do_fato_existe_na_dimensao(conn, fato, coluna, dimensao):
    chave = DIMENSOES[dimensao]
    orfaos = conn.execute(
        f"SELECT DISTINCT f.{coluna} FROM relatorio.{fato} f"
        f" WHERE f.{coluna} IS NULL OR NOT EXISTS (SELECT 1 FROM relatorio.{dimensao} d WHERE d.{chave} = f.{coluna})"
        " LIMIT 5"
    ).fetchall()
    assert orfaos == []


def test_todo_fato_e_dimensao_da_camada_esta_coberto_pelos_testes(conn):
    # Uma view f_/d_ nova precisa entrar em RELACOES ou DIMENSOES, senão a integridade dela não é testada.
    camada = {r[0] for r in conn.execute(
        "SELECT viewname FROM pg_views WHERE schemaname = 'relatorio' AND (viewname LIKE 'f\\_%' OR viewname LIKE 'd\\_%')")}
    cobertos = set(DIMENSOES) | {f for f, _, _ in RELACOES}
    assert camada == cobertos


def test_ignorado_fora_de_d_municipio(conn):
    n, ignorado = conn.execute(
        "SELECT count(*), count(*) FILTER (WHERE cod_municipio = 4399999) FROM relatorio.d_municipio"
    ).fetchone()
    assert (n, ignorado) == (497, 0)


def test_alto_tem_rotulo_diferente_em_cada_definicao(conn):
    # Motivo das duas dimensões de grupo: "Alto" não pode significar >= 10% e >= 5% com o mesmo rótulo.
    rotulos = dict(conn.execute(
        "SELECT especificacao, rotulo FROM relatorio.d_grupo_estimacao"
        " WHERE grupo = 'alto' AND especificacao IN ('principal', 'corte_5', 'populacao_mancha')"
    ).fetchall())
    if not rotulos:
        pytest.skip("res_* vazias: rode scripts/estimar_efeitos.py")
    assert len(set(rotulos.values())) == 3
    assert "10%" in rotulos["principal"] and "5%" in rotulos["corte_5"] and "população" in rotulos["populacao_mancha"]


def test_totais_da_camada_batem_com_as_views_de_origem(conn):
    saldo_f, saldo_v = conn.execute(
        "SELECT (SELECT sum(saldo) FROM relatorio.f_saldo_rs), (SELECT sum(saldo) FROM vw_emprego_rs_mensal)"
    ).fetchone()
    assert saldo_f == saldo_v
    rais_f, rais_v = conn.execute(
        """SELECT (SELECT sum(vinculos) FROM relatorio.f_rais_vinculos WHERE categoria = 'tipo_clt' AND competencia = '2023-12-01'),
                  (SELECT estoque_rais FROM relatorio.vw_conferencia_estoque WHERE nivel = 'RS' AND ano = 2023)"""
    ).fetchone()
    assert rais_f == rais_v


def test_calendario_cobre_todos_os_meses_do_caged(conn):
    faltando = conn.execute(
        "SELECT count(*) FROM (SELECT DISTINCT competencia FROM fato_emprego_mensal) c"
        " WHERE NOT EXISTS (SELECT 1 FROM relatorio.d_calendario d WHERE d.competencia = c.competencia)"
    ).fetchone()[0]
    assert faltando == 0
