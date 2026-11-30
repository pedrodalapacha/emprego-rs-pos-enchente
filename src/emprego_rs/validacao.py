"""Validação do CAGED carregado contra a série oficial "com ajustes" do MTE.

Fonte: planilha "3-tabelas_<Mês> de <Ano>.xlsx" publicada pelo MTE a cada mês
(link "Tabelas.xlsx" na página do Novo CAGED, que aponta para uma pasta do
Google Drive). Usamos a aba "Tabela 7.1": evolução mensal por UF, COM ajustes
(inclui declarações fora do prazo), de jan/2020 até o mês de referência.

Formato verificado na edição de setembro de 2026:
- linha 3: nome do mês na 1ª célula de cada bloco ("Janeiro/2020"), demais vazias;
- linha 4: "Estoque", "Admissões", "Desligamentos", "Saldos" e, a partir de
  fev/2020, "Variação Relativa (%)";
- depois, uma linha por região/UF (ex.: "Rio Grande do Sul");
- no fim há colunas de acumulado sem nome de mês, que são ignoradas.
"""

from __future__ import annotations

import re
from datetime import date
from pathlib import Path

import polars as pl

from emprego_rs import PASTA_DADOS

# Edição de setembro de 2026 (arquivo no Google Drive do MTE; ~45 MB).
ID_DRIVE_SETEMBRO_2026 = "1HYU84SAj3uKU9M_Nop0V0FQKhWMb94Xr"
URL_TABELAS_OFICIAIS = f"https://drive.google.com/uc?export=download&id={ID_DRIVE_SETEMBRO_2026}"
ARQUIVO_TABELAS_OFICIAIS = PASTA_DADOS / "raw" / "caged_oficial" / "3-tabelas_setembro_2026.xlsx"
ABA_UF_COM_AJUSTES = "Tabela 7.1"

MESES = {
    "janeiro": 1, "fevereiro": 2, "março": 3, "marco": 3, "abril": 4, "maio": 5, "junho": 6,
    "julho": 7, "agosto": 8, "setembro": 9, "outubro": 10, "novembro": 11, "dezembro": 12,
}
CAMPOS = {"Admissões": "admissoes", "Desligamentos": "desligamentos", "Saldos": "saldo"}


class ErroTabelaOficial(ValueError):
    """A planilha oficial não tem o formato esperado."""


def interpretar_mes(texto: str) -> date | None:
    """'Janeiro/2020' -> date(2020, 1, 1); qualquer outra coisa -> None."""
    casamento = re.fullmatch(r"\s*([A-Za-zçÇ]+)\s*/\s*(\d{4})\s*\**\s*", texto or "")
    if casamento is None or casamento.group(1).lower() not in MESES:
        return None
    return date(int(casamento.group(2)), MESES[casamento.group(1).lower()], 1)


def achar_linha_meses(tabela: pl.DataFrame) -> int:
    """Índice da primeira linha que tem algum mês ('Janeiro/2020').

    Não fixamos o número da linha: o leitor de Excel pode descartar linhas
    vazias do topo, e aí a posição muda (na planilha real, os meses estão na
    linha 3 do Excel, mas chegam como linha 1 no polars).
    """
    for i in range(tabela.height):
        if any(interpretar_mes(str(v)) for v in tabela.row(i) if v is not None):
            return i
    raise ErroTabelaOficial("Nenhum mês reconhecido no cabeçalho.")


def ler_serie_uf(tabela: pl.DataFrame, nome_uf: str) -> pl.DataFrame:
    """Tabela larga (sem cabeçalho) -> série longa (competencia, admissoes, desligamentos, saldo).

    Os campos (Admissões, Desligamentos...) ficam na linha logo abaixo dos meses.
    """
    linha_meses = achar_linha_meses(tabela)
    meses = [str(v) if v is not None else "" for v in tabela.row(linha_meses)]
    campos = [str(v).strip() if v is not None else "" for v in tabela.row(linha_meses + 1)]
    primeira_coluna = [str(v).strip() if v is not None else "" for v in tabela.to_series(0).to_list()]
    if nome_uf not in primeira_coluna:
        raise ErroTabelaOficial(f"Linha '{nome_uf}' não encontrada na tabela.")
    valores = tabela.row(primeira_coluna.index(nome_uf))

    registros: dict[date, dict] = {}
    mes_atual = None
    for coluna in range(1, len(meses)):
        if meses[coluna].strip():
            mes_atual = interpretar_mes(meses[coluna])  # None nos blocos de acumulado
        if mes_atual is None or campos[coluna] not in CAMPOS:
            continue
        registros.setdefault(mes_atual, {"competencia": mes_atual})[CAMPOS[campos[coluna]]] = int(float(valores[coluna]))

    if not registros:
        raise ErroTabelaOficial("Nenhum mês reconhecido no cabeçalho.")
    serie = pl.DataFrame(list(registros.values())).sort("competencia")
    faltando = set(CAMPOS.values()) - set(serie.columns)
    if faltando:
        raise ErroTabelaOficial(f"Campos ausentes: {sorted(faltando)}")
    return serie.select("competencia", "admissoes", "desligamentos", "saldo")


def ler_planilha_oficial(caminho: Path, nome_uf: str = "Rio Grande do Sul") -> pl.DataFrame:
    tabela = pl.read_excel(caminho, sheet_name=ABA_UF_COM_AJUSTES, has_header=False, infer_schema_length=0)
    return ler_serie_uf(tabela, nome_uf)


def comparar(nosso: pl.DataFrame, oficial: pl.DataFrame) -> pl.DataFrame:
    """Junta as duas séries por competência e calcula as diferenças (nosso - oficial)."""
    juntos = nosso.join(oficial, on="competencia", how="full", suffix="_oficial", coalesce=True).sort("competencia")
    return juntos.with_columns(
        (pl.col(c) - pl.col(f"{c}_oficial")).alias(f"dif_{c}") for c in ("admissoes", "desligamentos", "saldo")
    )
