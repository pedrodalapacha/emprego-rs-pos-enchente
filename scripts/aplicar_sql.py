"""Aplica os arquivos sql/NNN_*.sql que ainda não foram aplicados.

Uso:  uv run python scripts/aplicar_sql.py
Pode rodar quantas vezes quiser: o que já foi aplicado é pulado.
"""

import sys

import psycopg

from emprego_rs.config import ErroConfiguracao
from emprego_rs.db import aplicar_migracoes, conectar


def main() -> int:
    try:
        with conectar(autocommit=True) as conn:
            aplicados = aplicar_migracoes(conn)
    except ErroConfiguracao as erro:
        print(f"Erro de configuração: {erro}")
        return 1
    except psycopg.OperationalError as erro:
        print("Não consegui conectar ao banco. O container está no ar?")
        print("  Confira com: docker compose ps   (deve aparecer 'healthy')")
        print(f"Detalhe: {erro}")
        return 1
    except psycopg.Error as erro:
        print(f"Erro ao executar SQL (nada desse arquivo foi gravado): {erro}")
        return 1

    if aplicados:
        print("Arquivos aplicados agora:")
        for nome in aplicados:
            print(f"  - {nome}")
    else:
        print("Nada a aplicar: o banco já está em dia.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
