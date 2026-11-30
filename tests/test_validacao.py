"""Testes da leitura da Tabela 7.1 oficial (tabela larga sintética)."""

from datetime import date

import polars as pl
import pytest

from emprego_rs.validacao import ErroTabelaOficial, comparar, interpretar_mes, ler_serie_uf


def tabela_sintetica():
    # Imita o layout real: 3 linhas de título, meses mesclados, campos, linhas de UF, acumulado no fim.
    linhas = [
        ["TABELA 7.1", None, None, None, None, None, None, None, None, None, None, None],
        [None] * 12,
        [None] * 12,
        ["Região e UF", "Janeiro/2020", None, None, None, "Fevereiro/2020", None, None, None, None, "Acumulado", None],
        [None, "Estoque", "Admissões", "Desligamentos", "Saldos",
         "Estoque", "Admissões", "Desligamentos", "Saldos", "Variação Relativa (%)", "Admissões", "Saldos"],
        ["Brasil", "100", "10", "5", "5", "105", "20", "10", "10", "0.9", "999", "999"],
        ["Rio Grande do Sul", "50", "4", "1", "3", "53", "6", "8", "-2", "-0.4", "999", "999"],
    ]
    return pl.DataFrame([[str(v) if v is not None else None for v in linha] for linha in linhas], orient="row")


@pytest.mark.parametrize(
    "texto,esperado",
    [("Janeiro/2020", date(2020, 1, 1)), ("Março/2024", date(2024, 3, 1)), ("Setembro/2026***", date(2026, 9, 1)),
     ("Acumulado", None), ("", None)],
)
def test_interpretar_mes(texto, esperado):
    assert interpretar_mes(texto) == esperado


def test_ler_serie_uf_converte_para_formato_longo_e_ignora_acumulado():
    serie = ler_serie_uf(tabela_sintetica(), "Rio Grande do Sul")
    assert serie.rows() == [(date(2020, 1, 1), 4, 1, 3), (date(2020, 2, 1), 6, 8, -2)]


def test_acha_meses_mesmo_sem_as_linhas_vazias_do_topo():
    # O polars descarta as linhas vazias do topo da planilha real: os meses sobem de posição.
    sem_vazias = tabela_sintetica().filter(~pl.all_horizontal(pl.all().is_null()))
    assert ler_serie_uf(sem_vazias, "Rio Grande do Sul").equals(ler_serie_uf(tabela_sintetica(), "Rio Grande do Sul"))


def test_tabela_sem_meses_da_erro():
    with pytest.raises(ErroTabelaOficial, match="Nenhum mês"):
        ler_serie_uf(tabela_sintetica().slice(4), "Rio Grande do Sul")


def test_uf_inexistente_da_erro():
    with pytest.raises(ErroTabelaOficial, match="não encontrada"):
        ler_serie_uf(tabela_sintetica(), "Atlântida")


def test_comparar_calcula_diferencas():
    oficial = ler_serie_uf(tabela_sintetica(), "Rio Grande do Sul")
    nosso = oficial.with_columns(pl.col("admissoes") + 1, pl.col("saldo") + 1)
    dif = comparar(nosso, oficial)
    assert dif["dif_admissoes"].to_list() == [1, 1]
    assert dif["dif_desligamentos"].to_list() == [0, 0]
