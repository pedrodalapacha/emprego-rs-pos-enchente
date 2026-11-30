"""Testes do leitor da RAIS Vínculos do PDET (arquivo .COMT sintético, sem rede)."""

import polars as pl
import pytest

from emprego_rs.rais_pdet import (
    GRUPO_DO_CODIGO,
    GRUPOS_TIPO_CLT,
    GRUPOS_VINCULO,
    ErroRaisPdet,
    agregar,
    ler_comt_rs,
    separar_por_dimensoes,
)

# Cabeçalho com os nomes reais (acentos em Latin-1) e colunas que o leitor ignora.
CABECALHO = [
    "Bairros SP - Código", "Município - Código", "Ind Vínculo Ativo 31/12 - Código",
    "CNAE 2.0 Subclasse - Codigo", "Tipo Vínculo - Código", "Vl Rem Média Nom",
    "Ind Vínculo Abandonado - Código", "Categoria Trabalhador - Código",
]


def linha(municipio, ativo, subclasse, tipo, abandonado, categoria=101):
    return [999997, municipio, ativo, f'" {subclasse}"', tipo, "1903.58", abandonado, categoria]


def escrever_comt(caminho, linhas, cabecalho=CABECALHO):
    texto = ",".join(f'"{c}"' for c in cabecalho) + "\r\n"
    texto += "".join(",".join(str(v) for v in l) + "\r\n" for l in linhas)
    caminho.write_bytes(texto.encode("latin-1"))
    return caminho


@pytest.fixture
def comt(tmp_path):
    return escrever_comt(tmp_path / "RAIS_VINC_PUB_SUL.COMT", [
        linha(431490, 1, "6209100", 10, 0),   # RS, CLT, ativo
        linha(431490, 1, "6209100", 10, 1),   # RS, CLT, ativo, abandonado
        linha(431490, 1, "6209100", 10, 0),
        linha(431490, 0, "6209100", 10, 0),   # desligado antes de 31/12: fora
        linha(431490, 1, "8411600", 30, 0),   # estatutário
        linha(431490, 1, "8630505", 55, 0),   # subclasse fora da dim_cnae
        linha(430510, 1, "4711302", 999, 0),  # código fora do dicionário oficial
        linha(411850, 1, "6209100", 10, 0),   # PR: fora
    ])


def test_le_so_rs_ativos_com_codigos_limpos(comt):
    df = ler_comt_rs(comt)
    assert df.height == 6
    assert set(df["cod_ibge6"].to_list()) == {431490, 430510}
    assert "6209100" in df["subclasse"].to_list()  # espaço à esquerda removido
    assert df["abandonado"].sum() == 1
    assert df.filter(pl.col("tipo_vinculo") == 999)["grupo_vinculo"].to_list() == ["ignorado"]


def test_coluna_renomeada_em_ano_novo_da_erro(tmp_path):
    cabecalho = [c.replace("Ind Vínculo Abandonado", "Vínculo Abandonado") for c in CABECALHO]
    arquivo = escrever_comt(tmp_path / "x.COMT", [linha(431490, 1, "6209100", 10, 0)], cabecalho)
    with pytest.raises(ErroRaisPdet, match="colunas ausentes"):
        ler_comt_rs(arquivo)


def test_tipo_de_vinculo_desconhecido_da_erro(tmp_path):
    arquivo = escrever_comt(tmp_path / "x.COMT", [linha(431490, 1, "6209100", 12, 0)])
    with pytest.raises(ErroRaisPdet, match="fora do dicionário"):
        ler_comt_rs(arquivo)


def test_indicador_fora_de_0_1_da_erro(tmp_path):
    arquivo = escrever_comt(tmp_path / "x.COMT", [linha(431490, 1, "6209100", 10, 9)])
    with pytest.raises(ErroRaisPdet, match="abandonado fora de 0/1"):
        ler_comt_rs(arquivo)


def test_grupos_cobrem_cada_codigo_uma_unica_vez():
    todos = [c for codigos in GRUPOS_VINCULO.values() for c in codigos]
    assert len(todos) == len(set(todos)) == len(GRUPO_DO_CODIGO)
    # Decisão registrada: temporário no "tipo CLT"; avulso e diretor fora.
    assert "temporario" in GRUPOS_TIPO_CLT
    assert "avulso" not in GRUPOS_TIPO_CLT and "diretor" not in GRUPOS_TIPO_CLT
    assert GRUPO_DO_CODIGO[50] == "temporario" and GRUPO_DO_CODIGO[40] == "avulso"


def test_agregar_separa_abandonados(comt):
    agregado = agregar(ler_comt_rs(comt), 2023)
    clt = agregado.filter((pl.col("cod_ibge6") == 431490) & (pl.col("grupo_vinculo") == "clt_indeterminado"))
    assert clt.select("ano", "vinculos", "vinculos_abandonados").row(0) == (2023, 2, 1)
    assert agregado["vinculos"].sum() + agregado["vinculos_abandonados"].sum() == 6


def test_separar_manda_subclasse_desconhecida_para_qualidade(comt):
    agregado = agregar(ler_comt_rs(comt), 2023)
    municipios = pl.DataFrame({"cod_ibge6": [431490, 430510], "cod_ibge": [4314902, 4305108]},
                              schema={"cod_ibge6": pl.Int32, "cod_ibge": pl.Int32})
    subclasses = pl.Series("subclasse", ["6209100", "8411600", "4711302"])
    fato, qualidade = separar_por_dimensoes(agregado, municipios, subclasses)
    assert qualidade["subclasse_original"].to_list() == ["8630505"]
    assert fato.height + qualidade.height == agregado.height
    assert set(fato["cod_municipio"].to_list()) == {4314902, 4305108}


def test_municipio_fora_da_dimensao_da_erro(comt):
    agregado = agregar(ler_comt_rs(comt), 2023)
    municipios = pl.DataFrame({"cod_ibge6": [431490], "cod_ibge": [4314902]},
                              schema={"cod_ibge6": pl.Int32, "cod_ibge": pl.Int32})
    with pytest.raises(ErroRaisPdet, match="fora da dim_municipio"):
        separar_por_dimensoes(agregado, municipios, pl.Series("subclasse", ["6209100"]))
