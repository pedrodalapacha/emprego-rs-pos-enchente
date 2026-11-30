"""Fase 4: estima as páginas 3 (setores) e 4 (atingidos × sem exposição direta) e grava relatorio.res_*.

Uso:
    uv run python scripts/estimar_efeitos.py                   # tudo, bootstrap com 999 repetições
    uv run python scripts/estimar_efeitos.py --repeticoes 199  # mais rápido, para testar

Atualiza antes a materialized view do estoque (caso CAGED/RAIS tenham sido
recarregados). Grava tudo numa transação: ou o relatório inteiro muda, ou nada.
"""

import argparse
import sys
import time

import polars as pl

from emprego_rs.db import aplicar_migracoes, conectar, copiar_dataframe
from emprego_rs.estimacao import (
    ESPECIFICACOES,
    LIMITE_AMOSTRA_PEQUENA,
    REFERENCIA,
    dessazonalizar,
    diferenca_em_diferencas,
    estoque_ajustado_rais,
    estudo_de_evento,
    fatores_sazonais,
    gap_sazonal,
    indexar,
    montar_painel,
    placebo,
    recuperacao,
    tendencia_pre,
)

# Ordem de limpeza: tabelas que apontam para res_especificacoes primeiro.
TABELAS = ["res_estudo_evento", "res_did", "res_pretendencia", "res_placebo", "res_placebo_evento",
           "res_especificacoes", "res_setor_mensal", "res_setor_recuperacao"]
ESPECS_PLACEBO = ("principal", "sem_enchente_set2023")


def ler(conn, consulta: str, schema: dict) -> pl.DataFrame:
    return pl.DataFrame(conn.execute(consulta).fetchall(), schema=schema, orient="row")


def pagina4(estoque_a, rais, municipios, repeticoes):
    """estoque_a: (cod_ibge, competencia, estoque, saldo)."""
    # Perfil sazonal de cada município, só com o pré, a partir do estoque A (no pré,
    # A e B só diferem de jan a abr/2024, por uma fração pequena da correção de 2024).
    fatores = fatores_sazonais(estoque_a)
    bruto_a = indexar(estoque_a)
    indices = {
        ("A", True): dessazonalizar(bruto_a, fatores),
        ("A", False): bruto_a,
        ("B", True): dessazonalizar(indexar(estoque_ajustado_rais(estoque_a.drop("saldo"), rais)), fatores),
    }
    especs, eventos, dids, pres = [], [], [], []
    for e in ESPECIFICACOES:
        t = time.perf_counter()
        painel = montar_painel(indices[(e.estoque, e.dessazonalizar)], municipios, e)
        evento, testes = estudo_de_evento(painel, repeticoes, bootstrap_municipios=repeticoes)
        did = diferenca_em_diferencas(painel, repeticoes, bootstrap_municipios=repeticoes)
        tendencia = tendencia_pre(painel, repeticoes)
        marca = pl.lit(e.nome).alias("especificacao")
        eventos.append(evento.with_columns(marca))
        dids.append(did.with_columns(marca))
        pres.append(tendencia.join(testes, on="grupo").with_columns(marca))
        especs.append({"especificacao": e.nome, "ordem": e.ordem, "descricao": e.descricao,
                       "variavel_grupo": e.variavel_grupo, "controle": e.controle, "amostra": e.amostra,
                       "ponderacao": e.ponderar, "estoque": e.estoque, "dessazonalizado": e.dessazonalizar,
                       "lado_a_lado": e.lado_a_lado or e.nome == "principal",
                       "n_municipios": painel.n_municipios})
        print(f"  {e.nome:<24} {painel.n_municipios:>3} municípios  ({time.perf_counter() - t:.0f}s)", flush=True)
    return pl.DataFrame(especs), pl.concat(eventos, how="vertical_relaxed"), \
        pl.concat(dids, how="vertical_relaxed"), pl.concat(pres, how="vertical_relaxed")


