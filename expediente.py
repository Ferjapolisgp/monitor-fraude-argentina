"""Expediente de un caso: reunir notas, capturar los datos que importan y dejar historia de cada cambio.

Lo usan el portal y el MCP, así que todo cambio hecho a mano pasa por acá y queda registrado.
"""
import ipaddress
import json
import socket
import uuid
from datetime import date, datetime, timedelta
from urllib.parse import urlsplit

import base
import extraer as ex
import recolector

CAMPOS = ("Persona y rol", "Entidad", "Causa judicial", "Juzgado o fiscalía", "Víctimas", "Fecha del hecho", "Cómo operaban", "Pendiente de verificar", "Otro")
_MANUALES = ("nota", "monto", "moneda", "monto_origen", "frase", "desmentido_manual", "expuestos_manual")


def anotar(c, eid, accion, detalle, actor, respaldo=None):
    c.execute("INSERT INTO historial(evento_id,cuando,actor,accion,detalle,respaldo) VALUES(?,?,?,?,?,?)",
              (eid, datetime.now().isoformat(timespec="seconds"), actor, accion, detalle[:6000],
               json.dumps(respaldo, ensure_ascii=False) if respaldo else None))


def _evento(c, eid):
    e = c.execute("SELECT * FROM eventos WHERE id=?", (eid,)).fetchone() if isinstance(eid, int) else None
    if not e:
        raise ValueError(f"El caso {eid} no existe")
    return e


def derivados(e, docs):
    """Desmentida, datos expuestos y riesgo: lo que se lee de las notas, salvo que se haya fijado a mano."""
    desmentida = None
    for d in docs:
        if ex.desmentida(d["titulo"] + ". " + (d["resumen"] or "")):
            desmentida = dict(titulo=d["titulo"], medio=d["medio"], fecha=d["fecha"], url=d["url"], manual=False)
    if e["desmentido_manual"] == 1:
        desmentida = dict(desmentida or {}, manual=True)
    elif e["desmentido_manual"] == 0:
        desmentida = None
    if e["expuestos_manual"] is not None:
        claves = json.loads(e["expuestos_manual"])
    elif e["tipo"] == "hackeo":
        halladas = {k for d in docs for k in base.lista(d["expuestos"]) + ex.expuestos(d["titulo"] + ". " + (d["resumen"] or ""))}
        claves = [k for k in ex.EXPUESTOS if k in halladas]
    else:
        claves = []
    return dict(desmentida=desmentida, expuestos=claves, riesgo=ex.riesgo(claves))


def ficha(c, e):
    """Lo que el expediente suma al detalle de un caso ya armado."""
    docs = e["documentos"]
    faltan = [texto for falta, texto in (
        (e["respaldo"] != "oficial", "una fuente oficial"), (e["medios"] < 2, "un segundo medio"), (not e["monto"], "el monto"),
        (not e["etapa"], "la etapa judicial"), (not e["provincias"], "la provincia"), (not e["instituciones"], "la entidad"),
        (e["tipo"] == "hackeo" and not e["expuestos"], "qué datos se expusieron")) if falta]
    return dict(
        datos=[dict(x) for x in c.execute("SELECT * FROM datos WHERE evento_id=? ORDER BY campo, id", (e["id"],))],
        historial=[dict(x) for x in c.execute("SELECT id,cuando,actor,accion,detalle,deshecho,respaldo IS NOT NULL AS reversible FROM historial WHERE evento_id=? ORDER BY id DESC LIMIT 100", (e["id"],))],
        cobertura=dict(notas=len(docs), medios=e["medios"], oficiales=sum(d["oficial"] for d in docs),
                       desde=docs[0]["fecha"] if docs else None, hasta=docs[-1]["fecha"] if docs else None, faltan=faltan),
        catalogo=dict(campos=CAMPOS, expuestos={k: v[0] for k, v in ex.EXPUESTOS.items()}))


