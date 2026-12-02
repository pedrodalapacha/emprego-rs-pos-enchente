"""Gera as telas do relatório (prévias) e os fundos das páginas do Power BI.

Uso, a partir de powerbi/design/:
    python scripts/gerar_telas.py previas            # telas completas (para revisar o desenho)
    python scripts/gerar_telas.py fundos --fundo     # só o que é estático: o Power BI põe os gráficos por cima

Requisitos: Python 3, Pillow, fonte Inter instalada e rsvg-convert (librsvg).
Os números das telas foram conferidos no modelo em 01/12/2026.

Uma conclusão por tela: título-mensagem, um número grande, poucos fatos de apoio,
um gráfico principal em cinza com destaque em laranja e uma chamada para a próxima tela.
"""

import json
import math
import subprocess
import sys
from html import escape
from pathlib import Path

from PIL import ImageFont

SAIDA = Path(sys.argv[1] if len(sys.argv) > 1 else "telas")
SAIDA.mkdir(exist_ok=True)
MODO_FUNDO = "--fundo" in sys.argv
W, H = 1280, 720
FONT = "Inter, 'Segoe UI', sans-serif"
FUNDO, TINTA, TINTA2, TINTA3 = "#FAF8F5", "#1E1E1E", "#5C5852", "#9A958F"
LINHA, CINZA, CINZA_ESC = "#E8E4DE", "#CFCAC4", "#8F8A84"
LARANJA, LARANJA_TXT, FAIXA = "#F47230", "#D2581A", "#FCE9DC"

ABAS = ["Visão geral", "O choque", "Exposição", "Efeito", "Setores", "Recuperação", "Metodologia", "Conclusões"]
FONTE_ARQ = {400: "Inter-Regular.otf", 500: "Inter-Medium.otf", 600: "Inter-SemiBold.otf", 700: "Inter-Bold.otf"}
_cache = {}


def larg(s, size, peso=400):
    chave = (peso, size)
    if chave not in _cache:
        _cache[chave] = ImageFont.truetype(f"/usr/share/fonts/opentype/inter/{FONTE_ARQ[peso]}", size * 10)
    return _cache[chave].getlength(s) / 10


def t(x, y, s, size, cor, peso=400, anchor="start", extra=""):
    return (f'<text x="{x:.1f}" y="{y:.1f}" font-family="{FONT}" font-size="{size}" font-weight="{peso}" '
            f'fill="{cor}" text-anchor="{anchor}" {extra}>{escape(s)}</text>')


def ln(x1, y1, x2, y2, cor=LINHA, w=1, extra=""):
    return f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" stroke="{cor}" stroke-width="{w}" {extra}/>'


class Tela:
    def __init__(self, ativa):
        self.p = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}">',
                  f'<rect width="{W}" height="{H}" fill="{FUNDO}"/>']
        self.ativa = ativa
        self.grafico = False
        self.abas = []
        self.topo()

    def add(self, *itens):
        if not (MODO_FUNDO and self.grafico):
            self.p += list(itens)

    def add_fixo(self, *itens):
        self.p += list(itens)

    def topo(self):
        self.add(t(48, 30, "EMPREGO FORMAL NO RS · ENCHENTE DE 2024", 10, TINTA3, 600, extra='letter-spacing="1.3"'))
        x = W - 48
        pos = []
        for a in reversed(ABAS):
            w = larg(a, 11, 600)
            x -= w
            pos.append((x, w, a))
            x -= 22
        for x, w, a in reversed(pos):
            at = a == self.ativa
            self.add(t(x + w / 2, 30, a, 11, TINTA if at else TINTA3, 600 if at else 500, "middle"))
            if at:
                self.add(f'<rect x="{x - 2:.1f}" y="38" width="{w + 4:.1f}" height="2" fill="{LARANJA}"/>')
            self.abas.append({"rotulo": a, "x": round(x - 8), "y": 14, "largura": round(w + 16), "altura": 28})
        self.add(f'<rect x="48" y="48" width="{W - 96}" height="1" fill="{LINHA}"/>')

    def titulo(self, l1, l2, sub=None, sub2=None):
        self.add(t(48, 104, l1, 30, TINTA, 600), t(48, 142, l2, 30, LARANJA_TXT, 700))
        if sub:
            self.add(t(48, 176, sub, 15, TINTA2))
        if sub2:
            self.add(t(48, 198, sub2, 15, TINTA2))

    def numero(self, num, rotulo, y=292, rotulo2=None):
        self.add(t(48, y, num, 52, LARANJA_TXT, 700), t(50, y + 26, rotulo, 12.5, TINTA2))
        if rotulo2:
            self.add(t(50, y + 44, rotulo2, 12.5, TINTA2))

    def fatos(self, itens, y=380, passo=72, largura=290):
        for num, txt, *extra in itens:
            self.add(f'<rect x="48" y="{y - 26}" width="{largura}" height="1" fill="{LINHA}"/>',
                     t(48, y, num, 19, TINTA, 600), t(48, y + 20, txt, 12, TINTA2))
            if extra:
                self.add(t(48, y + 36, extra[0], 12, TINTA2))
            y += passo
        self.grafico = True

    def rodape(self, frase, destino, fonte):
        self.grafico = False
        self.add(f'<rect x="48" y="{H - 62}" width="{W - 96}" height="1" fill="{LINHA}"/>',
                 t(48, H - 36, frase, 13, TINTA2))
        if destino:
            self.add(t(48 + larg(frase, 13), H - 36, destino, 13, LARANJA_TXT, 700))
        self.add(t(W - 48, H - 36, fonte, 10, TINTA3, anchor="end"))

    def salvar(self, nome):
        self.add("</svg>")
        svg = SAIDA / f"{nome}.svg"
        svg.write_text("\n".join(self.p), encoding="utf-8")
        subprocess.run(["rsvg-convert", "-w", "1920", "-h", "1080", "-o", str(SAIDA / f"{nome}.png"), str(svg)], check=True)
        if MODO_FUNDO:
            svg.unlink()


