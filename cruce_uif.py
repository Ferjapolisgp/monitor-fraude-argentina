"""Cruce entre las empresas nombradas en los casos y las sancionadas por la UIF."""
import re
from functools import lru_cache

import base
import extraer as ex

LEGAL = {"sa", "srl", "ltda", "limitada", "sas", "saic"}
_EMPRESA = r"\b(s\.?\s?a\.?|s\.?r\.?l\.?|ltda|limitada|banco|bank|cooperativa|coop|mutual|asociacion|asoc|cia|company|propiedades|inmobiliaria|inmobiliarios|hipodromo)(\b|$)"
# Palabras que describen el rubro y no distinguen a una empresa de otra
RUBRO = set("""cooperativa coop de del la las el los y e en credito crdito consumo vivienda vienda servicio servicios transporte asistencia asociacion
asoc mutual sociedad bolsa cambio cambios agencia compania cia financiera fiduciaria fidu bursatil propiedades propiedad inmobiliaria inmobiliarios
negocios automoviles automotores automobile instituto seguros internacional desarrollos norte mundo cultural social profesional profesionales
personal empleados trust investment investments global hnos company banco bank argentina""".split())
_MAY = r"(?:[A-ZÁÉÍÓÚÑ][\wáéíóúñü]*(?:\.[A-Z]\.?)*|S\.\s?A\.|S\.\s?R\.\s?L\.|&)"
_PROPIO = re.compile(_MAY + r"(?:\s+(?:(?:de|del|la|las|los|y|e)\s+){0,2}" + _MAY + r")*")
_COOP = re.compile(r"\b(?:[Cc]ooperativa|[Mm]utual)\b[^.,;:\n]{0,70}")


@lru_cache(20000)
def normal(s):
    s = ex.plano(s)
    s = re.sub(r"\bs\.?\s?r\.?\s?l\b\.?", " srl ", re.sub(r"\bs\.?\s?a\.?(?=\W|$)", " sa ", s))
    return " ".join(re.findall(r"[a-z0-9]+", s))


@lru_cache(20000)
def bancos(s):
    return frozenset(ex.instituciones(s))


def propios(texto):
    """Nombres propios de una nota. Es lo único que se guarda del texto, para poder volver a cruzar."""
    out = {re.sub(r"\s+", " ", m.group()).strip() for rx in (_PROPIO, _COOP) for m in rx.finditer(texto or "")}
    return sorted(x for x in out if len(x) > 4 and (" " in x or "." in x))[:400]


def empresas(c):
    """Sancionadas que se pueden comparar: con nombre completo, que no sean personas y con sanción vigente."""
    por = {}
    for s in c.execute("SELECT id, titulo, sujeto, anio, url, estado, sector FROM judicial WHERE fuente LIKE 'UIF%' ORDER BY anio DESC, id"):
        n = ex.plano(s["sujeto"])
        if " " not in s["sujeto"].strip() or re.fullmatch(r"[A-ZÁÉÍÓÚÑ.\s]{1,9}", s["sujeto"]) or not re.search(_EMPRESA, n) or "nulidad total" in ex.plano(s["estado"]):
            continue
        ts = [t for t in normal(re.sub(r"\(.*?\)", " ", s["sujeto"])).split() if t not in LEGAL]
        if not ts:
            continue
        banco = ex.instituciones(s["sujeto"]) if re.match(r"(banco|bbva|hsbc)\b", n) else []
        clave = banco[0] if banco else " ".join(ts)
        e = por.setdefault(clave, dict(entidad=banco[0] if banco else s["sujeto"], alias=banco[0] if banco else None, completo=" ".join(ts),
                                       nucleo=[t for t in ts if t not in RUBRO], social=bool(re.search(r"cooperativa|\bcoop\b|mutual", n)), sanciones=[]))
        e["sanciones"].append(dict(id=s["id"], titulo=s["titulo"], anio=s["anio"], url=s["url"], estado=s["estado"]))
    return list(por.values())


def comparar(e, nombre):
    """'exacta', 'parcial' o None para una empresa sancionada y un nombre propio de la nota."""
    n = f" {normal(nombre)} "
    if e["alias"]:
        return "exacta" if e["alias"] in bancos(nombre) else None
    if f" {e['completo']} " in n:
        con_forma = re.search(re.escape(f" {e['completo']} ") + r"(sa|srl|ltda|limitada|sas) ", n)
        if con_forma or (" " in e["completo"] and e["nucleo"]):
            return "exacta"
    if not e["nucleo"]:
        return None
    nucleo = " ".join(e["nucleo"])
    if e["social"]:   # "cooperativa Fénix": el nombre solo no alcanza, tiene que decir que es cooperativa o mutual
        return "parcial" if re.search(r" (cooperativa|mutual) ", n) and f" {nucleo} " in n else None
    return "parcial" if len(e["nucleo"]) >= 2 and f" {nucleo} " in n else None


def cruzar(c):
    """{evento: [{entidad, nivel, directa, nombre, nota, sanciones}]}"""
    es, out = empresas(c), {}
    for d in c.execute("SELECT id, evento_id, titulo, resumen, url, propios FROM documentos ORDER BY fecha, id"):
        visible = propios(d["titulo"]) + propios(d["resumen"] or "")
        for nombre, directa in [(x, True) for x in visible] + [(x, False) for x in base.lista(d["propios"])]:
            for e in es:
                nivel = comparar(e, nombre)
                if not nivel:
                    continue
                caso = out.setdefault(d["evento_id"], {})
                previo = caso.get(e["entidad"])
                peso = (nivel == "exacta", directa)
                if not previo or peso > (previo["nivel"] == "exacta", previo["directa"]):
                    caso[e["entidad"]] = dict(entidad=e["entidad"], nivel=nivel, directa=directa, nombre=nombre[:120],
                                              nota=dict(titulo=d["titulo"], url=d["url"]), sanciones=e["sanciones"])
    return {k: sorted(v.values(), key=lambda x: (x["nivel"] != "exacta", not x["directa"], x["entidad"])) for k, v in out.items()}
