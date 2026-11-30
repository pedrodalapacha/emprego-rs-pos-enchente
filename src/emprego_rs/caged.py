"""Novo CAGED (microdados do PDET): coleta, recorte do RS e carga.

Formato verificado na amostra de mai/2024 (28/11/2026):
- .7z com um .txt dentro (MOV de mai/2024: 52 MB compactado, 428 MB aberto,
  4,1 milhões de linhas para o Brasil);
- UTF-8, separador ";", linhas CRLF, com cabeçalho;
- MOV e FOR têm 28 colunas; EXC tem 30 (+ competênciaexc, indicadordeexclusão);
- "subclasse" PERDE o zero à esquerda (seção A vem com 6 dígitos: 111301);
- "município" tem 6 dígitos (código IBGE sem o dígito verificador);
- "salário" usa vírgula decimal ("1414,52"); "saldomovimentação" é +1 ou -1.

Regra de soma (Leia-me oficial do PDET): para cada competência de
movimentação, somam-se MOV e FOR e SUBTRAI-SE o EXC (excluir uma admissão
reduz o saldo; excluir um desligamento aumenta).
"""

from __future__ import annotations

import shutil
import tempfile
from datetime import date
from pathlib import Path

import polars as pl
import psycopg
import py7zr

from emprego_rs import PASTA_DADOS
from emprego_rs.db import copiar_dataframe

URL_BASE = "ftp://ftp.mtps.gov.br/pdet/microdados/NOVO%20CAGED/{ano}/{ano}{mes:02d}/CAGED{tipo}{ano}{mes:02d}.7z"
TIPOS = ("MOV", "FOR", "EXC")
PASTA_7Z = PASTA_DADOS / "raw" / "caged"
PASTA_PARQUET = PASTA_DADOS / "interim" / "caged_rs"
UF_RS = "43"
INICIO_SERIE = date(2022, 1, 1)

# O layout do CAGED tem dois códigos para Pinto Bandeira; só 431454 é o do IBGE (4314548).
CORRECOES_MUNICIPIO = {431453: 431454}

# Nomes reais das colunas no .txt -> nomes que usamos.
COLUNAS = {
    "competênciamov": "competencia",
    "município": "cod_ibge6",
    "seção": "secao_caged",
    "subclasse": "subclasse",
    "saldomovimentação": "saldo_mov",
    "salário": "salario",
}


class ErroCaged(ValueError):
    """Formato ou conteúdo inesperado nos microdados do CAGED."""


# -----------------------------------------------------------------------------
# Coleta
# -----------------------------------------------------------------------------
def url_arquivo(ano: int, mes: int, tipo: str) -> str:
    return URL_BASE.format(ano=ano, mes=mes, tipo=tipo)


def caminho_7z(ano: int, mes: int, tipo: str) -> Path:
    return PASTA_7Z / str(ano) / f"CAGED{tipo}{ano}{mes:02d}.7z"


def caminho_parquet(ano: int, mes: int, tipo: str) -> Path:
    return PASTA_PARQUET / f"CAGED{tipo}{ano}{mes:02d}_RS.parquet"


def meses_entre(inicio: str, fim: str) -> list[tuple[int, int]]:
    """'202201', '202203' -> [(2022, 1), (2022, 2), (2022, 3)]"""
    ano, mes = int(inicio[:4]), int(inicio[4:])
    ano_fim, mes_fim = int(fim[:4]), int(fim[4:])
    meses = []
    while (ano, mes) <= (ano_fim, mes_fim):
        meses.append((ano, mes))
        ano, mes = (ano + 1, 1) if mes == 12 else (ano, mes + 1)
    return meses


def ultimo_mes_publicado() -> str:
    """Consulta o FTP do PDET e devolve o mês mais recente publicado (AAAAMM)."""
    import ftplib

    with ftplib.FTP("ftp.mtps.gov.br", timeout=60, encoding="latin-1") as ftp:
        ftp.login()
        ftp.cwd("/pdet/microdados/NOVO CAGED")
        ano = max(n for n in ftp.nlst() if n.isdigit() and len(n) == 4)
        ftp.cwd(ano)
        return max(n for n in ftp.nlst() if n.isdigit() and len(n) == 6)


