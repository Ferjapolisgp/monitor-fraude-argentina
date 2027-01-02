"""Recolector: lee fuentes públicas permitidas, descarta lo irrelevante y agrupa noticias en eventos únicos.

Uso:  python recolector.py [--historico]
"""
import csv
import gzip
import hashlib
import html
import io
import json
import os
import re
import sys
import threading
import time
import urllib.parse as up
import urllib.request as ur
import urllib.robotparser as rp
import xml.etree.ElementTree as ET
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from email.utils import parsedate_to_datetime

import base
import cruce_uif
import extraer as ex
import registros
import seguimiento

UA = "Mozilla/5.0 (compatible; NewsMonitor/0.1)"
CACHE = os.environ.get("PORTAL_CACHE")  # solo para desarrollo
AR = timezone(timedelta(hours=-3))

RSS = {
    "Infobae": "https://www.infobae.com/arc/outboundfeeds/rss/",
    "La Nación": "https://www.lanacion.com.ar/arc/outboundfeeds/rss/",
    "Clarín Policiales": "https://www.clarin.com/rss/policiales/",
    "Ámbito Economía": "https://www.ambito.com/rss/pages/economia.xml",
    "iProUP": "https://www.iproup.com/rss/home",
    "Perfil": "https://www.perfil.com/feed",
    "La Capital": "https://www.lacapital.com.ar/rss/pages/home.xml",
    "La Gaceta": "https://www.lagaceta.com.ar/rss",
    "Río Negro": "https://www.rionegro.com.ar/feed/",
    "El Día": "https://www.eldia.com/.rss",
}
MESES_HISTORIA = 24
WP_BUSCAR = ["estafa", "defraudación", "lavado de activos", "phishing", "criptomonedas", "billetera virtual", "hackeo"]
CORDOBA = "https://www.mpfcordoba.gob.ar/feed/"
SANTA_FE = "https://www.mpa.santafe.gov.ar/noticias/noticias/29"
BUSQUEDAS = [
    '"lavado de activos" billetera virtual', '"lavado de activos" financiera procesaron', '"lavado de dinero" cripto Argentina',
    "estafa billeteras virtuales Argentina millones", "estafa Mercado Pago detenidos", "estafa piramidal criptomonedas Argentina",
    "fraude banco Argentina detenidos transferencias", "hackeo banco Argentina", "hackeo billetera virtual Argentina",
    "ciberataque fintech Argentina", "phishing homebanking Argentina detenidos", "SIM swapping estafa Argentina",
    "intermediación financiera no autorizada condena", "PSP lavado de activos BCRA", "Interbanking hackeo", "Ripio hackeo",
    "Sur Finanzas lavado", "cueva financiera allanamiento lavado", "UIF querellante lavado de activos fintech",
]
FISCALES = ["criminalidad-economica", "ciberdelincuencia"]
FISCALES_BUSCAR = ["billeteras virtuales", "criptomonedas lavado", "estafas bancarias", "intermediación financiera no autorizada"]
UIF_PLANILLA = "1A7fxqsM6MY0bg-dlW4nBxDACjKGXsWdJMb57zKvjHkE"  # publicada en argentina.gob.ar/uif/sanciones
SAIJ_BUSCAR = ['texto:"lavado de activos"', 'texto:"intermediación financiera"', 'texto:phishing', 'texto:"billetera virtual"',
               'texto:"estafa informática"', 'texto:"Mercado Pago"']

_robots, _cerrojo, _turnos = {}, threading.Lock(), {}


class NoPermitido(Exception):
    pass


def _en_cache(url):
    f = CACHE and os.path.join(CACHE, hashlib.sha1(url.encode()).hexdigest())
    return f if f and os.path.exists(f) else None


def _bajar(url, espera=20):
    if CACHE:
        if _en_cache(url):
            return open(_en_cache(url), "rb").read()
        f = os.path.join(CACHE, hashlib.sha1(url.encode()).hexdigest())
    with ur.urlopen(ur.Request(url, headers={"User-Agent": UA, "Accept-Language": "es-AR,es"}), timeout=espera) as r:
        datos = r.read(15_000_000)
    if datos[:2] == b"\x1f\x8b":
        datos = gzip.decompress(datos)
    if CACHE:
        os.makedirs(CACHE, exist_ok=True)
        open(f, "wb").write(datos)
    return datos


def permitido(url):
    p = up.urlsplit(url)
    raiz = f"{p.scheme}://{p.netloc}"
    with _cerrojo:
        r = _robots.get(raiz)
    if r is None:
        r = rp.RobotFileParser()
        try:
            r.parse(_bajar(raiz + "/robots.txt", 10).decode("utf8", "replace").splitlines())
        except ur.HTTPError as e:
            if e.code in (401, 403) or e.code >= 500:
                r.disallow_all = True
            else:
                r.allow_all = True
        except Exception:
            r.disallow_all = True
        r.modified()
        with _cerrojo:
            _robots[raiz] = r
    return r.can_fetch("NewsMonitor", url)


