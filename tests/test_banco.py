"""Testes de integração do schema: precisam do container PostgreSQL no ar.

Se o banco não estiver acessível, os testes são PULADOS (aparecem como "s").
Usam códigos fictícios (conftest.py) e desfazem tudo no fim (force_rollback).
"""

import psycopg
import pytest
from conftest import MUNICIPIO_TESTE, SUBCLASSE_TESTE

from emprego_rs.db import aplicar_migracoes

pytestmark = pytest.mark.integracao

TABELAS_ESPERADAS = {
    "dim_municipio",
    "dim_cnae",
    "fato_emprego_mensal",
    "fato_estoque_rais",
    "fato_empresas_mensal",
    "qualidade_emprego_sem_subclasse",
    "schema_migrations",
}

INSERIR_FATO = """
    INSERT INTO fato_emprego_mensal (competencia, cod_municipio, subclasse, admissoes, desligamentos)
    VALUES (%s, %s, %s, %s, %s)
"""


def test_rodar_migracoes_de_novo_nao_faz_nada(conn):
    assert aplicar_migracoes(conn) == []


def test_tabelas_existem(conn):
    tabelas = {
        linha[0]
        for linha in conn.execute(
            "SELECT table_name FROM information_schema.tables WHERE table_schema = 'public'"
        )
    }
    assert TABELAS_ESPERADAS <= tabelas


def test_versao_e_18(conn):
    versao = conn.execute("SHOW server_version_num").fetchone()[0]
    assert int(versao) // 10000 == 18


def test_saldo_e_cod_ibge6_sao_calculados(conn, inserir_dimensoes_teste):
    with conn.transaction(force_rollback=True):
        inserir_dimensoes_teste(conn)
        conn.execute(INSERIR_FATO, ("2024-05-01", MUNICIPIO_TESTE, SUBCLASSE_TESTE, 10, 7))
        saldo = conn.execute(
            "SELECT saldo FROM fato_emprego_mensal WHERE cod_municipio = %s", (MUNICIPIO_TESTE,)
        ).fetchone()[0]
        cod6 = conn.execute(
            "SELECT cod_ibge6 FROM dim_municipio WHERE cod_ibge = %s", (MUNICIPIO_TESTE,)
        ).fetchone()[0]
    assert saldo == 3
    assert cod6 == MUNICIPIO_TESTE // 10


@pytest.mark.parametrize(
    "comando",
    [
        # decreto fora da lista permitida
        f"INSERT INTO dim_municipio (cod_ibge, nome, decreto_estadual) VALUES ({MUNICIPIO_TESTE}, 'X', 'xyz')",
        # município fora do RS (3550308 = São Paulo)
        "INSERT INTO dim_municipio (cod_ibge, nome) VALUES (3550308, 'X')",
        # percentual acima de 100
        f"INSERT INTO dim_municipio (cod_ibge, nome, decreto_estadual, pct_vinc_mancha)"
        f" VALUES ({MUNICIPIO_TESTE}, 'X', 'calamidade', 120)",
        # município "ignorado" não pode ter decreto nem exposição
        "UPDATE dim_municipio SET decreto_estadual = 'calamidade' WHERE cod_ibge = 4399999",
        # o Ipea só avaliou municípios com decreto: % sem decreto é incoerente
        f"INSERT INTO dim_municipio (cod_ibge, nome, decreto_estadual, pct_vinc_mancha)"
        f" VALUES ({MUNICIPIO_TESTE}, 'X', 'sem_decreto', 3)",
        # e todo município com decreto precisa do % do Ipea
        f"INSERT INTO dim_municipio (cod_ibge, nome, decreto_estadual) VALUES ({MUNICIPIO_TESTE}, 'X', 'emergencia')",
        # hierarquia CNAE incoerente (classe não começa pela subclasse)
        "INSERT INTO dim_cnae (subclasse, desc_subclasse, classe, desc_classe, grupo, desc_grupo,"
        " divisao, desc_divisao, secao, desc_secao)"
        " VALUES ('0000002','s','99999','c','999','g','99','d','G','s')",
        # subclasse antiga do CAGED não pode estar marcada como vigente
        "INSERT INTO dim_cnae (subclasse, desc_subclasse, classe, desc_classe, grupo, desc_grupo,"
        " divisao, desc_divisao, secao, desc_secao, vigente, origem)"
        " VALUES ('0000002','s','00000','c','000','g','00','d','A','s', true, 'CAGED_LEGADO')",
    ],
)
def test_check_bloqueia_dado_invalido(conn, comando):
    with pytest.raises(psycopg.errors.CheckViolation):
        with conn.transaction(force_rollback=True):
            conn.execute(comando)


