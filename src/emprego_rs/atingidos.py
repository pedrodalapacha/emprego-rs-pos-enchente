"""Fase 3: municípios do RS — nomes/sedes/regiões (IBGE) e exposição à enchente de 2024.

Fontes (todas guardadas em data/raw, com cache):
- IBGE, Localidades 2022 (GeoPackage): nome oficial, coordenada da SEDE municipal
  e regiões geográficas imediata/intermediária. Um único critério para os 497.
- Decreto RS 57.626 (21/05/2024): 78 em calamidade e 340 em emergência. Lista
  publicada no HTML da notícia oficial do governo do estado.
- Decreto RS 57.197 (set/2023): 20 municípios em calamidade na enchente anterior.
- IBGE, mancha_v3 (INPE/ANA): população dentro da mancha de inundação (.xlsx).
- Ipea, Nota Técnica nº 01: % dos vínculos formais dentro da mancha, por
  município (tabela A.1 de um PDF).

A lista federal (Portaria MIDR 1.802/2024) não pôde ser obtida automaticamente:
o registro do IBGE fica atrás de uma verificação anti-robô, e o texto não foi
localizado no DOU. O decreto estadual é a referência de decreto do projeto.
"""

from __future__ import annotations

import html
import re
import sqlite3
import unicodedata
import zipfile
from pathlib import Path

import polars as pl
import psycopg
from pypdf import PdfReader

from emprego_rs import PASTA_DADOS
from emprego_rs.db import copiar_dataframe, criar_temporaria
from emprego_rs.download import baixar_arquivo

PASTA = PASTA_DADOS / "raw" / "atingidos"

FONTES = {
    "decreto_57626": (
        "https://estado.rs.gov.br/decreto-amplia-numero-de-municipios-em-estado-de-calamidade-e-em-situacao-de-emergencia",
        PASTA / "decretos_rs" / "decreto_57626.html",
    ),
    "decreto_57197": (
        "https://www.estado.rs.gov.br/decreto-reclassifica-municipios-em-estado-de-calamidade-publica",
        PASTA / "decretos_rs" / "decreto_57197.html",
    ),
    "mancha_ibge": (
        "https://ftp.ibge.gov.br/Informacoes_Gerais_e_Referencia/SINGED_Lab/apoio_rs/"
        "Dados_agregados_para_toda_a_area_afetada_v3_Governo_Federal/"
        "Dados_Agregados_para_as_Areas_Afetadas_Municipios_do_RS_GTCasaCivil_26jun24.xlsx",
        PASTA / "ibge_mancha_v3" / "Dados_Agregados_para_as_Areas_Afetadas_Municipios_do_RS_GTCasaCivil_26jun24.xlsx",
    ),
    "ipea_nt01": (
        "https://repositorio.ipea.gov.br/bitstreams/f29f56c0-600c-45c2-9654-bcde81d7ec2f/download",
        PASTA / "ipea" / "NT_01_empresas_empregos.pdf",
    ),
    "localidades_ibge": (
        "https://geoftp.ibge.gov.br/organizacao_do_territorio/estrutura_territorial/localidades/"
        "Localidades_do_Brasil/2022/Localidades_Brasil_gpkg.zip",
        PASTA_DADOS / "raw" / "municipios" / "ibge_localidades_2022" / "Localidades_Brasil_gpkg.zip",
    ),
}

ESPERADO_DECRETO = {"calamidade": 78, "emergencia": 340}
ESPERADO_SET2023 = 20


class ErroAtingidos(ValueError):
    """Fonte com formato ou conteúdo diferente do esperado."""


# -----------------------------------------------------------------------------
# Utilidades
# -----------------------------------------------------------------------------
def normalizar_nome(nome: str) -> str:
    """Chave para casar nomes de fontes diferentes.

    'Sant'Ana do Livramento' e 'Santana do Livramento' -> 'santana do livramento';
    'Entre-Ijuís' e 'Entre-ijuís' -> 'entre ijuis'.
    """
    sem_acento = unicodedata.normalize("NFKD", nome).encode("ascii", "ignore").decode().lower()
    sem_apostrofo = re.sub(r"['’]", "", sem_acento)
    return re.sub(r"\s+", " ", sem_apostrofo.replace("-", " ")).strip()


