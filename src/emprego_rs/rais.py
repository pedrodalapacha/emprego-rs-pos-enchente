"""RAIS agregada do portal de dados abertos do RS (conjunto dee-5474).

Formato verificado em 27/11/2026 (arquivo dee-5603.csv):
- codificação ISO-8859-1 (Latin-1), linhas terminadas em CRLF;
- a 1ª linha é lixo (um caractere solto), o cabeçalho vem na 2ª;
- colunas: "Município", "ibge", "latitude", "longitude" e uma coluna por ano,
  com nome do tipo ".../CNAE 2.0 Seção/03.Indústria de Transformação 2022 (-)";
- números com ponto de milhar ("1.373") e coordenadas com vírgula decimal.

Fluxo: baixar_arquivos() -> ler_arquivo_rais() (para cada CSV) ->
juntar_arquivos() -> carregar_municipios() + carregar_estoque().
"""

from __future__ import annotations

import io
import re
import urllib.request
from dataclasses import dataclass
from pathlib import Path

import polars as pl
import psycopg

from emprego_rs import PASTA_DADOS

URL_BASE = "https://data.rs.gov.br/download/dee-{numero}.csv"
# Os 21 arquivos vão de dee-5601 (seção 01 = A) até dee-5621 (seção 21 = U).
NUMEROS_ARQUIVOS = range(5601, 5622)
PASTA_RAIS = PASTA_DADOS / "raw" / "rais_portal_rs"
AGENTE = "emprego-rs-portfolio/0.1"

COLUNAS_FIXAS = {"Município": "nome", "ibge": "cod_ibge", "latitude": "latitude", "longitude": "longitude"}
# Ex.: ".../CNAE 2.0 Seção/03.Indústria de Transformação 2022 (-)" -> seção 03, ano 2022
PADRAO_COLUNA_ANO = re.compile(r"CNAE 2\.0 Seção/(\d{2})\..* (\d{4}) \(-\)$")
# Número no formato brasileiro, só inteiros: "13", "1.373", "1.234.567"
PADRAO_INTEIRO_BR = r"^\d{1,3}(\.\d{3})*$"


class ErroFormatoRais(ValueError):
    """O arquivo não tem o formato esperado (o portal pode ter mudado o layout)."""


# -----------------------------------------------------------------------------
# Funções pequenas (fáceis de testar)
# -----------------------------------------------------------------------------
def secao_do_numero(numero: int) -> str:
    """Seção CNAE a partir do número de ordem: 1 -> 'A', 3 -> 'C', 21 -> 'U'."""
    if not 1 <= numero <= 21:
        raise ValueError(f"Número de seção fora de 1..21: {numero}")
    return chr(ord("A") + numero - 1)


def secao_do_arquivo(caminho: Path) -> str:
    """dee-5603.csv -> 'C' (pelo número do arquivo)."""
    casamento = re.fullmatch(r"dee-(\d{4})\.csv", caminho.name)
    if casamento is None:
        raise ErroFormatoRais(f"Nome de arquivo inesperado: {caminho.name}")
    return secao_do_numero(int(casamento.group(1)) - 5600)


def interpretar_coluna_ano(nome_coluna: str) -> tuple[str, int]:
    """Nome da coluna de ano -> (seção, ano). Ex.: '.../03.Indústria... 2022 (-)' -> ('C', 2022)."""
    casamento = PADRAO_COLUNA_ANO.search(nome_coluna)
    if casamento is None:
        raise ErroFormatoRais(f"Coluna de ano em formato inesperado: {nome_coluna!r}")
    return secao_do_numero(int(casamento.group(1))), int(casamento.group(2))


def decodificar_csv(conteudo: bytes) -> str:
    """Bytes do CSV -> texto a partir da linha de cabeçalho (descarta o lixo antes dela)."""
    texto = conteudo.decode("latin-1")
    posicao = texto.find('"Município"')
    if posicao == -1:
        raise ErroFormatoRais('Cabeçalho com "Município" não encontrado.')
    return texto[posicao:]


def inteiro_br(coluna: str) -> pl.Expr:
    """'1.373' -> 1373. Valores fora do padrão viram erro (strict) em vez de nulo."""
    return pl.col(coluna).str.replace_all(".", "", literal=True).cast(pl.Int64, strict=True)


