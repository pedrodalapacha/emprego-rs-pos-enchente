"""Fase 6: mede as consultas mais pesadas do relatório sem e com os índices da migração 016.

Uso:
    uv run python scripts/medir_desempenho.py            # mede e grava em docs/desempenho/ (~5 min)
    uv run python scripts/medir_desempenho.py comparar   # só mostra de novo a tabela da última medição

Como mede: EXPLAIN (ANALYZE, BUFFERS) em 4 rodadas. Em cada rodada, a consulta
roda 5 vezes sem os índices e 5 vezes com eles, e a 1ª de cada 5 é descartada
(cache frio). O tempo é a mediana das 16 execuções restantes. "Sem os índices"
é um DROP INDEX dentro de uma transação desfeita no fim: nada muda no banco.
Alternar sem/com faz a oscilação da máquina (outros programas abertos) pesar
igual nos dois lados. Antes de tudo, VACUUM ANALYZE nas tabelas.

Atenção: durante a medição, o DROP INDEX bloqueia as tabelas por alguns
segundos. Não rode junto com uma carga ou com a atualização do Power BI.

Arquivos gravados em antes/ (sem índices) e depois/ (com índices):
  NN_nome.txt       plano da execução mais próxima da mediana
  resumo.json       tempos de todas as execuções
  conferencia.json  nº de linhas e hash do conteúdo de cada view, para provar
                    que os índices não mudaram nenhum número
"""

import argparse
import json
import re
import statistics
import sys
from contextlib import contextmanager
from pathlib import Path

from psycopg import sql

from emprego_rs.db import conectar

PASTA = Path(__file__).resolve().parents[1] / "docs" / "desempenho"
EXECUCOES = 5
RODADAS = 4

# Índices da migração 016.
INDICES = ("public.ix_fato_emprego_mensal_negativos", "relatorio.ix_mv_estoque_clt_mensal_dezembro")

# REFRESH não aceita EXPLAIN: medimos a consulta que define a materialized view.
DEFINICAO_MV = "SELECT pg_get_viewdef('relatorio.mv_estoque_clt_mensal'::regclass)"

# (nome, quem usa, consulta). None = definição da materialized view.
CONSULTAS = [
    ("refresh_estoque_clt", "atualizar_relatorio.py", None),
    ("estoque_por_setor_e_grupo", "atualizar_relatorio.py",
     """SELECT e.competencia, e.secao::text, m.grupo_exposicao, m.calamidade_set2023,
               sum(e.estoque_clt)::float8, sum(e.saldo)::float8
        FROM relatorio.mv_estoque_clt_mensal e
        JOIN dim_municipio m ON m.cod_ibge = e.cod_municipio
        GROUP BY 1, 2, 3, 4"""),
    ("t_resumo_qualidade", "Power BI", "SELECT * FROM relatorio.t_resumo_qualidade"),
    ("f_rais_did_anual", "Power BI", "SELECT * FROM relatorio.f_rais_did_anual"),
    ("f_rais_vinculos", "Power BI", "SELECT * FROM relatorio.f_rais_vinculos"),
    ("f_conferencia_estoque", "Power BI", "SELECT * FROM relatorio.f_conferencia_estoque"),
    ("f_contexto_mensal", "Power BI", "SELECT * FROM relatorio.f_contexto_mensal"),
    ("f_saldo_rs", "Power BI e validar_caged.py", "SELECT * FROM relatorio.f_saldo_rs"),
]


def vacuum_analyze(conn) -> None:
    tabelas = conn.execute(
        "SELECT schemaname, relname FROM pg_stat_user_tables WHERE schemaname IN ('public', 'relatorio')"
    ).fetchall()
    for esquema, tabela in tabelas:
        conn.execute(sql.SQL("VACUUM ANALYZE {}").format(sql.Identifier(esquema, tabela)))


@contextmanager
def sem_indices(conn):
    """Remove os índices da migração 016 só dentro do bloco (a transação é desfeita no fim)."""
    with conn.transaction(force_rollback=True):
        for indice in INDICES:
            conn.execute(sql.SQL("DROP INDEX {}").format(sql.Identifier(*indice.split("."))))
        yield


def executar(conn, consulta: str) -> list[tuple[float, str]]:
    """Uma rodada: (tempo em ms, plano) de cada execução."""
    execucoes = []
    for _ in range(EXECUCOES):
        linhas = conn.execute("EXPLAIN (ANALYZE, BUFFERS) " + consulta).fetchall()
        plano = "\n".join(linha[0] for linha in linhas)
        execucoes.append((float(re.search(r"Execution Time: ([\d.]+) ms", plano).group(1)), plano))
    return execucoes