def texto_do_html(conteudo: str) -> str:
    """Remove scripts, estilos e tags; devolve o texto em uma linha."""
    sem_codigo = re.sub(r"(?s)<(script|style).*?</\1>", " ", conteudo)
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", sem_codigo)))


def extrair_lista_numerada(texto: str, inicio: str, fim: str) -> list[str]:
    """Lista "1 Nome 2 Nome ..." (ou "1. Nome") entre dois marcadores.

    Falha se algum marcador não existir ou se a numeração não for 1, 2, 3...
    sem buracos: é assim que percebemos que a página mudou.
    """
    i = texto.find(inicio)
    j = texto.find(fim, i + len(inicio)) if i >= 0 else -1
    if i < 0 or j < 0:
        raise ErroAtingidos(f"marcadores não encontrados: {inicio!r} / {fim!r}")
    partes = re.split(r"(?:^|\s)(\d{1,3})\.?\s+", " " + texto[i + len(inicio):j].strip())
    numeros = [int(n) for n in partes[1::2]]
    if not numeros or numeros != list(range(1, len(numeros) + 1)):
        raise ErroAtingidos(f"numeração quebrada na lista após {inicio!r}: {numeros[:5]}...")
    return [nome.strip() for nome in partes[2::2]]


def casar_com_codigos(df: pl.DataFrame, municipios: pl.DataFrame, origem: str) -> pl.DataFrame:
    """Acrescenta cod_ibge pelo nome normalizado. Nome sem par ou repetido é erro."""
    chave = municipios.select("cod_ibge", pl.col("nome").map_elements(normalizar_nome, return_dtype=pl.String).alias("_k"))
    com_chave = df.with_columns(pl.col("nome").map_elements(normalizar_nome, return_dtype=pl.String).alias("_k"))
    casado = com_chave.join(chave, on="_k", how="left")
    sem_par = casado.filter(pl.col("cod_ibge").is_null())["nome"].to_list()
    if sem_par:
        raise ErroAtingidos(f"{origem}: nomes sem município correspondente: {sem_par[:10]}")
    repetidos = casado.filter(pl.col("cod_ibge").is_duplicated())["nome"].to_list()
    if repetidos:
        raise ErroAtingidos(f"{origem}: municípios repetidos: {repetidos[:10]}")
    return casado.drop("_k")


# -----------------------------------------------------------------------------
# Leitores (um por fonte)
# -----------------------------------------------------------------------------
def ler_localidades(arquivo_zip: Path) -> pl.DataFrame:
    """Sedes municipais do RS no GeoPackage do IBGE (SQLite; dispensa biblioteca de GIS)."""
    gpkg = arquivo_zip.with_name("BR_localidades_2022.gpkg")
    if not gpkg.exists():
        with zipfile.ZipFile(arquivo_zip) as z:
            z.extract(gpkg.name, gpkg.parent)
    with sqlite3.connect(f"file:{gpkg}?mode=ro", uri=True) as conn:
        linhas = conn.execute(
            """
            SELECT CAST(CD_MUN AS INTEGER), NM_MUN, LAT_LOCALIDADE, LONG_LOCALIDADE,
                   CAST(CD_RGI AS INTEGER), NM_RGI, CAST(CD_RGINT AS INTEGER), NM_RGINT
            FROM BR_localidades_2022
            WHERE SIGLA_UF = 'RS' AND SCT_LOCALIDADE = 'Sede Municipal'
            """
        ).fetchall()
    df = pl.DataFrame(linhas, orient="row", schema={
        "cod_ibge": pl.Int32, "nome": pl.String, "latitude": pl.Float64, "longitude": pl.Float64,
        "cod_regiao_imediata": pl.Int32, "regiao_imediata": pl.String,
        "cod_regiao_intermediaria": pl.Int32, "regiao_intermediaria": pl.String,
    })
    if df.height != 497 or df["cod_ibge"].n_unique() != 497:
        raise ErroAtingidos(f"esperadas 497 sedes municipais no RS, vieram {df.height}")
    return df.with_columns(pl.col("latitude").round(6), pl.col("longitude").round(6))


