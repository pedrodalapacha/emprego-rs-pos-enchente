"""Cria (ou atualiza) o usuário de LOGIN que o Power BI usa: só lê o esquema "relatorio".

Uso:  uv run python scripts/criar_usuario_leitura.py

Lê POWERBI_USER e POWERBI_PASSWORD do .env. Se não existirem, gera uma senha
forte e ACRESCENTA as duas variáveis ao .env (que não vai para o Git). A senha
nunca é impressa: para conectar o Power BI, copie-a do .env.

O usuário entra no papel de grupo "relatorio_leitura" (migração 008), que só
tem USAGE no esquema relatorio e SELECT nas views/tabelas dele.
"""

import os
import secrets
import sys
from dataclasses import replace

import psycopg
from dotenv import load_dotenv
from psycopg import sql

from emprego_rs import RAIZ_PROJETO
from emprego_rs.config import carregar_config
from emprego_rs.db import aplicar_migracoes, conectar

ARQUIVO_ENV = RAIZ_PROJETO / ".env"
USUARIO_PADRAO = "powerbi_leitor"


def garantir_credenciais() -> tuple[str, str]:
    load_dotenv(ARQUIVO_ENV, override=False)
    usuario = os.environ.get("POWERBI_USER")
    senha = os.environ.get("POWERBI_PASSWORD")
    if usuario and senha:
        return usuario, senha
    usuario = usuario or USUARIO_PADRAO
    senha = secrets.token_urlsafe(24)  # ~32 caracteres, só letras, números, - e _
    with ARQUIVO_ENV.open("a", encoding="utf-8") as f:
        f.write("\n# Usuário só de leitura do Power BI (criado por scripts/criar_usuario_leitura.py)\n")
        f.write(f"POWERBI_USER={usuario}\nPOWERBI_PASSWORD={senha}\n")
    print(f"  credenciais novas gravadas no .env (POWERBI_USER={usuario}; senha no arquivo)")
    return usuario, senha


def main() -> int:
    usuario, senha = garantir_credenciais()
    with conectar(autocommit=True) as conn:
        aplicar_migracoes(conn)
        existe = conn.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", (usuario,)).fetchone()
        # Nomes e senha entram com sql.Identifier/sql.Literal (comandos de papel não aceitam %s).
        comando = "ALTER ROLE {} WITH LOGIN PASSWORD {}" if existe else "CREATE ROLE {} WITH LOGIN PASSWORD {}"
        conn.execute(sql.SQL(comando).format(sql.Identifier(usuario), sql.Literal(senha)))
        conn.execute(sql.SQL("GRANT relatorio_leitura TO {}").format(sql.Identifier(usuario)))
        print(f"  usuário '{usuario}' {'atualizado' if existe else 'criado'} no papel relatorio_leitura")

    # Conferência: conectar COMO o usuário novo (mesmo host/porta/banco do .env).
    config_leitor = replace(carregar_config(), usuario=usuario, senha=senha)
    with conectar(config_leitor) as conn:
        n = conn.execute("SELECT count(*) FROM relatorio.vw_conferencia_estoque").fetchone()[0]
        print(f"  leitura do esquema relatorio: ok ({n} linhas em vw_conferencia_estoque)")
        try:
            conn.execute("SELECT 1 FROM public.fato_emprego_mensal LIMIT 1")
            print("  ERRO: o usuário consegue ler o esquema public")
            return 1
        except psycopg.errors.InsufficientPrivilege:
            print("  esquema public bloqueado: ok")
    return 0


if __name__ == "__main__":
    sys.exit(main())
