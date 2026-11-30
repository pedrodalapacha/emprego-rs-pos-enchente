"""Testes da estimação (Fase 4) em dados SINTÉTICOS com efeito conhecido.

Se o código estiver certo, ele precisa recuperar o efeito que nós mesmos
plantamos nos dados — antes de ser usado nos dados reais.
"""

import math
from datetime import date

import numpy as np
import polars as pl
import pytest

from emprego_rs.estimacao import (
    ESPECIFICACOES,
    REFERENCIA,
    diferenca_em_diferencas,
    estoque_ajustado_rais,
    estudo_de_evento,
    gap_sazonal,
    indexar,
    montar_painel,
    recuperacao,
    tendencia_pre,
)

MESES = pl.date_range(date(2022, 1, 1), date(2026, 9, 1), "1mo", eager=True).to_list()
REF = MESES.index(REFERENCIA)
PRINCIPAL = next(e for e in ESPECIFICACOES if e.nome == "principal")


def efeito_alto(k: int) -> float:
    """-5 pontos nos 3 primeiros meses depois do choque, volta em linha reta até zero no mês 12."""
    if k <= 0:
        return 0.0
    if k <= 3:
        return -5.0
    return -5.0 * max(0.0, (12 - k) / 9)


def efeito_baixo(k: int) -> float:
    return -2.0 if k > 0 else 0.0


def painel_sintetico(tendencia_pre_alto: float = 0.0, ruido: float = 0.3, semente: int = 1,
                     sazonal_extra_alto: float = 0.0):
    """150 municípios (30 alto, 30 baixo, 90 sem exposição), 57 meses, efeitos conhecidos.

    sazonal_extra_alto: amplitude (pontos) de uma sazonalidade a mais só no grupo
    alto, como a diferença de perfil setorial encontrada nos dados reais.
    Devolve estoque com saldo (estoque do mês − estoque do mês anterior).
    """
    rng = np.random.default_rng(semente)
    grupos = ["alto"] * 30 + ["baixo"] * 30 + ["sem_exposicao_direta"] * 90
    linhas, municipios = [], []
    lam = {t: 2 * math.sin(2 * math.pi * t / 12) + 0.25 * t for t in range(-1, len(MESES))}  # sazonalidade + tendência comum
    for i, grupo in enumerate(grupos):
        cod = 4300000 + i
        estoque_ref = float(rng.uniform(500, 5000))
        choque = rng.normal(0, ruido, len(MESES) + 1)      # posição 0 = dez/2021
        choque[REF + 1] = 0.0
        anterior = None
        for t in range(-1, len(MESES)):
            k = t - REF
            efeito = {"alto": efeito_alto(k), "baixo": efeito_baixo(k)}.get(grupo, 0.0)
            pre = tendencia_pre_alto * k / 12 if (grupo == "alto" and k <= 0) else 0.0
            extra = sazonal_extra_alto * math.sin(2 * math.pi * k / 12) if grupo == "alto" else 0.0
            estoque = estoque_ref * (100 + lam[t] - lam[REF] + efeito + pre + extra + choque[t + 1]) / 100
            if t >= 0:
                linhas.append((cod, MESES[t], estoque, estoque - anterior))
            anterior = estoque
        municipios.append({
            "cod_ibge": cod, "grupo_exposicao": grupo, "grupo_exposicao_corte5": grupo,
            "pct_vinc_mancha": {"alto": 20.0, "baixo": 5.0}.get(grupo), "pct_pop_mancha": 0.0,
            "decreto_estadual": "sem_decreto" if grupo == "sem_exposicao_direta" else "calamidade",
            "calamidade_set2023": False,
        })
    estoque = pl.DataFrame(linhas, schema=["cod_ibge", "competencia", "estoque", "saldo"], orient="row")
    return estoque, pl.DataFrame(municipios)


