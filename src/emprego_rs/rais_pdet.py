"""RAIS Vínculos do PDET (formato novo, a partir de 2023): coleta, recorte do RS e agregação.

É a série PRINCIPAL de estoque (2023 a 2025). A RAIS do portal RS (rais.py,
dee-5474) fica só como referência para 2022 e 2023.

Formato verificado no arquivo de 2023 (regerado pelo MTE em 18/05/2026):
- RAIS_VINC_PUB_SUL.7z (PR, SC e RS) com um único .COMT de ~4 GB;
- .COMT é texto delimitado: Latin-1, separador ",", aspas, ponto decimal;
- 62 colunas com nomes no padrão "<Variável> - Código";
- códigos de texto às vezes vêm com espaço à esquerda (" 6209100");
- "Município - Código" tem 6 dígitos (IBGE sem o dígito verificador);
- novidades do processamento via eSocial: "Ind Vínculo Abandonado - Código"
  (o MTE recomenda excluir esses vínculos) e "Categoria Trabalhador - Código".

O MTE anunciou uma tabela "de-para" com os nomes novos, mas ela não veio no
.7z nem está no FTP. Usamos só 6 colunas, mapeadas abaixo a partir do
cabeçalho real; se um ano mudar algum nome, a leitura falha com erro claro.
"""

from __future__ import annotations

import time
from dataclasses import dataclass
from pathlib import Path

import polars as pl
import psycopg
import py7zr

from emprego_rs import PASTA_DADOS
from emprego_rs.db import copiar_dataframe
from emprego_rs.temporarios import pasta_temporaria

ANOS = (2023, 2024, 2025)
URL_BASE = "ftp://ftp.mtps.gov.br/pdet/microdados/RAIS/{ano}/RAIS_VINC_PUB_SUL.7z"
PASTA_7Z = PASTA_DADOS / "raw" / "rais_pdet"
PASTA_PARQUET = PASTA_DADOS / "interim" / "rais_pdet_rs"
PREFIXO_RS = "43"

# Nomes reais no cabeçalho do .COMT -> nomes que usamos.
COLUNAS = {
    "Município - Código": "cod_ibge6",
    "Ind Vínculo Ativo 31/12 - Código": "ativo_3112",
    "Ind Vínculo Abandonado - Código": "abandonado",
    "CNAE 2.0 Subclasse - Codigo": "subclasse",  # sem acento no original
    "Tipo Vínculo - Código": "tipo_vinculo",
    "Categoria Trabalhador - Código": "categoria_trabalhador",
}

# Tipo de vínculo (dicionário oficial: RAIS_vinculos_layout2020.xls, PDET) -> grupo.
# 999 aparece nos dados (24 vínculos no RS em 2023) mas não está no dicionário;
# vai para "ignorado", junto com o -1 oficial.
GRUPOS_VINCULO: dict[str, tuple[int, ...]] = {
    "clt_indeterminado": (10, 15, 20, 25),
    "clt_determinado": (60, 65, 70, 75),
    "aprendiz": (55,),
    "temporario": (50,),
    "avulso": (40,),
    "estatutario": (30, 31, 35),
    "outros_publicos": (90, 95, 96, 97),
    "diretor": (80,),
    "ignorado": (-1, 999),
}
# Grupos comparáveis ao Novo CAGED (que conta aprendizes e temporários, todos CLT).
GRUPOS_TIPO_CLT = ("clt_indeterminado", "clt_determinado", "aprendiz", "temporario")
GRUPO_DO_CODIGO = {codigo: grupo for grupo, codigos in GRUPOS_VINCULO.items() for codigo in codigos}


class ErroRaisPdet(ValueError):
    """Formato ou conteúdo inesperado nos microdados da RAIS do PDET."""


# -----------------------------------------------------------------------------
# Coleta
# -----------------------------------------------------------------------------
def url_arquivo(ano: int) -> str:
    return URL_BASE.format(ano=ano)


def caminho_7z(ano: int) -> Path:
    return PASTA_7Z / str(ano) / "RAIS_VINC_PUB_SUL.7z"


def caminho_parquet(ano: int) -> Path:
    return PASTA_PARQUET / f"RAIS_VINC_RS_{ano}.parquet"