def decimal_br(coluna: str) -> pl.Expr:
    """'-31,864015000000' -> -31.864015"""
    return pl.col(coluna).str.replace(",", ".", literal=True).cast(pl.Float64, strict=True)


# -----------------------------------------------------------------------------
# Download (com cache)
# -----------------------------------------------------------------------------
def baixar_arquivos(pasta: Path = PASTA_RAIS, forcar: bool = False) -> list[Path]:
    """Baixa os 21 CSVs. Arquivos já baixados são pulados (cache).

    Cada download é gravado primeiro como .part e só depois renomeado: se a
    internet cair no meio, o arquivo incompleto não é confundido com um bom.
    """
    pasta.mkdir(parents=True, exist_ok=True)
    caminhos = []
    for numero in NUMEROS_ARQUIVOS:
        destino = pasta / f"dee-{numero}.csv"
        caminhos.append(destino)
        if destino.exists() and destino.stat().st_size > 0 and not forcar:
            print(f"  [cache]  {destino.name}")
            continue
        pedido = urllib.request.Request(URL_BASE.format(numero=numero), headers={"User-Agent": AGENTE})
        temporario = destino.with_suffix(".csv.part")
        with urllib.request.urlopen(pedido, timeout=60) as resposta:
            temporario.write_bytes(resposta.read())
        temporario.replace(destino)
        print(f"  [baixado] {destino.name} ({destino.stat().st_size / 1024:.0f} KB)")
    return caminhos


# -----------------------------------------------------------------------------
# Leitura e limpeza
# -----------------------------------------------------------------------------
@dataclass
class ArquivoRais:
    municipios: pl.DataFrame  # cod_ibge, nome, latitude, longitude
    estoque: pl.DataFrame     # ano, cod_municipio, secao, vinculos


def ler_arquivo_rais(conteudo: bytes, secao_esperada: str) -> ArquivoRais:
    """Lê um CSV do dee-5474 e devolve municípios + estoque em formato longo."""
    texto = decodificar_csv(conteudo)
    # infer_schema=False: tudo vem como texto; nós convertemos de propósito,
    # para pegar erro em vez de deixar o Polars "adivinhar" errado.
    bruto = pl.read_csv(io.StringIO(texto), infer_schema=False)

    faltando = set(COLUNAS_FIXAS) - set(bruto.columns)
    if faltando:
        raise ErroFormatoRais(f"Colunas ausentes: {sorted(faltando)}")

    colunas_ano = [c for c in bruto.columns if c not in COLUNAS_FIXAS]
    if not colunas_ano:
        raise ErroFormatoRais("Nenhuma coluna de ano encontrada.")
    anos = {}
    for coluna in colunas_ano:
        secao, ano = interpretar_coluna_ano(coluna)
        if secao != secao_esperada:
            raise ErroFormatoRais(
                f"O cabeçalho diz seção {secao}, mas o arquivo deveria ser da seção {secao_esperada}."
            )
        anos[coluna] = str(ano)

    tabela = bruto.rename(COLUNAS_FIXAS | anos)

    # Confere números ANTES de converter, para dar uma mensagem clara.
    for ano in anos.values():
        ruins = tabela.filter(~pl.col(ano).fill_null("").str.contains(PADRAO_INTEIRO_BR))
        if ruins.height:
            exemplos = ruins.select("nome", ano).head(3).rows()
            raise ErroFormatoRais(f"Valores não numéricos no ano {ano}: {exemplos}")

    tabela = tabela.with_columns(
        pl.col("cod_ibge").cast(pl.Int32, strict=True),
        decimal_br("latitude"),
        decimal_br("longitude"),
    )

    municipios = tabela.select("cod_ibge", "nome", "latitude", "longitude")
    if municipios["cod_ibge"].is_duplicated().any():
        raise ErroFormatoRais("Há municípios repetidos no arquivo.")

    estoque = (
        tabela.unpivot(index="cod_ibge", on=list(anos.values()), variable_name="ano", value_name="vinculos")
        .with_columns(
            pl.col("ano").cast(pl.Int16),
            inteiro_br("vinculos").cast(pl.Int32),
            pl.lit(secao_esperada).alias("secao"),
        )
        .rename({"cod_ibge": "cod_municipio"})
        .select("ano", "cod_municipio", "secao", "vinculos")
        .sort("ano", "cod_municipio")
    )
    return ArquivoRais(municipios=municipios, estoque=estoque)