MUN = json.loads(Path(__file__).with_name("municipios.json").read_text(encoding="utf-8"))
MESES = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"]


GEO = json.loads(Path(__file__).with_name("rs_mun.json").read_text(encoding="utf-8"))["features"]
EXPO = {l.split()[0]: float(l.split()[1]) for l in Path(__file__).with_name("exposicao.txt").read_text().split("\n") if l.strip()}
FAIXAS = [(50, "#B5430F", "50% ou mais"), (25, "#E0611F", "25–50%"), (10, "#F49A62", "10–25%"),
          (0.01, "#F9D2B6", "menos de 10%"), (-1, "#E8E4DE", "nenhum")]


def cor_expo(v):
    return next(c for lim, c, _ in FAIXAS if v >= lim)


def mapa(tela, x0, y0, escala, rotular=(), legenda=None):
    """Mapa coroplético do RS: municípios coloridos pela % de empregos formais na área alagada (Ipea)."""
    k = math.cos(math.radians(30))
    XY = lambda lo, la: (x0 + (lo + 57.65) * escala * k, y0 + (-27.08 - la) * escala)
    centro = {}
    for f in GEO:
        g = f["geometry"]
        polis = g["coordinates"] if g["type"] == "MultiPolygon" else [g["coordinates"]]
        d = ""
        for poli in polis:
            for anel in poli:
                pts = [XY(*c[:2]) for c in anel]
                d += "M" + "L".join(f"{x:.1f},{y:.1f}" for x, y in pts) + "Z"
        cod = f["properties"]["id"]
        v = EXPO.get(cod, 0)
        tela.add(f'<path d="{d}" fill="{cor_expo(v)}" stroke="{FUNDO}" stroke-width="0.35"/>')
        anel = max((a[0] for a in polis), key=len)
        centro[f["properties"]["name"]] = XY(sum(c[0] for c in anel) / len(anel), sum(c[1] for c in anel) / len(anel))
    for nome, dx, dy, anc in rotular:
        x, y = centro[nome]
        tela.add(ln(x, y, x + dx * 0.8, y + dy * 0.8, TINTA2, 0.8),
                 f'<circle cx="{x:.1f}" cy="{y:.1f}" r="2" fill="{TINTA}"/>',
                 t(x + dx + (4 if anc == "start" else -4), y + dy + 4, nome, 11, TINTA, 600, anc))
    if legenda:
        lx, ly = legenda
        tela.add(t(lx, ly, "% dos empregos formais na área alagada", 10.5, TINTA2, 600))
        for i, (_, c, rot) in enumerate(reversed(FAIXAS)):
            tela.add(f'<rect x="{lx}" y="{ly + 10 + i * 19}" width="14" height="12" rx="2" fill="{c}"/>',
                     t(lx + 21, ly + 20 + i * 19, rot, 11, TINTA2))
        tela.add(ln(lx + 112, ly + 48, lx + 112, ly + 103, TINTA3), ln(lx + 106, ly + 48, lx + 112, ly + 48, TINTA3),
                 ln(lx + 106, ly + 103, lx + 112, ly + 103, TINTA3),
                 t(lx + 118, ly + 74, "os 43 mais", 11, LARANJA_TXT, 700), t(lx + 118, ly + 89, "atingidos", 11, LARANJA_TXT, 700))
    return XY


