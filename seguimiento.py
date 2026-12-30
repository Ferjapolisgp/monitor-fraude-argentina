"""Del hackeo a la estafa: avisa si una entidad hackeada aparece en estafas dentro de los 90 días."""
import re
from datetime import date, timedelta

import base
import extraer as ex

DIAS = 90
# Un fallo, una multa o un juicio llegan mucho después del hecho: la estafa es anterior al hackeo
FALLO = r"\bmult(aron|an|o|ad[oa]s?)\b|\bconden|indemniz|resarc|\bjuicio\b|apelaci|sentencia|\bfallo\b|casacion|sobrese|debera[n]? (pagar|devolver|restituir)|(justicia|juez|jueza|camara) (ordeno|obligo)"


def hackeos(c, hoy=None):
    """Cada hackeo con entidad reconocida en el título, y las estafas posteriores que la nombran."""
    hoy = hoy or date.today().isoformat()
    docs = {}
    for d in c.execute("SELECT evento_id, fecha, titulo, resumen, instituciones FROM documentos ORDER BY fecha, id"):
        docs.setdefault(d["evento_id"], []).append(d)
    evs = c.execute("SELECT id, titulo, fecha, tipo FROM eventos WHERE estado!='descartado' ORDER BY fecha DESC, id DESC").fetchall()
    vistos = {tuple(v) for v in c.execute("SELECT hackeo, estafa, entidad FROM avisos_vistos")}
    out = []
    for hk in (e for e in evs if e["tipo"] == "hackeo"):
        entidades = sorted({i for d in docs.get(hk["id"], []) for i in ex.instituciones(d["titulo"])})
        hasta = (date.fromisoformat(hk["fecha"]) + timedelta(days=DIAS)).isoformat()
        casos = []
        for es in evs:
            # el caso tiene que haberse conocido después del hackeo: si ya existía, no pudo derivar de él
            if es["tipo"] != "fraude" or not hk["fecha"] <= es["fecha"] <= hasta:
                continue
            for ent in entidades:
                enc = [(d["fecha"], ent in ex.instituciones(d["titulo"] + " " + (d["resumen"] or ""))) for d in docs.get(es["id"], [])
                       if d["fecha"] <= hasta and (ent in base.lista(d["instituciones"]) or ent in ex.instituciones(d["titulo"] + " " + (d["resumen"] or "")))]
                if not enc:
                    continue
                directa = any(x[1] for x in enc)
                previa = bool(re.search(FALLO, ex.plano(docs[es["id"]][0]["titulo"])))
                fecha = min(f for f, x in enc if x == directa)
                casos.append(dict(id=es["id"], titulo=es["titulo"], entidad=ent, fecha=fecha, directa=directa and not previa, previa=previa,
                                  dias=(date.fromisoformat(fecha) - date.fromisoformat(hk["fecha"])).days,
                                  visto=(hk["id"], es["id"], ent) in vistos))
        out.append(dict(id=hk["id"], titulo=hk["titulo"], fecha=hk["fecha"], hasta=hasta, entidades=entidades,
                        activo=bool(entidades) and hoy <= hasta,
                        dia=min(DIAS, max(0, (date.fromisoformat(hoy) - date.fromisoformat(hk["fecha"])).days)),
                        casos=sorted(casos, key=lambda x: (not x["directa"], x["fecha"]))))
    return out


def en_curso(c):
    """Entidades hackeadas cuyo plazo de 90 días sigue abierto."""
    return sorted({e for x in hackeos(c) if x["activo"] for e in x["entidades"]})
