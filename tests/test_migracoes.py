"""Testes de unidade da listagem de arquivos SQL (não precisam do banco)."""

import pytest

from emprego_rs import PASTA_SQL
from emprego_rs.db import listar_migracoes


def _criar(pasta, *nomes):
    for nome in nomes:
        (pasta / nome).write_text("SELECT 1;", encoding="utf-8")


def test_ordena_pelo_numero(tmp_path):
    _criar(tmp_path, "010_c.sql", "002_b.sql", "001_a.sql")
    assert [a.name for a in listar_migracoes(tmp_path)] == [
        "001_a.sql",
        "002_b.sql",
        "010_c.sql",
    ]


def test_ignora_arquivos_que_nao_sao_sql(tmp_path):
    _criar(tmp_path, "001_a.sql", "anotacoes.txt")
    assert [a.name for a in listar_migracoes(tmp_path)] == ["001_a.sql"]


# Obs.: maiúsculas usam outro número (002_Ajuste) porque no Windows "001_A.sql" e
# "001_a.sql" seriam o MESMO arquivo (o sistema não diferencia maiúsculas).
@pytest.mark.parametrize("nome_ruim", ["schema.sql", "1_a.sql", "001-a.sql", "002_Ajuste.sql"])
def test_nome_fora_do_padrao_da_erro(tmp_path, nome_ruim):
    _criar(tmp_path, "001_a.sql", nome_ruim)
    with pytest.raises(ValueError, match="fora do padrão"):
        listar_migracoes(tmp_path)


def test_numero_repetido_da_erro(tmp_path):
    _criar(tmp_path, "001_a.sql", "001_b.sql")
    with pytest.raises(ValueError, match="repetido"):
        listar_migracoes(tmp_path)


def test_pasta_sql_do_projeto_esta_valida():
    arquivos = listar_migracoes(PASTA_SQL)
    assert arquivos[0].name == "001_schema.sql"
