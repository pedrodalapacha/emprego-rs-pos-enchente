"""Testa a conexão com o banco e mostra um resumo do que existe nele.

Uso:  uv run python scripts/testar_conexao.py
"""

import sys

import psycopg
from psycopg import sql

from emprego_rs.config import ErroConfiguracao, carregar_config
from emprego_rs.db import conectar


def main() -> int:
    try:
        config = carregar_config()
        print(f"Conectando em {config.host}:{config.porta}, banco '{config.banco}', usuário '{config.usuario}'...")
        conn = conectar(config)
    except ErroConfiguracao as erro:
        print(f"Erro de configuração: {erro}")
        return 1
    except psycopg.OperationalError as erro:
        print("Falhou. Causas mais comuns:")
        print("  1. Docker Desktop fechado ou container parado -> docker compose up -d")
        print("  2. Senha do .env diferente da usada quando o volume foi criado")
        print("  3. Porta errada no .env (POSTGRES_PORT)")
        print(f"Detalhe: {erro}")
        return 1

    with conn:
        versao = conn.execute("SHOW server_version").fetchone()[0]
        memoria = conn.execute("SHOW shared_buffers").fetchone()[0]
        fuso = conn.execute("SHOW TimeZone").fetchone()[0]
        print("Conexão OK!")
        print(f"  Versão do PostgreSQL: {versao}")
        print(f"  shared_buffers:       {memoria}")
        print(f"  Fuso horário:         {fuso}")

        tabelas = [
            linha[0]
            for linha in conn.execute(
                """
                SELECT table_name
                FROM information_schema.tables
                WHERE table_schema = 'public' AND table_type = 'BASE TABLE'
                ORDER BY table_name
                """
            )
        ]
        if not tabelas:
            print("\nNenhuma tabela ainda. Rode: uv run python scripts/aplicar_sql.py")
            return 0

        print(f"\nTabelas ({len(tabelas)}):")
        for tabela in tabelas:
            # sql.Identifier coloca o nome entre aspas com segurança.
            consulta = sql.SQL("SELECT count(*) FROM {}").format(sql.Identifier(tabela))
            linhas = conn.execute(consulta).fetchone()[0]
            print(f"  {tabela:<24} {linhas:>10,} linhas".replace(",", "."))
    return 0


if __name__ == "__main__":
    sys.exit(main())