# -----------------------------------------------------------------------------
# Leitura e recorte do RS
# -----------------------------------------------------------------------------
def ler_txt_rs(caminho_txt: Path) -> pl.DataFrame:
    """Lê um .txt do CAGED (Brasil), fica só com o RS e já limpa as colunas."""
    cabecalho = caminho_txt.open(encoding="utf-8").readline().strip().split(";")
    faltando = (set(COLUNAS) | {"uf"}) - set(cabecalho)
    if faltando:
        raise ErroCaged(f"{caminho_txt.name}: colunas ausentes {sorted(faltando)}")

    df = (
        pl.scan_csv(caminho_txt, separator=";", infer_schema=False)
        .filter(pl.col("uf") == UF_RS)
        .select(list(COLUNAS))
        .rename(COLUNAS)
        .collect()
    )
    return limpar(df)


def limpar(df: pl.DataFrame) -> pl.DataFrame:
    """Converte tipos. Valores fora do formato esperado viram erro, não nulo."""
    limpo = df.with_columns(
        pl.col("competencia").str.strptime(pl.Date, "%Y%m", strict=True),
        pl.col("cod_ibge6").cast(pl.Int32, strict=True).replace(CORRECOES_MUNICIPIO),
        pl.col("subclasse").str.strip_chars().str.zfill(7),
        pl.col("saldo_mov").cast(pl.Int8, strict=True),
        pl.col("salario").str.replace(",", ".", literal=True).cast(pl.Float64, strict=True),
    )
    invalidos = limpo.filter(~pl.col("saldo_mov").is_in([1, -1]))
    if invalidos.height:
        raise ErroCaged(f"saldomovimentação diferente de +1/-1 em {invalidos.height} linhas")
    return limpo


def extrair_rs(arquivo_7z: Path, destino_parquet: Path) -> Path:
    """Descompacta o .7z numa pasta temporária, grava só o RS em Parquet e apaga o .txt.

    Se o Parquet já existe, nada é feito (cache).
    """
    if destino_parquet.exists():
        return destino_parquet
    destino_parquet.parent.mkdir(parents=True, exist_ok=True)
    pasta_tmp = Path(tempfile.mkdtemp(prefix="caged_", dir=PASTA_DADOS / "interim"))
    try:
        with py7zr.SevenZipFile(arquivo_7z) as z:
            nomes = z.getnames()
            if len(nomes) != 1 or not nomes[0].endswith(".txt"):
                raise ErroCaged(f"{arquivo_7z.name}: conteúdo inesperado {nomes}")
            z.extractall(pasta_tmp)
        df = ler_txt_rs(pasta_tmp / nomes[0])
        parcial = destino_parquet.with_name(destino_parquet.name + ".part")
        df.write_parquet(parcial)
        parcial.replace(destino_parquet)
    finally:
        shutil.rmtree(pasta_tmp, ignore_errors=True)  # o .txt nacional nunca fica no disco
    return destino_parquet


# -----------------------------------------------------------------------------
# Agregação
# -----------------------------------------------------------------------------
def agregar(partes: dict[str, pl.DataFrame], competencias: list[date] | None = None) -> pl.DataFrame:
    """Junta MOV/FOR/EXC e soma por competência × município × subclasse.

    `partes` = {"MOV": df, "FOR": df, "EXC": df} (podem ter vários meses empilhados).
    EXC entra com sinal negativo. Só ficam competências >= jan/2022 (ou as pedidas).
    """
    empilhado = pl.concat(
        [df.with_columns(sinal=pl.lit(-1 if tipo == "EXC" else 1, pl.Int32)) for tipo, df in partes.items()],
        how="diagonal_relaxed",
    ).filter(pl.col("competencia") >= INICIO_SERIE)
    if competencias is not None:
        empilhado = empilhado.filter(pl.col("competencia").is_in(competencias))

    admissao = pl.col("saldo_mov") == 1
    return (
        empilhado.group_by("competencia", "cod_ibge6", "subclasse")
        .agg(
            admissoes=pl.when(admissao).then(pl.col("sinal")).otherwise(0).sum(),
            desligamentos=pl.when(~admissao).then(pl.col("sinal")).otherwise(0).sum(),
            soma_salario_admissao=pl.when(admissao).then(pl.col("sinal") * pl.col("salario")).otherwise(0.0).sum().round(2),
        )
        .sort("competencia", "cod_ibge6", "subclasse")
    )


