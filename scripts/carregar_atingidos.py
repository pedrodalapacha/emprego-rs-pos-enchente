"""Fase 3: nomes/sedes/regiões (IBGE) e exposição à enchente de 2024 na dim_municipio.

Uso:  uv run python scripts/carregar_atingidos.py

Baixa (com cache, ~15 MB no total) as 5 fontes descritas em atingidos.py,
valida cada uma (contagens, numeração das listas, nomes casados com os códigos
do IBGE) e atualiza os 497 municípios. Rodar duas vezes dá o mesmo resultado.
"""

import sys

import polars as pl

from emprego_rs.atingidos import ErroAtingidos, carregar, coletar, montar
from emprego_rs.db import aplicar_migracoes, conectar


def main() -> int:
    print("1) Fontes (download com cache)")
    arquivos = coletar()
    for nome, caminho in arquivos.items():
        print(f"  {nome:<17} {caminho.stat().st_size / 1e6:6.1f} MB  {caminho.name}")

    print("\n2) Leitura e validação")
    try:
        municipios = montar(arquivos)
    except ErroAtingidos as erro:
        print(f"ERRO: {erro}")
        return 1
    print(f"  municípios: {municipios.height}")
    print("  decreto 57.626:", dict(municipios.group_by("decreto_estadual").len().sort("decreto_estadual").iter_rows()))
    print(f"  calamidade em set/2023 (decreto 57.197): {municipios['calamidade_set2023'].sum()}")
    print(f"  com população na mancha: {municipios.filter(pl.col('pop_mancha') > 0).height}")

    print("\n3) Carga no PostgreSQL")
    with conectar(autocommit=True) as conn:
        novas = aplicar_migracoes(conn)
        if novas:
            print(f"  migrações aplicadas agora: {novas}")
        antes = dict(conn.execute("SELECT cod_ibge, nome FROM dim_municipio").fetchall())
        try:
            print(f"  municípios atualizados: {carregar(conn, municipios)}")
        except ErroAtingidos as erro:
            print(f"ERRO: {erro}")
            return 1
        depois = dict(conn.execute("SELECT cod_ibge, nome FROM dim_municipio").fetchall())
        for cod in sorted(c for c in antes if antes[c] != depois[c]):
            print(f"  nome corrigido: {antes[cod]} -> {depois[cod]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
