"""Atualiza tudo o que o relatório (Power BI) lê, na ordem certa, depois de recarregar dados.

Uso:
    uv run python scripts/atualizar_relatorio.py                   # bootstrap com 999 repetições (~6 min)
    uv run python scripts/atualizar_relatorio.py --repeticoes 199  # mais rápido, para conferir

Etapas (para na primeira que falhar):
  1. validar_caged.py    -> compara o CAGED com a série oficial e grava relatorio.tb_validacao_caged
  2. estimar_efeitos.py  -> atualiza o estoque reconstruído e grava relatorio.res_* (páginas 3, 4 e 6)

As cargas (carregar_*.py) continuam separadas: elas baixam arquivos grandes e
só precisam rodar quando sai dado novo. As views das páginas 1, 2 e 5 são SQL
puro e se atualizam sozinhas.
"""

import argparse
import subprocess
import sys
import time
from pathlib import Path

PASTA_SCRIPTS = Path(__file__).resolve().parent


def rodar(script: str, *argumentos: str) -> bool:
    print(f"\n=== {script} {' '.join(argumentos)}".rstrip(), flush=True)
    inicio = time.perf_counter()
    resultado = subprocess.run([sys.executable, str(PASTA_SCRIPTS / script), *argumentos])
    print(f"=== {script}: {'ok' if resultado.returncode == 0 else 'FALHOU'} ({time.perf_counter() - inicio:.0f}s)")
    return resultado.returncode == 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--repeticoes", type=int, default=999, help="repetições dos bootstraps da estimação")
    args = parser.parse_args()

    etapas = [("validar_caged.py",), ("estimar_efeitos.py", "--repeticoes", str(args.repeticoes))]
    for etapa in etapas:
        if not rodar(*etapa):
            print("\nParado: corrija o erro acima e rode de novo.")
            return 1
    print("\nRelatório atualizado.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
