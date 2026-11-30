"""RAIS Vínculos do PDET (RS): estoque em 31/12 de 2023 a 2025, série principal.

Uso:
    uv run python scripts/carregar_rais_pdet.py                 # 2023, 2024 e 2025 (~2 GB na 1ª vez)
    uv run python scripts/carregar_rais_pdet.py --anos 2024     # só um ano
    uv run python scripts/carregar_rais_pdet.py --so-carga      # não baixa; usa os Parquet em cache

Os .7z ficam em cache (data/raw/rais_pdet). Cada .COMT (~4 GB) é aberto numa
pasta temporária, lido em modo lazy (pico de ~1,6 GB de memória) e apagado.
A carga substitui os anos presentes, então rodar duas vezes não duplica.
"""

import argparse
import sys
import time

import polars as pl

from emprego_rs.caged import ler_dimensoes
from emprego_rs.db import aplicar_migracoes, conectar
from emprego_rs.download import baixar_arquivo
from emprego_rs.rais_pdet import (
    ANOS,
    ErroRaisPdet,
    agregar,
    caminho_7z,
    caminho_parquet,
    carregar,
    extrair_rs,
    separar_por_dimensoes,
    url_arquivo,
)
from emprego_rs.temporarios import limpar_temporarios


def coletar(anos: list[int]) -> None:
    for sobra in limpar_temporarios():
        print(f"  apagada sobra de execução anterior: {sobra}")
    for ano in anos:
        t = time.perf_counter()
        arquivo = baixar_arquivo(url_arquivo(ano), caminho_7z(ano))
        medicao = extrair_rs(arquivo, caminho_parquet(ano))
        if medicao is None:
            print(f"  {ano}: cache")
        else:
            print(f"  {ano}: extração {medicao.segundos_extracao:.0f}s, leitura {medicao.segundos_leitura:.0f}s"
                  f" (total com download {time.perf_counter() - t:.0f}s)")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--anos", type=int, nargs="+", default=list(ANOS))
    parser.add_argument("--so-carga", action="store_true", help="não baixa; usa só os Parquet em cache")
    args = parser.parse_args()

    if not args.so_carga:
        print("1) Coleta: download + recorte do RS (ativos em 31/12) em Parquet")
        try:
            coletar(args.anos)
        except ErroRaisPdet as erro:
            print(f"ERRO: {erro}")
            return 1

    print("\n2) Agregação por município × subclasse × grupo de vínculo")
    agregado = pl.concat([agregar(pl.read_parquet(caminho_parquet(ano)), ano) for ano in args.anos])
    for ano, vinculos, abandonados in agregado.group_by("ano").agg(
        pl.col("vinculos").sum(), pl.col("vinculos_abandonados").sum()
    ).sort("ano").iter_rows():
        print(f"  {ano}: {vinculos:,} vínculos + {abandonados:,} abandonados".replace(",", "."))

    print("\n3) Carga no PostgreSQL")
    with conectar(autocommit=True) as conn:
        aplicar_migracoes(conn)
        municipios, subclasses = ler_dimensoes(conn)
        try:
            fato, qualidade = separar_por_dimensoes(agregado, municipios, subclasses)
        except ErroRaisPdet as erro:
            print(f"ERRO: {erro}")
            return 1
        print(f"  {carregar(conn, fato, qualidade)}")
        for codigo, anos, vinculos in conn.execute(
            "SELECT subclasse_original, count(DISTINCT ano), sum(vinculos)"
            " FROM qualidade_estoque_rais_sem_subclasse GROUP BY 1 ORDER BY 3 DESC"
        ):
            print(f"  sem subclasse válida: {codigo} ({anos} anos, {vinculos} vínculos)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
