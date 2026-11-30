"""Fase 2 (parte 1): carrega a dim_cnae (IBGE + subclasses antigas do CAGED).

Uso:  uv run python scripts/carregar_cnae.py
Downloads: API do IBGE (~3,6 MB) e layout do CAGED (~290 KB), com cache.
"""

import sys

from emprego_rs.cnae import (
    ARQUIVO_CNAE_IBGE,
    ARQUIVO_LAYOUT_CAGED,
    URL_CNAE_IBGE,
    URL_LAYOUT_CAGED,
    carregar_dim_cnae,
    ler_subclasses_ibge,
    ler_subclasses_layout_caged,
    montar_dim_cnae,
)
from emprego_rs.db import aplicar_migracoes, conectar
from emprego_rs.download import baixar_arquivo


def main() -> int:
    print("1) Download (com cache)")
    baixar_arquivo(URL_CNAE_IBGE, ARQUIVO_CNAE_IBGE)
    baixar_arquivo(URL_LAYOUT_CAGED, ARQUIVO_LAYOUT_CAGED)
    print(f"  {ARQUIVO_CNAE_IBGE.name}: {ARQUIVO_CNAE_IBGE.stat().st_size / 1e6:.1f} MB")
    print(f"  {ARQUIVO_LAYOUT_CAGED.name}: {ARQUIVO_LAYOUT_CAGED.stat().st_size / 1e3:.0f} KB")

    print("\n2) Montagem da dimensão")
    ibge = ler_subclasses_ibge(ARQUIVO_CNAE_IBGE.read_bytes())
    layout = ler_subclasses_layout_caged(ARQUIVO_LAYOUT_CAGED)
    dim, fora = montar_dim_cnae(ibge, layout)
    print(f"  IBGE (vigentes): {ibge.height}")
    for origem, n in dim.filter(~dim["vigente"]).group_by("origem").len().sort("origem").iter_rows():
        print(f"  extintas, origem {origem} (vigente = false): {n}")
    print(f"  deixadas FORA da dimensão: {fora.rows()}")

    print("\n3) Carga")
    with conectar(autocommit=True) as conn:
        novas = aplicar_migracoes(conn)
        if novas:
            print(f"  migrações aplicadas agora: {novas}")
        print(f"  dim_cnae: {carregar_dim_cnae(conn, dim)} linhas gravadas")
        print("\n4) Subclasses por seção")
        for secao, total, antigas in conn.execute(
            "SELECT secao, count(*), count(*) FILTER (WHERE NOT vigente) FROM dim_cnae GROUP BY secao ORDER BY secao"
        ):
            print(f"  {secao}: {total:>4}" + (f"  ({antigas} antigas)" if antigas else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
