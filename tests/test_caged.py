"""Testes da leitura, agregação e carga do Novo CAGED (dados sintéticos)."""

from datetime import date

import polars as pl
import pytest
from conftest import MUNICIPIO_TESTE, SUBCLASSE_TESTE

from emprego_rs.caged import ErroCaged, agregar, carregar, ler_txt_rs, separar_por_dimensoes

# Cabeçalho real do MOV (28 colunas), como no arquivo de mai/2024.
CABECALHO = (
    "competênciamov;região;uf;município;seção;subclasse;saldomovimentação;cbo2002ocupação;categoria;"
    "graudeinstrução;idade;horascontratuais;raçacor;sexo;tipoempregador;tipoestabelecimento;"
    "tipomovimentação;tipodedeficiência;indtrabintermitente;indtrabparcial;salário;tamestabjan;"
    "indicadoraprendiz;origemdainformação;competênciadec;indicadordeforadoprazo;unidadesaláriocódigo;"
    "valorsaláriofixo"
)


def linha(uf, municipio, subclasse, saldo, salario, competencia="202405", secao="A"):
    return (
        f"{competencia};5;{uf};{municipio};{secao};{subclasse};{saldo};782510;101;7;43;44,00;3;1;0;1;31;"
        f"0;0;0;{salario};1;0;1;{competencia};0;5;{salario}"
    )


@pytest.fixture
def txt_sintetico(tmp_path):
    caminho = tmp_path / "CAGEDMOV202405.txt"
    linhas = [
        CABECALHO,
        linha("43", "431490", "111301", "1", "1500,50"),   # RS, subclasse sem zero à esquerda
        linha("43", "431490", "111301", "-1", "1400,00"),
        linha("43", "431453", "4711302", "1", "2000,00", secao="G"),  # código antigo de Pinto Bandeira
        linha("35", "355030", "4711302", "1", "9999,00", secao="G"),  # São Paulo: deve sair
    ]
    caminho.write_bytes("\r\n".join(linhas).encode("utf-8"))
    return caminho


def test_le_so_rs_e_limpa(txt_sintetico):
    df = ler_txt_rs(txt_sintetico)
    assert df.height == 3
    assert df["subclasse"].to_list()[:2] == ["0111301", "0111301"]  # zero recolocado
    assert df["competencia"][0] == date(2024, 5, 1)
    assert df["salario"][0] == pytest.approx(1500.50)  # vírgula decimal


def test_corrige_codigo_antigo_de_pinto_bandeira(txt_sintetico):
    df = ler_txt_rs(txt_sintetico)
    assert 431453 not in df["cod_ibge6"].to_list()
    assert 431454 in df["cod_ibge6"].to_list()


def test_coluna_ausente_da_erro(tmp_path):
    caminho = tmp_path / "ruim.txt"
    caminho.write_text("competênciamov;uf\n202405;43\n", encoding="utf-8")
    with pytest.raises(ErroCaged, match="colunas ausentes"):
        ler_txt_rs(caminho)


def _df(competencia, cod6, subclasse, saldo, salario):
    return pl.DataFrame(
        {"competencia": [competencia], "cod_ibge6": [cod6], "subclasse": [subclasse],
         "saldo_mov": [saldo], "salario": [salario]},
        schema_overrides={"cod_ibge6": pl.Int32, "saldo_mov": pl.Int8},
    )


def test_agregar_soma_mov_for_e_subtrai_exc():
    mai = date(2024, 5, 1)
    partes = {
        "MOV": pl.concat([_df(mai, 431490, "0111301", 1, 1000.0), _df(mai, 431490, "0111301", 1, 2000.0),
                          _df(mai, 431490, "0111301", -1, 500.0)]),
        "FOR": _df(mai, 431490, "0111301", -1, 700.0),     # desligamento declarado com atraso
        "EXC": _df(mai, 431490, "0111301", 1, 2000.0),     # admissão excluída
    }
    resultado = agregar(partes).row(0, named=True)
    assert resultado["admissoes"] == 1          # 2 admissões - 1 excluída
    assert resultado["desligamentos"] == 2      # 1 no prazo + 1 fora do prazo
    assert resultado["soma_salario_admissao"] == pytest.approx(1000.0)


def test_agregar_descarta_competencias_antes_de_2022():
    partes = {"EXC": _df(date(2021, 12, 1), 431490, "0111301", 1, 1000.0),
              "MOV": _df(date(2022, 1, 1), 431490, "0111301", 1, 1000.0)}
    assert agregar(partes)["competencia"].to_list() == [date(2022, 1, 1)]


def test_separar_manda_subclasse_desconhecida_para_qualidade():
    agregado = pl.DataFrame(
        {"competencia": [date(2024, 5, 1)] * 2, "cod_ibge6": [431490, 431490],
         "subclasse": ["0111301", "9999999"], "admissoes": [3, 1], "desligamentos": [1, 0],
         "soma_salario_admissao": [100.0, 50.0]},
        schema_overrides={"cod_ibge6": pl.Int32},
    )
    municipios = pl.DataFrame({"cod_ibge6": [431490], "cod_ibge": [4314902]}, schema={"cod_ibge6": pl.Int32, "cod_ibge": pl.Int32})
    fato, qualidade = separar_por_dimensoes(agregado, municipios, pl.Series(["0111301"]))
    assert fato["subclasse"].to_list() == ["0111301"]
    assert fato["cod_municipio"].to_list() == [4314902]
    assert qualidade["subclasse_original"].to_list() == ["9999999"]


def test_separar_municipio_desconhecido_da_erro():
    agregado = pl.DataFrame({"competencia": [date(2024, 5, 1)], "cod_ibge6": [439990], "subclasse": ["0111301"],
                             "admissoes": [1], "desligamentos": [0], "soma_salario_admissao": [1.0]},
                            schema_overrides={"cod_ibge6": pl.Int32})
    municipios = pl.DataFrame({"cod_ibge6": [431490], "cod_ibge": [4314902]}, schema={"cod_ibge6": pl.Int32, "cod_ibge": pl.Int32})
    with pytest.raises(ErroCaged, match="fora da dim_municipio"):
        separar_por_dimensoes(agregado, municipios, pl.Series(["0111301"]))


@pytest.mark.integracao
def test_carga_idempotente_substitui_competencia(conn, inserir_dimensoes_teste):
    comp = date(2099, 1, 1)  # competência fictícia
    fato = pl.DataFrame({"competencia": [comp], "cod_municipio": [MUNICIPIO_TESTE], "subclasse": [SUBCLASSE_TESTE],
                         "admissoes": [5], "desligamentos": [2], "soma_salario_admissao": [7500.0]})
    qualidade = pl.DataFrame({"competencia": [comp], "cod_municipio": [4399999], "subclasse_original": ["9999999"],
                              "admissoes": [1], "desligamentos": [0]})
    consulta = "SELECT count(*), sum(saldo) FROM fato_emprego_mensal WHERE competencia = '2099-01-01'"
    with conn.transaction(force_rollback=True):
        inserir_dimensoes_teste(conn)
        carregar(conn, fato, qualidade)
        carregar(conn, fato, qualidade)  # 2ª vez: substitui, não duplica
        assert conn.execute(consulta).fetchone() == (1, 3)
        assert conn.execute(
            "SELECT saldo FROM vw_emprego_rs_mensal WHERE competencia = '2099-01-01'"
        ).fetchone()[0] == 4  # 3 com setor + 1 sem subclasse