def traer(url):
    """Descarga respetando robots.txt y con una pausa por sitio."""
    if not url.startswith(("http://", "https://")):
        raise NoPermitido("Dirección no válida")
    if not permitido(url):
        raise NoPermitido("El sitio no permite la lectura automática de esta página")
    host = up.urlsplit(url).netloc
    with _cerrojo:
        t = _turnos.setdefault(host, threading.Lock())
    with t:
        nueva = not _en_cache(url)
        try:
            b = _bajar(url)
        finally:
            if nueva:   # la pausa que pide el sitio en robots.txt, o 0,4 s
                time.sleep(max(0.4, float(_robots[f"{up.urlsplit(url).scheme}://{host}"].crawl_delay("NewsMonitor") or 0)))
    try:
        return b.decode("utf8")   # muchos sitios declaran otra codificación y envían UTF-8
    except UnicodeDecodeError:
        pass
    m = re.search(rb'charset=["\']?([\w-]+)', b[:3000])
    cs = m.group(1).decode() if m else "utf8"
    try:
        return b.decode(cs, "replace")
    except LookupError:
        return b.decode("utf8", "replace")


def limpio(s):
    s = re.sub(r"<(script|style|figure|figcaption)\b.*?</\1>", " ", s or "", flags=re.S | re.I)
    s = re.sub(r"</(p|h\d|li|div)>", "\n", s, flags=re.I)
    s = html.unescape(re.sub(r"<[^>]+>", " ", s))
    return re.sub(r"[ \t\r\xa0]+", " ", re.sub(r"\s*\n\s*", "\n", s)).strip()


def canonica(url):
    p = up.urlsplit(url)
    host = p.netloc.lower()
    q = "" if not re.search(r"(^|&)(id|p|nota|idnota)=", p.query, re.I) else p.query
    return up.urlunsplit(("https", host, re.sub(r"/amp/?$", "/", p.path), q, ""))


def fecha_iso(s):
    if not s:
        return None
    try:
        d = datetime.fromisoformat(s.replace("Z", "+00:00"))
    except ValueError:
        try:
            d = parsedate_to_datetime(s)
        except (ValueError, TypeError):
            m = re.match(r"(20\d\d-\d\d-\d\d)", s)
            return m.group(1) if m else None
    return (d.astimezone(AR) if d.tzinfo else d).date().isoformat()


# ---------- fuentes ----------
def leer_rss(url):
    raiz = ET.fromstring(re.sub(r"^\s*<\?xml[^>]*\?>", "", traer(url)).strip())
    for it in raiz.iter("item"):
        g = lambda n: (it.findtext(n) or "").strip()
        fuente = next((e.text for e in it if e.tag.endswith("}Source")), None)
        link = g("link")
        if "apiclick.aspx" in link:
            link = up.parse_qs(up.urlsplit(link).query).get("url", [link])[0]
        yield dict(url=canonica(link), titulo=limpio(g("title")), resumen=limpio(g("description"))[:600],
                   fecha=fecha_iso(g("pubDate")), medio=fuente)


def leer_bing(q):
    return leer_rss("https://www.bing.com/news/search?" + up.urlencode(dict(q=q, format="rss", setmkt="es-AR", setlang="es")))


def leer_fiscales(url):
    for u in dict.fromkeys(re.findall(r'href="(https://www\.fiscales\.gob\.ar/(?:criminalidad-economica|ciberdelincuencia|fiscalias|corrupcion|narcocriminalidad)/[a-z0-9-]{25,}/)"', traer(url))):
        yield dict(url=u, titulo="", resumen="", fecha=None, medio="Ministerio Público Fiscal")


def del_tema(texto):
    """Filtro barato por título o dirección, antes de abrir la nota."""
    t = ex.plano(texto)
    return bool(re.search(r"lavado (activos|dinero)|" + "|".join(r for _, r in ex.TIPOS), t)) \
        and not (re.search(ex.EXTRANJERO, t) and not re.search(ex.ARGENTINO, t))


def limite():
    return (date.today() - timedelta(days=round(MESES_HISTORIA * 30.44))).isoformat()