def separar_por_dimensoes(
    agregado: pl.DataFrame, municipios: pl.DataFrame, subclasses: pl.Series
) -> tuple[pl.DataFrame, pl.DataFrame]:
    """Troca cod_ibge6 por cod_ibge e separa o que vai para a fato e para a qualidade.

    `municipios` tem colunas (cod_ibge6, cod_ibge). Município desconhecido é erro
    (não deveria acontecer: o RS-Ignorado já está na dimensão).
    """
    com_codigo = agregado.join(municipios, on="cod_ibge6", how="left")
    sem_municipio = com_codigo.filter(pl.col("cod_ibge").is_null())
    if sem_municipio.height:
        raise ErroCaged(f"Municípios fora da dim_municipio: {sem_municipio['cod_ibge6'].unique().to_list()[:10]}")
    com_codigo = com_codigo.rename({"cod_ibge": "cod_municipio"}).drop("cod_ibge6")

    na_dimensao = pl.col("subclasse").is_in(subclasses.implode())
    fato = com_codigo.filter(na_dimensao).select(
        "competencia", "cod_municipio", "subclasse", "admissoes", "desligamentos", "soma_salario_admissao"
    )
    qualidade = (
        com_codigo.filter(~na_dimensao)
        .rename({"subclasse": "subclasse_original"})
        .select("competencia", "cod_municipio", "subclasse_original", "admissoes", "desligamentos")
    )
    return fato, qualidade


# -----------------------------------------------------------------------------
# Carga (idempotente por competência)
# -----------------------------------------------------------------------------
def carregar(conn: psycopg.Connection, fato: pl.DataFrame, qualidade: pl.DataFrame) -> dict[str, int]:
    """Substitui, numa transação, as competências presentes em `fato`/`qualidade`.

    Apagar e recarregar a competência inteira (em vez de somar) é o que torna a
    carga idempotente: rodar 2× deixa o mesmo resultado. E é o comportamento
    certo para o CAGED, porque arquivos FOR/EXC de meses posteriores mudam
    competências antigas: a competência é sempre recalculada do zero.
    """
    competencias = sorted(set(fato["competencia"].to_list()) | set(qualidade["competencia"].to_list()))
    with conn.transaction():
        apagadas = conn.execute(
            "DELETE FROM fato_emprego_mensal WHERE competencia = ANY(%s)", (competencias,)
        ).rowcount
        conn.execute("DELETE FROM qualidade_emprego_sem_subclasse WHERE competencia = ANY(%s)", (competencias,))
        copiar_dataframe(conn, "fato_emprego_mensal", fato)
        copiar_dataframe(conn, "qualidade_emprego_sem_subclasse", qualidade)
    return {"competencias": len(competencias), "apagadas": apagadas, "fato": fato.height, "qualidade": qualidade.height}


def ler_dimensoes(conn: psycopg.Connection) -> tuple[pl.DataFrame, pl.Series]:
    municipios = pl.DataFrame(
        conn.execute("SELECT cod_ibge6, cod_ibge FROM dim_municipio").fetchall(),
        schema={"cod_ibge6": pl.Int32, "cod_ibge": pl.Int32},
        orient="row",
    )
    subclasses = pl.Series("subclasse", [r[0] for r in conn.execute("SELECT subclasse FROM dim_cnae")])
    return municipios, subclasses
