"""Fixtures compartilhadas pelos testes (o pytest carrega este arquivo sozinho).

Os testes de integração usam códigos FICTÍCIOS, que nunca existem nos dados
reais, e desfazem tudo no fim (force_rollback). Assim podem rodar com o banco
já carregado sem colidir com dados de verdade.
"""

import psycopg
import pytest

from emprego_rs.config import ErroConfiguracao
from emprego_rs.db import aplicar_migracoes, conectar

# 4399989 / 10 = 439998: não é município real nem o "Ignorado (RS)" (4399999).
MUNICIPIO_TESTE = 4399989
SUBCLASSE_TESTE = "0000001"


@pytest.fixture(scope="session")
def conn():
    try:
        conexao = conectar(autocommit=True)
    except (ErroConfiguracao, psycopg.OperationalError) as erro:
        pytest.skip(f"Banco indisponível: {erro}")
    aplicar_migracoes(conexao)
    yield conexao
    conexao.close()


@pytest.fixture
def inserir_dimensoes_teste():
    """Devolve uma função que cria 1 município e 1 subclasse fictícios."""

    def _inserir(conexao):
        conexao.execute(
            "INSERT INTO dim_municipio (cod_ibge, nome, decreto_estadual, pct_vinc_mancha)"
            " VALUES (%s, 'Município Teste', 'calamidade', 50)",
            (MUNICIPIO_TESTE,),
        )
        conexao.execute(
            """
            INSERT INTO dim_cnae (subclasse, desc_subclasse, classe, desc_classe, grupo, desc_grupo,
                                  divisao, desc_divisao, secao, desc_secao)
            VALUES (%s, 'Teste', '00000', 'Teste', '000', 'Teste', '00', 'Teste', 'A', 'Teste')
            """,
            (SUBCLASSE_TESTE,),
        )

    return _inserir
