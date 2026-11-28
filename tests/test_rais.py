"""Testes da leitura, limpeza e carga da RAIS do portal RS.

Usa um CSV SINTÉTICO que imita o formato real (Latin-1, linha de lixo antes
do cabeçalho, ponto de milhar, vírgula decimal). Nada aqui depende da internet.
"""

from pathlib import Path

import polars as pl
import psycopg
import pytest

from emprego_rs.config import ErroConfiguracao
from emprego_rs.db import aplicar_migracoes, conectar
from emprego_rs.rais import (
    ErroFormatoRais,
    anular_coordenadas_fora_do_rs,
    carregar_estoque,
    carregar_municipios,
    interpretar_coluna_ano,
    juntar_arquivos,
    ler_arquivo_rais,
    secao_do_arquivo,
    secao_do_numero,
)

PREFIXO = "Emprego/2022 em diante/Número de Vínculos Empregatícios/Ativos/CNAE 2.0 Seção/03.Indústria de Transformação"


def csv_sintetico(linhas_dados: list[str], secao_num: str = "03") -> bytes:
    prefixo = PREFIXO.replace("/03.", f"/{secao_num}.")
    texto = "\r\n".join(
        [
            "ç",  # a linha de lixo que o arquivo real traz
            f'"Município","ibge","latitude","longitude","{prefixo} 2022 (-)","{prefixo} 2023 (-)"',
            *linhas_dados,
        ]
    )
    return texto.encode("latin-1")


LINHAS_OK = [
    '"Aceguá","4300034","-31,864015000000","-54,164732000000","13","18"',
    '"Westfália","4323770","-29,423450000000","-51,766156000000","1.373","765"',
]


# ---------------------------- funções pequenas -------------------------------
@pytest.mark.parametrize("numero,letra", [(1, "A"), (3, "C"), (21, "U")])
def test_secao_do_numero(numero, letra):
    assert secao_do_numero(numero) == letra


@pytest.mark.parametrize("numero", [0, 22])
def test_secao_do_numero_invalido(numero):
    with pytest.raises(ValueError):
        secao_do_numero(numero)


def test_secao_do_arquivo():
    assert secao_do_arquivo(Path("dee-5601.csv")) == "A"
    assert secao_do_arquivo(Path("dee-5621.csv")) == "U"


def test_interpretar_coluna_ano():
    assert interpretar_coluna_ano(f"{PREFIXO} 2023 (-)") == ("C", 2023)


# ------------------------------- leitura -------------------------------------
def test_leitura_converte_para_formato_longo():
    resultado = ler_arquivo_rais(csv_sintetico(LINHAS_OK), "C")
    assert resultado.estoque.columns == ["ano", "cod_municipio", "secao", "vinculos"]
    assert resultado.estoque.height == 4  # 2 municípios x 2 anos
    westfalia_2022 = resultado.estoque.filter(
        (pl.col("cod_municipio") == 4323770) & (pl.col("ano") == 2022)
    )["vinculos"].item()
    assert westfalia_2022 == 1373  # o ponto de milhar foi removido


def test_leitura_acentos_e_coordenadas():
    municipios = ler_arquivo_rais(csv_sintetico(LINHAS_OK), "C").municipios
    assert municipios["nome"].to_list() == ["Aceguá", "Westfália"]
    assert municipios["latitude"][0] == pytest.approx(-31.864015)


def test_secao_do_cabecalho_diferente_do_arquivo_da_erro():
    with pytest.raises(ErroFormatoRais, match="seção"):
        ler_arquivo_rais(csv_sintetico(LINHAS_OK, secao_num="04"), "C")


@pytest.mark.parametrize("valor", ["-", "", "12,5", "1.37"])
def test_valor_nao_numerico_da_erro(valor):
    linhas = [LINHAS_OK[0].replace('"18"', f'"{valor}"')]
    with pytest.raises(ErroFormatoRais, match="não numéricos"):
        ler_arquivo_rais(csv_sintetico(linhas), "C")


def test_sem_cabecalho_da_erro():
    with pytest.raises(ErroFormatoRais, match="Cabeçalho"):
        ler_arquivo_rais(b"a,b,c\r\n1,2,3", "C")


def test_municipio_repetido_da_erro():
    with pytest.raises(ErroFormatoRais, match="repetidos"):
        ler_arquivo_rais(csv_sintetico([LINHAS_OK[0], LINHAS_OK[0]]), "C")


def test_juntar_detecta_nome_diferente_entre_arquivos():
    a = ler_arquivo_rais(csv_sintetico(LINHAS_OK), "C")
    b = ler_arquivo_rais(csv_sintetico([LINHAS_OK[0].replace("Aceguá", "Acegua")], "04"), "D")
    with pytest.raises(ErroFormatoRais, match="diferentes"):
        juntar_arquivos([a, b])


def test_coordenada_fora_do_rs_vira_nula():
    # Reproduz o caso real de Pinto Bandeira no dee-5474.
    municipios = pl.DataFrame(
        {
            "cod_ibge": [4314548, 4300034],
            "nome": ["Pinto Bandeira", "Aceguá"],
            "latitude": [-54.45, -31.864015],
            "longitude": [-29.10, -54.164732],
        }
    )
    corrigidos, problemas = anular_coordenadas_fora_do_rs(municipios)
    assert problemas["cod_ibge"].to_list() == [4314548]
    assert corrigidos.filter(pl.col("cod_ibge") == 4314548).row(0)[2:] == (None, None)
    # O município correto não é alterado.
    assert corrigidos.filter(pl.col("cod_ibge") == 4300034)["latitude"].item() == pytest.approx(-31.864015)


# ------------------------------ carga (banco) --------------------------------
@pytest.fixture(scope="module")
def conn():
    try:
        conexao = conectar(autocommit=True)
    except (ErroConfiguracao, psycopg.OperationalError) as erro:
        pytest.skip(f"Banco indisponível: {erro}")
    aplicar_migracoes(conexao)
    yield conexao
    conexao.close()


@pytest.mark.integracao
def test_carga_duas_vezes_nao_duplica(conn):
    # Município fictício 4399999, para não se misturar com os dados reais.
    municipios = pl.DataFrame(
        {"cod_ibge": [4399999], "nome": ["Teste"], "latitude": [-30.0], "longitude": [-51.0]}
    )
    estoque = pl.DataFrame(
        {"ano": [2022, 2023], "cod_municipio": [4399999, 4399999], "secao": ["C", "C"], "vinculos": [10, 12]}
    )
    with conn.transaction(force_rollback=True):  # tudo é desfeito no fim
        for _ in range(2):
            carregar_municipios(conn, municipios)
            carregar_estoque(conn, estoque)
        linhas = conn.execute(
            "SELECT count(*), sum(vinculos) FROM fato_estoque_rais WHERE cod_municipio = 4399999"
        ).fetchone()
        assert linhas == (2, 22)

        # Recarregar com valor novo ATUALIZA em vez de duplicar.
        carregar_estoque(conn, estoque.with_columns(pl.col("vinculos") * 2))
        assert conn.execute(
            "SELECT sum(vinculos) FROM fato_estoque_rais WHERE cod_municipio = 4399999"
        ).fetchone()[0] == 44
