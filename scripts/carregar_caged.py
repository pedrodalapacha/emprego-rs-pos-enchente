"""Fase 2: coleta e carga do Novo CAGED (RS) de jan/2022 até o último mês publicado.

Uso:
    uv run python scripts/carregar_caged.py                    # tudo (baixa ~2,9 GB na 1ª vez)
    uv run python scripts/carregar_caged.py --fim 202412       # até um mês específico
    uv run python scripts/carregar_caged.py --so-carga         # não baixa nada, só recarrega

Pode ser interrompido (Ctrl+C, queda de internet) e rodado de novo: os .7z e
os Parquet do RS já prontos ficam em cache, e um download pela metade
continua de onde parou. A carga no banco substitui as competências, então
rodar duas vezes não duplica.
"""

import argparse
import sys
import time

import polars as pl

from emprego_rs.caged import (
    TIPOS,
    ErroCaged,
    agregar,
    caminho_7z,
    caminho_parquet,
    carregar,
    extrair_rs,
    ler_dimensoes,
    meses_entre,
    separar_por_dimensoes,
    ultimo_mes_publicado,
    url_arquivo,
)
from emprego_rs.db import aplicar_migracoes, conectar
from emprego_rs.download import baixar_arquivo
from emprego_rs.temporarios import limpar_temporarios


def coletar(meses: list[tuple[int, int]]) -> None:
    # Sobras de uma execução morta à força (o finally não chegou a rodar).
    for sobra in limpar_temporarios():
        print(f"  apagada sobra de execução anterior: {sobra}")
    inicio_geral = time.perf_counter()
    for i, (ano, mes) in enumerate(meses, start=1):
        t = time.perf_counter()
        situacao = []
        for tipo in TIPOS:
            parquet = caminho_parquet(ano, mes, tipo)
            if parquet.exists():
                situacao.append(f"{tipo}:cache")
                continue
            arquivo = baixar_arquivo(url_arquivo(ano, mes, tipo), caminho_7z(ano, mes, tipo))
            extrair_rs(arquivo, parquet)
            situacao.append(f"{tipo}:ok")
        print(f"  [{i:>2}/{len(meses)}] {ano}-{mes:02d}  {' '.join(situacao)}  ({time.perf_counter() - t:.0f}s)", flush=True)
    print(f"  coleta concluída em {(time.perf_counter() - inicio_geral) / 60:.1f} min")


def ler_parquets(meses: list[tuple[int, int]]) -> dict[str, pl.DataFrame]:
    return {
        tipo: pl.concat([pl.read_parquet(caminho_parquet(ano, mes, tipo)) for ano, mes in meses])
        for tipo in TIPOS
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--inicio", default="202201")
    parser.add_argument("--fim", default=None, help="AAAAMM (padrão: último mês publicado no FTP)")
    parser.add_argument("--so-carga", action="store_true", help="não baixa; usa só os Parquet em cache")
    args = parser.parse_args()

    fim = args.fim or ultimo_mes_publicado()
    meses = meses_entre(args.inicio, fim)
    print(f"Período: {args.inicio} a {fim} ({len(meses)} meses)")

    if not args.so_carga:
        print("\n1) Coleta: download + recorte do RS em Parquet")
        coletar(meses)

    print("\n2) Agregação (MOV + FOR - EXC)")
    t = time.perf_counter()
    partes = ler_parquets(meses)
    agregado = agregar(partes)
    print(f"  linhas RS: " + ", ".join(f"{k} {v.height:,}" for k, v in partes.items()))
    print(f"  células agregadas: {agregado.height:,} ({time.perf_counter() - t:.1f}s)")

    # Valores negativos são raros e esperados (exclusão repetida em dois arquivos
    # EXC; o MTE também subtrai duas vezes, ver sql/004). Só avisamos: depois da
    # carga eles ficam listados em vw_qualidade_caged_negativos.
    negativos = agregado.filter(
        (pl.col("admissoes") < 0) | (pl.col("desligamentos") < 0) | (pl.col("soma_salario_admissao") < 0)
    )
    if negativos.height:
        print(f"  AVISO: {negativos.height} células com valor líquido negativo (ver vw_qualidade_caged_negativos)")

    print("\n3) Carga no PostgreSQL")
    with conectar(autocommit=True) as conn:
        aplicar_migracoes(conn)
        municipios, subclasses = ler_dimensoes(conn)
        try:
            fato, qualidade = separar_por_dimensoes(agregado, municipios, subclasses)
        except ErroCaged as erro:
            print(f"ERRO: {erro}")
            return 1
        t = time.perf_counter()
        resultado = carregar(conn, fato, qualidade)
        print(f"  {resultado} em {time.perf_counter() - t:.1f}s")
        print("  sem subclasse válida (tabela de qualidade), por código:")
        for codigo, linhas, adm, desl in conn.execute(
            "SELECT subclasse_original, count(*), sum(admissoes), sum(desligamentos)"
            " FROM qualidade_emprego_sem_subclasse GROUP BY 1 ORDER BY 2 DESC"
        ):
            print(f"    {codigo}: {linhas} células, {adm} admissões, {desl} desligamentos")
        ignorado = conn.execute(
            "SELECT count(*), COALESCE(sum(saldo), 0) FROM fato_emprego_mensal WHERE cod_municipio = 4399999"
        ).fetchone()
        print(f"  município 'Ignorado (RS)': {ignorado[0]} células, saldo {ignorado[1]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
