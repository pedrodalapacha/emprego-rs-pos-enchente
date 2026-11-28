"""Emprego no RS depois da enchente de 2024: código do projeto."""

from pathlib import Path

# Pasta raiz do repositório (dois níveis acima de src/emprego_rs/).
RAIZ_PROJETO = Path(__file__).resolve().parents[2]
PASTA_SQL = RAIZ_PROJETO / "sql"
PASTA_DADOS = RAIZ_PROJETO / "data"
