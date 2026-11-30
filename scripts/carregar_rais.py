"""Fase 1: baixa, limpa e carrega a RAIS do portal RS (dee-5474).

Uso:  uv run python scripts/carregar_rais.py
      uv run python scripts/carregar_rais.py --forcar-download

Pode rodar quantas vezes quiser: os arquivos ficam em cache em data/raw/ e a
carga atualiza as linhas existentes em vez de duplicar.
"""

import argparse
import sys

from emprego_rs.db import aplicar_migracoes, conectar
from emprego_rs.rais import (
    ErroFormatoRais,
    anular_coordenadas_fora_do_rs,
    baixar_arquivos,
    carregar_estoque,
    carregar_municipios,
    juntar_arquivos,
    ler_arquivo_rais,
    secao_do_arquivo,
)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--forcar-download", action="store_true", help="baixa de novo mesmo com cache")
    args = parser.parse_args()

    print("1) Download (21 arquivos, ~780 KB no total)")
    caminhos = baixar_arquivos(forcar=args.forcar_download)

    print("\n2) Leitura e limpeza")
    try:
        arquivos = [ler_arquivo_rais(c.read_bytes(), secao_do_arquivo(c)) for c in caminhos]
        dados = juntar_arquivos(arquivos)
    except ErroFormatoRais as erro:
        print(f"ERRO de formato: {erro}")
        return 1
    dados.municipios, problemas = anular_coordenadas_fora_do_rs(dados.municipios)
    for cod, nome, lat, lon in problemas.rows():
        print(f"  AVISO: {nome} ({cod}) com coordenadas fora do RS ({lat}, {lon}); gravadas como nulas.")
    anos = sorted(dados.estoque["ano"].unique().to_list())
    print(f"  municípios: {dados.municipios.height}")
    print(f"  linhas de estoque: {dados.estoque.height} (anos {anos}, seções {dados.estoque['secao'].n_unique()})")

    print("\n3) Carga no PostgreSQL")
    with conectar(autocommit=True) as conn:
        novas = aplicar_migracoes(conn)
        if novas:
            print(f"  migrações aplicadas agora: {novas}")
        # Só insere municípios novos: nome e sede já vêm do IBGE (Fase 3, atingidos.py).
        print(f"  dim_municipio:     {carregar_municipios(conn, dados.municipios)} municípios novos")
        print(f"  fato_estoque_rais: {carregar_estoque(conn, dados.estoque)} linhas gravadas")

        print("\n4) Conferência: total do RS por ano (view vw_estoque_rais_rs)")
        for ano, vinculos in conn.execute(
            "SELECT ano, vinculos FROM vw_estoque_rais_rs WHERE secao = 'TOTAL' ORDER BY ano"
        ):
            print(f"  {ano}: {vinculos:>12,} vínculos".replace(",", "."))
    return 0


if __name__ == "__main__":
    sys.exit(main())