def legenda_h(tela, y, x_dir=None, x_esq=None):
    """Legenda do mapa em linha, na ordem das faixas, com chave nos 43 mais atingidos (fica no fundo)."""
    itens = list(reversed(FAIXAS))
    larg_item = [16 + larg(rot, 10.5) for _, _, rot in itens]
    gap = 14
    total = sum(larg_item) + gap * (len(itens) - 1)
    x = x_esq if x_esq is not None else x_dir - total
    tela.add_fixo(t(x, y - 12, "% dos empregos formais na área alagada", 10.5, TINTA2, 600))
    xs = []
    for (_, c, rot), w in zip(itens, larg_item):
        tela.add_fixo(f'<rect x="{x:.1f}" y="{y - 1}" width="11" height="11" rx="2" fill="{c}"/>', t(x + 16, y + 9, rot, 10.5, TINTA2))
        xs.append((x, x + w)); x += w + gap
    a, b = xs[2][0], xs[4][1]
    tela.add_fixo(ln(a, y + 17, b, y + 17, LARANJA_TXT, 1), ln(a, y + 13, a, y + 17, LARANJA_TXT, 1), ln(b, y + 13, b, y + 17, LARANJA_TXT, 1),
                  t((a + b) / 2, y + 30, "os 43 mais atingidos", 10.5, LARANJA_TXT, 700, "middle"))


# ---------------------------------------------------------------------------
def visao_geral():
    T = Tela("Visão geral")
    T.titulo("A enchente derrubou o emprego no estado inteiro.",
             "Nos mais atingidos, a perda a mais durou dois meses.",
             "Emprego com carteira no Rio Grande do Sul, jan/2022–set/2026 · Novo CAGED e RAIS (MTE)")
    T.numero("2 meses", "de perda a mais nos 43 municípios mais atingidos", rotulo2="(mai e jun/2024, −0,6 e −0,8 ponto)")
    T.fatos([
        ("−30,6 mil", "empregos com carteira no RS em mai–jun/2024;", "o normal seria +4,4 mil"),
        ("out/2024", "a diferença entre os mais atingidos e os demais some"),
        ("+4,3% × +4,2%", "empregos com carteira de 2023 a 2025:", "mais atingidos × sem exposição direta"),
    ], y=394, passo=78, largura=420)
    mapa(T, 690, 250, 56, rotular=[("Porto Alegre", 46, -10, "start")])
    legenda_h(T, 212, x_dir=1232)
    T.rodape("Por onde começar: o tamanho do choque. Veja a página ", "O choque →",
             "Elaboração: Pedro Christo Reis · dados públicos")
    T.salvar("tela_00_visao_geral")
    return T