def juntar_arquivos(arquivos: list[ArquivoRais]) -> ArquivoRais:
    """Empilha os 21 arquivos e confere se os municípios são os mesmos em todos."""
    municipios = pl.concat([a.municipios for a in arquivos]).unique().sort("cod_ibge")
    conflitos = municipios.filter(pl.col("cod_ibge").is_duplicated())
    if conflitos.height:
        raise ErroFormatoRais(
            f"O mesmo código aparece com nome/coordenadas diferentes entre arquivos: {conflitos.head(4).rows()}"
        )
    estoque = pl.concat([a.estoque for a in arquivos]).sort("ano", "secao", "cod_municipio")
    return ArquivoRais(municipios=municipios, estoque=estoque)


# Mesmos limites do CHECK em sql/002_rais_definitiva.sql.
LIMITES_LATITUDE_RS = (-34.0, -27.0)
LIMITES_LONGITUDE_RS = (-58.0, -49.0)


def anular_coordenadas_fora_do_rs(municipios: pl.DataFrame) -> tuple[pl.DataFrame, pl.DataFrame]:
    """Coordenadas fora do RS viram nulas (não tentamos "consertar" adivinhando).

    Caso real: no dee-5474, Pinto Bandeira (4314548) vem com latitude -54,45 e
    longitude -29,10. Trocar as duas também não daria certo (o ponto cairia a
    ~300 km do município). O valor correto vem da lista do IBGE na Fase 3.
    Retorna (municípios corrigidos, linhas que tinham problema).
    """
    dentro = pl.col("latitude").is_between(*LIMITES_LATITUDE_RS) & pl.col("longitude").is_between(
        *LIMITES_LONGITUDE_RS
    )
    problemas = municipios.filter(~dentro)
    corrigidos = municipios.with_columns(
        pl.when(dentro).then(pl.col("latitude")).alias("latitude"),
        pl.when(dentro).then(pl.col("longitude")).alias("longitude"),
    )
    return corrigidos, problemas


# -----------------------------------------------------------------------------
# Carga no PostgreSQL com COPY (idempotente)
# -----------------------------------------------------------------------------
def _copiar_para_temporaria(conn: psycopg.Connection, tabela_temp: str, molde: str, df: pl.DataFrame) -> None:
    """Cria uma tabela temporária com as colunas do molde e despeja o DataFrame com COPY.

    Os nomes de tabela/coluna vêm do nosso código (nunca de dado externo).
    """
    colunas = ", ".join(df.columns)
    conn.execute(f"DROP TABLE IF EXISTS {tabela_temp}")
    conn.execute(f"CREATE TEMP TABLE {tabela_temp} AS SELECT {colunas} FROM {molde} WITH NO DATA")
    with conn.cursor().copy(f"COPY {tabela_temp} ({colunas}) FROM STDIN") as copia:
        for linha in df.iter_rows():
            copia.write_row(linha)


def carregar_municipios(conn: psycopg.Connection, municipios: pl.DataFrame) -> int:
    """Insere ou atualiza nome/coordenadas. Não mexe em grupo, intensidade etc."""
    with conn.transaction():
        _copiar_para_temporaria(conn, "tmp_municipio", "dim_municipio", municipios)
        cursor = conn.execute(
            """
            INSERT INTO dim_municipio (cod_ibge, nome, latitude, longitude)
            SELECT cod_ibge, nome, latitude, longitude FROM tmp_municipio
            ON CONFLICT (cod_ibge) DO UPDATE
               SET nome = EXCLUDED.nome,
                   latitude = EXCLUDED.latitude,
                   longitude = EXCLUDED.longitude
            """
        )
        return cursor.rowcount


def carregar_estoque(conn: psycopg.Connection, estoque: pl.DataFrame) -> int:
    """Insere ou atualiza os vínculos. Rodar 2× dá o mesmo resultado (idempotente)."""
    with conn.transaction():
        _copiar_para_temporaria(conn, "tmp_estoque_rais", "fato_estoque_rais", estoque)
        cursor = conn.execute(
            """
            INSERT INTO fato_estoque_rais (ano, cod_municipio, secao, vinculos)
            SELECT ano, cod_municipio, secao, vinculos FROM tmp_estoque_rais
            ON CONFLICT (ano, cod_municipio, secao) DO UPDATE
               SET vinculos = EXCLUDED.vinculos
            """
        )
        return cursor.rowcount
