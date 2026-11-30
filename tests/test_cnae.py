"""Testes da montagem e carga da dim_cnae (JSON e xlsx sintéticos)."""

import json

import polars as pl
import pytest

from emprego_rs.cnae import ErroCnae, carregar_dim_cnae, ler_subclasses_ibge, montar_dim_cnae


def item_ibge(subclasse, classe, grupo, divisao, secao):
    return {
        "id": subclasse, "descricao": f"SUB {subclasse}",
        "classe": {"id": classe, "descricao": f"CLASSE {classe}",
                   "grupo": {"id": grupo, "descricao": f"GRUPO {grupo}",
                             "divisao": {"id": divisao, "descricao": f"DIV {divisao}",
                                         "secao": {"id": secao, "descricao": f"SECAO {secao}"}}}},
        "atividades": [],
    }


JSON_IBGE = json.dumps(
    [
        item_ibge("4711302", "47113", "471", "47", "G"),
        item_ibge("4713004", "47130", "471", "47", "G"),
        item_ibge("9900800", "99008", "990", "99", "U"),
    ]
).encode()

LAYOUT = pl.DataFrame(
    {
        "subclasse": ["4711302", "4713004", "4713001", "9900800", "9999999"],
        "descricao": ["a", "b", "Lojas de Departamentos (Desativado)", "c", "Não Identificado"],
    }
)


def test_ler_ibge_achata_hierarquia():
    df = ler_subclasses_ibge(JSON_IBGE)
    linha = df.filter(pl.col("subclasse") == "4711302").row(0, named=True)
    assert (linha["classe"], linha["grupo"], linha["divisao"], linha["secao"]) == ("47113", "471", "47", "G")


def test_ibge_com_subclasse_repetida_da_erro():
    repetido = json.dumps([item_ibge("4711302", "47113", "471", "47", "G")] * 2).encode()
    with pytest.raises(ErroCnae, match="repetida"):
        ler_subclasses_ibge(repetido)


def test_subclasse_antiga_herda_hierarquia_da_classe():
    dim, _ = montar_dim_cnae(ler_subclasses_ibge(JSON_IBGE), LAYOUT, extintas={})
    antiga = dim.filter(pl.col("subclasse") == "4713001").row(0, named=True)
    assert antiga["classe"] == "47130"
    assert antiga["desc_classe"] == "CLASSE 47130"
    assert antiga["secao"] == "G"
    assert antiga["vigente"] is False
    assert antiga["origem"] == "CAGED_LEGADO"


def test_9999999_fica_fora_da_dimensao():
    # Se entrasse, cairia na divisão 99 (seção U) e contaria num setor real.
    dim, fora = montar_dim_cnae(ler_subclasses_ibge(JSON_IBGE), LAYOUT, extintas={})
    assert "9999999" not in dim["subclasse"].to_list()
    assert fora["subclasse"].to_list() == ["9999999"]
    assert dim.height == 4  # 3 do IBGE + 1 antiga


def test_subclasse_antiga_sem_classe_da_erro():
    layout = pl.DataFrame({"subclasse": ["1234567"], "descricao": ["inexistente"]})
    with pytest.raises(ErroCnae, match="sem classe"):
        montar_dim_cnae(ler_subclasses_ibge(JSON_IBGE), layout, extintas={})


def test_extinta_da_cnae20_original_herda_hierarquia():
    dim, _ = montar_dim_cnae(ler_subclasses_ibge(JSON_IBGE), LAYOUT, extintas={"4711399": "EXTINTA TESTE"})
    linha = dim.filter(pl.col("subclasse") == "4711399").row(0, named=True)
    assert (linha["classe"], linha["secao"], linha["desc_subclasse"]) == ("47113", "G", "EXTINTA TESTE")
    assert (linha["vigente"], linha["origem"]) == (False, "CNAE20_ORIGINAL")


def test_extinta_que_ja_existe_em_outra_fonte_nao_duplica():
    # 4713001 já vem do layout do CAGED: a origem CAGED_LEGADO prevalece.
    dim, _ = montar_dim_cnae(ler_subclasses_ibge(JSON_IBGE), LAYOUT, extintas={"4713001": "X"})
    assert dim.filter(pl.col("subclasse") == "4713001")["origem"].to_list() == ["CAGED_LEGADO"]


def test_extinta_sem_classe_da_erro():
    with pytest.raises(ErroCnae, match="CNAE20_ORIGINAL"):
        montar_dim_cnae(ler_subclasses_ibge(JSON_IBGE), LAYOUT, extintas={"1234567": "X"})


def test_lista_real_tem_8630505_na_classe_86305():
    from emprego_rs.cnae import SUBCLASSES_CNAE20_ORIGINAL

    assert list(SUBCLASSES_CNAE20_ORIGINAL) == ["8630505"]
    assert SUBCLASSES_CNAE20_ORIGINAL["8630505"].startswith("ATIVIDADE ODONTOLÓGICA SEM RECURSOS")


@pytest.mark.integracao
def test_carga_cnae_idempotente(conn):
    dim, _ = montar_dim_cnae(ler_subclasses_ibge(JSON_IBGE), LAYOUT, extintas={})
    # Prefixo 0000 garante códigos fictícios, que não colidem com a CNAE real.
    dim = dim.with_columns(("000" + pl.col("subclasse").str.slice(3)).alias("subclasse"))
    dim = dim.with_columns(
        pl.col("subclasse").str.slice(0, 5).alias("classe"),
        pl.col("subclasse").str.slice(0, 3).alias("grupo"),
        pl.col("subclasse").str.slice(0, 2).alias("divisao"),
    )
    with conn.transaction(force_rollback=True):
        carregar_dim_cnae(conn, dim)
        carregar_dim_cnae(conn, dim)
        total = conn.execute("SELECT count(*) FROM dim_cnae WHERE subclasse LIKE '000%'").fetchone()[0]
        assert total == dim.height