def placebos(estoque_a, municipios, repeticoes):
    resumos, eventos = [], []
    for nome in ESPECS_PLACEBO:
        t = time.perf_counter()
        espec = next(e for e in ESPECIFICACOES if e.nome == nome)
        evento, testes, did = placebo(estoque_a, municipios, espec, repeticoes, repeticoes)
        marca = pl.lit(nome).alias("especificacao")
        resumos.append(did.join(testes, on="grupo").with_columns(marca))
        eventos.append(evento.with_columns(marca))
        print(f"  placebo {nome:<22} ({time.perf_counter() - t:.0f}s)", flush=True)
    return pl.concat(resumos, how="vertical_relaxed"), pl.concat(eventos, how="vertical_relaxed")


def pagina3(setor: pl.DataFrame, secoes: pl.DataFrame):
    """setor: (especificacao, grupo_exposicao, secao, competencia, estoque, saldo)."""
    mensal, resumo = [], []
    for (espec, grupo, secao), serie in setor.group_by(["especificacao", "grupo_exposicao", "secao"]):
        gap = gap_sazonal(serie.select("competencia", "estoque", "saldo"))
        r = recuperacao(gap)
        estoque_ref = float(serie.filter(pl.col("competencia") == REFERENCIA)["estoque"].item())
        chave = {"especificacao": espec, "grupo_exposicao": grupo, "secao": secao}
        mensal.append(gap.rename({"estoque": "estoque_clt"}).with_columns(pl.lit(v).alias(k) for k, v in chave.items()))
        resumo.append({**chave, "estoque_abr24": estoque_ref,
                       "amostra_pequena": estoque_ref < LIMITE_AMOSTRA_PEQUENA, **r,
                       "empregos_perdidos_no_minimo": (r["queda_max_pts"] / 100 * estoque_ref
                                                       if r["queda_max_pts"] is not None else None)})
    # infer_schema_length=None: colunas que são nulas nas primeiras linhas (ex.: seções sem queda)
    # não podem virar tipo "nulo" por engano.
    resumo_df = pl.DataFrame(resumo, infer_schema_length=None).join(secoes, on="secao").select(
        "especificacao", "grupo_exposicao", "secao", "desc_secao", "estoque_abr24", "amostra_pequena", "sem_queda",
        "queda_max_pts", "mes_do_minimo", "mes_inicio_queda", "meses_ate_recuperar", "recuperado",
        "empregos_perdidos_no_minimo")
    mensal_df = pl.concat(mensal, how="vertical_relaxed").select(
        "especificacao", "grupo_exposicao", "secao", "competencia", "estoque_clt", "indice", "indice_esperado", "gap_sazonal")
    return mensal_df, resumo_df


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--repeticoes", type=int, default=999)
    args = parser.parse_args()

    inicio_total = time.perf_counter()
    with conectar(autocommit=True) as conn:
        aplicar_migracoes(conn)
        print("1) Atualizando o estoque reconstruído (materialized view)")
        conn.execute("REFRESH MATERIALIZED VIEW relatorio.mv_estoque_clt_mensal")
        estoque_a = ler(conn, "SELECT cod_municipio, competencia, sum(estoque_clt)::float8, sum(saldo)::float8"
                              " FROM relatorio.mv_estoque_clt_mensal GROUP BY 1, 2",
                        {"cod_ibge": pl.Int64, "competencia": pl.Date, "estoque": pl.Float64, "saldo": pl.Float64})
        rais = ler(conn, """SELECT f.cod_municipio, f.ano::int, sum(f.vinculos)::float8 FROM fato_estoque_rais_pdet f
                            JOIN dim_grupo_vinculo g ON g.grupo = f.grupo_vinculo AND g.tipo_clt GROUP BY 1, 2""",
                   {"cod_ibge": pl.Int64, "ano": pl.Int32, "estoque_rais": pl.Float64})
        municipios = ler(conn, """SELECT cod_ibge, grupo_exposicao, grupo_exposicao_corte5, pct_vinc_mancha::float8,
                                         pct_pop_mancha::float8, decreto_estadual, calamidade_set2023
                                  FROM dim_municipio WHERE NOT ignorado""",
                         {"cod_ibge": pl.Int64, "grupo_exposicao": pl.String, "grupo_exposicao_corte5": pl.String,
                          "pct_vinc_mancha": pl.Float64, "pct_pop_mancha": pl.Float64,
                          "decreto_estadual": pl.String, "calamidade_set2023": pl.Boolean})
        setor_base = ler(conn, """SELECT e.competencia, e.secao::text, m.grupo_exposicao, m.calamidade_set2023,
                                         sum(e.estoque_clt)::float8, sum(e.saldo)::float8
                                  FROM relatorio.mv_estoque_clt_mensal e
                                  JOIN dim_municipio m ON m.cod_ibge = e.cod_municipio
                                  GROUP BY 1, 2, 3, 4""",
                         {"competencia": pl.Date, "secao": pl.String, "grupo_exposicao": pl.String,
                          "calamidade_set2023": pl.Boolean, "estoque": pl.Float64, "saldo": pl.Float64})
        secoes = ler(conn, "SELECT DISTINCT secao::text, desc_secao FROM dim_cnae",
                     {"secao": pl.String, "desc_secao": pl.String})

    print(f"\n2) Página 4: {len(ESPECIFICACOES)} especificações; bootstrap WCR e por município, "
          f"{args.repeticoes} repetições cada")
    especs, eventos, dids, pres = pagina4(estoque_a, rais, municipios, args.repeticoes)
    print("\n   Placebo fora da amostra (enchente falsa em mai/2023)")
    placebo_resumo, placebo_evento = placebos(estoque_a, municipios, args.repeticoes)

    print("\n3) Página 3: gap sazonal e recuperação por seção")
    partes = []
    # sem_enchente_set2023: tira os 20 municípios da série E do perfil sazonal (decisão de 30/11/2026).
    for espec, filtro in (("principal", pl.lit(True)), ("sem_enchente_set2023", ~pl.col("calamidade_set2023"))):
        base = setor_base.filter(filtro)
        por_grupo = base.group_by("competencia", "secao", "grupo_exposicao").agg(pl.col("estoque", "saldo").sum())
        todos = base.group_by("competencia", "secao").agg(pl.col("estoque", "saldo").sum()).with_columns(
            pl.lit("todos").alias("grupo_exposicao"))
        partes.append(pl.concat([por_grupo, todos.select(por_grupo.columns)])
                      .with_columns(pl.lit(espec).alias("especificacao")))
    setor_mensal, setor_resumo = pagina3(pl.concat(partes), secoes)

    print("\n4) Gravando relatorio.res_* (uma transação)")
    with conectar() as conn, conn.transaction():
        for tabela in TABELAS:
            conn.execute(f"DELETE FROM relatorio.{tabela}")
        copiar_dataframe(conn, "relatorio.res_especificacoes", especs)
        for tabela, df in (("res_estudo_evento", eventos), ("res_did", dids), ("res_pretendencia", pres),
                           ("res_placebo", placebo_resumo), ("res_placebo_evento", placebo_evento),
                           ("res_setor_mensal", setor_mensal), ("res_setor_recuperacao", setor_resumo)):
            colunas = [r[0] for r in conn.execute(
                "SELECT column_name FROM information_schema.columns WHERE table_schema = 'relatorio'"
                " AND table_name = %s ORDER BY ordinal_position", (tabela,))]
            copiar_dataframe(conn, f"relatorio.{tabela}", df.select(colunas))
            print(f"  {tabela}: {df.height} linhas")
        segundos = time.perf_counter() - inicio_total
        conn.execute("INSERT INTO relatorio.res_execucao (repeticoes_bootstrap, segundos, observacao) VALUES (%s, %s, %s)",
                     (args.repeticoes, segundos,
                      f"{len(ESPECIFICACOES)} especificações + placebo; dados até {estoque_a['competencia'].max()}"))
    print(f"\nTempo total: {segundos:.0f}s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