def test_municipio_ignorado_existe_e_esta_marcado(conn):
    linha = conn.execute(
        "SELECT cod_ibge6, ignorado, grupo_exposicao, grupo_exposicao_corte5 FROM dim_municipio WHERE cod_ibge = 4399999"
    ).fetchone()
    assert linha == (439999, True, None, None)


@pytest.mark.parametrize(
    "decreto, pct, esperado_10, esperado_5",
    [
        ("sem_decreto", None, "sem_exposicao_direta", "sem_exposicao_direta"),  # os 79 sem decreto
        ("emergencia", 0, "sem_exposicao_direta", "sem_exposicao_direta"),
        ("emergencia", 4.9, "baixo", "baixo"),
        ("emergencia", 5, "baixo", "alto"),
        ("calamidade", 9.9, "baixo", "alto"),
        ("calamidade", 10, "alto", "alto"),
    ],
)
def test_grupo_exposicao_gerado_pelo_banco(conn, decreto, pct, esperado_10, esperado_5):
    with conn.transaction(force_rollback=True):
        conn.execute(
            "INSERT INTO dim_municipio (cod_ibge, nome, decreto_estadual, pct_vinc_mancha) VALUES (%s, 'X', %s, %s)",
            (MUNICIPIO_TESTE, decreto, pct),
        )
        grupos = conn.execute(
            "SELECT grupo_exposicao, grupo_exposicao_corte5 FROM dim_municipio WHERE cod_ibge = %s", (MUNICIPIO_TESTE,)
        ).fetchone()
    assert grupos == (esperado_10, esperado_5)


def test_so_o_ignorado_fica_sem_grupo(conn):
    sem_grupo = conn.execute(
        "SELECT cod_ibge FROM dim_municipio WHERE grupo_exposicao IS NULL OR grupo_exposicao_corte5 IS NULL"
    ).fetchall()
    assert sem_grupo == [(4399999,)]


def test_competencia_precisa_ser_dia_1(conn, inserir_dimensoes_teste):
    with pytest.raises(psycopg.errors.CheckViolation):
        with conn.transaction(force_rollback=True):
            inserir_dimensoes_teste(conn)
            conn.execute(INSERIR_FATO, ("2024-05-15", MUNICIPIO_TESTE, SUBCLASSE_TESTE, 1, 0))


def test_chave_estrangeira_bloqueia_municipio_inexistente(conn, inserir_dimensoes_teste):
    with pytest.raises(psycopg.errors.ForeignKeyViolation):
        with conn.transaction(force_rollback=True):
            inserir_dimensoes_teste(conn)
            conn.execute(INSERIR_FATO, ("2024-05-01", 4399979, SUBCLASSE_TESTE, 1, 0))


def test_rais_exige_municipio_e_secao(conn):
    # Desde a 002, totais estaduais não ficam na tabela (saem da view).
    with pytest.raises(psycopg.errors.NotNullViolation):
        with conn.transaction(force_rollback=True):
            conn.execute("INSERT INTO fato_estoque_rais (ano, vinculos) VALUES (2023, 100)")


def test_rais_nao_duplica_mesmo_recorte(conn, inserir_dimensoes_teste):
    with pytest.raises(psycopg.errors.UniqueViolation):
        with conn.transaction(force_rollback=True):
            inserir_dimensoes_teste(conn)
            for _ in range(2):
                conn.execute(
                    "INSERT INTO fato_estoque_rais (ano, cod_municipio, secao, vinculos) VALUES (2023, %s, 'C', 1)",
                    (MUNICIPIO_TESTE,),
                )


def test_total_rs_inclui_movimentacoes_sem_subclasse(conn, inserir_dimensoes_teste):
    # Competência fictícia (2099) para não somar com dados reais.
    with conn.transaction(force_rollback=True):
        inserir_dimensoes_teste(conn)
        conn.execute(INSERIR_FATO, ("2099-01-01", MUNICIPIO_TESTE, SUBCLASSE_TESTE, 10, 4))
        conn.execute(
            """
            INSERT INTO qualidade_emprego_sem_subclasse
                (competencia, cod_municipio, subclasse_original, admissoes, desligamentos)
            VALUES ('2099-01-01', 4399999, '9999999', 3, 1)
            """
        )
        linha = conn.execute(
            "SELECT admissoes, desligamentos, saldo, saldo_sem_subclasse FROM vw_emprego_rs_mensal"
            " WHERE competencia = '2099-01-01'"
        ).fetchone()
    assert linha == (13, 5, 8, 2)