def ler_decreto_57626(arquivo: Path) -> pl.DataFrame:
    texto = texto_do_html(arquivo.read_text(encoding="utf-8", errors="replace"))
    calamidade = extrair_lista_numerada(texto, "Estado de calamidade pública", "Situação de emergência")
    emergencia = extrair_lista_numerada(texto, "Situação de emergência", "Texto: ")
    df = pl.DataFrame({
        "nome": calamidade + emergencia,
        "decreto_estadual": ["calamidade"] * len(calamidade) + ["emergencia"] * len(emergencia),
    })
    contagem = dict(df.group_by("decreto_estadual").len().iter_rows())
    if contagem != ESPERADO_DECRETO:
        raise ErroAtingidos(f"Decreto 57.626: esperado {ESPERADO_DECRETO}, veio {contagem}")
    return df


def ler_decreto_57197(arquivo: Path) -> pl.DataFrame:
    texto = texto_do_html(arquivo.read_text(encoding="utf-8", errors="replace"))
    nomes = extrair_lista_numerada(texto, "Em calamidade pública:", "Em situação de emergência:")
    if len(nomes) != ESPERADO_SET2023:
        raise ErroAtingidos(f"Decreto 57.197: esperados {ESPERADO_SET2023} municípios, vieram {len(nomes)}")
    return pl.DataFrame({"nome": nomes})


def ler_mancha_ibge(arquivo: Path) -> pl.DataFrame:
    """Colunas usadas: 0 código, 2 pessoas na mancha, 11 pessoas no município (Censo 2022)."""
    bruto = pl.read_excel(arquivo, sheet_id=1, has_header=False, infer_schema_length=0)
    cab1, cab2 = bruto.row(0), bruto.row(1)
    if (cab1[0], cab1[2], cab2[2], cab1[11], cab2[11]) != (
        "COD_MUNICIPIO", "ÁREAS AFETADAS", "Total de pessoas", "TOTAL DO MUNICÍPIO", "Total de pessoas"
    ):
        raise ErroAtingidos(f"planilha do IBGE com cabeçalho inesperado: {cab1[:3]} / {cab2[:3]}")
    c = bruto.columns
    return (
        bruto.slice(2)
        .filter(pl.col(c[0]).str.contains(r"^43\d{5}$"))
        .select(
            pl.col(c[0]).cast(pl.Int32).alias("cod_ibge"),
            pl.col(c[2]).cast(pl.Int32, strict=True).alias("pop_mancha"),
            pl.col(c[11]).cast(pl.Int32, strict=True).alias("pop_censo2022"),
        )
    )


# Tabela A.1 da NT 01: "Nome  estab_total estab_ating (%) estab_nao_loc (%)  vinc_total vinc_ating (%) vinc_nao_loc (%)".
# O texto extraído do PDF às vezes perde um dígito dos totais ("2.88 8"); os
# PERCENTUAIS vêm sempre íntegros e são o que usamos.
_NOME = r"([A-ZÁÂÃÉÊÍÓÔÕÚÇ][A-Za-zÀ-ÿ'’\- ]+?)"
_N = r"[\d.]+(?: \d)?"
_P = r"\((\d{1,3},\d)%\)"
_LINHA_IPEA = re.compile(rf"{_NOME} {_N} [\d.]+ {_P} [\d.]+ {_P} {_N} [\d.]+ {_P} [\d.]+ {_P}")
_CABECALHO_IPEA = re.compile(
    r"\d{1,2} (APÊNDICE .*?maio/2024\)|\(Continuação\)) Município Estabelecimentos Vínculos ativos "
    r"Total Atingidos Não encontrados Total Atingidos Não encontrados "
)


def interpretar_texto_ipea(texto: str) -> pl.DataFrame:
    """Texto da tabela A.1 -> (nome, % vínculos na mancha, % vínculos não localizados)."""
    texto = re.sub(r"\s+", " ", texto).replace("Não  encontrados", "Não encontrados")
    texto = _CABECALHO_IPEA.sub(" ", texto)  # cabeçalhos de página grudam no 1º nome
    linhas = [
        (m.group(1).strip(), float(m.group(4).replace(",", ".")), float(m.group(5).replace(",", ".")))
        for m in _LINHA_IPEA.finditer(texto)
    ]
    return pl.DataFrame(linhas, schema=["nome", "pct_vinc_mancha", "pct_vinc_nao_localizados"], orient="row")