# -----------------------------------------------------------------------------
# Leitura e recorte do RS
# -----------------------------------------------------------------------------
def ler_cabecalho(caminho: Path) -> list[str]:
    """Primeira linha do .COMT, decodificada em Latin-1 (o polars só lê UTF-8)."""
    with caminho.open(encoding="latin-1") as f:
        return [nome.strip().strip('"') for nome in f.readline().rstrip("\r\n").split(",")]


def ler_comt_rs(caminho: Path) -> pl.DataFrame:
    """Vínculos do RS ativos em 31/12, só com as colunas necessárias.

    Leitura lazy + streaming: o polars lê o arquivo em blocos, descarta as
    colunas que não usamos e as linhas fora do RS ANTES de materializar. No
    arquivo de 2023 (4 GB, 14,9 milhões de linhas), o pico foi de ~1,7 GB.
    """
    cabecalho = ler_cabecalho(caminho)
    faltando = set(COLUNAS) - set(cabecalho)
    if faltando:
        raise ErroRaisPdet(f"{caminho.name}: colunas ausentes {sorted(faltando)}")

    df = (
        # utf8-lossy: os valores que lemos são códigos (ASCII); o cabeçalho com
        # acentos é substituído pelos nomes já decodificados (new_columns).
        pl.scan_csv(caminho, has_header=True, new_columns=cabecalho, infer_schema=False, encoding="utf8-lossy")
        .select([pl.col(original).str.strip_chars().alias(nome) for original, nome in COLUNAS.items()])
        .filter(pl.col("cod_ibge6").str.starts_with(PREFIXO_RS))
        .collect(engine="streaming")
    )
    return limpar(df)


def limpar(df: pl.DataFrame) -> pl.DataFrame:
    """Valida os códigos, fica com os ativos em 31/12 e converte tipos.

    Qualquer valor fora do esperado vira erro (não nulo): é assim que
    percebemos se o layout de um ano novo mudou.
    """
    for coluna in ("ativo_3112", "abandonado"):
        invalidos = df.filter(~pl.col(coluna).is_in(["0", "1"]))
        if invalidos.height:
            raise ErroRaisPdet(f"{coluna} fora de 0/1 em {invalidos.height} linhas: {invalidos[coluna].unique().to_list()[:5]}")

    ativos = df.filter(pl.col("ativo_3112") == "1").drop("ativo_3112")

    mun_invalidos = ativos.filter(~pl.col("cod_ibge6").str.contains(r"^43\d{4}$"))
    if mun_invalidos.height:
        raise ErroRaisPdet(f"municípios fora do padrão: {mun_invalidos['cod_ibge6'].unique().to_list()[:5]}")
    sub_invalidas = ativos.filter(~pl.col("subclasse").str.contains(r"^\d{7}$"))
    if sub_invalidas.height:
        raise ErroRaisPdet(f"subclasses fora do padrão: {sub_invalidas['subclasse'].unique().to_list()[:5]}")

    limpo = ativos.with_columns(
        pl.col("cod_ibge6").cast(pl.Int32, strict=True),
        pl.col("abandonado") == "1",
        pl.col("tipo_vinculo").cast(pl.Int16, strict=True),
        pl.col("categoria_trabalhador").cast(pl.Int16, strict=True),
    )
    desconhecidos = set(limpo["tipo_vinculo"].unique().to_list()) - set(GRUPO_DO_CODIGO)
    if desconhecidos:
        raise ErroRaisPdet(f"tipos de vínculo fora do dicionário: {sorted(desconhecidos)}")
    return limpo.with_columns(
        pl.col("tipo_vinculo").replace_strict(GRUPO_DO_CODIGO, return_dtype=pl.String).alias("grupo_vinculo")
    )


@dataclass
class Medicao:
    segundos_extracao: float
    segundos_leitura: float