def choque():
    SALDO = [10782, 20371, 12572, 12069, -2238, -479, -2038, 2447, 830, 10568, 11406, -29576,
             20507, 25358, 10489, 13196, -21998, -8575, 6667, 10597, 10311, 14163, 11772, -28899,
             27402, 30691, 9180, 6963, -108, 1538, 468, -1529, 3815, 125, 4299, -37754]
    ESP = [14337, 23599, 11659, 10330, 718, 3704, 2701, 6161, 5634, 12246, 11335, -29025] * 3
    T = Tela("O choque")
    T.titulo("Em maio e junho de 2024, o Rio Grande do Sul perdeu", "30,6 mil empregos com carteira.",
             "Para esses dois meses, o normal seria ganhar 4,4 mil.")
    T.numero("−30,6 mil", "saldo de empregos com carteira em mai–jun/2024")
    T.fatos([("−35,0 mil", "abaixo do normal para mai–jun"),
             ("jul/2024", "o saldo mensal volta a ficar acima do normal"),
             ("−19,4 mil", "ainda abaixo do normal em dez/2024 (acumulado)")], y=394)
    gx0, gx1, gy0, gy1, vmax, vmin = 400, 1232, 230, 590, 35000, -42000
    Y = lambda v: gy0 + (vmax - v) / (vmax - vmin) * (gy1 - gy0)
    n = len(SALDO); passo = (gx1 - gx0) / n; lb = passo * 0.62
    fx = gx0 + 16 * passo
    T.add(f'<rect x="{fx:.1f}" y="{gy0 - 10}" width="{2 * passo:.1f}" height="{gy1 - gy0 + 20}" fill="{FAIXA}" rx="4"/>',
          t(fx + passo, gy0 - 18, "enchente", 11, LARANJA_TXT, 600, "middle"))
    for v, r in [(30000, "+30 mil"), (-30000, "−30 mil")]:
        T.add(ln(gx0, Y(v), gx1, Y(v)), t(gx0 - 8, Y(v) + 4, r, 10, TINTA3, anchor="end"))
    T.add(t(gx0 - 8, Y(0) + 4, "0", 10, TINTA3, anchor="end"))
    for i, v in enumerate(SALDO):
        cx = gx0 + i * passo + passo / 2
        a, b = sorted([Y(0), Y(v)])
        T.add(f'<rect x="{cx - lb / 2:.1f}" y="{a:.1f}" width="{lb:.1f}" height="{max(b - a, 1):.1f}" fill="{LARANJA if i in (16, 17) else CINZA}" rx="2"/>')
    T.add(t(gx0 + 16.5 * passo, Y(-21998) + 18, "−22,0 mil", 12, LARANJA_TXT, 700, "middle"),
          t(gx0 + 17.5 * passo + lb / 2 + 6, Y(-8575) + 4, "−8,6 mil", 12, LARANJA_TXT, 700))
    T.add(ln(gx0, Y(0), gx1, Y(0), "#B9B4AE"))
    pts = " ".join(f"{gx0 + i * passo + passo / 2:.1f},{Y(v):.1f}" for i, v in enumerate(ESP))
    T.add(f'<polyline points="{pts}" fill="none" stroke="#6E6A65" stroke-width="1.5" stroke-dasharray="4 3"/>',
          t(gx0 + 1.5 * passo + 12, Y(ESP[1]) - 8, "normal para o mês (média de 2022–2023)", 11, TINTA2))
    dx = gx0 + 11.5 * passo
    T.add(ln(dx, Y(-29576) + 4, dx, Y(-29576) + 22, TINTA3),
          t(dx - 4, Y(-29576) + 36, "Todo dezembro é negativo:", 11, TINTA2, anchor="middle"),
          t(dx - 4, Y(-29576) + 51, "fim dos contratos temporários", 11, TINTA2, anchor="middle"))
    for k, ano in enumerate(["2023", "2024", "2025"]):
        x0 = gx0 + k * 12 * passo
        T.add(t(x0 + 6 * passo, gy1 + 34, ano, 12, TINTA2, 600, "middle"))
        if k:
            T.add(ln(x0, gy1 + 16, x0, gy1 + 40))
    if MODO_FUNDO:
        T.add_fixo(f'<rect x="420" y="203" width="12" height="12" rx="2" fill="{LARANJA}"/>', t(438, 213, "mai e jun/2024 (enchente)", 11, TINTA2),
                   ln(612, 209, 636, 209, "#6E6A65", 1.5, 'stroke-dasharray="4 3"'), t(642, 213, "normal para o mês (média de 2022–2023)", 11, TINTA2),
                   f'<rect x="900" y="203" width="12" height="12" rx="2" fill="{CINZA}"/>', t(918, 213, "demais meses", 11, TINTA2))
    T.rodape("Onde estavam os empregos atingidos?  Veja a página ", "Exposição →",
             "Fonte: Novo CAGED (MTE), série com ajustes · Elaboração: Pedro Christo Reis")
    T.salvar("tela_01_choque")
    return T


def exposicao():
    T = Tela("Exposição")
    T.titulo("Um em cada três empregos com carteira do RS", "estava nos 43 municípios mais atingidos.",
             "Mais atingidos: pelo menos 10% dos empregos formais dentro da área alagada (Ipea).")
    T.numero("35%", "dos empregos com carteira do RS", rotulo2="950 mil de 2,7 milhões, em 31/12/2023")
    T.fatos([("55%", "desses 950 mil empregos estão em Porto Alegre"),
             ("43 de 497", "municípios formam o grupo dos mais atingidos"),
             ("385 municípios", "sem exposição direta: o grupo de comparação", "1,17 milhão de empregos com carteira")],
            y=402, passo=72)
    mapa(T, 590, 252, 57, rotular=[("Porto Alegre", 50, -6, "start"), ("Eldorado do Sul", -40, 34, "end"),
                                   ("Lajeado", -60, -26, "end"), ("Muçum", -50, -40, "end")],
         )
    legenda_h(T, 212, x_esq=420)
    T.rodape("Os mais atingidos perderam mais que os outros?  Veja a página ", "Efeito →",
             "Fontes: RAIS 2023 (MTE), Ipea (NT 01/2024), IBGE · Elaboração: Pedro Christo Reis")
    T.salvar("tela_02_exposicao")
    return T


