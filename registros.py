"""Registro de PSP del BCRA y alertas de la CNV: lectura y cruce con los casos.

Una coincidencia es de nombre y vale para hoy: ninguna de las listas dice cómo estaba la entidad en la fecha del caso.
Las personas se listan sin DNI y no se cruzan, porque un homónimo podría señalar a alguien equivocado.
"""
import csv
import html
import io
import json
import re
from datetime import date, datetime, timedelta, timezone

import base
import extraer as ex
from cruce_uif import LEGAL, RUBRO, normal, propios

BCRA, CNV = "BCRA · Registro de PSP", "CNV · Alertas"
BCRA_WEB = "https://www.bcra.gob.ar/registro-de-proveedores-de-servicios-de-pago-resultados-por-tipo/?tipoPSP="
BCRA_API = "https://www.bcra.gob.ar/api/endpoints/proveedores-psp.php?lang=es&tipoPSP="
CNV_WEB = "https://www.argentina.gob.ar/cnv/"
CNV_CESES = "https://www.cnv.gov.ar/SitioWeb/ProteccionInversor/TablaAdvertencias/"
CNV_PLANILLAS = [   # las publica argentina.gob.ar/cnv/alertas-al-inversor
    ("PSAV no inscripto", "1pIfrrS1UlTxyYtumH91s9fQkiEtX7pAdQ8O9lym2TzM", CNV_WEB + "alertas-al-inversor/advertencia-sobre-ciertos-psavs-no-inscriptos"),
    ("Otras entidades no inscriptas", "12p8SfrjqSkCeKcrmvoq0SJEyrm3kBjr1qxyUNzwfsp0", CNV_WEB + "otras-entidades")]
FUERA = "Ya no figura"

# Palabras que no distinguen a una entidad de otra: si el nombre tiene solo estas, hace falta la forma legal (S.A., S.R.L.)
GENERICAS = RUBRO | set("""pago pagos pay payment payments billetera billeteras wallet digital digitales capital capitales grupo group global control
solucion soluciones solutions solution trading trade trader markets market financial finance finanzas inversion inversiones inversor online argentino
medios medio tecnologia technology tecnologias click easy cash facil pronto simple plus real red network fast max go club academia
the and for of an o u un una buenos aires international company negocios valores bolsa bursatil app web portal plataforma administradora proveedor proveedores general city on ya soy one crypto cripto exchange""".split())
# Marcas de una sola palabra que son inconfundibles aunque no digan «pay» o «pago»
CLARAS = set("fiserv getnet ebanx dlocal global66 koywe cresium pedidosya uala mobbex remitee totalcoin profintech wibond zenrise ibanera".split())
# Nombres de pila frecuentes: alcanzan para no tratar como empresa a una persona publicada sin "Sr." ni DNI
PILA = set("""juan jose carlos luis jorge miguel angel marcelo marcos maria ana laura daniel daniela pablo diego gustavo sergio cristian christian adrian
alejandro alejandra alan andres antonio agustin agustina ariel brandon claudio cecilia damian dante dario emiliano emanuel eduardo ernesto fabrizzio fanny favio
facundo federico franco gabriel gaston gisel gonzalo guido hernan ivo jesus jonathan julian kevin lautaro leandro leonardo lucas luciano luciana manuel mario martin
matias mauricio maximiliano melina micaela michel nicolas oscar pedro ramiro raul ricardo roberto rodrigo roman santiago sebastian shirley stefani tomas uriel walter
yamila""".split())
_REDES = r"(facebook|instagram|youtube|linktr|t\.me|twitter|tiktok|telegram|blogspot)\b"
_FORMA = r"\b(s\.?\s?a\.?\s?u|s\.?\s?a\.?\s?s|s\.?\s?r\.?\s?l|s\.?\s?a|ltda?|llc|limited|inc|sapem|psp)\b\.?"
_DOC = re.compile(r"\(?\s*\b(?:D\.?\s?N\.?\s?I\.?|C\.?\s?U\.?\s?I\.?\s?[TL]\.?)[^\d()]{0,8}[\d.\-]{7,}\s*\)?", re.I)


