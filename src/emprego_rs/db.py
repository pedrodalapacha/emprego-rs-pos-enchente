"""Conexão com o PostgreSQL e aplicação dos arquivos sql/NNN_*.sql."""

from __future__ import annotations

import re
from pathlib import Path

import polars as pl
import psycopg

from emprego_rs import PASTA_SQL
from emprego_rs.config import ConfigBanco, carregar_config

# Nome válido: três dígitos, sublinhado, letras minúsculas/números/sublinhados.
# Ex.: 001_schema.sql, 002_ajuste_rais.sql
PADRAO_MIGRACAO = re.compile(r"^(\d{3})_[a-z0-9_]+\.sql$")

SQL_TABELA_CONTROLE = """
CREATE TABLE IF NOT EXISTS schema_migrations (
    arquivo     text PRIMARY KEY,
    aplicado_em timestamptz NOT NULL DEFAULT now()
)
"""


def conectar(config: ConfigBanco | None = None, **opcoes) -> psycopg.Connection:
    """Abre uma conexão. Use com `with conectar() as conn:` para fechar sozinha."""
    config = config or carregar_config()
    return psycopg.connect(**config.parametros_conexao(), connect_timeout=5, **opcoes)


def listar_migracoes(pasta: Path = PASTA_SQL) -> list[Path]:
    """Lista os arquivos .sql da pasta em ordem numérica.

    Para com erro se algum .sql tiver nome fora do padrão ou se dois arquivos
    tiverem o mesmo número: melhor falhar cedo do que aplicar na ordem errada.
    """
    arquivos = sorted(pasta.glob("*.sql"))
    vistos: dict[str, str] = {}
    for arquivo in arquivos:
        casamento = PADRAO_MIGRACAO.match(arquivo.name)
        if casamento is None:
            raise ValueError(
                f"Nome de arquivo SQL fora do padrão NNN_descricao.sql: {arquivo.name}"
            )
        numero = casamento.group(1)
        if numero in vistos:
            raise ValueError(
                f"Número {numero} repetido: {vistos[numero]} e {arquivo.name}"
            )
        vistos[numero] = arquivo.name
    return sorted(arquivos, key=lambda a: a.name)


def criar_temporaria(conn: psycopg.Connection, nome: str, molde: str, colunas: list[str]) -> None:
    """Cria (ou recria) uma tabela temporária com as colunas e tipos de `molde`.

    Nomes de tabela/coluna vêm sempre do nosso código, nunca de dado externo.
    """
    conn.execute(f"DROP TABLE IF EXISTS {nome}")
    conn.execute(f"CREATE TEMP TABLE {nome} AS SELECT {', '.join(colunas)} FROM {molde} WITH NO DATA")


def copiar_dataframe(
    conn: psycopg.Connection, tabela: str, df: pl.DataFrame, linhas_por_bloco: int = 200_000
) -> int:
    """Envia o DataFrame para `tabela` com COPY, em blocos de CSV gerados pelo Polars.

    Em vez de mandar linha a linha (lento em Python), o Polars converte cada
    bloco inteiro para texto CSV de uma vez (código em Rust, muito rápido) e o
    psycopg despeja esse texto no COPY. Nulos viram campo vazio, que o COPY
    em formato CSV entende como NULL.
    """
    colunas = ", ".join(df.columns)
    with conn.cursor().copy(f"COPY {tabela} ({colunas}) FROM STDIN (FORMAT csv)") as copia:
        for inicio in range(0, df.height, linhas_por_bloco):
            bloco = df.slice(inicio, linhas_por_bloco)
            copia.write(bloco.write_csv(include_header=False).encode("utf-8"))
    return df.height


def aplicar_migracoes(conn: psycopg.Connection, pasta: Path = PASTA_SQL) -> list[str]:
    """Aplica, em ordem, os arquivos que ainda não foram aplicados.

    Cada arquivo roda dentro de uma transação: se der erro no meio, nada
    daquele arquivo fica pela metade no banco. Retorna os nomes aplicados
    agora (lista vazia = estava tudo em dia).
    """
    pendentes_ordenados = listar_migracoes(pasta)

    with conn.transaction():
        conn.execute(SQL_TABELA_CONTROLE)
        ja_aplicados = {
            linha[0] for linha in conn.execute("SELECT arquivo FROM schema_migrations")
        }

    aplicados_agora: list[str] = []
    for arquivo in pendentes_ordenados:
        if arquivo.name in ja_aplicados:
            continue
        conteudo = arquivo.read_text(encoding="utf-8")
        with conn.transaction():
            conn.execute(conteudo)
            conn.execute(
                "INSERT INTO schema_migrations (arquivo) VALUES (%s)", (arquivo.name,)
            )
        aplicados_agora.append(arquivo.name)
    return aplicados_agora