def leer_wp(a):
    """Buscador de un sitio WordPress: página por página hasta la fecha límite, o solo la primera."""
    base_url, q, medio, historico = a
    for p in range(1, 121 if historico else 2):
        try:
            items = list(leer_rss(base_url + "?" + up.urlencode({"s": q, "paged": p})))
        except ur.HTTPError as e:
            if e.code == 404 and p > 1:   # se terminaron las páginas
                return
            raise
        for d in items:
            if del_tema(d["titulo"] + " " + d["resumen"]):
                yield dict(d, medio=medio)
        if not items or min(d["fecha"] or "9" for d in items) < limite():
            return


def leer_santa_fe(historico):
    raiz = SANTA_FE.split("/noticias/")[0]
    for p in range(1, 201 if historico else 3):
        t = traer(SANTA_FE + (f"?page={p}" if p > 1 else ""))
        ids = []
        for m in re.finditer(r'<a [^>]*href="/noticias/noticia/(\d+)"[^>]*>(.*?)</a>', t, re.S):
            ids.append(int(m.group(1)))
            g = lambda c: limpio(" ".join(re.findall(r'<p class="[^"]*' + c + r'[^"]*"[^>]*>(.*?)</p>', m.group(2), re.S)))
            if del_tema(limpio(m.group(2))):
                yield dict(url=f"{raiz}/noticias/noticia/{ids[-1]}", titulo=g("titulo"), resumen=g("copete")[:600], fecha=None, medio="Fiscalía de Santa Fe")
        if not ids:
            return
        if p % 10 == 0 and (articulo(dict(url=f"{raiz}/noticias/noticia/{min(ids)}", titulo="", resumen="", fecha=None))["fecha"] or "9") < limite():
            return


def _locs(url):
    return re.findall(r"<loc>\s*(.*?)\s*</loc>", traer(url))


def leer_archivo(nombre):
    """Archivo histórico de un diario, desde los índices que publica para buscadores."""
    lim = limite()
    if nombre == "La Capital":
        partes = [u for u in _locs("https://www.lacapital.com.ar/sitemap/news-full/sitemap-index.xml") if lim[:7].replace("-", "") <= (re.findall(r"-(\d{6})\.", u) or ["0"])[0]]
    elif nombre == "La Gaceta":   # un índice por edición diaria
        partes = _locs("https://www.lagaceta.com.ar/rss/index_historico.xml")[:round(MESES_HISTORIA * 30.44)]
    else:
        partes = _locs("https://www.eldia.com/sitemap-index.xml")
    for u in partes:
        try:
            notas = _locs(u)
        except NoPermitido:
            raise
        except Exception:
            continue   # falta un índice: se sigue con el resto
        for n in notas:
            if del_tema(re.sub(r"[-_/]", " ", up.urlsplit(n).path)):
                yield dict(url=canonica(n), titulo="", resumen="", fecha=None, medio=nombre)
        if nombre == "El Día":   # la dirección termina con la hora de publicación
            horas = [int(x) for x in re.findall(r"_(\d{10})(?:\s|$)", "\n".join(notas))]
            if not horas or date.fromtimestamp(max(horas)).isoformat() < lim:
                return


def articulo(d):
    """Completa título, bajada, fecha y texto. El texto se analiza y no se guarda."""
    t = traer(d["url"])

    def meta(*ns):
        for n in ns:
            for tag in re.findall(r"<meta\b[^>]*>", t):
                if re.search(r'(property|name|itemprop)=["\']' + re.escape(n) + r'["\']', tag):
                    m = re.search(r'content="([^"]*)"|content=\'([^\']*)\'', tag)
                    if m:
                        return limpio(m.group(1) or m.group(2) or "")
        return ""
    cuerpo, pub = "", None

    def buscar(o):
        nonlocal cuerpo, pub
        if isinstance(o, dict):
            if isinstance(o.get("articleBody"), str) and len(o["articleBody"]) > len(cuerpo):
                cuerpo = o["articleBody"]
            pub = pub or (o.get("datePublished") if isinstance(o.get("datePublished"), str) else None)
            for v in o.values():
                buscar(v)
        elif isinstance(o, list):
            for v in o:
                buscar(v)
    for s in re.findall(r'<script[^>]*ld\+json[^>]*>(.*?)</script>', t, re.S):
        try:
            buscar(json.loads(s, strict=False))
        except ValueError:
            pass
    if "fiscales.gob.ar" in d["url"]:
        i = t.find('class="article-content"')
        f = min([x for x in (t.find(m, i) for m in ('class="tag post-tag', "aside-widget", "</article>")) if x > 0] or [i + 60000])
        cuerpo = t[i + 24:f] if i > 0 else ""
    elif "mpa.santafe" in d["url"] or "mpfcordoba" in d["url"]:
        i = max(t.find("seccion-cuerpo"), t.find('widget-theme-post-content"'))
        f = min([x for x in (t.find(m, i) for m in ("</section>", "<footer")) if x > 0] or [i + 60000])
        cuerpo = "\n".join(re.findall(r"<p\b[^>]*>(.*?)</p>", t[i:f], re.S)) if i > 0 else ""
    elif len(cuerpo) < 300:
        art = max(re.findall(r"<article\b.*?</article>", t, re.S) or [""], key=len)
        cuerpo = "\n".join(p for p in re.findall(r"<p\b[^>]*>(.*?)</p>", art, re.S))
    d["texto"] = limpio(html.unescape(cuerpo))
    d["titulo"] = re.sub(r"\s+[-|–]\s+(Fiscales\.gob\.ar|Infobae|LA NACION|Clar[ií]n).*$", "", meta("og:title") or d["titulo"])
    d["resumen"] = (meta("og:description", "description") or d["resumen"])[:600]
    d["fecha"] = fecha_iso(meta("article:published_time") or pub) or d["fecha"]
    d["medio"] = d.get("medio") or meta("og:site_name") or up.urlsplit(d["url"]).netloc.replace("www.", "")
    return d