def sin_documento(s):
    return re.sub(r"\s+", " ", _DOC.sub(" ", s or "")).replace(" ,", ",").strip(" ,.-")


def es_persona(nombre, descripcion=""):
    """Ante la duda, persona: solo se pierde un cruce."""
    n = nombre.strip()
    if re.search(_FORMA, ex.plano(n)) or re.search(r"https?:|www\.|\.com|\d", n, re.I):
        return False
    if PILA & set(re.findall(r"[a-z]+", ex.plano(n))) and not GENERICAS - {"y", "de", "la", "del", "las", "los"} & set(re.findall(r"[a-z]+", ex.plano(n))):
        return True
    if re.match(r"(sr|sra|sres|srta|señor)[a-z]*\.?\s", n, re.I) or re.fullmatch(r"[^,]+,\s*[^,]+", n) or re.search(r"\b[A-ZÁÉÍÓÚÑ][a-záéíóúñü]+\s+(de\s+)?[A-ZÁÉÍÓÚÑ]{3,}", n):
        return True
    ps = [p for p in ex.plano(n).split() if len(p) > 2]
    for m in re.finditer(r"\b(?:Sr|Sra|Sres|Sras|Srta|señor|señora|señores)\b\.?(.{0,160}?)(?= no se | al cese|\(|;|$)", descripcion or "", re.I):
        if ps and sum(p in ex.plano(m.group(1)) for p in ps) >= min(2, len(ps)):
            return True
    return False


def nombres_cnv(titulo, descripcion):
    """Entidades de una resolución: del título del expediente y, con forma legal, de la descripción."""
    if es_persona(sin_documento(titulo), descripcion):
        return []
    t = re.sub(r"https?\s*:\s*/+\s*(www\.)?", " ", sin_documento(titulo), flags=re.I)
    t = re.sub(r"(digitalizaci[oó]n\s+)?\b(expediente|expte)\.?\s*(n[°º.]*)?\s*(EX-)?[\d/\-]*|EX-[\d\-]+\s*-?\s*(-?APN-\S+)?|DENUNCIA ID \d+", " ", t, flags=re.I)
    t = re.sub(r"\bs\s*/.*$", " ", t, flags=re.I)
    t = re.sub(r"\b(denuncia\s*(c/)?|(portal|plataforma|sitio)( web)?)", " ", t, flags=re.I)
    partes = re.split(r"\s+y/o\s+|(?<=S\.[ALU]\.)\s+[ye]\s+|(?<=R\.L\.)\s+[ye]\s+|(?<=A\.U\.)\s+[ye]\s+|\s+y\s+(?=otr)|\s+o\s+|,(?!\s*S\.)|/", t, flags=re.I)
    partes += re.findall(r"\b((?:[A-ZÁÉÍÓÚÑ&][\wÁÉÍÓÚÑ.&\-]*\s+){1,5}(?:S\.?A\.?U?|S\.?R\.?L|S\.?A\.?S|LLC|LTD|LIMITED)\b\.?)", sin_documento(descripcion))
    out = {}
    for p in partes:
        p = re.sub(r"\s+", " ", p).strip(" .,;:-–\"“”'()#")
        if len(p) > 3 and not re.match(r"y?\s*otr[oa]s?\b|cnv|apn|supuesta|entidades v|sin nombre", p, re.I) and not re.search(_REDES, p, re.I) and not p.startswith("@") and not es_persona(p, descripcion):
            out.setdefault(ex.plano(p), p)
    return list(out.values())