def test_wls_cluster_igual_ao_statsmodels():
    # Nossa implementação (equações normais) contra a referência do statsmodels.
    sm = pytest.importorskip("statsmodels.api")
    from emprego_rs.estimacao import wls_cluster

    rng = np.random.default_rng(7)
    n, k = 600, 5
    X = rng.normal(size=(n, k))
    grupo = rng.integers(0, 40, n)
    peso = rng.uniform(0.5, 3, n)
    y = X @ np.arange(1, k + 1) + rng.normal(size=n) + rng.normal(size=40)[grupo]
    nosso = wls_cluster(y, X, peso, grupo)
    ref = sm.WLS(y, X, weights=peso).fit(cov_type="cluster", cov_kwds={"groups": grupo})
    np.testing.assert_allclose(nosso.params, ref.params, rtol=1e-10)
    np.testing.assert_allclose(nosso.bse, ref.bse, rtol=1e-8)


def _wcr_direto(y, X, peso, grupo, testados, repeticoes, semente):
    """Versão direta (lenta) do bootstrap WCR: refaz a regressão inteira em cada repetição."""
    from emprego_rs.estimacao import PESOS_WEBB, wls_cluster

    def wald(yy):
        aj = wls_cluster(yy, X, peso, grupo)
        b = aj.params[testados]
        return float(b @ np.linalg.solve(aj.cov[np.ix_(testados, testados)], b))

    _, ids = np.unique(grupo, return_inverse=True)
    livres = [j for j in range(X.shape[1]) if j not in testados]
    Xr = X[:, livres]
    br = np.linalg.solve(Xr.T @ (Xr * peso[:, None]), (Xr * peso[:, None]).T @ y)
    aj_r, res_r = Xr @ br, y - Xr @ br
    w_obs = wald(y)
    rng = np.random.default_rng(semente)
    acima = 0
    for inicio in range(0, repeticoes, 100):
        b = min(100, repeticoes - inicio)
        v = rng.choice(PESOS_WEBB, size=(ids.max() + 1, b))
        acima += sum(wald(aj_r + v[ids, j] * res_r) >= w_obs for j in range(b))
    return (1 + acima) / (repeticoes + 1)