# ---------- agrupación en eventos ----------
def precisas(ms):
    """Cifras con 5 o más dígitos significativos: funcionan como huella del caso."""
    return {round(v) for v, _, _, _ in ms if len(str(round(v)).rstrip("0")) >= 5}


def mismo_caso(d, o, raras=frozenset()):
    """Puntaje de que d y el documento guardado o hablen del mismo caso (0 = casos distintos)."""
    dias = abs((date.fromisoformat(d["fecha"]) - date.fromisoformat(o["fecha"])).days)
    ra, rb = ex.raices(d["titulo"]), ex.raices(o["titulo"])
    j = len(ra & rb) / max(1, len(ra | rb))
    visible = lambda x: set(ex.instituciones(x["titulo"] + " " + (x["resumen"] or ""))) & ex.CASOS
    ia, ib = set(d["inst"]), set(base.lista(o["instituciones"]))
    if visible(d) & visible(o) or ((visible(d) & ib or visible(o) & ia) and j >= .12):
        return 3 + j
    # misma cifra exacta ($95.897.886) en ambas notas
    if any(abs(a - b) <= 2 for a in precisas(d["ms"]) for b in precisas(o["ms"])):
        return 2.5 + j
    if dias > 900:
        return 0
    ta, xa = set(d["nom_titulo"]), set(d["nom_texto"])
    tb, xb = set(base.lista(o["nom_titulo"])), set(base.lista(o["nom_texto"]))
    inst = {ex.plano(w) for i in ex.INSTITUCIONES for w in i.split()}
    comun_t = (ta & tb) - inst
    comun_x = {n for n in xa & xb if not set(n.split()) & ex._GENERICO}
    fuerte = [n for n in comun_x if set(n.split()) & (ta | tb)]
    central = [n for n in fuerte if set(n.split()) & ta & tb]   # nombrado en los dos títulos
    # una sola persona mencionada de paso no alcanza: une causas distintas
    if (central and j >= .1 and dias <= 300) or (fuerte and len(comun_x) >= 2 and j >= .06) or (fuerte and j >= .2):
        return 2 + j
    if (len(comun_t) >= 2 and j >= .2) or (comun_t and j >= .3):
        return 1.5 + j
    if dias <= 180 and len(comun_x) >= 3 and j >= .1:
        return 1.2 + j
    if dias <= 180 and len(ra & rb & raras) >= 2 and j >= .15:
        return 1.1 + j
    # misma cifra redonda y destacada, misma clase de hecho, misma semana
    da = {(v, m) for v, m, rol, n in d["ms"] if rol == "fraude" and n <= 1 and v >= 1e6}
    db = {(v, m) for v, m, rol, n in o["ms"] if rol == "fraude" and n <= 1 and v >= 1e6}
    if dias <= 10 and da & db and d["tipo"] == o["tipo"]:
        return 1.1 + j
    if j >= .45 and (dias <= 15 or (dias <= 400 and d["titulo"].split(":")[0] == o["titulo"].split(":")[0])):
        return 1 + j
    # misma cifra grande y poco redonda ($27 mil millones): la misma causa si algo más coincide
    grandes = lambda ms: {(v, m) for v, m, rol, n in ms if rol == "fraude" and v >= (1e8 if m == "ARS" else 1e6) and len(str(round(v)).rstrip("0")) >= 2}
    if dias <= 180 and grandes(d["ms"]) & grandes(o["ms"]) and (j >= .15 or comun_x):
        return 1.1 + j
    # misma cifra en el cuerpo y títulos parecidos: la misma causa en otra etapa
    todas = lambda ms: {(v, m) for v, m, rol, _ in ms if rol == "fraude" and v >= 1e6}
    if j >= .3 and todas(d["ms"]) & todas(o["ms"]):
        return 1 + j
    if d["tipo"] == o["tipo"] == "hackeo":
        td, to = set(ex.instituciones(d["titulo"])), set(ex.instituciones(o["titulo"]))
        if (dias <= 30 and td & to) or (dias <= 10 and (td & ib or to & ia)):
            return 1 + j
    return 0