def unir(c, destino, origen, actor):
    """Suma el caso origen al destino sin perder lo que se cargó a mano, y deja cómo deshacerlo."""
    d, o = _evento(c, destino), _evento(c, origen)
    if destino == origen:
        raise ValueError("Elegí otro caso para unir")
    antes = {k: d[k] for k in _MANUALES}
    nuevo = dict(antes)
    if o["nota"]:
        nuevo["nota"] = "\n\n".join(x for x in (d["nota"], o["nota"]) if x)
    if d["monto_origen"] != "manual" and o["monto_origen"] == "manual":
        nuevo.update({k: o[k] for k in ("monto", "moneda", "monto_origen", "frase")})
    for k in ("desmentido_manual", "expuestos_manual"):
        if d[k] is None:
            nuevo[k] = o[k]
    ids = lambda t: [x[0] for x in c.execute(f"SELECT id FROM {t} WHERE evento_id=?", (origen,))]
    respaldo = dict(evento=dict(o), documentos=ids("documentos"), datos=ids("datos"), antes=antes, despues=nuevo)
    c.execute("UPDATE documentos SET evento_id=? WHERE evento_id=?", (destino, origen))
    c.execute("UPDATE datos SET evento_id=? WHERE evento_id=?", (destino, origen))
    c.execute(f"UPDATE eventos SET {','.join(k + '=?' for k in _MANUALES)} WHERE id=?", (*(nuevo[k] for k in _MANUALES), destino))
    c.execute("DELETE FROM eventos WHERE id=?", (origen,))
    base.recalcular(c, destino)
    anotar(c, destino, "unir", f"Se sumó el caso {origen}: {o['titulo']}", actor, respaldo)


def deshacer(c, eid, hid, actor):
    h = c.execute("SELECT * FROM historial WHERE id=? AND evento_id=? AND accion='unir' AND deshecho=0", (hid, eid)).fetchone()
    if not h or not h["respaldo"]:
        raise ValueError("Ese cambio no se puede deshacer")
    r = json.loads(h["respaldo"])
    mias = {x[0] for x in c.execute("SELECT id FROM documentos WHERE evento_id=?", (eid,))}
    if not set(r["documentos"]) <= mias or not mias - set(r["documentos"]):
        raise ValueError("Las notas de esa unión ya se movieron: separalas una por una")
    viejo = r["evento"]
    if c.execute("SELECT 1 FROM eventos WHERE id=?", (viejo["id"],)).fetchone():
        viejo.pop("id")   # el número ya lo usa otro caso
    nuevo = c.execute(f"INSERT INTO eventos({','.join(viejo)}) VALUES({','.join('?' * len(viejo))})", tuple(viejo.values())).lastrowid
    for tabla in ("documentos", "datos"):
        c.executemany(f"UPDATE {tabla} SET evento_id=? WHERE id=? AND evento_id=?", [(nuevo, i, eid) for i in r[tabla]])
    # solo vuelve atrás lo que nadie tocó después de unir
    actual = _evento(c, eid)
    for k in _MANUALES:
        if actual[k] == r["despues"][k]:
            c.execute(f"UPDATE eventos SET {k}=? WHERE id=?", (r["antes"][k], eid))
    base.recalcular(c, nuevo)
    base.recalcular(c, eid)
    c.execute("UPDATE historial SET deshecho=1 WHERE id=?", (hid,))
    anotar(c, eid, "deshacer", f"Se volvió a separar el caso {nuevo}: {viejo['titulo']}", actor)


