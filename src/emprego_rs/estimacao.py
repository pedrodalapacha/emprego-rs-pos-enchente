"""Fase 4: estimação das páginas 3 (setores) e 4 (atingidos × sem exposição direta).

Funções puras sobre DataFrames (sem banco), para poderem ser testadas num
painel sintético com efeito conhecido. O script scripts/estimar_efeitos.py lê
o banco, chama estas funções e grava as tabelas relatorio.res_*.

Página 4 — modelo (estudo de evento), município m, mês t:

    índice_mt = α_m + λ_t + Σ_g Σ_{k ≠ ref} β_{g,k} · D_{g,m} · 1[t = k] + ε_mt

- índice_mt = 100 × estoque_mt / estoque_m,ref (ref = abr/2024 = 100), DESSAZONALIZADO
  por município (perfil fixo do pré; ver fatores_sazonais), exceto na versão
  "sem_dessazonalizar", mantida para transparência;
- α_m e λ_t: efeitos fixos de município e de mês;
- D_{g,m}: 1 se o município está no grupo g (ou a intensidade, na versão contínua);
- β_{g,k}: quantos pontos do índice o grupo g está acima (+) ou abaixo (−) do
  controle no mês k, em relação ao mês de referência;
- pesos: estoque do mês de referência (exceto na versão sem ponderação).

Incerteza (decisões de 30/11/2026, depois de testes em painel sintético):
- testes de hipótese: bootstrap wild cluster RESTRITO (WCR), porque o erro
  agrupado analítico rejeita demais com poucos municípios tratados;
- intervalos: bootstrap POR MUNICÍPIO (reamostra municípios com reposição), que dá
  intervalos para todos os coeficientes de uma vez.

Os efeitos fixos de município são removidos subtraindo a média de cada
município (teorema de Frisch-Waugh-Lovell). Isso é exato porque o painel é
balanceado e o peso é constante dentro de cada município.

Página 3 — gap sazonal por seção (fórmula aprovada em 30/11/2026):
    r_t = ln E_t − ln E_{t−1}, só no período pré (jan/2022 a abr/2024)
    r̄_m = média de r_t nos meses t do mês do calendário m
    f_m = r̄_m − média dos 12 r̄_m        (tira o crescimento médio)
    índice esperado_t = 100 · exp(Σ_{k = mai/24..t} f_{mês(k)})
    gap_t = 100 · E_t / E_abr/24 − índice esperado_t
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import date

import numpy as np
import polars as pl
from scipy import stats

REFERENCIA = date(2024, 4, 1)          # último mês antes da enchente (índice = 100)
INICIO_PRE = date(2022, 1, 1)
JANELAS = {                            # janelas da diferença em diferenças (aprovadas)
    "mai-dez/2024": (date(2024, 5, 1), date(2024, 12, 1)),
    "2025": (date(2025, 1, 1), date(2025, 12, 1)),
    "jan-set/2026": (date(2026, 1, 1), date(2026, 9, 1)),
}
# Placebo fora da amostra: enchente falsa em mai/2023, sazonalidade só de jan/2022 a abr/2023.
PLACEBO_REFERENCIA = date(2023, 4, 1)
PLACEBO_FIM = date(2024, 4, 1)
PLACEBO_JANELAS = {"mai/2023-abr/2024 (placebo)": (date(2023, 5, 1), PLACEBO_FIM)}

LIMITE_AMOSTRA_PEQUENA = 1_000         # estoque de abr/2024 abaixo disso: série ruidosa
MESES_PARA_RECUPERAR = 3               # gap >= 0 por 3 meses seguidos


class ErroEstimacao(ValueError):
    """Dados de entrada fora do formato esperado."""


# =============================================================================
# Especificações (página 4)
# =============================================================================
@dataclass(frozen=True)
class Especificacao:
    nome: str
    ordem: int
    descricao: str
    variavel_grupo: str        # coluna da dim_municipio que define os grupos (ou "intensidade")
    tratados: tuple[str, ...]  # valores tratados dessa coluna (vazio na versão contínua)
    controle: str              # descrição do grupo de comparação
    amostra: str = "todos os municípios"
    ponderar: bool = True
    estoque: str = "A"         # A = âncora única (principal); B = ajustado à RAIS em cada dezembro
    dessazonalizar: bool = True
    lado_a_lado: bool = False  # mostrar junto da principal na página 4
    excluir: str | None = None  # regra de amostra (ver _filtro_amostra)


_PRINCIPAL = dict(variavel_grupo="grupo_exposicao", tratados=("alto", "baixo"), controle="sem exposição direta")

ESPECIFICACOES = (
    Especificacao("principal", 1, "Definição principal: % dos empregos na mancha (Ipea), corte de 10%", **_PRINCIPAL),
    Especificacao("estoque_ajustado_rais", 2,
                  "Igual à principal, com o estoque ajustado à RAIS de dez/2024 e dez/2025",
                  estoque="B", lado_a_lado=True, **_PRINCIPAL),
    Especificacao("sem_dessazonalizar", 3,
                  "Igual à principal, SEM remover a sazonalidade de cada município (transparência)",
                  dessazonalizar=False, **_PRINCIPAL),
    Especificacao("corte_5", 4, "Corte de 5% dos empregos na mancha",
                  "grupo_exposicao_corte5", ("alto", "baixo"), "sem exposição direta"),
    Especificacao("intensidade_continua", 5, "Intensidade contínua: efeito de +10 p.p. de empregos na mancha",
                  "intensidade", (), "intensidade zero"),
    Especificacao("populacao_mancha", 6, "Grupos pela % da população na mancha (IBGE): alto >= 5%, baixo > 0",
                  "grupo_populacao", ("alto", "baixo"), "sem população na mancha"),
    Especificacao("decreto", 7, "Grupos pelo Decreto RS 57.626: calamidade e emergência",
                  "decreto_estadual", ("calamidade", "emergencia"), "sem decreto"),
    Especificacao("sem_porto_alegre", 8, "Principal, sem Porto Alegre",
                  amostra="sem Porto Alegre", excluir="porto_alegre", **_PRINCIPAL),
    Especificacao("sem_enchente_set2023", 9, "Principal, sem os 20 municípios da enchente de set/2023",
                  amostra="sem os 20 de set/2023", excluir="set2023", **_PRINCIPAL),
    Especificacao("controle_sem_decreto", 10, "Principal, com controle só nos 79 municípios sem decreto",
                  "grupo_exposicao", ("alto", "baixo"), "79 sem decreto",
                  amostra="sem os municípios com decreto e sem exposição direta", excluir="controle_com_decreto"),
    Especificacao("sem_ponderacao", 11, "Principal, sem ponderação por emprego (cada município pesa igual)",
                  ponderar=False, **_PRINCIPAL),
)


def _filtro_amostra(municipios: pl.DataFrame, regra: str | None) -> pl.DataFrame:
    if regra is None:
        return municipios
    if regra == "porto_alegre":
        return municipios.filter(pl.col("cod_ibge") != 4314902)
    if regra == "set2023":
        return municipios.filter(~pl.col("calamidade_set2023"))
    if regra == "controle_com_decreto":
        return municipios.filter(
            (pl.col("grupo_exposicao") != "sem_exposicao_direta") | (pl.col("decreto_estadual") == "sem_decreto")
        )
    raise ErroEstimacao(f"regra de amostra desconhecida: {regra}")


def preparar_municipios(municipios: pl.DataFrame) -> pl.DataFrame:
    """Acrescenta as colunas derivadas usadas pelas especificações."""
    return municipios.with_columns(
        (pl.col("pct_vinc_mancha").fill_null(0) / 10).alias("intensidade"),
        pl.when(pl.col("pct_pop_mancha").fill_null(0) >= 5).then(pl.lit("alto"))
        .when(pl.col("pct_pop_mancha").fill_null(0) > 0).then(pl.lit("baixo"))
        .otherwise(pl.lit("sem_populacao_na_mancha")).alias("grupo_populacao"),
    )


# =============================================================================
# Estoque, índice e sazonalidade
# =============================================================================
def estoque_ajustado_rais(estoque: pl.DataFrame, rais: pl.DataFrame) -> pl.DataFrame:
    """Estoque B: ajusta o estoque A à RAIS de cada dezembro (2024 e 2025), por município.

    estoque (cod_ibge, competencia, estoque) é o estoque A (âncora única em dez/2023).
    rais (cod_ibge, ano, estoque_rais) tem a RAIS tipo CLT de cada ano.
    A diferença d_Y = RAIS_Y − A(dez/Y) é distribuída em linha reta ao longo dos
    meses do ano: em 2024, a correção vai de 0 (dez/23) a d_2024 (dez/24); em 2025,
    de d_2024 a d_2025; em 2026 fica d_2025. Até dez/2023 nada muda.
    """
    dez = (
        estoque.filter(pl.col("competencia").dt.month() == 12)
        .with_columns(pl.col("competencia").dt.year().alias("ano"))
        .join(rais, on=["cod_ibge", "ano"], how="left")
        .with_columns((pl.col("estoque_rais").fill_null(0) - pl.col("estoque")).alias("d"))
        .select("cod_ibge", "ano", "d")
    )
    d24 = dez.filter(pl.col("ano") == 2024).select("cod_ibge", pl.col("d").alias("d24"))
    d25 = dez.filter(pl.col("ano") == 2025).select("cod_ibge", pl.col("d").alias("d25"))
    ano, mes = pl.col("competencia").dt.year(), pl.col("competencia").dt.month()
    return (
        estoque.join(d24, on="cod_ibge", how="left").join(d25, on="cod_ibge", how="left")
        .with_columns(pl.col("d24").fill_null(0), pl.col("d25").fill_null(0))
        .with_columns(
            pl.when(ano <= 2023).then(0.0)
            .when(ano == 2024).then(pl.col("d24") * mes / 12)
            .when(ano == 2025).then(pl.col("d24") + (pl.col("d25") - pl.col("d24")) * mes / 12)
            .otherwise(pl.col("d25")).alias("correcao")
        )
        .with_columns((pl.col("estoque") + pl.col("correcao")).alias("estoque"))
        .select("cod_ibge", "competencia", "estoque")
    )


def indexar(estoque: pl.DataFrame, referencia: date = REFERENCIA) -> pl.DataFrame:
    """(cod_ibge, competencia, estoque) -> + estoque_ref (mês de referência) e indice (referência = 100)."""
    ref = estoque.filter(pl.col("competencia") == referencia).select("cod_ibge", pl.col("estoque").alias("estoque_ref"))
    if ref.filter(pl.col("estoque_ref") <= 0).height:
        raise ErroEstimacao(f"município com estoque <= 0 em {referencia}")
    return estoque.select("cod_ibge", "competencia", "estoque").join(ref, on="cod_ibge").with_columns(
        (100 * pl.col("estoque") / pl.col("estoque_ref")).alias("indice")
    )


def fatores_sazonais(estoque: pl.DataFrame, fim: date = REFERENCIA, inicio: date = INICIO_PRE) -> pl.DataFrame:
    """Perfil sazonal FIXO de cada município, estimado só entre `inicio` e `fim`.

    estoque (cod_ibge, competencia, estoque, saldo). Mesma fórmula da página 3:
        r_t = ln E_t − ln(E_t − saldo_t)          (E_t − saldo_t = estoque do mês anterior)
        f_m = média de r_t no mês do calendário m − média dos 12 meses
    e o fator de NÍVEL L(m) = soma de f do mês seguinte ao de `fim` até m, que é
    periódico (os f somam zero) e vale 0 no mês do calendário de `fim`. Devolve
    (cod_ibge, mes, fator_nivel). Município com estoque não positivo no período
    fica sem ajuste (L = 0).
    """
    janela = estoque.filter(pl.col("competencia").is_between(inicio, fim)).with_columns(
        (pl.col("estoque") - pl.col("saldo")).alias("anterior"), pl.col("competencia").dt.month().alias("mes"))
    invalidos = set(janela.filter((pl.col("estoque") <= 0) | (pl.col("anterior") <= 0))["cod_ibge"].to_list())
    perfil = (
        janela.filter(~pl.col("cod_ibge").is_in(list(invalidos)))
        .with_columns((pl.col("estoque").log() - pl.col("anterior").log()).alias("r"))
        .group_by("cod_ibge", "mes").agg(pl.col("r").mean())
    )
    meses_por_municipio = perfil.group_by("cod_ibge").len()
    if meses_por_municipio.height and meses_por_municipio["len"].min() < 12:
        raise ErroEstimacao("o período do perfil sazonal precisa cobrir os 12 meses do calendário")
    perfil = perfil.with_columns((pl.col("r") - pl.col("r").mean().over("cod_ibge")).alias("f"))
    ordem = [(fim.month + i - 1) % 12 + 1 for i in range(1, 12)]   # do mês seguinte ao de `fim` em diante
    linhas = []
    for (cod,), p in perfil.group_by("cod_ibge"):
        f = dict(zip(p["mes"].to_list(), p["f"].to_list()))
        acumulado, nivel = 0.0, {fim.month: 0.0}
        for m in ordem:
            acumulado += f[m]
            nivel[m] = acumulado
        linhas += [(cod, m, nivel[m]) for m in range(1, 13)]
    linhas += [(cod, m, 0.0) for cod in invalidos for m in range(1, 13)]
    return pl.DataFrame(linhas, schema={"cod_ibge": estoque.schema["cod_ibge"], "mes": pl.Int8, "fator_nivel": pl.Float64},
                        orient="row")


def dessazonalizar(indice: pl.DataFrame, fatores: pl.DataFrame) -> pl.DataFrame:
    """indice / exp(L(mês)). No mês de referência L = 0, então o índice continua 100 ali."""
    return (
        indice.with_columns(pl.col("competencia").dt.month().cast(pl.Int8).alias("mes"))
        .join(fatores, on=["cod_ibge", "mes"], how="left")
        .with_columns((pl.col("indice") / pl.col("fator_nivel").fill_null(0).exp()).alias("indice"))
        .drop("mes", "fator_nivel")
    )


# =============================================================================
# Núcleo das regressões
# =============================================================================
@dataclass
class _Painel:
    y: np.ndarray
    peso: np.ndarray
    unidade: np.ndarray       # código do município (para agrupar o erro)
    meses: list[date]         # meses em ordem
    t: np.ndarray             # posição do mês (0..T-1)
    tratamento: dict[str, np.ndarray]   # nome -> D_m (0/1 ou intensidade), por linha
    estoque_ref: dict[str, float]       # nome -> soma de D_m × estoque_ref (para converter em empregos)
    n_municipios: int
    referencia: date = REFERENCIA


def montar_painel(indice: pl.DataFrame, municipios: pl.DataFrame, espec: Especificacao,
                  referencia: date = REFERENCIA) -> _Painel:
    """Junta o índice com os grupos da especificação e aplica a amostra."""
    muni = _filtro_amostra(preparar_municipios(municipios), espec.excluir)
    df = indice.join(muni, on="cod_ibge", how="inner").sort("cod_ibge", "competencia")
    meses = sorted(df["competencia"].unique().to_list())
    por_unidade = df.group_by("cod_ibge").len()
    if por_unidade["len"].n_unique() != 1 or por_unidade["len"][0] != len(meses):
        raise ErroEstimacao("painel desbalanceado: todo município precisa ter todos os meses")

    ref = df.filter(pl.col("competencia") == referencia)
    estoque_ref_m = ref["estoque_ref"].to_numpy().astype(float)
    if espec.variavel_grupo == "intensidade":
        tratamento = {"intensidade": df["intensidade"].to_numpy().astype(float)}
        estoque_ref = {"intensidade": float((estoque_ref_m * ref["intensidade"].to_numpy()).sum())}
    else:
        tratamento = {g: (df[espec.variavel_grupo] == g).to_numpy().astype(float) for g in espec.tratados}
        estoque_ref = {g: float(estoque_ref_m[(ref[espec.variavel_grupo] == g).to_numpy()].sum())
                       for g in espec.tratados}
    posicao = {m: i for i, m in enumerate(meses)}
    return _Painel(
        y=df["indice"].to_numpy().astype(float),
        peso=(df["estoque_ref"].to_numpy().astype(float) if espec.ponderar else np.ones(df.height)),
        unidade=df["cod_ibge"].to_numpy(),
        meses=meses,
        t=np.array([posicao[m] for m in df["competencia"].to_list()]),
        tratamento=tratamento,
        estoque_ref=estoque_ref,
        n_municipios=df["cod_ibge"].n_unique(),
        referencia=referencia,
    )


def _tirar_media_do_municipio(matriz: np.ndarray, unidade: np.ndarray) -> np.ndarray:
    """Subtrai a média de cada município (remove o efeito fixo de município)."""
    _, ids = np.unique(unidade, return_inverse=True)
    contagem = np.bincount(ids)
    if matriz.ndim == 1:
        return matriz - (np.bincount(ids, weights=matriz) / contagem)[ids]
    medias = np.column_stack([np.bincount(ids, weights=matriz[:, j]) / contagem for j in range(matriz.shape[1])])
    return matriz - medias[ids]


@dataclass
class Ajuste:
    """Resultado de uma regressão WLS com erro-padrão agrupado (cluster)."""
    params: np.ndarray
    cov: np.ndarray
    n_grupos: int
    dados: tuple | None = None   # (y, X, peso, grupo) já sem a média do município

    @property
    def bse(self) -> np.ndarray:
        return np.sqrt(np.diag(self.cov))

    @property
    def pvalues(self) -> np.ndarray:
        return 2 * stats.norm.sf(np.abs(self.params / self.bse))

    def teste_conjunto(self, indices: list[int]) -> float:
        """p-valor analítico de H0: todos esses coeficientes = 0 (F com q e G−1 graus de liberdade)."""
        b = self.params[indices]
        V = self.cov[np.ix_(indices, indices)]
        q = len(indices)
        return float(stats.f.sf(float(b @ np.linalg.solve(V, b)) / q, q, self.n_grupos - 1))


def wls_cluster(y: np.ndarray, X: np.ndarray, peso: np.ndarray, grupo: np.ndarray) -> Ajuste:
    """WLS pelas equações normais (k pequeno) + variância agrupada por `grupo`.

    V = c · A · (Σ_g s_g s_gᵀ) · A, com A = (XᵀWX)⁻¹, s_g = Σ_{i∈g} x_i w_i u_i e
    c = G/(G−1) · (N−1)/(N−K): a mesma correção de amostra pequena do
    statsmodels e do Stata (conferida em tests/test_estimacao.py). Os efeitos fixos
    de município, absorvidos antes, ficam dentro dos grupos e não entram em K.
    """
    Xw = X * peso[:, None]
    A = np.linalg.inv(X.T @ Xw)
    beta = A @ (Xw.T @ y)
    u = y - X @ beta
    _, ids = np.unique(grupo, return_inverse=True)
    G = ids.max() + 1
    escores = np.zeros((G, X.shape[1]))
    np.add.at(escores, ids, Xw * u[:, None])
    n, k = X.shape
    c = G / (G - 1) * (n - 1) / (n - k)
    return Ajuste(params=beta, cov=c * A @ (escores.T @ escores) @ A, n_grupos=int(G))


def _ordenar_por_grupo(grupo: np.ndarray):
    _, ids = np.unique(grupo, return_inverse=True)
    ordem = np.argsort(ids, kind="stable")
    inicio = np.searchsorted(ids[ordem], np.arange(ids.max() + 1))
    return ids, ordem, inicio


PESOS_WEBB = np.array([-math.sqrt(1.5), -1.0, -math.sqrt(0.5), math.sqrt(0.5), 1.0, math.sqrt(1.5)])


def bootstrap_wild_restrito(
    y: np.ndarray, X: np.ndarray, peso: np.ndarray, grupo: np.ndarray, testados: list[int],
    repeticoes: int = 999, semente: int = 2024,
) -> float:
    """p-valor do wild cluster bootstrap RESTRITO (WCR) para H0: coeficientes `testados` = 0.

    Por que existe: com poucos municípios tratados (e Porto Alegre pesando muito),
    o erro-padrão agrupado subestima a variância e os testes rejeitam demais. Num
    painel sintético sem efeito, o F dos 27 coeficientes pré rejeitou 80% das vezes
    a 5%; o WCR, 2%. O WCR (pesos de Webb, MacKinnon & Webb) gera a distribuição
    da estatística sob H0 mantendo a dependência dentro de cada município.

    Passos: (1) estatística de Wald agrupada W no modelo completo; (2) modelo
    restrito (sem as colunas testadas): ajuste ŷ_r e resíduo u_r; (3) em cada
    repetição, y* = ŷ_r + v_g · u_r, com um peso de Webb v_g por município;
    (4) W* no modelo completo; p = (1 + #{W* >= W}) / (B + 1).

    Atalho de cálculo (álgebra exata, conferida contra a versão direta nos testes):
    tudo é somado por município uma vez só. Com M = XW·A[testados]ᵀ,
        β* = β₀ + A·S_rᵀ·v              (S_r: somas de XW·u_r por município)
        z*_g = m_g + v_g·r_g − P_g·β*   (m_g, r_g, P_g: somas de M·ŷ_r, M·u_r, M·xᵀ)
    e a variância agrupada dos coeficientes testados é c·Σ_g z*_g z*_gᵀ.
    """
    ids, ordem, inicio_grupo = _ordenar_por_grupo(grupo)
    G = ids.max() + 1
    n, k = X.shape
    q = len(testados)
    c = G / (G - 1) * (n - 1) / (n - k)
    Xw = X * peso[:, None]
    A = np.linalg.inv(X.T @ Xw)
    M = Xw @ A[testados, :].T                        # n × q: liga resíduo -> coeficientes testados

    def soma_por_municipio(matriz: np.ndarray) -> np.ndarray:
        return np.add.reduceat(matriz[ordem], inicio_grupo, axis=0)

    def wald(b: np.ndarray, Z: np.ndarray) -> np.ndarray:   # b: q × B ; Z: G × q × B
        V = c * np.einsum("gqb,grb->bqr", Z, Z)
        return np.einsum("qb,bq->b", b, np.linalg.solve(V, b.T[:, :, None])[:, :, 0])

    beta = A @ (Xw.T @ y)
    u = y - X @ beta
    w_obs = wald(beta[testados][:, None], soma_por_municipio(M * u[:, None])[:, :, None])[0]

    livres = [j for j in range(k) if j not in set(testados)]
    Xr = X[:, livres]
    beta_r = np.linalg.solve(Xr.T @ (Xr * peso[:, None]), (Xr * peso[:, None]).T @ y)
    ajustado_r = Xr @ beta_r
    residuo_r = y - ajustado_r
    S_r = soma_por_municipio(Xw * residuo_r[:, None])                 # G × k
    beta0 = A @ (Xw.T @ ajustado_r)                                   # k
    m = soma_por_municipio(M * ajustado_r[:, None])                   # G × q
    r = soma_por_municipio(M * residuo_r[:, None])                    # G × q
    P = np.stack([soma_por_municipio(M[:, j:j + 1] * X) for j in range(q)], axis=1)   # G × q × k

    rng = np.random.default_rng(semente)
    acima = 0
    for inicio in range(0, repeticoes, 100):
        b = min(100, repeticoes - inicio)
        v = rng.choice(PESOS_WEBB, size=(G, b))
        beta_b = beta0[:, None] + A @ (S_r.T @ v)                       # k × B
        Z = m[:, :, None] + v[:, None, :] * r[:, :, None] - np.einsum("gqk,kb->gqb", P, beta_b)
        acima += int((wald(beta_b[testados], Z) >= w_obs).sum())
    return (1 + acima) / (repeticoes + 1)


def bootstrap_por_municipio(modelo: Ajuste, indices: list[int], repeticoes: int = 999,
                            semente: int = 2024) -> tuple[np.ndarray, int]:
    """Bootstrap de pares por município: reamostra municípios com reposição e reestima.

    Devolve (coeficientes × repetições válidas, nº de repetições descartadas por
    matriz singular, ex.: nenhum município de um grupo sorteado).

    Atalho exato: com os dados já sem a média do município, a contribuição de cada
    município é fixa (C_g = X_gᵀ W X_g, d_g = X_gᵀ W y_g). Numa reamostragem, o
    município g aparece c_g vezes, então β* = (Σ c_g C_g)⁻¹ (Σ c_g d_g). Várias
    repetições viram um único produto de matrizes (C empilhado × contagens).
    """
    y, X, peso, grupo = modelo.dados
    ids, ordem, inicio = _ordenar_por_grupo(grupo)
    G = ids.max() + 1
    k = X.shape[1]
    fim = np.append(inicio[1:], len(ids))
    Xs, ys, ws = X[ordem], y[ordem], peso[ordem]
    C = np.empty((G, k, k))
    d = np.empty((G, k))
    for g in range(G):
        bloco, wb = Xs[inicio[g]:fim[g]], ws[inicio[g]:fim[g]]
        C[g] = bloco.T @ (bloco * wb[:, None])
        d[g] = (bloco * wb[:, None]).T @ ys[inicio[g]:fim[g]]
    C_plano = C.reshape(G, k * k)
    rng = np.random.default_rng(semente)
    resultados, descartadas = [], 0
    for ini in range(0, repeticoes, 200):
        b = min(200, repeticoes - ini)
        contagem = rng.multinomial(G, np.full(G, 1 / G), size=b).T.astype(float)   # G × b
        XtX = (C_plano.T @ contagem).T.reshape(b, k, k)
        Xty = (d.T @ contagem).T
        for j in range(b):
            try:
                resultados.append(np.linalg.solve(XtX[j], Xty[j])[indices])
            except np.linalg.LinAlgError:
                descartadas += 1
    return np.array(resultados), descartadas


def _ajustar(p: _Painel, colunas: dict[str, np.ndarray], linhas: np.ndarray | None = None):
    """WLS com efeitos fixos de município (via média) e de mês (dummies), erro agrupado por município."""
    sel = np.ones(len(p.y), bool) if linhas is None else linhas
    t = p.t[sel]
    meses_usados = np.unique(t)
    dummies_mes = np.column_stack([(t == k).astype(float) for k in meses_usados[1:]])
    nomes = list(colunas)
    X = np.column_stack([dummies_mes] + [colunas[n][sel] for n in nomes])
    unidade = p.unidade[sel]
    y = _tirar_media_do_municipio(p.y[sel], unidade)
    X = _tirar_media_do_municipio(X, unidade)
    modelo = wls_cluster(y, X, p.peso[sel], unidade)
    deslocamento = dummies_mes.shape[1]
    modelo.dados = (y, X, p.peso[sel], unidade)   # reaproveitado pelos bootstraps
    return modelo, {n: deslocamento + i for i, n in enumerate(nomes)}


def _p_wcr(modelo: Ajuste, testados: list[int], repeticoes: int) -> float:
    y, X, peso, unidade = modelo.dados
    return bootstrap_wild_restrito(y, X, peso, unidade, testados, repeticoes)


def _linha_resultado(modelo, posicao: int, estoque_ref: float) -> dict:
    coef, ep = float(modelo.params[posicao]), float(modelo.bse[posicao])
    return {
        "coef": coef, "ep": ep, "ic95_inf": coef - 1.96 * ep, "ic95_sup": coef + 1.96 * ep,
        "p_valor": float(modelo.pvalues[posicao]),
        "empregos_equivalentes": coef / 100 * estoque_ref,
    }


def _intervalos_bootstrap(modelo: Ajuste, posicoes: list[int], repeticoes: int) -> tuple[np.ndarray, np.ndarray, int]:
    """Percentis 2,5% e 97,5% do bootstrap por município (NaN se repeticoes = 0)."""
    if not repeticoes:
        vazio = np.full(len(posicoes), np.nan)
        return vazio, vazio, 0
    amostras, descartadas = bootstrap_por_municipio(modelo, posicoes, repeticoes)
    inf, sup = np.percentile(amostras, [2.5, 97.5], axis=0)
    return inf, sup, descartadas


def estudo_de_evento(p: _Painel, repeticoes: int = 999, bootstrap_municipios: int = 0,
                     testar_pos: bool = False) -> tuple[pl.DataFrame, pl.DataFrame]:
    """Coeficientes mês a mês (mês de referência omitido) e testes conjuntos.

    ic95_inf/sup: analíticos (erro agrupado; podem ser estreitos demais).
    ic95_inf_boot/sup_boot: bootstrap por município (os confiáveis).
    p_conjunto_pre(_wcr): H0 = todos os coeficientes antes da referência = 0.
    p_conjunto_pos(_wcr) (só com testar_pos): H0 = todos os coeficientes depois = 0 (usado no placebo).
    repeticoes = 0 pula o WCR; bootstrap_municipios = 0 pula os intervalos de bootstrap.
    """
    ref = p.meses.index(p.referencia)
    colunas = {
        f"{g}|{k}": p.tratamento[g] * (p.t == k)
        for g in p.tratamento for k in range(len(p.meses)) if k != ref
    }
    modelo, pos = _ajustar(p, colunas)
    posicoes = list(pos.values())
    inf_b, sup_b, _ = _intervalos_bootstrap(modelo, posicoes, bootstrap_municipios)
    boot = {nome: (inf_b[i], sup_b[i]) for i, nome in enumerate(pos)}
    linhas, testes = [], []
    for g in p.tratamento:
        for k in range(len(p.meses)):
            if k == ref:
                linhas.append({"grupo": g, "competencia": p.meses[k], "meses_desde_choque": 0, "coef": 0.0,
                               "ep": 0.0, "ic95_inf": 0.0, "ic95_sup": 0.0, "p_valor": None,
                               "empregos_equivalentes": 0.0, "ic95_inf_boot": 0.0, "ic95_sup_boot": 0.0})
                continue
            nome = f"{g}|{k}"
            linhas.append({"grupo": g, "competencia": p.meses[k], "meses_desde_choque": k - ref,
                           **_linha_resultado(modelo, pos[nome], p.estoque_ref[g]),
                           "ic95_inf_boot": float(boot[nome][0]), "ic95_sup_boot": float(boot[nome][1])})
        pre = [pos[f"{g}|{k}"] for k in range(ref)]
        teste = {"grupo": g, "n_coef_pre": len(pre), "p_conjunto_pre": modelo.teste_conjunto(pre),
                 "p_conjunto_pre_wcr": _p_wcr(modelo, pre, repeticoes) if repeticoes else None}
        if testar_pos:
            depois = [pos[f"{g}|{k}"] for k in range(ref + 1, len(p.meses))]
            teste |= {"p_conjunto_pos": modelo.teste_conjunto(depois),
                      "p_conjunto_pos_wcr": _p_wcr(modelo, depois, repeticoes) if repeticoes else None}
        testes.append(teste)
    return pl.DataFrame(linhas), pl.DataFrame(testes)


def diferenca_em_diferencas(p: _Painel, repeticoes: int = 999, bootstrap_municipios: int = 0,
                            janelas: dict | None = None) -> pl.DataFrame:
    """Efeito médio em cada janela pós (meses pré = referência).

    p_valor_wcr (bootstrap WCR) é o p-valor confiável; ic95_*_boot (bootstrap por
    município) é o intervalo confiável. pior_caso_pts = limite inferior do
    intervalo de bootstrap: a maior perda relativa compatível com os dados.
    """
    janelas = JANELAS if janelas is None else janelas
    colunas = {}
    for g in p.tratamento:
        for janela, (ini, fim) in janelas.items():
            no_intervalo = np.array([ini <= m <= fim for m in p.meses])
            colunas[f"{g}|{janela}"] = p.tratamento[g] * no_intervalo[p.t]
    modelo, pos = _ajustar(p, colunas)
    nomes = list(pos)
    inf_b, sup_b, _ = _intervalos_bootstrap(modelo, [pos[n] for n in nomes], bootstrap_municipios)
    linhas = []
    for g in p.tratamento:
        for i, janela in enumerate(janelas):
            nome = f"{g}|{janela}"
            j = nomes.index(nome)
            linhas.append({
                "grupo": g, "janela": janela, "ordem_janela": i + 1, "n_municipios": p.n_municipios,
                **_linha_resultado(modelo, pos[nome], p.estoque_ref[g]),
                "p_valor_wcr": _p_wcr(modelo, [pos[nome]], repeticoes) if repeticoes else None,
                "ic95_inf_boot": float(inf_b[j]), "ic95_sup_boot": float(sup_b[j]),
                "pior_caso_pts": float(inf_b[j]),
                "pior_caso_empregos": float(inf_b[j]) / 100 * p.estoque_ref[g],
            })
    return pl.DataFrame(linhas)


def tendencia_pre(p: _Painel, repeticoes: int = 999) -> pl.DataFrame:
    """Diferença de tendência linear antes da referência, em pontos por ano."""
    ref = p.meses.index(p.referencia)
    linhas = p.t <= ref
    colunas = {g: p.tratamento[g] * p.t for g in p.tratamento}
    modelo, pos = _ajustar(p, colunas, linhas)
    return pl.DataFrame([
        {"grupo": g, "dif_tendencia_pts_ano": float(modelo.params[pos[g]]) * 12,
         "ep_tendencia": float(modelo.bse[pos[g]]) * 12, "p_tendencia": float(modelo.pvalues[pos[g]]),
         "p_tendencia_wcr": _p_wcr(modelo, [pos[g]], repeticoes) if repeticoes else None}
        for g in p.tratamento
    ])


def placebo(estoque: pl.DataFrame, municipios: pl.DataFrame, espec: Especificacao,
            repeticoes: int = 999, bootstrap_municipios: int = 999) -> tuple[pl.DataFrame, pl.DataFrame, pl.DataFrame]:
    """Enchente FALSA em mai/2023, fora da amostra da sazonalidade.

    estoque (cod_ibge, competencia, estoque, saldo). A sazonalidade de cada
    município é estimada só de jan/2022 a abr/2023 (antes da data falsa), o índice
    tem abr/2023 = 100 e a amostra vai até abr/2024 (antes da enchente real).
    Se o desenho estiver bom, não deve aparecer "efeito" de mai/2023 a abr/2024.
    Devolve (estudo de evento, testes conjuntos pré e pós, efeito médio no período placebo).
    """
    fatores = fatores_sazonais(estoque, fim=PLACEBO_REFERENCIA)
    base = estoque.filter(pl.col("competencia") <= PLACEBO_FIM)
    indice = dessazonalizar(indexar(base, PLACEBO_REFERENCIA), fatores)
    painel = montar_painel(indice, municipios, espec, PLACEBO_REFERENCIA)
    evento, testes = estudo_de_evento(painel, repeticoes, bootstrap_municipios, testar_pos=True)
    did = diferenca_em_diferencas(painel, repeticoes, bootstrap_municipios, PLACEBO_JANELAS)
    return evento, testes, did


# =============================================================================
# Página 3: gap sazonal e recuperação por seção
# =============================================================================
def gap_sazonal(serie: pl.DataFrame) -> pl.DataFrame:
    """serie (competencia, estoque, saldo) de UMA seção, jan/2022 em diante, sem buracos.

    Devolve competencia, estoque, indice, indice_esperado, gap_sazonal (de abr/2024
    em diante). Se algum estoque do período pré for <= 0, o perfil não existe e as
    colunas calculadas ficam nulas.
    """
    s = serie.sort("competencia")
    estoque = s["estoque"].to_numpy().astype(float)
    meses = s["competencia"].to_list()
    dez21 = estoque[0] - float(s["saldo"][0])            # estoque de dez/2021
    anterior = np.concatenate([[dez21], estoque[:-1]])
    pre = np.array([m <= REFERENCIA for m in meses])
    i_ref = meses.index(REFERENCIA)
    base = s.filter(pl.col("competencia") >= REFERENCIA).select("competencia", "estoque")
    if (estoque[pre] <= 0).any() or dez21 <= 0:
        return base.with_columns(pl.lit(None, pl.Float64).alias(c) for c in ("indice", "indice_esperado", "gap_sazonal"))

    r = np.log(estoque[pre]) - np.log(anterior[pre])
    mes_do_ano = np.array([m.month for m in meses])
    r_medio = {m: r[mes_do_ano[pre] == m].mean() for m in range(1, 13)}
    media_anual = sum(r_medio.values()) / 12
    fator = {m: r_medio[m] - media_anual for m in range(1, 13)}       # soma zero nos 12 meses

    acumulado, esperados = 0.0, []
    for k in range(i_ref, len(meses)):
        if k > i_ref:
            acumulado += fator[meses[k].month]
        esperados.append(100 * math.exp(acumulado))
    indice = 100 * estoque[i_ref:] / estoque[i_ref]
    return base.with_columns(
        pl.Series("indice", indice), pl.Series("indice_esperado", esperados),
        pl.Series("gap_sazonal", indice - np.array(esperados)),
    )


FIM_JANELA_CHOQUE = date(2024, 12, 1)   # o episódio de queda precisa começar até aqui


def recuperacao(gap: pl.DataFrame) -> dict:
    """Resumo do EPISÓDIO de queda do choque, a partir da série de gap (de abr/2024 em diante).

    Regra (aprovada em 30/11/2026):
    - o episódio começa no primeiro mês com gap < 0 entre mai/2024 e dez/2024;
      sem gap negativo nessa janela, a seção fica "sem queda no choque"
      (sem_queda = True), mesmo que caia depois;
    - recuperação: primeiro mês depois do início com gap >= 0 por 3 meses seguidos;
      meses_ate_recuperar conta de abr/2024 (mai/2024 = 1);
    - queda máxima e mês do mínimo: só DENTRO do episódio (do início até a
      recuperação, ou até o fim da série se não recuperou). Uma queda posterior,
      sem relação com a enchente, não entra.
    """
    pos = gap.filter(pl.col("competencia") > REFERENCIA).sort("competencia")
    if pos["gap_sazonal"].null_count():
        return {"sem_queda": None, "queda_max_pts": None, "mes_do_minimo": None, "mes_inicio_queda": None,
                "meses_ate_recuperar": None, "recuperado": None}
    valores, meses = pos["gap_sazonal"].to_list(), pos["competencia"].to_list()
    inicio = next((i for i, (m, v) in enumerate(zip(meses, valores)) if m <= FIM_JANELA_CHOQUE and v < 0), None)
    if inicio is None:
        return {"sem_queda": True, "queda_max_pts": 0.0, "mes_do_minimo": None, "mes_inicio_queda": None,
                "meses_ate_recuperar": 0, "recuperado": True}
    recuperou = next(
        (i for i in range(inicio + 1, len(valores) - MESES_PARA_RECUPERAR + 1)
         if all(v >= 0 for v in valores[i:i + MESES_PARA_RECUPERAR])),
        None,
    )
    fim_episodio = recuperou if recuperou is not None else len(valores)
    i_min = inicio + int(np.argmin(valores[inicio:fim_episodio]))
    return {
        "sem_queda": False, "queda_max_pts": float(valores[i_min]), "mes_do_minimo": meses[i_min],
        "mes_inicio_queda": meses[inicio],
        "meses_ate_recuperar": (recuperou + 1) if recuperou is not None else None,
        "recuperado": recuperou is not None,
    }