def efeito():
    EST = [("2023-01", 0.11, -0.91, 2.78), ("2023-02", 0.04, -0.93, 2.44), ("2023-03", -0.09, -1.06, 2.12), ("2023-04", -0.17, -1.19, 1.87),
           ("2023-05", -0.04, -0.93, 1.78), ("2023-06", 0.02, -0.79, 1.62), ("2023-07", 0.15, -0.58, 1.51), ("2023-08", 0.15, -0.51, 1.26),
           ("2023-09", -0.06, -0.68, 1.03), ("2023-10", -0.06, -0.64, 0.95), ("2023-11", 0.06, -0.42, 0.74), ("2023-12", -0.03, -0.45, 0.57),
           ("2024-01", -0.15, -0.57, 0.62), ("2024-02", -0.04, -0.47, 0.86), ("2024-03", 0.08, -0.12, 0.43), ("2024-04", 0, 0, 0),
           ("2024-05", -0.64, -1.4, -0.26), ("2024-06", -0.83, -2.02, -0.09), ("2024-07", -0.72, -1.83, 0.21), ("2024-08", -0.48, -1.54, 0.64),
           ("2024-09", -0.23, -1.04, 0.9), ("2024-10", -0.03, -0.92, 1.38), ("2024-11", -0.21, -1.08, 1.05), ("2024-12", -0.1, -1.03, 1.11),
           ("2025-01", -0.47, -1.54, 0.72), ("2025-02", -0.02, -1.12, 0.99), ("2025-03", -0.14, -1.56, 0.64), ("2025-04", 0.08, -1.37, 0.84),
           ("2025-05", 0.13, -1.05, 1.05), ("2025-06", 0.12, -0.97, 1.24), ("2025-07", 0.26, -0.9, 1.52), ("2025-08", 0.16, -1.26, 1.62),
           ("2025-09", 0.1, -1.14, 1.99), ("2025-10", -0.02, -1.34, 1.37), ("2025-11", -0.26, -1.86, 0.91), ("2025-12", 0.14, -1.58, 1.2)]
    T = Tela("Efeito")
    T.titulo("Nos municípios mais atingidos, a perda a mais", "durou dois meses.",
             "Diferença no emprego com carteira: 43 mais atingidos × 385 sem exposição direta, sem a sazonalidade.")
    T.numero("−0,8 ponto", "a mais de perda no pior mês, jun/2024", rotulo2="(índice de emprego, abr/2024 = 100)")
    T.fatos([("mai e jun/2024", "os únicos meses com diferença estatisticamente clara"),
             ("out/2024", "a diferença volta a zero e não reaparece"),
             ("até −2,8 pontos", "a maior perda média em mai–dez/2024", "que os dados ainda não permitem descartar")], y=412, passo=74)
    gx0, gx1, gy0, gy1, vmax, vmin = 420, 1110, 240, 588, 2.0, -2.4
    Y = lambda v: gy0 + (vmax - max(min(v, vmax), vmin)) / (vmax - vmin) * (gy1 - gy0)
    n = len(EST); passo = (gx1 - gx0) / (n - 1)
    X = lambda i: gx0 + i * passo
    T.add(f'<rect x="{X(15.5):.1f}" y="{gy0 - 10}" width="{2 * passo:.1f}" height="{gy1 - gy0 + 20}" fill="{FAIXA}" rx="4"/>',
          t(X(16.5), gy0 - 18, "enchente", 11, LARANJA_TXT, 600, "middle"))
    banda = [f"{X(i):.1f},{Y(e[3]):.1f}" for i, e in enumerate(EST)] + [f"{X(i):.1f},{Y(e[2]):.1f}" for i, e in reversed(list(enumerate(EST)))]
    T.add(f'<polygon points="{" ".join(banda)}" fill="#ECE8E2" fill-opacity="0.85"/>')
    for v in (1, -1, -2):
        T.add(ln(gx0, Y(v), gx1, Y(v)), t(gx0 - 8, Y(v) + 4, f"{v:+d}".replace("-", "−"), 10, TINTA3, anchor="end"))
    T.add(ln(gx0, Y(0), gx1, Y(0), "#8F8A84", 1.2), t(gx0 - 8, Y(0) + 4, "0", 10, TINTA3, anchor="end"),
          t(gx1 + 12, Y(0) - 3, "sem diferença", 11, TINTA2), t(gx1 + 12, Y(0) + 12, "entre os grupos", 11, TINTA2))
    pts = " ".join(f"{X(i):.1f},{Y(e[1]):.1f}" for i, e in enumerate(EST))
    T.add(f'<polyline points="{pts}" fill="none" stroke="#6E6A65" stroke-width="2"/>')
    for i in (16, 17):
        T.add(f'<circle cx="{X(i):.1f}" cy="{Y(EST[i][1]):.1f}" r="5" fill="{LARANJA}" stroke="{FUNDO}" stroke-width="1.5"/>')
    T.add(t(X(16) - 10, Y(-0.64) + 4, "−0,64", 12, LARANJA_TXT, 700, "end"),
          t(X(17) + 4, Y(-0.83) + 22, "−0,83", 12, LARANJA_TXT, 700, "middle"))
    T.add(ln(X(21), Y(-0.03) - 8, X(21), Y(1.75), TINTA3),
          t(X(21) + 6, Y(1.75) + 4, "out/2024: a diferença desaparece", 11, TINTA2))
    T.add(t(gx1 + 12, Y(-1.6), "faixa: intervalo", 10.5, TINTA3), t(gx1 + 12, Y(-1.6) + 14, "de confiança de 95%", 10.5, TINTA3))
    for k, ano in enumerate(["2023", "2024", "2025"]):
        T.add(t(X(k * 12 + 5.5), gy1 + 34, ano, 12, TINTA2, 600, "middle"))
        if k:
            T.add(ln(X(k * 12) - passo / 2, gy1 + 16, X(k * 12) - passo / 2, gy1 + 40))
    if MODO_FUNDO:
        T.add_fixo(f'<circle cx="426" cy="209" r="5" fill="{LARANJA}"/>', t(438, 213, "mai e jun/2024: diferença estatisticamente clara", 11, TINTA2),
                   ln(742, 209, 766, 209, "#6E6A65", 2), t(772, 213, "diferença mês a mês, em pontos (0 = sem diferença entre os grupos)", 11, TINTA2))
    T.rodape("Quais setores sentiram mais?  Veja a página ", "Setores →",
             "Fontes: Novo CAGED, RAIS (MTE), Ipea · estudo de evento, 999 reamostragens · Elaboração: Pedro Christo Reis")
    T.salvar("tela_03_efeito")
    return T


