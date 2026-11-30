"""Fase 2: compara o CAGED carregado (RS) com a série oficial "com ajustes" do MTE.

Uso:  uv run python scripts/validar_caged.py
Download: planilha oficial de setembro de 2026 (~45 MB), com cache.
Saída: tabela mês a mês na tela e em data/interim/validacao_caged_rs.csv
"""

import sys

import polars as pl

from emprego_rs import PASTA_DADOS
from emprego_rs.db import aplicar_migracoes, conectar, copiar_dataframe
from emprego_rs.download import baixar_arquivo
from emprego_rs.validacao import ARQUIVO_TABELAS_OFICIAIS, URL_TABELAS_OFICIAIS, comparar, ler_planilha_oficial


def main() -> int:
    baixar_arquivo(URL_TABELAS_OFICIAIS, ARQUIVO_TABELAS_OFICIAIS)
    oficial = ler_planilha_oficial(ARQUIVO_TABELAS_OFICIAIS)

    with conectar() as conn:
        nosso = pl.DataFrame(
            conn.execute(
                "SELECT competencia, admissoes::bigint, desligamentos::bigint, saldo::bigint"
                " FROM vw_emprego_rs_mensal ORDER BY competencia"
            ).fetchall(),
            schema=["competencia", "admissoes", "desligamentos", "saldo"],
            orient="row",
        )
    inicio, fim = nosso["competencia"].min(), nosso["competencia"].max()
    resultado = comparar(nosso, oficial.filter(pl.col("competencia").is_between(inicio, fim)))

    print(f"RS: nosso (microdados MOV+FOR-EXC) x oficial (Tabela 7.1, com ajustes), {inicio:%m/%Y} a {fim:%m/%Y}\n")
    print(f"{'mês':<8}{'saldo nosso':>12}{'oficial':>10}{'dif':>7} | {'dif adm':>8}{'dif desl':>9}")
    for r in resultado.iter_rows(named=True):
        print(
            f"{r['competencia']:%m/%Y} {r['saldo']:>11,}{r['saldo_oficial']:>10,}{r['dif_saldo']:>7,} |"
            f" {r['dif_admissoes']:>8,}{r['dif_desligamentos']:>9,}".replace(",", ".")
        )
    meses_iguais = resultado.filter(pl.col("dif_saldo") == 0).height
    print(f"\nmeses com saldo idêntico: {meses_iguais} de {resultado.height}")
    for campo in ("admissoes", "desligamentos", "saldo"):
        dif = resultado[f"dif_{campo}"].abs()
        print(f"{campo:<14} maior |dif| = {dif.max():,}  |  soma |dif| = {dif.sum():,}  |"
              f"  dif relativa máx = {(dif / resultado[f'{campo}_oficial'].abs()).max() * 100:.3f}%".replace(",", "."))

    saida = PASTA_DADOS / "interim" / "validacao_caged_rs.csv"
    resultado.write_csv(saida)
    print(f"\ntabela completa: {saida}")

    # Página 6 do relatório: a mesma tabela no banco (relatorio.tb_validacao_caged, migração 011).
    with conectar() as conn, conn.transaction():
        aplicar_migracoes(conn)
        conn.execute("DELETE FROM relatorio.tb_validacao_caged")
        copiar_dataframe(conn, "relatorio.tb_validacao_caged", resultado.select(
            "competencia", "admissoes", "desligamentos", "saldo", "admissoes_oficial", "desligamentos_oficial",
            "saldo_oficial", "dif_admissoes", "dif_desligamentos", "dif_saldo"))
    print("gravada também em relatorio.tb_validacao_caged")
    return 0


if __name__ == "__main__":
    sys.exit(main())