def conferir_views(conn) -> dict[str, dict]:
    """Nº de linhas e hash do conteúdo (sem depender da ordem) de views e da materialized view."""
    objetos = conn.execute(
        """SELECT schemaname, viewname FROM pg_views WHERE schemaname IN ('public', 'relatorio')
           UNION ALL
           SELECT schemaname, matviewname FROM pg_matviews WHERE schemaname = 'relatorio'
           ORDER BY 1, 2"""
    ).fetchall()
    resultado = {}
    for esquema, view in objetos:
        linhas, resumo = conn.execute(
            sql.SQL("SELECT count(*), md5(string_agg(t::text, chr(10) ORDER BY t::text)) FROM {} t").format(
                sql.Identifier(esquema, view)
            )
        ).fetchone()
        resultado[f"{esquema}.{view}"] = {"linhas": linhas, "md5": resumo}
    return resultado


def gravar_json(arquivo: Path, conteudo) -> None:
    arquivo.write_text(json.dumps(conteudo, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")


def rodar_medicao() -> None:
    resumos = {"antes": [], "depois": []}
    for rotulo in resumos:
        (PASTA / rotulo).mkdir(parents=True, exist_ok=True)
    with conectar(autocommit=True) as conn:
        print("VACUUM ANALYZE...", flush=True)
        vacuum_analyze(conn)
        for i, (nome, uso, consulta) in enumerate(CONSULTAS, start=1):
            consulta = consulta or conn.execute(DEFINICAO_MV).fetchone()[0]
            rodadas = {"antes": [], "depois": []}
            for _ in range(RODADAS):
                with sem_indices(conn):
                    rodadas["antes"].append(executar(conn, consulta))
                rodadas["depois"].append(executar(conn, consulta))
            for rotulo, lista in rodadas.items():
                validas = [execucao for rodada in lista for execucao in rodada[1:]]  # descarta a 1ª de cada rodada
                mediana = statistics.median(tempo for tempo, _ in validas)
                plano = min(validas, key=lambda execucao: abs(execucao[0] - mediana))[1]
                cabecalho = f"-- {nome} ({uso})\n-- mediana de {len(validas)} execuções: {mediana:.1f} ms\n\n"
                (PASTA / rotulo / f"{i:02d}_{nome}.txt").write_text(cabecalho + plano + "\n", encoding="utf-8", newline="\n")
                resumos[rotulo].append({"consulta": nome, "uso": uso, "mediana_ms": round(mediana, 1),
                                        "rodadas_ms": [[tempo for tempo, _ in rodada] for rodada in lista]})
            print(f"  {nome}", flush=True)
        print("Contagem e hash das views...", flush=True)
        with sem_indices(conn):
            gravar_json(PASTA / "antes" / "conferencia.json", conferir_views(conn))
        gravar_json(PASTA / "depois" / "conferencia.json", conferir_views(conn))
    for rotulo, resumo in resumos.items():
        gravar_json(PASTA / rotulo / "resumo.json", resumo)


def comparar() -> int:
    def ler(rotulo, arquivo):
        return json.loads((PASTA / rotulo / arquivo).read_text(encoding="utf-8"))

    antes = {r["consulta"]: r["mediana_ms"] for r in ler("antes", "resumo.json")}
    depois = {r["consulta"]: r["mediana_ms"] for r in ler("depois", "resumo.json")}
    print(f"{'consulta':<28} {'antes (ms)':>10} {'depois (ms)':>11} {'variação':>9}")
    for nome, ms in antes.items():
        print(f"{nome:<28} {ms:>10.1f} {depois[nome]:>11.1f} {100 * (depois[nome] / ms - 1):>+8.0f}%")

    views_antes, views_depois = ler("antes", "conferencia.json"), ler("depois", "conferencia.json")
    diferentes = [v for v in sorted(views_antes.keys() | views_depois.keys())
                  if views_antes.get(v) != views_depois.get(v)]
    print(f"\nViews idênticas (linhas e hash): {len(views_antes) - len(diferentes)} de {len(views_antes)}")
    for view in diferentes:
        print(f"  DIFERENTE: {view}: {views_antes.get(view)} -> {views_depois.get(view)}")
    return 1 if diferentes else 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("acao", nargs="?", choices=["medir", "comparar"], default="medir")
    if parser.parse_args().acao == "medir":
        rodar_medicao()
    return comparar()


if __name__ == "__main__":
    sys.exit(main())