def extrair_rs(arquivo_7z: Path, destino_parquet: Path) -> Medicao | None:
    """Descompacta o .7z numa pasta temporária, grava o RS em Parquet e apaga o .COMT.

    Se o Parquet já existe, nada é feito (cache) e devolve None.
    """
    if destino_parquet.exists():
        return None
    destino_parquet.parent.mkdir(parents=True, exist_ok=True)
    # O .COMT (4 GB) só existe dentro deste bloco (ver temporarios.py).
    with pasta_temporaria("rais_") as pasta_tmp:
        t = time.perf_counter()
        with py7zr.SevenZipFile(arquivo_7z) as z:
            nomes = z.getnames()
            if len(nomes) != 1 or not nomes[0].upper().endswith(".COMT"):
                raise ErroRaisPdet(f"{arquivo_7z.name}: conteúdo inesperado {nomes}")
            z.extractall(pasta_tmp)
        t_extracao = time.perf_counter() - t
        t = time.perf_counter()
        df = ler_comt_rs(pasta_tmp / nomes[0])
        t_leitura = time.perf_counter() - t
        parcial = destino_parquet.with_name(destino_parquet.name + ".part")
        df.write_parquet(parcial)
        parcial.replace(destino_parquet)
    return Medicao(t_extracao, t_leitura)


# -----------------------------------------------------------------------------
# Agregação
# -----------------------------------------------------------------------------
def agregar(vinculos: pl.DataFrame, ano: int) -> pl.DataFrame:
    """Uma linha por ano × município × subclasse × grupo de vínculo.

    `vinculos` conta só os NÃO abandonados; os abandonados ficam em coluna
    própria, para as views escolherem (padrão: excluir).
    """
    return (
        vinculos.group_by("cod_ibge6", "subclasse", "grupo_vinculo")
        .agg(
            vinculos=(~pl.col("abandonado")).sum().cast(pl.Int32),
            vinculos_abandonados=pl.col("abandonado").sum().cast(pl.Int32),
        )
        .with_columns(pl.lit(ano, pl.Int16).alias("ano"))
        .select("ano", "cod_ibge6", "subclasse", "grupo_vinculo", "vinculos", "vinculos_abandonados")
        .sort("cod_ibge6", "subclasse", "grupo_vinculo")
    )


def separar_por_dimensoes(
    agregado: pl.DataFrame, municipios: pl.DataFrame, subclasses: pl.Series
) -> tuple[pl.DataFrame, pl.DataFrame]:
    """Troca cod_ibge6 por cod_ibge e separa fato (subclasse na dim_cnae) e qualidade.

    Mesma regra do CAGED: subclasse fora da dim_cnae (ex.: 8630505) não se
    perde; vai para a tabela de qualidade e entra só nos totais.
    """
    com_codigo = agregado.join(municipios, on="cod_ibge6", how="left")
    sem_municipio = com_codigo.filter(pl.col("cod_ibge").is_null())
    if sem_municipio.height:
        raise ErroRaisPdet(f"municípios fora da dim_municipio: {sem_municipio['cod_ibge6'].unique().to_list()[:10]}")
    com_codigo = com_codigo.rename({"cod_ibge": "cod_municipio"}).drop("cod_ibge6")

    na_dimensao = pl.col("subclasse").is_in(subclasses.implode())
    colunas = ["ano", "cod_municipio", "subclasse", "grupo_vinculo", "vinculos", "vinculos_abandonados"]
    fato = com_codigo.filter(na_dimensao).select(colunas)
    qualidade = com_codigo.filter(~na_dimensao).select(colunas).rename({"subclasse": "subclasse_original"})
    return fato, qualidade


# -----------------------------------------------------------------------------
# Carga (idempotente por ano) - tabelas criadas na migração 005
# -----------------------------------------------------------------------------
def carregar(conn: psycopg.Connection, fato: pl.DataFrame, qualidade: pl.DataFrame) -> dict[str, int]:
    """Substitui, numa transação, os anos presentes em `fato`/`qualidade`."""
    anos = sorted(set(fato["ano"].to_list()) | set(qualidade["ano"].to_list()))
    with conn.transaction():
        apagadas = conn.execute("DELETE FROM fato_estoque_rais_pdet WHERE ano = ANY(%s)", (anos,)).rowcount
        conn.execute("DELETE FROM qualidade_estoque_rais_sem_subclasse WHERE ano = ANY(%s)", (anos,))
        copiar_dataframe(conn, "fato_estoque_rais_pdet", fato)
        copiar_dataframe(conn, "qualidade_estoque_rais_sem_subclasse", qualidade)
    return {"anos": len(anos), "apagadas": apagadas, "fato": fato.height, "qualidade": qualidade.height}