def _guardar(c, fuente, prefijo, filas):
    """filas: (clave, titulo, sujeto, sector, anio, url, estado, extracto). Lo que dejó de publicarse queda marcado, no se borra."""
    if not filas:
        raise ValueError("la lista llegó vacía")
    habia = {r[0] for r in c.execute("SELECT clave FROM judicial WHERE clave LIKE ? AND estado<>?", (prefijo + "%", FUERA))}
    vistas = {f[0] for f in filas}
    if len(vistas) < len(habia) / 2:
        raise ValueError(f"llegaron {len(vistas)} registros y había {len(habia)}: no se cambió nada")
    hoy = date.today().isoformat()
    for f in filas:
        c.execute("""INSERT INTO judicial(clave,fuente,titulo,sujeto,sector,anio,url,estado,extracto,financiero,visto) VALUES(?,?,?,?,?,?,?,?,?,1,?)
            ON CONFLICT(clave) DO UPDATE SET titulo=excluded.titulo, sujeto=excluded.sujeto, sector=excluded.sector, anio=excluded.anio, url=excluded.url,
            estado=excluded.estado, extracto=excluded.extracto, visto=excluded.visto""", (f[0], fuente, *f[1:], hoy))
    c.executemany("UPDATE judicial SET estado=? WHERE clave=?", [(FUERA, k) for k in habia - vistas])
    return len(vistas)


def leer_bcra(c, traer):
    psp = {}
    for i in range(1, 10):
        j = json.loads(traer(BCRA_API + str(i)))
        if not j.get("success"):
            raise ValueError(f"el tipo {i} no respondió")
        for p in j["proveedores"]:
            x = psp.setdefault(p["id_proveedor"], dict(p, roles=[], tipo=i))
            x["roles"].append(re.sub(r"^Proveedor de Servicio de Pago que ofrece Cuenta de Pago$", "Cuentas de pago", j["tipo_psp_nombre"]))
    limpio = lambda s: re.sub(r"\s+", " ", s or "").strip()
    return _guardar(c, BCRA, "bcra|", [(f"bcra|{k}", f"PSP N° {p['codigo']}", limpio(p["denominacion_pj"]), ", ".join(p["roles"]), "", BCRA_WEB + str(p["tipo"]),
                                        "Inscripto", limpio(p["denominacion"])) for k, p in psp.items()])


def _anio(s):
    m = re.search(r"\b(20\d\d)\b", s or "")
    return m.group(1) if m else ""


def filas_ceses(datos):
    out = []
    for x in datos:
        t, d = re.sub(r"\s+", " ", x["Persona"] or "").strip(), re.sub(r"\s+", " ", x["Descripcion"] or "").strip()
        ms = re.search(r"-?\d+", x["Fecha"] or "")
        f = (datetime(1970, 1, 1, tzinfo=timezone.utc) + timedelta(milliseconds=int(ms.group()))).astimezone(timezone(timedelta(hours=-3))).date() if ms else None
        levantada = bool(x.get("RelacionReso")) or re.search(r"levantamiento|dejar? sin efecto|dejo sin efecto", ex.plano(x["TipoResoDescripcion"] + " " + d))
        url = x["Link"] if (x["Link"] or "").startswith("https://www.cnv.gov.ar/") else "https://www.cnv.gov.ar/SitioWeb/ProteccionInversor"
        nro = (x["NroReso"] or "").strip()
        out.append((f"cnv|cese|{nro}|{t}", nro + (f" ({f:%d/%m/%Y})" if f else ""), sin_documento(t), "Cese o advertencia", str(f.year) if f else "", url,
                    "Levantada" if levantada else "Vigente", sin_documento(d)[:700]))
    return out


def filas_planilla(lista, web, texto):
    out = []
    for f in list(csv.reader(io.StringIO(texto)))[1:]:
        nombre, _, fecha = (f + ["", "", ""])[:3]
        nombre = re.sub(r"\s+", " ", nombre).strip(" -")
        if nombre:
            out.append((f"cnv|{lista}|{nombre}", f"{lista}" + (f" ({fecha.strip()})" if _anio(fecha) else ""), sin_documento(nombre), lista, _anio(fecha), web, "Vigente", ""))
    return out