def guardar(c, d, caso=None):
    """Guarda un documento. Devuelve 'nuevo', 'novedad' o None si ya existía.

    caso: None lo agrupa solo, 0 abre un caso nuevo y un número lo suma a ese caso.
    """
    if c.execute("SELECT 1 FROM documentos WHERE url=?", (d["url"],)).fetchone():
        return None
    d["nom_titulo"], d["nom_texto"] = map(sorted, ex.nombres(d["titulo"], d["titulo"] + ". " + d["resumen"] + "\n" + d["texto"]))
    d["inst"] = ex.instituciones(d["titulo"] + " " + d["resumen"] + " " + d["texto"])
    lista = [(n, m) for n, t in enumerate((d["titulo"], d["resumen"], d["texto"])) for m in ex.montos(t, n)]
    d["ms"] = [(m["valor"], m["moneda"], m["rol"], n) for n, m in lista]
    previos = [dict(o) for o in c.execute("SELECT * FROM documentos")]
    de = {}
    for m in c.execute("SELECT documento_id, valor, moneda, rol, nivel FROM montos"):
        de.setdefault(m[0], []).append(tuple(m)[1:])
    frec = Counter(w for o in previos for w in ex.raices(o["titulo"]))
    raras = {w for w, n in frec.items() if n <= max(4, len(previos) * .03) and w not in ex._COMUN}
    por_evento = {}
    for o in previos:
        o["ms"] = de.get(o["id"], [])
        por_evento.setdefault(o["evento_id"], []).append(mismo_caso(d, o, raras))
    # la nota tiene que parecerse a un tercio del caso, no a una sola de sus notas: evita encadenar causas
    validos = [(max(ps), e) for e, ps in por_evento.items() if max(ps) >= 3 or (max(ps) > 0 and sum(p > 0 for p in ps) * 3 >= len(ps))]
    eid = max(validos, key=lambda x: (x[0], -x[1]))[1] if validos else None
    if caso is not None:
        eid = caso or None
    estado = "novedad" if eid else "nuevo"
    if not eid:
        eid = c.execute("INSERT INTO eventos(titulo, fecha, ultima) VALUES(?,?,?)", (d["titulo"], d["fecha"], d["fecha"])).lastrowid
    did = c.execute("""INSERT INTO documentos(evento_id,url,titulo,medio,oficial,fecha,resumen,tipo,vinculo,instituciones,nom_titulo,nom_texto,propios)
                       VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                    (eid, d["url"], d["titulo"], d["medio"], d["oficial"], d["fecha"], d["resumen"], d["tipo"], d["vinculo"],
                     json.dumps(d["inst"], ensure_ascii=False),
                     json.dumps(d["nom_titulo"]), json.dumps(d["nom_texto"]),
                     json.dumps(cruce_uif.propios(d["texto"]), ensure_ascii=False) if d["texto"] else None)).lastrowid
    c.execute("UPDATE documentos SET expuestos=? WHERE id=?", (json.dumps(ex.expuestos("\n".join((d["titulo"], d["resumen"], d["texto"])))), did))
    vistos = set()
    for nivel, m in lista:
        k = (m["valor"], m["moneda"], m["rol"])
        if k not in vistos:
            vistos.add(k)
            c.execute("INSERT INTO montos(documento_id,valor,moneda,rol,frase,nivel) VALUES(?,?,?,?,?,?)",
                      (did, m["valor"], m["moneda"], m["rol"], m["frase"], nivel))
    base.recalcular(c, eid)
    if estado == "novedad":
        c.execute("UPDATE eventos SET novedad=1 WHERE id=? AND estado='confirmado'", (eid,))
    return estado


def preparar(d):
    """Lee la nota y decide si entra. Devuelve (documento, motivo_descarte)."""
    try:
        d = articulo(d)
    except NoPermitido:
        d["texto"] = ""   # queda el título y la bajada que publica el propio canal
    except Exception as e:
        if not d["titulo"]:
            return d, "ERROR " + type(e).__name__
        d["texto"] = ""
    host = up.urlsplit(d["url"]).netloc
    d["titulo"] = re.sub(r"\s*[-–—|]\s*P[aá]gina\s*\|?\s*12\s*$", "", d["titulo"])
    letras = lambda x: re.sub(r"[^a-z0-9]", "", ex.plano(x))
    m = re.match(r"(.{25,}?)[\s\-–—|]+[-–—|]\s*([^-–—|]{3,40})$", d["titulo"])   # " - Nombre del medio"
    if m and letras(m.group(2)) and (letras(m.group(2)) in letras(host) or letras(m.group(2)) in letras(d["medio"] or "")):
        d["titulo"] = m.group(1).strip()
    d["oficial"] = int(host.endswith(".gob.ar") or host.endswith(".gov.ar"))
    if d["oficial"] and d["titulo"].isupper():
        d["titulo"] = d["titulo"].capitalize()
    if not d["fecha"] or not d["titulo"]:
        return d, "Sin fecha o sin título"
    if d["fecha"] > date.today().isoformat():
        return d, "Fecha inválida"
    d["tipo"], d["vinculo"], motivo = ex.clasificar(d["titulo"], d["resumen"], d["texto"], host, d["oficial"])
    return d, motivo


def completar_nombres(c):
    """Vuelve a leer las notas de las que todavía no se guardaron los nombres propios."""
    def leer(f):
        try:
            return f["id"], articulo(dict(url=f["url"], titulo="", resumen="", fecha=None, medio=None))["texto"]
        except NoPermitido:
            return f["id"], ""
        except Exception:
            return f["id"], None   # se reintenta en la próxima actualización
    n = 0
    with ThreadPoolExecutor(10) as pool:
        for i, t in pool.map(leer, c.execute("SELECT id, url FROM documentos WHERE propios IS NULL").fetchall()):
            if t is not None:
                n += c.execute("UPDATE documentos SET propios=? WHERE id=?", (json.dumps(cruce_uif.propios(t), ensure_ascii=False), i)).rowcount
    c.commit()
    return n


def cotizaciones(c, desde):
    n = 0
    for moneda in ("USD", "EUR"):
        ult = c.execute("SELECT max(fecha) f, min(fecha) p FROM cotizaciones WHERE moneda=?", (moneda,)).fetchone()
        ini = desde if not ult["p"] or ult["p"] > desde else ult["f"]
        ini = date.fromisoformat(ini)
        while ini <= date.today():
            fin = min(ini + timedelta(days=360), date.today())
            j = json.loads(traer(f"https://api.bcra.gob.ar/estadisticascambiarias/v1.0/Cotizaciones/{moneda}?fechadesde={ini}&fechahasta={fin}&limit=1000"))
            for r in j["results"]:
                for x in r["detalle"]:
                    if x["tipoCotizacion"]:
                        n += c.execute("INSERT OR REPLACE INTO cotizaciones VALUES(?,?,?)", (r["fecha"], moneda, x["tipoCotizacion"])).rowcount
            ini = fin + timedelta(days=1)
    return n


def judiciales(c, fuentes):
    hoy, rx = date.today().isoformat(), r"financier|cambi|remesa|pago|cooperativa|mutual|activos virtuales|fondos|tarjeta|capitales"
    try:
        n = 0
        for hoja in ("sanciones", "historico"):
            t = _bajar(f"https://docs.google.com/spreadsheets/d/{UIF_PLANILLA}/gviz/tq?tqx=out:csv&sheet={hoja}").decode("utf8")
            for f in list(csv.reader(io.StringIO(t)))[1:]:
                sector, sujeto, acto, anio, _, estado, obs = (f + [""] * 7)[:7]
                m = re.match(r"\[(.*?)\]\((.*?)\)", acto)
                nombre, url = m.groups() if m else (acto, "")
                if not nombre:
                    continue
                url = url if url.startswith("https://") else "https://www.argentina.gob.ar/uif/sanciones" + ("/historico" if hoja == "historico" else "")
                n += c.execute("""INSERT INTO judicial(clave,fuente,titulo,sujeto,sector,anio,url,estado,extracto,financiero,visto)
                    VALUES(?,?,?,?,?,?,?,?,?,?,?) ON CONFLICT(clave) DO UPDATE SET estado=excluded.estado, url=excluded.url""",
                               (f"uif|{nombre}|{sujeto}", "UIF · Sanciones", nombre.strip(), sujeto.strip(), sector.strip(), anio, url, estado,
                                obs, int(bool(re.search(rx, ex.plano(sector)))), hoy)).rowcount
        fuentes["UIF · Sanciones"] = f"{n} resoluciones"
    except Exception as e:
        fuentes["UIF · Sanciones"] = "ERROR " + str(e)[:120]
    try:
        n = 0
        for q in SAIJ_BUSCAR:
            j = json.loads(traer("https://www.saij.gob.ar/busqueda?" + up.urlencode(dict(
                o=0, p=60, f="Total|Tipo de Documento/Jurisprudencia/Sumario", s="fecha-rango|DESC", v="colapsada", r=q))))
            for x in j.get("searchResults", {}).get("documentResultList", []):
                a = x["documentAbstract"]
                doc = (json.loads(a) if isinstance(a, str) else a)["document"]
                k, amigo = doc["content"], doc["metadata"]["friendly-url"]
                url = f"https://www.saij.gob.ar/{amigo['description']}/{doc['metadata']['uuid']}"
                tx = limpio(k.get("texto") if isinstance(k.get("texto"), str) else "")
                n += c.execute("""INSERT OR IGNORE INTO judicial(clave,fuente,titulo,sujeto,sector,anio,url,estado,extracto,financiero,visto)
                    VALUES(?,?,?,?,?,?,?,?,?,?,?)""", ("saij|" + doc["metadata"]["uuid"], "SAIJ · Jurisprudencia", limpio(str(k.get("titulo", "Sumario"))),
                                                      "", re.sub(r'^texto:|"', "", q), "", url, "Sumario " + str(k.get("numero-sumario", "")), tx,
                                                      int(bool(re.search(ex.PSP + "|" + ex.FINANCIERO, ex.plano(tx + str(k.get("titulo")))))), hoy)).rowcount
        fuentes["SAIJ · Jurisprudencia"] = f"{n} sumarios nuevos"
    except Exception as e:
        fuentes["SAIJ · Jurisprudencia"] = "ERROR " + str(e)[:120]


def _enviar(url, datos):
    """Consulta de una tabla pública que el propio sitio carga por POST."""
    if not permitido(url):
        raise NoPermitido("El sitio no permite la lectura automática de esta página")
    p = ur.Request(url, json.dumps(datos).encode(), {"User-Agent": UA, "Content-Type": "application/json"})
    with ur.urlopen(p, timeout=30) as resp:
        return resp.read(15_000_000).decode("utf8")


def listas_oficiales(c, fuentes):
    planilla = lambda i: _bajar(f"https://docs.google.com/spreadsheets/d/{i}/gviz/tq?tqx=out:csv&sheet=Hoja%201").decode("utf8")
    for nombre, leer in ((registros.BCRA, lambda: f"{registros.leer_bcra(c, traer)} inscriptos"), (registros.CNV, lambda: registros.leer_cnv(c, traer, planilla, _enviar))):
        try:
            fuentes[nombre] = leer()
        except Exception as e:
            fuentes[nombre] = "ERROR " + str(e)[:120]
        c.commit()
    registros.activar(c)


ESTADO = dict(activo=False, paso="")
_uno = threading.Lock()


def leer_notas(cand):
    """Lee las notas de a un sitio por vez, varios sitios en paralelo: uno lento no frena al resto."""
    por_sitio = {}
    for d in cand:
        por_sitio.setdefault(up.urlsplit(d["url"]).netloc, []).append(d)
    with ThreadPoolExecutor(16) as pool:
        return [x for l in pool.map(lambda l: [preparar(d) for d in l], sorted(por_sitio.values(), key=len, reverse=True)) for x in l]


def recolectar(historico=False):
    if not _uno.acquire(blocking=False):
        return None
    ESTADO.update(activo=True, paso="Buscando en las fuentes")
    c = base.abrir()
    try:
        registros.activar(c)
        inicio, fuentes = datetime.now().isoformat(timespec="seconds"), {}
        tareas = [(n, leer_rss, u) for n, u in RSS.items()] + [("Bing Noticias", leer_bing, q) for q in BUSQUEDAS]
        # entidades hackeadas hace menos de 90 días: se buscan sus estafas a propósito
        tareas += [("Seguimiento de hackeos", leer_bing, f'{q} "{e}"') for e in seguimiento.en_curso(c) for q in ("estafa", "fraude clientes", "phishing")]
        for s in FISCALES:
            for p in range(1, 31 if historico else 3):
                tareas.append(("Ministerio Público Fiscal", leer_fiscales, f"https://www.fiscales.gob.ar/{s}/" + (f"page/{p}/" if p > 1 else "")))
        tareas += [("Ministerio Público Fiscal", leer_fiscales, "https://www.fiscales.gob.ar/?" + up.urlencode({"s": q})) for q in FISCALES_BUSCAR]

        tareas += [("Fiscalía de Córdoba", leer_wp, (CORDOBA, q, "Fiscalía de Córdoba", historico)) for q in WP_BUSCAR]
        tareas.append(("Fiscalía de Santa Fe", leer_santa_fe, historico))
        if historico:
            tareas += [("Archivo de Río Negro", leer_wp, (RSS["Río Negro"], q, "Río Negro", True)) for q in WP_BUSCAR]
            tareas += [("Archivo de " + n, leer_archivo, n) for n in ("La Capital", "La Gaceta", "El Día")]

        def correr(t):
            try:
                return t[0], list(t[1](t[2])), None
            except Exception as e:
                return t[0], [], f"{type(e).__name__}: {e}"[:120]
        conocidos = {r[0] for r in c.execute("SELECT url FROM documentos UNION SELECT url FROM descartados")}
        cand, cuenta, errores = {}, {}, {}
        with ThreadPoolExecutor(16) as pool:
            for nombre, items, err in pool.map(correr, tareas):
                cuenta[nombre] = cuenta.get(nombre, 0) + len(items)
                if err:
                    errores[nombre] = err
                for d in items:
                    d["medio"] = d["medio"] or (nombre.split(" Pol")[0].split(" Eco")[0] if nombre in RSS else None)
                    if d["url"] in conocidos or d["url"] in cand:
                        continue
                    # los RSS generales traen de todo: se filtra por título antes de abrir la nota
                    if nombre in RSS and not any(re.search(r, ex.plano(d["titulo"] + " " + d["resumen"])) for _, r in ex.TIPOS):
                        continue
                    cand[d["url"]] = d
        for n in cuenta:
            fuentes[n] = f"{cuenta[n]} notas leídas" + (f" · con fallas: {errores[n]}" if n in errores else "")
            if n in errores and not cuenta[n]:
                fuentes[n] = "ERROR " + errores[n]
        ESTADO["paso"] = f"Leyendo {len(cand)} notas"
        listos = leer_notas(cand.values())
        if historico:   # la carga histórica no va más atrás del límite
            listos = [(d, m or ("Anterior a la carga histórica" if d["fecha"] < limite() else None)) for d, m in listos]
        ESTADO["paso"] = "Agrupando en eventos"
        try:
            viejo = min([d["fecha"] for d, m in listos if not m] + [(date.today() - timedelta(days=30)).isoformat()])
            fuentes["BCRA · Tipo de cambio"] = f"{cotizaciones(c, (date.fromisoformat(viejo) - timedelta(days=10)).isoformat())} cotizaciones"
        except Exception as e:
            fuentes["BCRA · Tipo de cambio"] = "ERROR " + str(e)[:120]
        res = dict(nuevo=0, novedad=0)
        for d, motivo in sorted(listos, key=lambda x: x[0]["fecha"] or ""):
            if motivo:
                if not motivo.startswith("ERROR"):   # los errores se reintentan la próxima vez
                    c.execute("INSERT OR IGNORE INTO descartados VALUES(?,?,?,?)", (d["url"], d["titulo"], motivo, d["fecha"]))
            else:
                r = guardar(c, d)
                if r:
                    res[r] += 1
        ESTADO["paso"] = "Leyendo documentos judiciales"
        c.commit()
        judiciales(c, fuentes)
        ESTADO["paso"] = "Leyendo registros del BCRA y la CNV"
        listas_oficiales(c, fuentes)
        completar_nombres(c)
        c.execute("INSERT INTO ejecuciones(inicio,fin,nuevos,novedades,fuentes) VALUES(?,?,?,?,?)",
                  (inicio, datetime.now().isoformat(timespec="seconds"), res["nuevo"], res["novedad"], json.dumps(fuentes, ensure_ascii=False)))
        c.commit()
        return dict(res, fuentes=fuentes)
    finally:
        c.close()
        ESTADO.update(activo=False, paso="")
        _uno.release()


def agregar_url(url):
    """Alta manual de una nota (por ejemplo, un enlace que trajo Gemini)."""
    c = base.abrir()
    try:
        d = dict(url=canonica(url.strip()), titulo="", resumen="", fecha=None, medio=None)
        ya = c.execute("SELECT evento_id FROM documentos WHERE url=?", (d["url"],)).fetchone()
        if ya:
            return dict(estado="repetida", evento=ya[0])
        d, motivo = preparar(d)
        if motivo:
            return dict(estado="descartada", motivo="No se pudo leer la página" if motivo.startswith("ERROR") or not d["titulo"] else motivo)
        cotizaciones(c, (date.fromisoformat(d["fecha"]) - timedelta(days=10)).isoformat())
        r = guardar(c, d)
        c.commit()
        return dict(estado=r, evento=c.execute("SELECT evento_id FROM documentos WHERE url=?", (d["url"],)).fetchone()[0])
    finally:
        c.close()


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf8")
    print(json.dumps(recolectar("--historico" in sys.argv), ensure_ascii=False, indent=1))