def test_bootstrap_rapido_igual_ao_direto():
    # O atalho por município é álgebra exata: mesmo sorteio -> mesmo p-valor.
    from emprego_rs.estimacao import bootstrap_wild_restrito

    rng = np.random.default_rng(3)
    n, k, G = 400, 6, 25
    grupo = np.repeat(np.arange(G), n // G)
    X = rng.normal(size=(n, k))
    peso = rng.uniform(0.5, 3, n)
    y = X @ np.array([1.0, 0.3, 0.0, 0.0, 2.0, -1.0]) + rng.normal(size=n) + rng.normal(size=G)[grupo]
    for testados in ([2], [2, 3], [1, 2, 3]):
        rapido = bootstrap_wild_restrito(y, X, peso, grupo, testados, repeticoes=199, semente=11)
        direto = _wcr_direto(y, X, peso, grupo, testados, repeticoes=199, semente=11)
        assert rapido == pytest.approx(direto, abs=1e-12)


@pytest.fixture(scope="module")
def sintetico():
    estoque, municipios = painel_sintetico()
    return montar_painel(indexar(estoque), municipios, PRINCIPAL)


def test_estudo_de_evento_recupera_o_efeito_plantado(sintetico):
    coefs, testes = estudo_de_evento(sintetico, repeticoes=199)
    for grupo, verdadeiro in (("alto", efeito_alto), ("baixo", efeito_baixo)):
        g = coefs.filter(pl.col("grupo") == grupo)
        erros = [abs(c - verdadeiro(k)) for k, c in zip(g["meses_desde_choque"], g["coef"])]
        assert max(erros) < 0.6, f"{grupo}: erro máximo {max(erros):.2f}"
    # Sem tendência plantada, o teste conjunto pré pelo bootstrap WCR não rejeita.
    # (O F analítico rejeitaria: em 40 simulações sem tendência, rejeitou 80% a 5%.)
    assert testes["p_conjunto_pre_wcr"].min() > 0.01


def test_referencia_vale_zero_e_ic_contem_o_coeficiente(sintetico):
    coefs, _ = estudo_de_evento(sintetico, repeticoes=0)
    assert coefs.filter(pl.col("meses_desde_choque") == 0)["coef"].to_list() == [0.0, 0.0]
    assert (coefs["ic95_inf"] <= coefs["coef"]).all() and (coefs["coef"] <= coefs["ic95_sup"]).all()


def test_did_recupera_a_media_de_cada_janela(sintetico):
    did = diferenca_em_diferencas(sintetico, repeticoes=99)
    # Efeito de -4,7 pontos com ruído pequeno: o bootstrap também precisa rejeitar H0.
    assert did.filter((pl.col("grupo") == "alto") & (pl.col("janela") == "mai-dez/2024"))["p_valor_wcr"].item() < 0.05
    alto_2024 = did.filter((pl.col("grupo") == "alto") & (pl.col("janela") == "mai-dez/2024"))["coef"].item()
    esperado = np.mean([efeito_alto(k) for k in range(1, 9)])          # mai a dez/2024 = k 1..8
    assert alto_2024 == pytest.approx(esperado, abs=0.3)
    baixo_2025 = did.filter((pl.col("grupo") == "baixo") & (pl.col("janela") == "2025"))["coef"].item()
    assert baixo_2025 == pytest.approx(-2.0, abs=0.3)


def test_empregos_equivalentes_usam_o_estoque_do_grupo(sintetico):
    coefs, _ = estudo_de_evento(sintetico, repeticoes=0)
    linha = coefs.filter((pl.col("grupo") == "alto") & (pl.col("meses_desde_choque") == 1)).row(0, named=True)
    assert linha["empregos_equivalentes"] == pytest.approx(linha["coef"] / 100 * sintetico.estoque_ref["alto"])


def test_tendencia_pre_plantada_e_detectada():
    estoque, municipios = painel_sintetico(tendencia_pre_alto=2.0)
    painel = montar_painel(indexar(estoque), municipios, PRINCIPAL)
    t = tendencia_pre(painel, repeticoes=199).filter(pl.col("grupo") == "alto").row(0, named=True)
    assert t["dif_tendencia_pts_ano"] == pytest.approx(2.0, abs=0.3)
    assert t["p_tendencia_wcr"] < 0.05          # o bootstrap continua detectando (poder)
    _, testes = estudo_de_evento(painel, repeticoes=199)
    assert testes.filter(pl.col("grupo") == "alto")["p_conjunto_pre_wcr"].item() < 0.05


def test_sem_tendencia_pre_a_estimativa_fica_perto_de_zero(sintetico):
    t = tendencia_pre(sintetico, repeticoes=0)
    assert t["dif_tendencia_pts_ano"].abs().max() < 0.3


def test_intensidade_continua_e_amostras():
    estoque, municipios = painel_sintetico()
    indice = indexar(estoque)
    continua = next(e for e in ESPECIFICACOES if e.nome == "intensidade_continua")
    painel = montar_painel(indice, municipios, continua)
    assert list(painel.tratamento) == ["intensidade"]
    assert painel.tratamento["intensidade"].max() == pytest.approx(2.0)   # 20% / 10
    controle79 = next(e for e in ESPECIFICACOES if e.nome == "controle_sem_decreto")
    assert montar_painel(indice, municipios, controle79).n_municipios == 150   # todos os sem exposição são "sem decreto"


def test_dessazonalizar_resolve_sazonalidade_diferente_entre_grupos():
    # Sem efeito pré, mas o grupo alto tem sazonalidade própria (como nos dados reais).
    from emprego_rs.estimacao import dessazonalizar, fatores_sazonais

    estoque, municipios = painel_sintetico(sazonal_extra_alto=1.5)
    bruto = montar_painel(indexar(estoque), municipios, PRINCIPAL)
    _, testes_bruto = estudo_de_evento(bruto, repeticoes=199)
    assert testes_bruto.filter(pl.col("grupo") == "alto")["p_conjunto_pre_wcr"].item() < 0.05   # rejeita à toa

    ajustado = montar_painel(dessazonalizar(indexar(estoque), fatores_sazonais(estoque)), municipios, PRINCIPAL)
    coefs, testes = estudo_de_evento(ajustado, repeticoes=199)
    assert testes.filter(pl.col("grupo") == "alto")["p_conjunto_pre_wcr"].item() > 0.05
    pre = coefs.filter((pl.col("grupo") == "alto") & (pl.col("meses_desde_choque") < 0))["coef"]
    assert pre.abs().max() < 0.6
    # O efeito pós continua sendo recuperado depois do ajuste.
    mai24 = coefs.filter((pl.col("grupo") == "alto") & (pl.col("meses_desde_choque") == 1))["coef"].item()
    assert mai24 == pytest.approx(-5.0, abs=0.6)


def test_fator_sazonal_vale_zero_no_mes_de_referencia():
    from emprego_rs.estimacao import fatores_sazonais

    estoque, _ = painel_sintetico()
    fatores = fatores_sazonais(estoque)
    assert fatores.filter(pl.col("mes") == 4)["fator_nivel"].abs().max() == 0.0
    assert fatores.group_by("cod_ibge").len()["len"].unique().to_list() == [12]


def test_bootstrap_por_municipio_cobre_o_efeito(sintetico):
    coefs, _ = estudo_de_evento(sintetico, repeticoes=0, bootstrap_municipios=199)
    alto = coefs.filter((pl.col("grupo") == "alto") & (pl.col("meses_desde_choque") != 0))
    verdadeiro = [efeito_alto(k) for k in alto["meses_desde_choque"]]
    cobre = [lo <= v <= hi for v, lo, hi in zip(verdadeiro, alto["ic95_inf_boot"], alto["ic95_sup_boot"])]
    assert sum(cobre) / len(cobre) >= 0.85


def test_did_tem_pior_caso_do_bootstrap(sintetico):
    did = diferenca_em_diferencas(sintetico, repeticoes=0, bootstrap_municipios=199)
    linha = did.filter((pl.col("grupo") == "alto") & (pl.col("janela") == "mai-dez/2024")).row(0, named=True)
    assert linha["pior_caso_pts"] == linha["ic95_inf_boot"] < linha["coef"] < linha["ic95_sup_boot"]
    assert linha["pior_caso_empregos"] == pytest.approx(linha["pior_caso_pts"] / 100 * sintetico.estoque_ref["alto"])


def test_placebo_nao_acha_efeito_onde_nao_ha():
    # No painel sintético nada acontece antes de mai/2024: a enchente falsa de mai/2023 deve dar ~0.
    from emprego_rs.estimacao import placebo

    estoque, municipios = painel_sintetico(sazonal_extra_alto=1.5)
    _, testes, did = placebo(estoque, municipios, PRINCIPAL, repeticoes=199, bootstrap_municipios=199)
    alto = did.filter(pl.col("grupo") == "alto").row(0, named=True)
    assert abs(alto["coef"]) < 0.3 and alto["p_valor_wcr"] > 0.05
    assert testes.filter(pl.col("grupo") == "alto")["p_conjunto_pos_wcr"].item() > 0.01


def test_estoque_ajustado_rais_bate_em_cada_dezembro():
    estoque = pl.DataFrame({
        "cod_ibge": [1] * len(MESES), "competencia": MESES, "estoque": [1000.0] * len(MESES),
    })
    rais = pl.DataFrame({"cod_ibge": [1, 1], "ano": [2024, 2025], "estoque_rais": [1120.0, 1060.0]})
    b = dict(estoque_ajustado_rais(estoque, rais).select("competencia", "estoque").iter_rows())
    assert b[date(2023, 12, 1)] == 1000.0                   # até dez/2023 nada muda
    assert b[date(2024, 6, 1)] == pytest.approx(1060.0)     # metade da diferença de 2024
    assert b[date(2024, 12, 1)] == pytest.approx(1120.0)    # = RAIS 2024
    assert b[date(2025, 12, 1)] == pytest.approx(1060.0)    # = RAIS 2025
    assert b[date(2026, 9, 1)] == pytest.approx(1060.0)     # 2026: mantém a correção de 2025


# ------------------------------ página 3 -------------------------------------
SAZONAL = {m: 0.03 * math.sin(2 * math.pi * m / 12) for m in range(1, 13)}


def serie_secao(choque_ate: date | None = None, nivel_choque: float = 0.95, tendencia: float = 0.003):
    """Pré: tendência + sazonalidade. Pós: só sazonalidade (sem tendência), com choque opcional."""
    def log_estoque(i, mes):
        t = min(i, REF)                       # a tendência para em abr/2024
        return math.log(1000) + tendencia * t + SAZONAL[mes.month]
    estoques, saldos = [], []
    anterior = math.exp(math.log(1000) - tendencia + SAZONAL[12])   # dez/2021
    for i, mes in enumerate(MESES):
        e = math.exp(log_estoque(i, mes))
        if choque_ate and REFERENCIA < mes <= choque_ate:
            e *= nivel_choque
        elif choque_ate and mes > choque_ate:
            e *= 1.001                        # recuperação um pouco acima (evita empate em zero)
        estoques.append(e)
        saldos.append(e - anterior)
        anterior = e
    return pl.DataFrame({"competencia": MESES, "estoque": estoques, "saldo": saldos})


def test_gap_e_zero_sem_choque_mesmo_com_tendencia_no_pre():
    # O crescimento médio do pré é retirado do perfil: sem choque, o gap fica em zero.
    gap = gap_sazonal(serie_secao())
    assert gap["gap_sazonal"].abs().max() < 0.01


def test_gap_mede_o_choque_e_o_mes_da_recuperacao():
    gap = gap_sazonal(serie_secao(choque_ate=date(2024, 8, 1)))
    durante = gap.filter(pl.col("competencia").is_between(date(2024, 5, 1), date(2024, 8, 1)))["gap_sazonal"]
    assert durante.max() < -4 and durante.min() > -6           # -5% ≈ -5 pontos
    r = recuperacao(gap)
    assert r["mes_inicio_queda"] == date(2024, 5, 1)
    assert r["meses_ate_recuperar"] == 5                       # set/2024 (mai = 1, ..., set = 5)
    assert r["queda_max_pts"] < -4


def _gap_de(valores_pos_abr24: list[float]) -> pl.DataFrame:
    """Série de gap pronta: abr/2024 = 0 e depois os valores dados, mês a mês."""
    meses = [m for m in MESES if m >= REFERENCIA][: len(valores_pos_abr24) + 1]
    return pl.DataFrame({"competencia": meses, "gap_sazonal": [0.0] + valores_pos_abr24})


def test_queda_maxima_so_dentro_do_episodio():
    # Cai em mai/24 (-2), recupera em ago/24 por 3 meses; depois uma queda maior em 2025 (-5) não conta.
    g = _gap_de([-2.0, -1.0, 0.5, 0.5, 0.5, 0.5, 0.5, 0.5, 0.5, -5.0, -5.0])
    r = recuperacao(g)
    assert (r["queda_max_pts"], r["mes_do_minimo"], r["meses_ate_recuperar"]) == (-2.0, date(2024, 5, 1), 3)


def test_queda_que_so_comeca_depois_de_dez2024_e_sem_queda_no_choque():
    g = _gap_de([0.2] * 8 + [-4.0, -4.0, -4.0])          # primeiro gap negativo em jan/2025
    r = recuperacao(g)
    assert r["sem_queda"] is True and r["queda_max_pts"] == 0.0


def test_episodio_pode_comecar_ate_dez2024():
    g = _gap_de([0.1] * 7 + [-1.5, 0.3, 0.3, 0.3])       # gap negativo em dez/2024
    r = recuperacao(g)
    assert (r["mes_inicio_queda"], r["queda_max_pts"], r["meses_ate_recuperar"]) == (date(2024, 12, 1), -1.5, 9)


def test_secao_que_nunca_recupera():
    gap = gap_sazonal(serie_secao(choque_ate=date(2026, 9, 1)))
    r = recuperacao(gap)
    assert (r["recuperado"], r["meses_ate_recuperar"]) == (False, None)


def test_estoque_nao_positivo_no_pre_deixa_gap_nulo():
    serie = serie_secao().with_columns(
        pl.when(pl.col("competencia") == date(2023, 3, 1)).then(0.0).otherwise(pl.col("estoque")).alias("estoque")
    )
    gap = gap_sazonal(serie)
    assert gap["gap_sazonal"].null_count() == gap.height
    assert recuperacao(gap)["recuperado"] is None