def ler_ipea_nt01(arquivo: Path) -> pl.DataFrame:
    paginas = PdfReader(arquivo).pages
    texto = " ".join((p.extract_text() or "") for p in paginas[14:26])  # apêndice, p. 15 a 26
    df = interpretar_texto_ipea(texto)
    if df.height != 418:
        raise ErroAtingidos(f"Ipea NT 01: esperados 418 municípios na tabela A.1, vieram {df.height}")
    return df


# -----------------------------------------------------------------------------
# Montagem e carga
# -----------------------------------------------------------------------------
def coletar() -> dict[str, Path]:
    return {nome: baixar_arquivo(url, destino) for nome, (url, destino) in FONTES.items()}


def montar(arquivos: dict[str, Path]) -> pl.DataFrame:
    """Uma linha por município (497), com todas as colunas da Fase 3 já validadas."""
    base = ler_localidades(arquivos["localidades_ibge"])
    decreto = casar_com_codigos(ler_decreto_57626(arquivos["decreto_57626"]), base, "Decreto 57.626")
    set2023 = casar_com_codigos(ler_decreto_57197(arquivos["decreto_57197"]), base, "Decreto 57.197")
    ipea = casar_com_codigos(ler_ipea_nt01(arquivos["ipea_nt01"]), base, "Ipea NT 01")
    mancha = ler_mancha_ibge(arquivos["mancha_ibge"])

    if set(ipea["cod_ibge"]) != set(decreto["cod_ibge"]):
        raise ErroAtingidos("os 418 municípios do Ipea não são os mesmos do Decreto 57.626")

    # Fora da planilha da mancha (152 municípios): pop_mancha = 0 e pop_censo2022
    # nula (a planilha é a única fonte de população aqui); pct_pop_mancha fica nulo
    # e as análises tratam como 0.
    return (
        base.join(decreto.select("cod_ibge", "decreto_estadual"), on="cod_ibge", how="left")
        .join(ipea.select("cod_ibge", "pct_vinc_mancha", "pct_vinc_nao_localizados"), on="cod_ibge", how="left")
        .join(mancha, on="cod_ibge", how="left")
        .with_columns(
            pl.col("decreto_estadual").fill_null("sem_decreto"),
            pl.col("cod_ibge").is_in(set2023["cod_ibge"].implode()).alias("calamidade_set2023"),
            pl.col("pop_mancha").fill_null(0),
        )
        .sort("cod_ibge")
    )


COLUNAS_CARGA = [
    "cod_ibge", "nome", "latitude", "longitude", "cod_regiao_imediata", "regiao_imediata",
    "cod_regiao_intermediaria", "regiao_intermediaria", "decreto_estadual", "calamidade_set2023",
    "pop_mancha", "pop_censo2022", "pct_vinc_mancha", "pct_vinc_nao_localizados",
]


def carregar(conn: psycopg.Connection, municipios: pl.DataFrame) -> int:
    """Atualiza os 497 municípios reais (UPDATE; o 'Ignorado (RS)' não é tocado). Idempotente."""
    df = municipios.select(COLUNAS_CARGA)
    with conn.transaction():
        faltando = conn.execute(
            "SELECT count(*) FROM unnest(%s::int[]) AS c WHERE c NOT IN (SELECT cod_ibge FROM dim_municipio)",
            (df["cod_ibge"].to_list(),),
        ).fetchone()[0]
        if faltando:
            raise ErroAtingidos(f"{faltando} municípios ainda não existem na dim_municipio")
        criar_temporaria(conn, "tmp_atingidos", "dim_municipio", df.columns)
        copiar_dataframe(conn, "tmp_atingidos", df)
        atribuicoes = ", ".join(f"{c} = t.{c}" for c in COLUNAS_CARGA if c != "cod_ibge")
        return conn.execute(
            f"UPDATE dim_municipio d SET {atribuicoes} FROM tmp_atingidos t WHERE d.cod_ibge = t.cod_ibge"
        ).rowcount