def setores():
    S = [("Alojamento e alimentação", 6.9, 4.1, None, 13), ("Indústria de transformação", 3.2, 0.6, 9, 6),
         ("Comércio", 2.4, 0.5, 9, 5), ("Construção", 2.2, 1.0, 3, 3), ("Atividades profissionais", 2.0, 0, 6, None),
         ("Transporte e armazenagem", 1.6, 0.1, 10, 2), ("Outros serviços", 1.2, 0.2, 6, 3)]
    T = Tela("Setores")
    T.titulo("Nos mais atingidos, alojamento e alimentação", "ainda não se recuperou.",
             "Indústria e comércio caíram cerca de 5 vezes mais que nos municípios sem exposição direta.")
    T.numero("−6,9 pontos", "queda de alojamento e alimentação", rotulo2="nos mais atingidos (−4,1 nos sem exposição)")
    T.fatos([("9 meses", "para indústria e comércio voltarem ao nível de abr/2024"),
             ("13 meses", "para o setor voltar nos municípios sem exposição;", "nos mais atingidos, ainda não voltou")],
            y=412, passo=80)
    gx0, gx1, y0, passo = 600, 960, 262, 44
    X = lambda v: gx0 + v / 8 * (gx1 - gx0)
    T.add_fixo(t(gx0 - 190, y0 - 34, "Queda máxima no emprego (pontos, abr/2024 = 100)", 11, TINTA2, 600))
    T.add_fixo(f'<rect x="{gx0 - 190}" y="{y0 - 22}" width="10" height="10" rx="2" fill="{CINZA_ESC}"/>', t(gx0 - 176, y0 - 13, "mais atingidos", 11, TINTA2),
          ln(gx0 - 71, y0 - 24, gx0 - 71, y0 - 10, "#5C5852", 2.5), t(gx0 - 62, y0 - 13, "sem exposição direta", 11, TINTA2))

    for i, (nome, a_, c, ma, mc) in enumerate(S):
        y = y0 + 16 + i * passo
        dest = i == 0
        T.add(ln(gx0 - 190, y - 20, 1232, y - 20) if i else "")
        T.add(t(gx0 - 12, y + 4, nome, 12.5, TINTA, 600 if dest else 500, "end"))
        T.add(f'<rect x="{gx0}" y="{y - 9}" width="{max(X(a_) - gx0, 2):.1f}" height="12" rx="2" fill="{LARANJA if dest else CINZA_ESC}"/>',
              ln(X(c), y - 13, X(c), y + 7, "#5C5852", 2.5))
        T.add(t(X(a_) + 8, y + 2, f"−{a_:.1f}".replace(".", ","), 12, LARANJA_TXT if dest else TINTA, 700 if dest else 600),
              t(X(c), y + 19, f"−{c:.1f}".replace(".", ",").replace("−0,0", "0"), 10, TINTA3, anchor="middle"))
        if dest:
            T.add(t(X(a_) + 52, y + 2, "não voltou ao nível de abr/2024", 11, LARANJA_TXT, 600))
    yl = y0 + 7 * passo + 22
    T.add_fixo(t(gx0 - 190, yl, "Setores com pelo menos 20 mil empregos e queda de 1 ponto ou mais. Saúde, serviços administrativos e informação não caíram.", 10.5, TINTA3))
    T.add_fixo(t(gx0 - 190, yl + 16, "Passe o mouse para ver quantos meses cada setor levou para voltar. Comparação descritiva, não causal: cada setor contra a própria sazonalidade.", 10.5, TINTA3))
    T.rodape("E um ano e meio depois?  Veja a página ", "Recuperação →",
             "Fonte: Novo CAGED (MTE), estoque reconstruído com a RAIS · Elaboração: Pedro Christo Reis")
    T.salvar("tela_04_setores")
    return T


