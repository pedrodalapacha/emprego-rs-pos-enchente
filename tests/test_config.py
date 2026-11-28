"""Testes de unidade da leitura de configuração (não precisam do banco)."""

import pytest

from emprego_rs.config import ErroConfiguracao, carregar_config

AMBIENTE_VALIDO = {
    "POSTGRES_HOST": "localhost",
    "POSTGRES_PORT": "5432",
    "POSTGRES_USER": "usuario_teste",
    "POSTGRES_PASSWORD": "senha_teste",
    "POSTGRES_DB": "banco_teste",
}


def test_config_valida_monta_parametros():
    config = carregar_config(AMBIENTE_VALIDO)
    assert config.parametros_conexao() == {
        "host": "localhost",
        "port": 5432,
        "user": "usuario_teste",
        "password": "senha_teste",
        "dbname": "banco_teste",
    }


def test_senha_nao_aparece_no_print():
    config = carregar_config(AMBIENTE_VALIDO)
    assert "senha_teste" not in repr(config)


@pytest.mark.parametrize("variavel", ["POSTGRES_PASSWORD", "POSTGRES_DB"])
def test_variavel_faltando_da_erro_com_nome(variavel):
    ambiente = {k: v for k, v in AMBIENTE_VALIDO.items() if k != variavel}
    with pytest.raises(ErroConfiguracao, match=variavel):
        carregar_config(ambiente)


def test_variavel_vazia_conta_como_faltando():
    ambiente = {**AMBIENTE_VALIDO, "POSTGRES_USER": ""}
    with pytest.raises(ErroConfiguracao, match="POSTGRES_USER"):
        carregar_config(ambiente)


@pytest.mark.parametrize("porta", ["abc", "0", "70000", "-1"])
def test_porta_invalida(porta):
    with pytest.raises(ErroConfiguracao, match="POSTGRES_PORT"):
        carregar_config({**AMBIENTE_VALIDO, "POSTGRES_PORT": porta})
