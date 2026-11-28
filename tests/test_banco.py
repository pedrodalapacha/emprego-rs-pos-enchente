"""Testes de integração: precisam do container PostgreSQL no ar.

Se o banco não estiver acessível, os testes são PULADOS (aparecem como "s"),
não reprovados. Tudo o que é inserido aqui é desfeito no fim (rollback).
"""

import psycopg
import pytest

from emprego_rs.config import ErroConfiguracao
from emprego_rs.db import aplicar_migracoes, conectar

pytestmark = pytest.mark.integracao

TABELAS_ESPERADAS = {
    "dim_municipio",
    "dim_cnae",
    "fato_emprego_mensal",
    "fato_estoque_rais",
    "fato_empresas_mensal",
    "schema_migrations",
}


@pytest.fixture(scope="module")
def conn():
    try:
        conexao = conectar(autocommit=True)
    except (ErroConfiguracao, psycopg.OperationalError) as erro:
        pytest.skip(f"Banco indisponível: {erro}")
    aplicar_migracoes(conexao)
    yield conexao
    conexao.close()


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


def _inserir_dimensoes_teste(conn):
    conn.execute(
        "INSERT INTO dim_municipio (cod_ibge, nome, grupo) VALUES (4314902, 'Município Teste', 'calamidade')"
    )
    conn.execute(
        """
        INSERT INTO dim_cnae VALUES
        ('4711302', 'Subclasse teste', '47113', 'Classe teste', '471', 'Grupo teste',
         '47', 'Divisão teste', 'G', 'Seção teste')
        """
    )


def test_saldo_e_cod_ibge6_sao_calculados(conn):
    # force_rollback=True: no fim do bloco tudo é desfeito, o banco fica limpo.
    with conn.transaction(force_rollback=True):
        _inserir_dimensoes_teste(conn)
        conn.execute(
            """
            INSERT INTO fato_emprego_mensal (competencia, cod_municipio, subclasse, admissoes, desligamentos)
            VALUES ('2024-05-01', 4314902, '4711302', 10, 7)
            """
        )
        saldo = conn.execute("SELECT saldo FROM fato_emprego_mensal").fetchone()[0]
        cod6 = conn.execute(
            "SELECT cod_ibge6 FROM dim_municipio WHERE cod_ibge = 4314902"
        ).fetchone()[0]
    assert saldo == 3
    assert cod6 == 431490


@pytest.mark.parametrize(
    "comando",
    [
        # grupo fora da lista permitida
        "INSERT INTO dim_municipio (cod_ibge, nome, grupo) VALUES (4314902, 'X', 'xyz')",
        # município fora do RS (3550308 = São Paulo)
        "INSERT INTO dim_municipio (cod_ibge, nome) VALUES (3550308, 'X')",
        # percentual acima de 100
        "INSERT INTO dim_municipio (cod_ibge, nome, pct_pop_atingida) VALUES (4314902, 'X', 120)",
        # hierarquia CNAE incoerente (classe não começa pela subclasse)
        "INSERT INTO dim_cnae VALUES ('4711302','s','99999','c','999','g','99','d','G','s')",
    ],
)
def test_check_bloqueia_dado_invalido(conn, comando):
    with pytest.raises(psycopg.errors.CheckViolation):
        with conn.transaction(force_rollback=True):
            conn.execute(comando)


def test_competencia_precisa_ser_dia_1(conn):
    with pytest.raises(psycopg.errors.CheckViolation):
        with conn.transaction(force_rollback=True):
            _inserir_dimensoes_teste(conn)
            conn.execute(
                """
                INSERT INTO fato_emprego_mensal (competencia, cod_municipio, subclasse, admissoes, desligamentos)
                VALUES ('2024-05-15', 4314902, '4711302', 1, 0)
                """
            )


def test_chave_estrangeira_bloqueia_municipio_inexistente(conn):
    with pytest.raises(psycopg.errors.ForeignKeyViolation):
        with conn.transaction(force_rollback=True):
            conn.execute(
                """
                INSERT INTO fato_emprego_mensal (competencia, cod_municipio, subclasse, admissoes, desligamentos)
                VALUES ('2024-05-01', 4300001, '4711302', 1, 0)
                """
            )


def test_rais_exige_municipio_e_secao(conn):
    # Desde a 002, totais estaduais não ficam na tabela (saem da view):
    # município e seção são obrigatórios.
    with pytest.raises(psycopg.errors.NotNullViolation):
        with conn.transaction(force_rollback=True):
            conn.execute("INSERT INTO fato_estoque_rais (ano, vinculos) VALUES (2023, 100)")


def test_rais_nao_duplica_mesmo_recorte(conn):
    with pytest.raises(psycopg.errors.UniqueViolation):
        with conn.transaction(force_rollback=True):
            _inserir_dimensoes_teste(conn)
            for _ in range(2):
                conn.execute(
                    "INSERT INTO fato_estoque_rais (ano, cod_municipio, secao, vinculos) VALUES (2023, 4314902, 'C', 1)"
                )