def recuperacao():
    T = Tela("Recuperação")
    T.titulo("No fim de 2025, os municípios mais atingidos", "tinham crescido tanto quanto os demais.",
             "Empregos com carteira em 31/12 de cada ano (RAIS), índice 2023 = 100.")
    T.numero("+4,3%", "empregos com carteira nos mais atingidos,", rotulo2="de dez/2023 a dez/2025")
    T.fatos([("+4,2%", "nos municípios sem exposição direta, no mesmo período"),
             ("−0,6 p.p.", "diferença em dez/2024: a perda de mai–jun ainda aparece"),
             ("+0,2 p.p.", "diferença em dez/2025: os grupos se igualam")], y=412, passo=72)
    gx0, gx1, gy0, gy1, vmax, vmin = 520, 1080, 250, 580, 105.0, 99.5
    Y = lambda v: gy0 + (vmax - v) / (vmax - vmin) * (gy1 - gy0)
    X = {2023: gx0, 2024: (gx0 + gx1) / 2, 2025: gx1}
    for v in (100, 102, 104):
        T.add(ln(gx0 - 20, Y(v), gx1 + 20, Y(v)), t(gx0 - 30, Y(v) + 4, f"{v}", 10, TINTA3, anchor="end"))
    for ano in X:
        T.add(t(X[ano], gy1 + 34, str(ano), 12, TINTA2, 600, "middle"))
    series = [("Sem exposição direta", [100, 102.4, 104.2], CINZA_ESC, TINTA2, 500),
              ("Mais atingidos", [100, 101.8, 104.3], LARANJA, LARANJA_TXT, 700)]
    for nome, vals, cor, ctxt, peso in series:
        pts = " ".join(f"{X[a]:.1f},{Y(v):.1f}" for a, v in zip(X, vals))
        T.add(f'<polyline points="{pts}" fill="none" stroke="{cor}" stroke-width="{3 if cor == LARANJA else 2}"/>')
        for a, v in zip(X, vals):
            T.add(f'<circle cx="{X[a]:.1f}" cy="{Y(v):.1f}" r="5" fill="{cor}" stroke="{FUNDO}" stroke-width="1.5"/>')
    T.add(t(gx1 + 14, Y(104.3) - 6, "Mais atingidos  104,3", 12.5, LARANJA_TXT, 700),
          t(gx1 + 14, Y(104.2) + 14, "Sem exposição  104,2", 12.5, TINTA2, 600))
    T.add(t(X[2024], Y(102.4) - 14, "102,4", 11, TINTA2, 600, "middle"),
          t(X[2024], Y(101.8) + 22, "101,8", 11, LARANJA_TXT, 700, "middle"))
    T.add_fixo(t(gx0 - 30, gy1 + 64, "Servidores estatutários ficam de fora: variam com o ciclo eleitoral municipal (eleições em out/2024).", 10.5, TINTA3))
    T.rodape("Como sabemos que esses números são confiáveis?  Veja a página ", "Metodologia →",
             "Fonte: RAIS 2023–2025 (MTE/PDET), sem vínculos abandonados · Elaboração: Pedro Christo Reis")
    T.salvar("tela_05_recuperacao")
    return T


def metodologia():
    R = [("Principal", -0.40, True), ("Estoque ajustado à RAIS", -0.74, False), ("Corte de 5% dos empregos", -0.27, False),
         ("População na área alagada", 0.33, False), ("Sem Porto Alegre", -1.14, False), ("Sem a enchente de set/2023", -0.21, False)]
    T = Tela("Metodologia")
    T.titulo("Mudar o jeito de medir não muda a conclusão,", "e uma enchente falsa não produz efeito.",
             "Efeito médio nos mais atingidos em mai–dez/2024, em pontos do índice de emprego (abr/2024 = 100).")
    T.numero("+0,06 ponto", "efeito de uma enchente falsa em mai/2023", rotulo2="(p = 0,92): o método não inventa efeito")
    T.fatos([("6 de 6", "versões da análise com efeito perto de zero;", "nenhuma estatisticamente diferente de zero"),
             ("57 de 57", "meses idênticos à série oficial do CAGED")], y=412, passo=84, largura=300)
    T.grafico = False  # a régua é estática: fica no fundo da página
    gx0, gx1, y = 620, 1200, 440
    X = lambda v: gx0 + (v + 3) / 6 * (gx1 - gx0)
    T.add(f'<rect x="{X(-1.14):.1f}" y="{y-34}" width="{X(0.33)-X(-1.14):.1f}" height="68" rx="6" fill="{FAIXA}"/>',
          t(X(-0.12), y-46, "aqui caem as 6 versões da análise", 13, LARANJA_TXT, 700, "end"),
          ln(gx0, y, gx1, y, "#8F8A84", 1.5))
    for v in range(-3, 4):
        T.add(ln(X(v), y-6, X(v), y+6, "#8F8A84", 1.5), t(X(v), y+26, f"{v:+d}".replace("-", "−").replace("+0", "0"), 12, TINTA3, anchor="middle"))
    for nome, v, pr in R:
        T.add(f'<circle cx="{X(v):.1f}" cy="{y}" r="{8 if pr else 6}" fill="{LARANJA if pr else CINZA_ESC}" stroke="{FUNDO}" stroke-width="2"/>')
    T.add(ln(X(-0.40), y+10, X(-0.40), y+46, LARANJA_TXT, 1), t(X(-0.40), y+62, "principal: −0,40", 13, LARANJA_TXT, 700, "middle"))
    T.add(f'<path d="M{X(0.06):.1f},{y-12} l-7,-12 h14 z" fill="#1E1E1E"/>',
          ln(X(0.06), y-26, X(0.9), y-86, TINTA, 1), t(X(0.9)+6, y-84, "enchente falsa: +0,06", 13, TINTA, 700))
    T.add(t(X(-3), y+110, "← perda a mais nos mais atingidos", 12, TINTA2, 600), t(X(3), y+110, "ganho a mais →", 12, TINTA2, 600, "end"))
    T.add(t(gx0, y+140, "Cada ponto é uma versão da análise: principal, estoque ajustado à RAIS, sem Porto Alegre,", 11, TINTA3),
          t(gx0, y+156, "corte de 5%, população na área alagada e sem a enchente de set/2023.", 11, TINTA3),
          t(gx0, y+172, "Nenhuma se afasta do zero de forma estatisticamente clara.", 11, TINTA3))
    T.add(t(48, 636, "Limites: só emprego com carteira; a exposição do Ipea é um piso; o grupo de comparação também sentiu a enchente.", 10.5, TINTA3))
    T.rodape("E o que fica de tudo isso?  Veja a página ", "Conclusões →",
             "Python · PostgreSQL · Power BI · Elaboração: Pedro Christo Reis")
    T.salvar("tela_06_metodologia")
    return T


