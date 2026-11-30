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


@pytest.mark.parametrize("valor, casas, esperado", [
    (1234567.891, 1, "1.234.567,9"), (-30573, 0, "-30.573"), (0.0414, 3, "0,041"), (2.79, 1, "2,8"),
])
def test_fmt_usa_padrao_brasileiro(conn, valor, casas, esperado):
    assert conn.execute("SELECT relatorio.fmt(%s::numeric, %s)", (valor, casas)).fetchone()[0] == esperado


def test_pagina6_conclusoes_na_ordem_definida(conn):
    titulos = [r[0] for r in conn.execute("SELECT titulo FROM relatorio.vw_conclusoes ORDER BY ordem")]
    if not titulos:
        pytest.skip("res_* vazias: rode scripts/estimar_efeitos.py")
    assert titulos[:4] == ["Choque estadual", "Perda relativa adicional nos municípios mais expostos",
                           "Efeito médio por janela", "Incerteza"]
    incerteza = conn.execute("SELECT texto FROM relatorio.vw_conclusoes WHERE ordem = 4").fetchone()[0]
    assert "não permitem descartar" in incerteza and "não uma estimativa" in incerteza


def test_pagina6_choque_estadual_e_o_saldo_oficial_de_mai_jun_2024(conn):
    texto = conn.execute("SELECT texto FROM relatorio.vw_conclusoes WHERE ordem = 1").fetchone()
    if texto is None:
        pytest.skip("sem conclusões")
    oficial = conn.execute(
        "SELECT sum(saldo_oficial) FROM relatorio.tb_validacao_caged WHERE competencia IN ('2024-05-01', '2024-06-01')"
    ).fetchone()[0]
    assert conn.execute("SELECT relatorio.fmt(%s)", (oficial,)).fetchone()[0] in texto[0]


def test_pagina6_validacao_57_de_57(conn):
    valor = conn.execute("SELECT valor FROM relatorio.vw_resumo_qualidade WHERE ordem = 1").fetchone()
    if valor is None or valor[0].startswith("0 de 0"):
        pytest.skip("tb_validacao_caged vazia: rode scripts/validar_caged.py")
    assert valor[0] == "57 de 57"


def test_pagina3_comparacao_e_rotulada_como_descritiva(conn):
    linhas = conn.execute(
        "SELECT rotulo, diferenca_queda_pts, queda_max_alto, queda_max_controle"
        " FROM relatorio.vw_setor_alto_vs_controle WHERE especificacao = 'principal'"
    ).fetchall()
    if not linhas:
        pytest.skip("res_* vazias: rode scripts/estimar_efeitos.py")
    assert len(linhas) == 21
    assert all("não causal" in r[0] for r in linhas)
    assert all(r[1] is None or abs(r[1] - (r[2] - r[3])) < 1e-9 for r in linhas)


def test_pagina3_minimo_fica_dentro_do_episodio(conn):
    # O mês do mínimo nunca vem depois da recuperação (regra do episódio).
    fora = conn.execute(
        """SELECT count(*) FROM relatorio.res_setor_recuperacao
           WHERE recuperado AND NOT sem_queda
             AND mes_do_minimo >= (DATE '2024-04-01' + make_interval(months => meses_ate_recuperar))"""
    ).fetchone()[0]
    assert fora == 0


def _objetos_do_relatorio(conn) -> list[str]:
    return [r[0] for r in conn.execute(
        "SELECT c.relname FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace"
        " WHERE n.nspname = 'relatorio' AND c.relkind IN ('r', 'v', 'm') ORDER BY 1")]


def test_papel_de_leitura_alcanca_todos_os_objetos_do_relatorio(conn):
    # Guarda contra uma view nova sem GRANT: o Power BI pararia sem ninguém perceber.
    sem_acesso = [
        o for o in _objetos_do_relatorio(conn)
        if not conn.execute("SELECT has_table_privilege('relatorio_leitura', %s, 'SELECT')",
                            (f"relatorio.{o}",)).fetchone()[0]
    ]
    assert sem_acesso == []


def test_todo_objeto_do_relatorio_tem_descricao(conn):
    sem_comment = conn.execute(
        "SELECT DISTINCT objeto FROM relatorio.vw_dicionario WHERE descricao_objeto IS NULL"
    ).fetchall()
    assert sem_comment == []


def test_dicionario_lista_todos_os_objetos(conn):
    no_dicionario = {r[0] for r in conn.execute("SELECT DISTINCT objeto FROM relatorio.vw_dicionario")}
    assert no_dicionario == set(_objetos_do_relatorio(conn))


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


def test_pagina6_conclusao_8_tem_a_regra_do_tcu(conn):
    # Migração 015: a contrapartida do Apoio Financeiro, segundo o TCU (vínculos mantidos por pelo menos quatro meses).
    texto = conn.execute("SELECT texto FROM relatorio.t_conclusoes WHERE ordem = 8").fetchone()[0]
    assert "pelo menos quatro meses (dois de benefício e dois seguintes), segundo o TCU" in texto
    assert "exigência de manter os vínculos" not in texto
