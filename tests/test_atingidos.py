"""Testes dos leitores da Fase 3 (entradas sintéticas, sem rede)."""

import polars as pl
import pytest

from emprego_rs.atingidos import (
    ErroAtingidos,
    casar_com_codigos,
    extrair_lista_numerada,
    interpretar_texto_ipea,
    ler_decreto_57197,
    ler_decreto_57626,
    normalizar_nome,
    texto_do_html,
)

MUNICIPIOS = pl.DataFrame({
    "cod_ibge": [4306932, 4317103, 4322855, 4314902],
    "nome": ["Entre-Ijuís", "Sant'Ana do Livramento", "Vespasiano Corrêa", "Porto Alegre"],
})


@pytest.mark.parametrize("a, b", [
    ("Sant'Ana do Livramento", "Santana do Livramento"),
    ("Entre-Ijuís", "Entre-ijuís"),
    ("Vespasiano Corrêa", "Vespasiano Correa"),
    ("André Da Rocha", "André da Rocha"),
])
def test_normalizar_nome_casa_grafias_diferentes(a, b):
    assert normalizar_nome(a) == normalizar_nome(b)


def test_lista_numerada_com_e_sem_ponto():
    assert extrair_lista_numerada("X 1 Arambaré 2 Arroio do Meio Y", "X", "Y") == ["Arambaré", "Arroio do Meio"]
    assert extrair_lista_numerada("X: 1. Muçum 2. Roca Sales Y", "X:", "Y") == ["Muçum", "Roca Sales"]


def test_lista_numerada_com_buraco_da_erro():
    with pytest.raises(ErroAtingidos, match="numeração"):
        extrair_lista_numerada("X 1 Arambaré 3 Canoas Y", "X", "Y")


def test_marcador_ausente_da_erro():
    with pytest.raises(ErroAtingidos, match="marcadores"):
        extrair_lista_numerada("nada aqui", "X", "Y")


def test_texto_do_html_ignora_scripts_e_entidades():
    assert texto_do_html("<p>Muçum&nbsp;e<script>var x=1;</script> <b>Canoas</b></p>").split() == ["Muçum", "e", "Canoas"]


def _pagina_decreto(n_calamidade: int, n_emergencia: int) -> str:
    cal = " ".join(f"{i} Município C{i}" for i in range(1, n_calamidade + 1))
    emg = " ".join(f"{i} Município E{i}" for i in range(1, n_emergencia + 1))
    return (f"<html><p>Decreto 57.626</p><p>Estado de calamidade pública {cal}</p>"
            f"<p>Situação de emergência {emg}</p><p>Texto: Ascom</p><aside>1 notícia 2 outra</aside></html>")


def test_decreto_57626_conta_78_e_340(tmp_path):
    arquivo = tmp_path / "d.html"
    arquivo.write_text(_pagina_decreto(78, 340), encoding="utf-8")
    df = ler_decreto_57626(arquivo)
    assert dict(df.group_by("decreto_estadual").len().iter_rows()) == {"calamidade": 78, "emergencia": 340}
    assert df["nome"][-1] == "Município E340"  # o rodapé da página não entra


def test_decreto_57626_com_contagem_diferente_da_erro(tmp_path):
    arquivo = tmp_path / "d.html"
    arquivo.write_text(_pagina_decreto(46, 320), encoding="utf-8")  # números do decreto anterior
    with pytest.raises(ErroAtingidos, match="esperado"):
        ler_decreto_57626(arquivo)


def test_decreto_57197_exige_20(tmp_path):
    # Nomes sem dígitos, como os reais (dígito no nome seria lido como numeração).
    nomes = " ".join(f"{i}. Cidade {chr(64 + i)}" for i in range(1, 21))
    arquivo = tmp_path / "d.html"
    arquivo.write_text(f"<p>Em calamidade pública: {nomes} Em situação de emergência: 1. Outra</p>", encoding="utf-8")
    assert ler_decreto_57197(arquivo).height == 20


def test_ipea_usa_percentuais_e_ignora_cabecalho_e_digito_perdido():
    texto = (
        "16 (Continuação) Município Estabelecimentos Vínculos ativos Total Atingidos Não  encontrados "
        "Total Atingidos Não encontrados Eldorado do Sul 514 414 (80,5%) 59 (11,5%) 15.771 14.533 (92,2%) 1.056 (6,7%)\n"
        # total com dígito perdido pela extração do PDF ("2.88 8"):
        "Uruguaiana 2.88 8 (0,3%) 537 (18,6%) 19.488 126 (0,6%) 3.115 (16,0%) Sant’Ana do Livramento "
        "1.000 0 (0,0%) 10 (1,0%) 9.000 0 (0,0%) 90 (1,0%)"
    )
    df = interpretar_texto_ipea(texto)
    assert df.rows() == [
        ("Eldorado do Sul", 92.2, 6.7),
        ("Uruguaiana", 0.6, 16.0),
        ("Sant’Ana do Livramento", 0.0, 1.0),
    ]


def test_casar_nomes_com_grafias_diferentes():
    df = pl.DataFrame({"nome": ["Santana do Livramento", "Vespasiano Correa", "Entre-ijuís"]})
    assert casar_com_codigos(df, MUNICIPIOS, "teste")["cod_ibge"].to_list() == [4317103, 4322855, 4306932]


def test_casar_nome_inexistente_da_erro():
    with pytest.raises(ErroAtingidos, match="sem município"):
        casar_com_codigos(pl.DataFrame({"nome": ["Atlântida"]}), MUNICIPIOS, "teste")


def test_casar_municipio_repetido_da_erro():
    with pytest.raises(ErroAtingidos, match="repetidos"):
        casar_com_codigos(pl.DataFrame({"nome": ["Porto Alegre", "porto alegre"]}), MUNICIPIOS, "teste")