def conclusoes():
    T = Tela("Conclusões")
    T.titulo("A enchente causou um choque forte, mas curto,", "no emprego com carteira do RS.",
             "O que fica deste estudo: três números e duas perguntas em aberto.")
    cols = [("−30,6 mil", ["empregos com carteira em mai–jun/2024,", "quando o normal seria ganhar 4,4 mil"], "O choque"),
            ("2 meses", ["de perda a mais nos 43 municípios mais", "atingidos; no fim de 2025, eles tinham", "crescido tanto quanto os demais"], "Efeito e Recuperação"),
            ("−6,9 pontos", ["em alojamento e alimentação nos mais", "atingidos: o único grande setor que ainda", "não voltou ao nível de abr/2024"], "Setores")]
    x0, larg_col, gap = 48, 360, 52
    for i, (num, linhas, pag) in enumerate(cols):
        x = x0 + i * (larg_col + gap)
        T.add(f'<rect x="{x}" y="236" width="{larg_col}" height="2" fill="{LINHA}"/>',
              t(x, 312, num, 46, LARANJA_TXT, 700))
        for k, l in enumerate(linhas):
            T.add(t(x, 344 + k * 20, l, 13.5, TINTA2))
        T.add(t(x, 344 + len(linhas) * 20 + 14, f"página {pag}", 11, TINTA3, 600))
    T.add(t(48, 482, "AINDA EM ABERTO", 10, TINTA3, 600, extra='letter-spacing="1.3"'),
          f'<rect x="48" y="492" width="{W - 96}" height="1" fill="{LINHA}"/>')
    perguntas = [("O apoio federal segurou os empregos?", "O Apoio Financeiro pagou cerca de 100 mil trabalhadores em jul–ago/2024 e coincide com o fim da perda a mais.", "Teste depende dos dados por município, pedidos ao MTE via Lei de Acesso à Informação."),
                 ("Por que alojamento e alimentação não voltou?", "Pista: sem Porto Alegre, o setor volta para perto do nível anterior a partir de dez/2024.", "A demora parece concentrada na capital; falta entender a causa.")]
    for i, (q, a, b) in enumerate(perguntas):
        y = 528 + i * 58
        T.add(t(48, y, q, 15, TINTA, 600), t(470, y, a, 12.5, TINTA2), t(470, y + 19, b, 12.5, TINTA3))
    T.rodape("Só emprego com carteira. Perdas de até 2,8 pontos em 2024 não podem ser descartadas.  ", None,
             "Código, dados e testes: github.com/pedrodalapacha/emprego-rs-pos-enchente · Pedro Christo Reis")
    T.salvar("tela_07_conclusoes")
    return T


if __name__ == "__main__":
    telas = {f.__name__: f() for f in (visao_geral, choque, exposicao, efeito, setores, recuperacao, metodologia, conclusoes)}
    json.dump({k: v.abas for k, v in telas.items()}, open(SAIDA / "abas.json", "w"), ensure_ascii=False, indent=1)
    print("ok")
