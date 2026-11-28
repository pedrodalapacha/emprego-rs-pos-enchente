"""Leitura da configuração do banco a partir do arquivo .env."""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

from emprego_rs import RAIZ_PROJETO

VARIAVEIS_OBRIGATORIAS = (
    "POSTGRES_HOST",
    "POSTGRES_PORT",
    "POSTGRES_USER",
    "POSTGRES_PASSWORD",
    "POSTGRES_DB",
)


class ErroConfiguracao(RuntimeError):
    """Falta alguma variável no .env ou ela tem valor inválido."""


@dataclass(frozen=True)
class ConfigBanco:
    host: str
    porta: int
    usuario: str
    # repr=False: a senha não aparece se alguém der print(config).
    senha: str = field(repr=False)
    banco: str

    def parametros_conexao(self) -> dict[str, str | int]:
        """Parâmetros no formato que psycopg.connect(**params) espera."""
        return {
            "host": self.host,
            "port": self.porta,
            "user": self.usuario,
            "password": self.senha,
            "dbname": self.banco,
        }


def carregar_config(
    ambiente: Mapping[str, str] | None = None,
    arquivo_env: Path = RAIZ_PROJETO / ".env",
) -> ConfigBanco:
    """Monta a configuração do banco.

    Sem argumentos, lê o arquivo .env da raiz do projeto (variáveis já
    definidas no sistema têm prioridade). Nos testes, passamos um dicionário
    em `ambiente` para não depender do .env real.
    """
    if ambiente is None:
        load_dotenv(arquivo_env, override=False)
        ambiente = os.environ

    faltando = [nome for nome in VARIAVEIS_OBRIGATORIAS if not ambiente.get(nome)]
    if faltando:
        raise ErroConfiguracao(
            "Variáveis ausentes ou vazias: "
            + ", ".join(faltando)
            + ". Você criou o arquivo .env? (copy .env.example .env)"
        )

    texto_porta = ambiente["POSTGRES_PORT"].strip()
    if not texto_porta.isdigit() or not 1 <= int(texto_porta) <= 65535:
        raise ErroConfiguracao(
            f"POSTGRES_PORT deve ser um número entre 1 e 65535, mas veio {texto_porta!r}."
        )

    return ConfigBanco(
        host=ambiente["POSTGRES_HOST"].strip(),
        porta=int(texto_porta),
        usuario=ambiente["POSTGRES_USER"].strip(),
        senha=ambiente["POSTGRES_PASSWORD"],
        banco=ambiente["POSTGRES_DB"].strip(),
    )