def cambiar(c, e, b, actor):
    """Aplica un cambio pedido a mano sobre el caso e. Lanza ValueError si no corresponde."""
    eid, a = e["id"], b.get("accion")
    if a == "estado" and b.get("valor") in ("pendiente", "confirmado", "descartado"):
        c.execute("UPDATE eventos SET estado=?, novedad=0 WHERE id=?", (b["valor"], eid))
        anotar(c, eid, a, f"Estado: {e['estado']} → {b['valor']}", actor)
    elif a == "monto":
        ver = lambda x: "sin monto" if x["monto"] is None else f"{x['moneda']} {x['monto']:,.2f}"
        if b.get("automatico"):
            c.execute("UPDATE eventos SET monto_origen=NULL WHERE id=?", (eid,))
        else:
            v, m = b.get("monto"), b.get("moneda")
            if v is not None and (not isinstance(v, (int, float)) or isinstance(v, bool) or not 0 <= v < 1e15):
                raise ValueError("Monto inválido")
            if m not in ("ARS", "USD", "EUR"):
                raise ValueError("Moneda inválida")
            c.execute("UPDATE eventos SET monto=?, moneda=?, monto_origen='manual', frase=? WHERE id=?",
                      (v, m if v is not None else None, str(b.get("frase") or "")[:300], eid))
        base.recalcular(c, eid)
        anotar(c, eid, a, f"Monto: {ver(e)} → {ver(_evento(c, eid))}" + (" (automático)" if b.get("automatico") else ""), actor)
    elif a == "nota":
        nota = str(b.get("valor") or "")[:4000]
        c.execute("UPDATE eventos SET nota=? WHERE id=?", (nota, eid))
        anotar(c, eid, a, f"Notas propias. Antes decía: {e['nota'] or '(vacío)'}", actor)
    elif a == "unir":
        unir(c, eid, b.get("con"), actor)
    elif a == "separar":
        d = c.execute("SELECT * FROM documentos WHERE id=? AND evento_id=?", (b.get("documento"), eid)).fetchone()
        if not d or c.execute("SELECT count(*) FROM documentos WHERE evento_id=?", (eid,)).fetchone()[0] < 2:
            raise ValueError("No se puede separar esa nota")
        nuevo = c.execute("INSERT INTO eventos(titulo,fecha,ultima) VALUES(?,?,?)", (d["titulo"], d["fecha"], d["fecha"])).lastrowid
        c.execute("UPDATE documentos SET evento_id=? WHERE id=?", (nuevo, d["id"]))
        base.recalcular(c, nuevo)
        base.recalcular(c, eid)
        anotar(c, eid, a, f"Se separó una nota al caso {nuevo}: {d['titulo']}", actor)
        anotar(c, nuevo, a, f"Caso creado al separar una nota del caso {eid}", actor)
    elif a == "desmentido" and b.get("valor") in (True, False, None):
        v = b.get("valor")
        c.execute("UPDATE eventos SET desmentido_manual=? WHERE id=?", (None if v is None else int(v), eid))
        anotar(c, eid, a, {True: "Marcado como desmentido", False: "Marcado como no desmentido", None: "Desmentida: vuelve a leerse de las notas"}[v], actor)
    elif a == "expuestos":
        v = b.get("valor")
        if v is not None and not (isinstance(v, list) and all(x in ex.EXPUESTOS for x in v)):
            raise ValueError("Categorías válidas: " + ", ".join(ex.EXPUESTOS))
        c.execute("UPDATE eventos SET expuestos_manual=? WHERE id=?", (None if v is None else json.dumps(v), eid))
        anotar(c, eid, a, "Datos expuestos: " + ("automático" if v is None else ", ".join(ex.EXPUESTOS[x][0] for x in v) or "ninguno"), actor)
    elif a == "dato_agregar":
        campo, valor = b.get("campo"), str(b.get("valor") or "").strip()[:600]
        if campo not in CAMPOS or not valor:
            raise ValueError("Completá el dato. Campos válidos: " + ", ".join(CAMPOS))
        c.execute("INSERT INTO datos(evento_id,campo,valor,fuente,cuando,actor) VALUES(?,?,?,?,?,?)",
                  (eid, campo, valor, str(b.get("fuente") or "").strip()[:500], datetime.now().isoformat(timespec="seconds"), actor))
        anotar(c, eid, a, f"{campo}: {valor}", actor)
    elif a == "dato_borrar":
        x = c.execute("SELECT * FROM datos WHERE id=? AND evento_id=?", (b.get("dato"), eid)).fetchone()
        if not x:
            raise ValueError("Ese dato no existe")
        c.execute("DELETE FROM datos WHERE id=?", (x["id"],))
        anotar(c, eid, a, f"Se borró {x['campo']}: {x['valor']}", actor)
    elif a == "deshacer":
        deshacer(c, eid, b.get("historial"), actor)
    else:
        raise ValueError("Acción desconocida")


def _publica(url):
    """Solo direcciones de internet: un enlace pegado no puede apuntar a la red propia."""
    p = urlsplit(url)
    if p.scheme not in ("http", "https") or not p.hostname:
        return False
    try:
        return all(ipaddress.ip_address(x[4][0]).is_global for x in socket.getaddrinfo(p.hostname, None))
    except (OSError, ValueError):
        return False


def _leer(url):
    if not _publica(url):
        raise ValueError("No es una dirección pública de internet")
    d, motivo = recolector.preparar(dict(url=recolector.canonica(url), titulo="", resumen="", fecha=None, medio=None))
    if not d.get("titulo") or not d.get("fecha") or d["fecha"] > date.today().isoformat():
        raise ValueError("No se pudo leer el título y la fecha. Cargala como nota manual")
    return d, motivo


