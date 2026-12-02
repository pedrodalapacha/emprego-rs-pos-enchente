"""Troca os fundos das 8 páginas do PBIP pelos de design/fundos e refaz os botões invisíveis das abas.
Não mexe nos gráficos. Rodar com o Power BI FECHADO, a partir de powerbi/:
    python design/scripts/atualizar_fundos_e_abas.py .
"""
import json, secrets, shutil, sys
from pathlib import Path

RAIZ = Path(sys.argv[1]).resolve()
REP = RAIZ / "Power_Bi_Emprego_Rs-Enchente.Report"
DEF, RES = REP / "definition", REP / "StaticResources" / "RegisteredResources"
DESIGN = RAIZ / "design"
S = "https://developer.microsoft.com/json-schemas/fabric/item/report/definition/visualContainer/2.11.0/schema.json"
PAG = {"Visão geral": "611818b695ddc00b9d63", "O choque": "0a296ddce5e71ef6fa38", "Exposição": "0c2964aa899685148a09",
       "Efeito": "9de65fc75df1631fc3a3", "Setores": "6f4654949e7420ca40fc", "Recuperação": "5c0505c96e75d2774c38",
       "Metodologia": "791b420e83bdc1323c5a", "Conclusões": "c0c1d5e3a7b2f4e6a8c0"}
ARQ = {"Visão geral": ("visao_geral", "00"), "O choque": ("choque", "01"), "Exposição": ("exposicao", "02"), "Efeito": ("efeito", "03"),
       "Setores": ("setores", "04"), "Recuperação": ("recuperacao", "05"), "Metodologia": ("metodologia", "06"), "Conclusões": ("conclusoes", "07")}
ESC = 1.5  # desenho em 1280x720, página em 1920x1080
ABAS = json.loads((DESIGN / "abas.json").read_text(encoding="utf-8"))

def lit(v):
    if isinstance(v, bool): v = "true" if v else "false"
    elif isinstance(v, (int, float)): v = f"{v}D"
    else: v = f"'{v}'"
    return {"expr": {"Literal": {"Value": v}}}
def props(sel=None, **kw):
    d = {"properties": {k: (v if isinstance(v, dict) else lit(v)) for k, v in kw.items()}}
    if sel: d["selector"] = sel
    return d
cor = lambda c: {"solid": {"color": lit(c)}}

rp = json.loads((DEF / "report.json").read_text(encoding="utf-8"))
itens = next(p for p in rp["resourcePackages"] if p["name"] == "RegisteredResources")["items"]
for pagina, (chave, num) in ARQ.items():
    fundo = f"fundo_{num}_{chave}.png"
    shutil.copy2(DESIGN / "fundos" / fundo, RES / fundo)
    if not any(i["name"] == fundo for i in itens):
        itens.append({"name": fundo, "path": fundo, "type": "Image"})
    pdir = DEF / "pages" / PAG[pagina]
    pg = json.loads((pdir / "page.json").read_text(encoding="utf-8"))
    img = pg["objects"]["background"][0]["properties"]["image"]["image"]
    img["name"] = lit(fundo)
    img["url"] = {"expr": {"ResourcePackageItem": {"PackageName": "RegisteredResources", "PackageType": 1, "ItemName": fundo}}}
    img["scaling"] = lit("Fit")
    (pdir / "page.json").write_text(json.dumps(pg, ensure_ascii=False, indent=2), encoding="utf-8")
    vis = pdir / "visuals"; vis.mkdir(exist_ok=True)
    for f in list(vis.glob("*/visual.json")):
        if json.loads(f.read_text(encoding="utf-8"))["visual"]["visualType"] == "actionButton":
            shutil.rmtree(f.parent)
    for i, a in enumerate(ABAS[chave]):
        nome = secrets.token_hex(10); d = vis / nome; d.mkdir()
        v = {"$schema": S, "name": nome,
             "position": {"x": a["x"] * ESC, "y": a["y"] * ESC, "z": 9000 + i * 10, "height": a["altura"] * ESC,
                          "width": a["largura"] * ESC, "tabOrder": 9000 + i * 10},
             "visual": {"visualType": "actionButton",
                "objects": {"icon": [props({"id": "default"}, shapeType="blank")],
                            "fill": [props({"id": s}, show=True, fillColor=cor("#FAF8F5"), transparency=100) for s in ("default", "hover", "press")],
                            "outline": [props({"id": s}, show=False) for s in ("default", "hover", "press")]},
                "visualContainerObjects": {"visualLink": [props(show=True, type="PageNavigation", navigationSection=PAG[a["rotulo"]])],
                                           "title": [props(show=False)], "background": [props(show=False)]},
                "drillFilterOtherVisuals": True},
             "howCreated": "InsertVisualButton"}
        (d / "visual.json").write_text(json.dumps(v, ensure_ascii=False, indent=2), encoding="utf-8")
(DEF / "report.json").write_text(json.dumps(rp, ensure_ascii=False, indent=2), encoding="utf-8")
print("ok")