def filas_penales(pagina):
    out = []
    for tr in re.findall(r"<tr>\s*<td.*?</tr>", pagina, re.S):
        td = re.findall(r"<td[^>]*>(.*?)</td>", tr, re.S)
        if len(td) < 3:
            continue
        fecha, nro, quien = (re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", x))).strip() for x in td[:3])
        link = re.search(r'href="(https://(?:www\.)?argentina\.gob\.ar/[^"]+)"', td[1])
        out.append((f"cnv|penal|{nro}", f"{nro} ({fecha})", sin_documento(quien) or "Sin nombre publicado", "Denuncia penal de la CNV", _anio(fecha),
                    link.group(1) if link else CNV_WEB + "denuncias-penales", "Denuncia", ""))
    return out


def leer_cnv(c, traer, planilla, enviar):
    """Cada lista se guarda por separado: si una falla, las demás se actualizan igual."""
    def ceses():
        datos, columnas = [], ["Fecha", "TipoDescripcion", "RESOLUCION", "PERSONA", "DESCRIPCION", "Link", "RelacionReso", "RelacionResoLink"]
        while True:
            j = json.loads(enviar(CNV_CESES, dict(draw=1, start=len(datos), length=100, search=dict(value="", regex=False), order=[dict(column=0, dir="desc")],
                columns=[dict(data=x, name="", searchable=True, orderable=True, search=dict(value="", regex=False)) for x in columnas], busquedaAvanzadaPredicados=[])))
            datos += j["data"]
            if not j["data"] or len(datos) >= j["recordsTotal"]:
                return filas_ceses(datos)
    tareas = [("cese", ceses), ("penal", lambda: filas_penales(traer(CNV_WEB + "denuncias-penales")))]
    tareas += [(l, lambda l=l, i=i, w=w: filas_planilla(l, w, planilla(i))) for l, i, w in CNV_PLANILLAS]
    n, fallas = 0, []
    for nombre, leer in tareas:
        try:
            n += _guardar(c, CNV, f"cnv|{nombre}|", leer())
        except Exception as e:
            fallas.append(f"{nombre}: {type(e).__name__} {e}"[:90])
    if fallas and not n:
        raise ValueError("; ".join(fallas))
    return f"{n} registros" + (" · con fallas: " + "; ".join(fallas) if fallas else "")


def _marca(s):
    """Expresión para una marca, que en el texto tiene que estar escrita como nombre propio."""
    return r"\s+".join("(?:" + "|".join(sorted({re.escape(x) for x in (p, p.capitalize(), p.upper()) if not x[0].islower()} or {re.escape(p.capitalize())})) + ")" for p in s.split())


def marca_clara(s):
    p = re.findall(r"[a-z0-9]+", ex.plano(s))
    if len(p) != 1 or p[0] in GENERICAS:
        return False
    return p[0] in CLARAS or (len(p[0]) >= 6 and bool(re.search(r"pay|pago|bille|coin", p[0])) and not re.fullmatch(r"\w*pagos?", p[0][:5]))


def es_banco(alias):
    return bool(re.match(r"Banco |BBVA|ICBC|HSBC|Santander", alias))


def _entidad(por, d, nombre, tipo):
    aliases = [a for a in ex.instituciones(nombre) if tipo == "cnv" or not es_banco(a)]
    limpio = re.sub(r"\(.*?\)|https?://\S+", " ", nombre)
    ts = [t for t in normal(re.sub(_FORMA, " ", ex.plano(limpio))).split() if t not in LEGAL]
    alias = "MODO" if nombre == "MODO" else aliases[0] if aliases else None
    if not ts and not alias:
        return
    e = por.setdefault((tipo, alias or " ".join(ts)), dict(tipo=tipo, entidad=alias or nombre, alias=alias, tokens=ts, completo=" ".join(ts), registros=[],
                                                          propio=[t for t in ts if t not in GENERICAS and len(t) > 2],
                                                          marca=re.compile(r"(?<![\w.])" + _marca(nombre) + r"(?!\w)") if len(ts) == 1 and not re.search(_FORMA, ex.plano(nombre)) and (marca_clara(nombre) or (tipo == "cnv" and len(ts[0]) > 5 and ts[0] not in GENERICAS)) else None))
    if all(x["id"] != d["id"] for x in e["registros"]):
        e["registros"].append(dict(id=d["id"], titulo=d["titulo"], sujeto=d["sujeto"], marca=d["extracto"] if tipo == "bcra" else "", lista=d["sector"], url=d["url"]))


def entidades(c):
    por = {}
    for d in c.execute("SELECT id,clave,titulo,sujeto,sector,anio,url,estado,extracto FROM judicial WHERE clave LIKE 'bcra|%' AND estado='Inscripto'"):
        for n in {d["sujeto"], d["extracto"]} - {""}:
            _entidad(por, d, n, "bcra")
    for d in c.execute("SELECT id,clave,titulo,sujeto,sector,anio,url,estado,extracto FROM judicial WHERE clave LIKE 'cnv|%' AND estado IN ('Vigente','Denuncia') ORDER BY anio DESC, id"):
        for n in nombres_cnv(d["sujeto"], d["extracto"]):
            _entidad(por, d, n, "cnv")
    return list(por.values())


def sin_coincidencia(instituciones, registros):
    """Entidades nombradas que no son bancos y no aparecen en ninguna lista. No prueba nada: puede figurar con otra razón social."""
    return [i for i in instituciones if not es_banco(i) and i not in ("$LIBRA", "Cuenta DNI", "Prisma") and all(r["entidad"] != i for r in registros)]


def comparar(e, nombre):
    """'exacta', 'parcial' o None entre una entidad de más de una palabra (o con forma legal) y un nombre propio de la nota."""
    n = f" {normal(nombre)} "
    if not e["completo"] or f" {e['completo']} " not in n:
        return None
    if re.search(re.escape(f" {e['completo']} ") + r"(sa|srl|sas|sau|ltda|limitada|s a u|s a s) ", n):
        return "exacta"
    if len(e["tokens"]) < 2 or not e["propio"]:
        return None
    return "exacta" if len(e["propio"]) >= 2 or e["tipo"] == "bcra" else "parcial"


def activar(c):
    """Suma las marcas inconfundibles del registro a las entidades que reconoce el recolector."""
    ms = {d["extracto"] for d in c.execute("SELECT extracto FROM judicial WHERE clave LIKE 'bcra|%' AND estado='Inscripto'") if marca_clara(d["extracto"])}
    ex.reconocer({m: r"(?<![\w.])" + _marca(m) + r"(?!\w)" for m in ms if not any(re.search(p, ex.plano(m)) for p in ex.INSTITUCIONES.values())})


def cruzar(c):
    """{evento: [{tipo, entidad, nivel, directa, nombre, nota, registros}]}"""
    out, indice, marcas, alias = {}, {}, [], {}
    for e in entidades(c):
        if e["alias"]:
            alias.setdefault(e["alias"], []).append(e)
        elif e["marca"]:
            marcas.append(e)
        if e["tokens"]:
            indice.setdefault(max(e["tokens"], key=len), []).append(e)
    for d in c.execute("SELECT id, evento_id, titulo, resumen, url, instituciones, propios FROM documentos ORDER BY fecha, id"):
        caso = out.setdefault(d["evento_id"], {})

        def sumar(e, nivel, directa, nombre):
            k, previo = (e["tipo"], e["entidad"]), caso.get((e["tipo"], e["entidad"]))
            if nivel and (not previo or (nivel == "exacta", directa) > (previo["nivel"] == "exacta", previo["directa"])):
                caso[k] = dict(tipo=e["tipo"], entidad=e["entidad"], nivel=nivel, directa=directa, nombre=nombre[:120], nota=dict(titulo=d["titulo"], url=d["url"]), registros=e["registros"])
        visible = d["titulo"] + ". " + (d["resumen"] or "")
        en_titulo = set(ex.instituciones(visible))
        for a in en_titulo | set(base.lista(d["instituciones"])):
            for e in alias.get(a, []):
                sumar(e, "exacta", a in en_titulo, a)
        for e in marcas:
            m = e["marca"].search(visible)
            if m:
                sumar(e, "exacta" if e["tipo"] == "bcra" else "parcial", True, m.group())
        for nombre, directa in [(x, True) for x in propios(d["titulo"]) + propios(d["resumen"] or "")] + [(x, False) for x in base.lista(d["propios"])]:
            for t in set(normal(nombre).split()):
                for e in indice.get(t, []):
                    sumar(e, comparar(e, nombre), directa, nombre)
    return {k: sorted(v.values(), key=lambda x: (x["tipo"] != "cnv", x["nivel"] != "exacta", not x["directa"], x["entidad"])) for k, v in out.items() if v}