def _manual(n):
    titulo, texto = str(n.get("titulo") or "").strip()[:300], str(n.get("texto") or "").strip()[:60000]
    try:
        f = date.fromisoformat(str(n.get("fecha"))).isoformat()
    except ValueError:
        raise ValueError("La nota manual necesita una fecha (AAAA-MM-DD)")
    if not titulo or f > date.today().isoformat():
        raise ValueError("La nota manual necesita un título y una fecha que no sea futura")
    d = dict(url="manual:" + uuid.uuid4().hex, titulo=titulo, resumen=texto[:600], texto=texto, fecha=f,
             medio=str(n.get("medio") or "").strip()[:80] or "Carga manual", oficial=0)
    d["tipo"], d["vinculo"], motivo = ex.clasificar(titulo, d["resumen"], texto, "manual.ar")
    return d, motivo


def agregar(c, b, actor):
    """Suma notas (enlaces o una cargada a mano) a un expediente; sin caso, abre uno nuevo."""
    caso = b.get("caso")
    if caso is not None:
        _evento(c, caso)
    urls = [u.strip() for u in b.get("urls") or [] if isinstance(u, str) and u.strip()]
    nota = b.get("nota") if isinstance(b.get("nota"), dict) else None
    if not urls and not nota:
        raise ValueError("Pegá al menos un enlace o completá la nota manual")
    if len(urls) > 20:
        raise ValueError("Hasta 20 enlaces por vez")
    out = []
    for origen in urls + ([nota] if nota else []):
        rotulo = origen if isinstance(origen, str) else str(origen.get("titulo") or "Nota manual")
        try:
            ya = isinstance(origen, str) and c.execute("SELECT * FROM documentos WHERE url=?", (recolector.canonica(origen),)).fetchone()
            if ya:
                caso, estado, aviso = _traer(c, caso, ya, actor)
            else:
                d, motivo = _leer(origen) if isinstance(origen, str) else _manual(origen)
                aviso = f"Las reglas la habrían descartado: {motivo}" if motivo else ""
                previo = _evento(c, caso) if caso else None
                d["tipo"] = d.get("tipo") or (previo["tipo"] if previo else ex.tipo_probable(d["titulo"], d["resumen"]) or "fraude")
                d["vinculo"] = d.get("vinculo") or (previo["vinculo"] if previo else "financiero")
                try:
                    recolector.cotizaciones(c, (date.fromisoformat(d["fecha"]) - timedelta(days=10)).isoformat())
                except Exception:
                    pass   # sin cotización el monto queda sin convertir; se completa en la próxima actualización
                recolector.guardar(c, d, caso or 0)
                caso = c.execute("SELECT evento_id FROM documentos WHERE url=?", (d["url"],)).fetchone()[0]
                c.execute("DELETE FROM descartados WHERE url=?", (d["url"],))
                anotar(c, caso, "nota_agregada", f"Se agregó «{d['titulo']}» ({d['medio']})", actor)
                estado = "agregada"
            c.commit()
        except ValueError as x:
            c.rollback()
            estado, aviso = "error", str(x)
        out.append(dict(nota=rotulo, estado=estado, aviso=aviso))
    return dict(caso=caso, resultados=out)


def _traer(c, caso, doc, actor):
    """La nota ya está cargada: si es de otro caso, la mueve al expediente."""
    otro = doc["evento_id"]
    if caso is None or caso == otro:
        return otro, "repetida", f"Ya estaba en el caso {otro}"
    if c.execute("SELECT count(*) FROM documentos WHERE evento_id=?", (otro,)).fetchone()[0] == 1:
        unir(c, caso, otro, actor)
    else:
        c.execute("UPDATE documentos SET evento_id=? WHERE id=?", (caso, doc["id"]))
        base.recalcular(c, otro)
        base.recalcular(c, caso)
        anotar(c, caso, "nota_movida", f"Se trajo del caso {otro}: «{doc['titulo']}»", actor)
        anotar(c, otro, "nota_movida", f"Se movió al caso {caso}: «{doc['titulo']}»", actor)
    return caso, "movida", f"Estaba en el caso {otro}"
