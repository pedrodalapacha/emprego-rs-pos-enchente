"""CNAE 2.x: API do IBGE + subclasses antigas que o Novo CAGED ainda usa.

Fontes (verificadas em 28/11/2026):
- API do IBGE: lista de 1.332 subclasses, cada uma com
  {"id", "descricao", "classe": {"id", "descricao", "grupo": {... "divisao": {... "secao": {...}}}}}
- Layout do Novo CAGED (xlsx, aba "subclasse"): 1.357 códigos. Sobram 24
  subclasses antigas (todas com classe ainda existente) e o 9999999
  "Não identificado", que NÃO entra na dimensão (vai para a tabela de qualidade).
"""

from __future__ import annotations

import json
from pathlib import Path

import polars as pl
import psycopg

from emprego_rs import PASTA_DADOS
from emprego_rs.db import copiar_dataframe, criar_temporaria

URL_CNAE_IBGE = "https://servicodados.ibge.gov.br/api/v2/cnae/subclasses"
URL_LAYOUT_CAGED = (
    "ftp://ftp.mtps.gov.br/pdet/microdados/NOVO%20CAGED/"
    "Layout%20N%E3o-identificado%20Novo%20Caged%20Movimenta%E7%E3o.xlsx"
)
ARQUIVO_CNAE_IBGE = PASTA_DADOS / "raw" / "cnae" / "subclasses_ibge.json"
ARQUIVO_LAYOUT_CAGED = PASTA_DADOS / "raw" / "caged" / "layout_novo_caged_movimentacao.xlsx"

# Subclasses que NÃO podem entrar na dim_cnae (decisão registrada no README).
SUBCLASSES_FORA_DA_DIMENSAO = {"9999999"}

COLUNAS_DIM = [
    "subclasse", "desc_subclasse", "classe", "desc_classe", "grupo", "desc_grupo",
    "divisao", "desc_divisao", "secao", "desc_secao", "vigente", "origem",
]


class ErroCnae(ValueError):
    """Dados da CNAE inconsistentes."""


def ler_subclasses_ibge(conteudo: bytes) -> pl.DataFrame:
    """JSON da API do IBGE -> uma linha por subclasse com a hierarquia "achatada"."""
    linhas = []
    for item in json.loads(conteudo):
        classe = item["classe"]
        grupo = classe["grupo"]
        divisao = grupo["divisao"]
        secao = divisao["secao"]
        linhas.append(
            {
                "subclasse": item["id"], "desc_subclasse": item["descricao"],
                "classe": classe["id"], "desc_classe": classe["descricao"],
                "grupo": grupo["id"], "desc_grupo": grupo["descricao"],
                "divisao": divisao["id"], "desc_divisao": divisao["descricao"],
                "secao": secao["id"], "desc_secao": secao["descricao"],
            }
        )
    df = pl.DataFrame(linhas)
    if df["subclasse"].is_duplicated().any():
        raise ErroCnae("Subclasse repetida na API do IBGE.")
    return df


def ler_subclasses_layout_caged(caminho: Path) -> pl.DataFrame:
    """Aba "subclasse" do layout do CAGED -> (subclasse com 7 dígitos, descricao).

    No xlsx o código é numérico e perde o zero à esquerda (111301 = 0111301).
    """
    bruto = pl.read_excel(caminho, sheet_name="subclasse")
    codigo, descricao = bruto.columns[:2]  # "Código", "Descrição"
    return bruto.select(
        pl.col(codigo).cast(pl.Int64).cast(pl.Utf8).str.zfill(7).alias("subclasse"),
        pl.col(descricao).cast(pl.Utf8).str.strip_chars().alias("descricao"),
    ).drop_nulls("subclasse")


def montar_dim_cnae(ibge: pl.DataFrame, layout_caged: pl.DataFrame) -> tuple[pl.DataFrame, pl.DataFrame]:
    """Junta IBGE + subclasses antigas do CAGED. Retorna (dimensão, códigos deixados de fora)."""
    vigentes = ibge.with_columns(vigente=pl.lit(True), origem=pl.lit("IBGE"))

    so_no_caged = layout_caged.filter(~pl.col("subclasse").is_in(ibge["subclasse"].implode()))
    fora = so_no_caged.filter(pl.col("subclasse").is_in(list(SUBCLASSES_FORA_DA_DIMENSAO)))
    legado = so_no_caged.filter(~pl.col("subclasse").is_in(list(SUBCLASSES_FORA_DA_DIMENSAO)))

    # Hierarquia das antigas = hierarquia da classe (5 primeiros dígitos) no IBGE.
    hierarquia_classes = ibge.drop("subclasse", "desc_subclasse").unique("classe")
    legado = (
        legado.with_columns(pl.col("subclasse").str.slice(0, 5).alias("classe"))
        .join(hierarquia_classes, on="classe", how="left")
        .rename({"descricao": "desc_subclasse"})
        .with_columns(vigente=pl.lit(False), origem=pl.lit("CAGED_LEGADO"))
    )
    sem_classe = legado.filter(pl.col("desc_classe").is_null())
    if sem_classe.height:
        raise ErroCnae(f"Subclasses antigas sem classe no IBGE: {sem_classe['subclasse'].to_list()}")

    dim = pl.concat([vigentes.select(COLUNAS_DIM), legado.select(COLUNAS_DIM)]).sort("subclasse")
    return dim, fora


def carregar_dim_cnae(conn: psycopg.Connection, dim: pl.DataFrame) -> int:
    """Insere ou atualiza a dim_cnae (idempotente)."""
    colunas = ", ".join(COLUNAS_DIM)
    atualizar = ", ".join(f"{c} = EXCLUDED.{c}" for c in COLUNAS_DIM if c != "subclasse")
    with conn.transaction():
        criar_temporaria(conn, "tmp_cnae", "dim_cnae", COLUNAS_DIM)
        copiar_dataframe(conn, "tmp_cnae", dim.select(COLUNAS_DIM))
        cursor = conn.execute(
            f"""
            INSERT INTO dim_cnae ({colunas})
            SELECT {colunas} FROM tmp_cnae
            ON CONFLICT (subclasse) DO UPDATE SET {atualizar}
            """
        )
        return cursor.rowcount
