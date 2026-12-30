"""Portal local.  Uso: python app.py   ->  http://127.0.0.1:9765"""
import json
import os
import re
import sys
import threading
import time
import webbrowser
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit

import base
import cruce_uif
import extraer as ex
import recolector
import registros
import seguimiento

PUERTO = int(os.environ.get("PORTAL_PUERTO", 9765))
HOST = os.environ.get("PORTAL_HOST", "127.0.0.1")  # 0.0.0.0 solo dentro de un contenedor
WEB = os.path.join(os.path.dirname(os.path.abspath(__file__)), "web")
CADA_HORAS = 12


class Falla(Exception):
    pass


def eventos(c):
    docs = {}
    for d in c.execute("SELECT id, evento_id, fecha, medio, oficial, titulo, resumen, url, instituciones FROM documentos ORDER BY fecha, id"):
        docs.setdefault(d["evento_id"], []).append(d)
    out, uif, regs = [], cruce_uif.cruzar(c), registros.cruzar(c)
    for e in c.execute("SELECT * FROM eventos ORDER BY fecha DESC, id DESC"):
        ds = docs.get(e["id"], [])
        medios = {ex.plano(d["medio"]) for d in ds}
        visibles = {i for d in ds for i in ex.instituciones(d["titulo"])}
        sobreseido = None   # vale lo último que se informó en la cronología
        for d in ds:
            s = ex.sobreseimiento(d["titulo"])
            s = ex.sobreseimiento(d["resumen"] or "") if s is None else s
            if s is not None:
                sobreseido = dict(titulo=d["titulo"], medio=d["medio"], fecha=d["fecha"], url=d["url"]) if s else None
        etapas = [ex.etapa(d["titulo"]) or ex.etapa(d["resumen"] or "") for d in ds]
        etapa = "Sobreseimiento" if sobreseido else max((s for s in etapas if s and s != "Sobreseimiento"), key=ex.ETAPAS.index, default=None)
        titulos, bajadas = " . ".join(d["titulo"] for d in ds), " . ".join(d["resumen"] or "" for d in ds)
        x = dict(e, uif=uif.get(e["id"], []), registros=regs.get(e["id"], []), sin_registro=registros.sin_coincidencia(sorted(visibles), regs.get(e["id"], [])),
                 sobreseido=sobreseido, etapa=etapa, modalidades=ex.modalidades(titulos + " . " + bajadas),
                 provincias=ex.provincias(titulos) or ex.provincias(bajadas) or
                 sorted({p for d in ds for k, p in (("mpfcordoba.", "Córdoba"), ("mpa.santafe.", "Santa Fe")) if k in d["url"]}),
                 notas=[dict(fecha=d["fecha"], titulo=d["titulo"], medio=d["medio"]) for d in ds], fuentes=len(ds), medios=len(medios),
                 respaldo="oficial" if any(d["oficial"] for d in ds) else "corroborada" if len(medios) >= 2 else "unica",
                 instituciones=sorted(visibles), seguimientos=sorted({d["fecha"] for d in ds} - {e["fecha"]}))
        out.append(x)
    return out


def detalle(c, eid):
    e = next((x for x in eventos(c) if x["id"] == eid), None)
    if not e:
        raise Falla("El evento no existe")
    e["documentos"] = [dict(d) for d in c.execute(
        "SELECT id,url,titulo,medio,oficial,fecha,resumen FROM documentos WHERE evento_id=? ORDER BY fecha,id", (eid,))]
    e["montos"] = [dict(m) for m in c.execute("""SELECT m.id,m.valor,m.moneda,m.rol,m.frase,m.nivel,d.medio FROM montos m
        JOIN documentos d ON d.id=m.documento_id WHERE d.evento_id=? GROUP BY m.valor,m.moneda,m.rol ORDER BY m.rol!='fraude', m.nivel, m.valor DESC""", (eid,))]
    e["cotizacion"] = base.cotizacion(c, e["fecha"], "USD")
    mias = set(e["instituciones"])
    e["relacionados"] = [dict(id=o["id"], titulo=o["titulo"], fecha=o["fecha"], tipo=o["tipo"], comparten=sorted(mias & set(o["instituciones"])))
                         for o in eventos(c) if o["id"] != eid and o["estado"] != "descartado" and mias & set(o["instituciones"])][:8]
    return e


def cambiar(c, eid, b):
    e = c.execute("SELECT * FROM eventos WHERE id=?", (eid,)).fetchone()
    if not e:
        raise Falla("El evento no existe")
    a = b.get("accion")
    if a == "estado" and b.get("valor") in ("pendiente", "confirmado", "descartado"):
        c.execute("UPDATE eventos SET estado=?, novedad=0 WHERE id=?", (b["valor"], eid))
    elif a == "monto":
        if b.get("automatico"):
            c.execute("UPDATE eventos SET monto_origen=NULL WHERE id=?", (eid,))
        else:
            v, m = b.get("monto"), b.get("moneda")
            if v is not None and (not isinstance(v, (int, float)) or isinstance(v, bool) or not 0 <= v < 1e15):
                raise Falla("Monto inválido")
            if m not in ("ARS", "USD", "EUR"):
                raise Falla("Moneda inválida")
            c.execute("UPDATE eventos SET monto=?, moneda=?, monto_origen='manual', frase=? WHERE id=?",
                      (v, m if v is not None else None, str(b.get("frase") or "")[:300], eid))
        base.recalcular(c, eid)
    elif a == "nota":
        c.execute("UPDATE eventos SET nota=? WHERE id=?", (str(b.get("valor") or "")[:4000], eid))
    elif a == "unir":
        otro = b.get("con")
        if otro == eid or not c.execute("SELECT 1 FROM eventos WHERE id=?", (otro,)).fetchone():
            raise Falla("Elegí otro evento existente")
        c.execute("UPDATE documentos SET evento_id=? WHERE evento_id=?", (eid, otro))
        c.execute("DELETE FROM eventos WHERE id=?", (otro,))
        base.recalcular(c, eid)
    elif a == "separar":
        d = c.execute("SELECT * FROM documentos WHERE id=? AND evento_id=?", (b.get("documento"), eid)).fetchone()
        n = c.execute("SELECT count(*) FROM documentos WHERE evento_id=?", (eid,)).fetchone()[0]
        if not d or n < 2:
            raise Falla("No se puede separar esa nota")
        nuevo = c.execute("INSERT INTO eventos(titulo,fecha,ultima) VALUES(?,?,?)", (d["titulo"], d["fecha"], d["fecha"])).lastrowid
        c.execute("UPDATE documentos SET evento_id=? WHERE id=?", (nuevo, d["id"]))
        base.recalcular(c, nuevo)
        base.recalcular(c, eid)
    else:
        raise Falla("Acción desconocida")
    c.commit()
    return detalle(c, eid)


def fuentes(c):
    u = c.execute("SELECT * FROM ejecuciones ORDER BY id DESC LIMIT 1").fetchone()
    p = c.execute("SELECT min(inicio) FROM ejecuciones").fetchone()[0]
    return dict(desde=p and p[:10], ultima=dict(u, fuentes=json.loads(u["fuentes"])) if u else None, estado=recolector.ESTADO,
                descartados=[dict(x) for x in c.execute("SELECT * FROM descartados ORDER BY fecha DESC LIMIT 400")])


class Pedido(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def responder(self, cuerpo, codigo=200, tipo="application/json; charset=utf-8"):
        if not isinstance(cuerpo, bytes):
            cuerpo = json.dumps(cuerpo, ensure_ascii=False).encode()
        self.send_response(codigo)
        self.send_header("Content-Type", tipo)
        self.send_header("Content-Length", str(len(cuerpo)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", "default-src 'self'; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'")
        self.end_headers()
        self.wfile.write(cuerpo)

    def local(self):
        """Solo esta computadora, y solo desde el propio portal."""
        validos = {f"127.0.0.1:{PUERTO}", f"localhost:{PUERTO}"}
        o = self.headers.get("Origin")
        return self.headers.get("Host") in validos and (not o or urlsplit(o).netloc in validos)

    def atender(self, f):
        if not self.local():
            return self.responder(dict(error="No permitido"), 403)
        c = base.abrir()
        try:
            self.responder(f(c))
        except Falla as e:
            self.responder(dict(error=str(e)), 400)
        except Exception as e:
            print("Error:", repr(e), file=sys.stderr)
            self.responder(dict(error="Error interno: " + type(e).__name__), 500)
        finally:
            c.close()

    def do_GET(self):
        u = urlsplit(self.path)
        p = u.path
        if p == "/api/eventos":
            return self.atender(eventos)
        if m := re.fullmatch(r"/api/eventos/(\d+)", p):
            return self.atender(lambda c: detalle(c, int(m[1])))
        if p == "/api/judicial":
            return self.atender(lambda c: [dict(x) for x in c.execute("SELECT * FROM judicial ORDER BY anio DESC, id")])
        if p == "/api/seguimiento":
            return self.atender(seguimiento.hackeos)
        if p == "/api/fuentes":
            return self.atender(fuentes)
        if not self.local():
            return self.responder(dict(error="No permitido"), 403)
        f = {"/": "index.html", "/portal.js": "portal.js", "/portal.css": "portal.css", "/analitica.js": "analitica.js",
             "/icono.svg": "icono.svg", "/icono-chico.svg": "icono-chico.svg", "/favicon.ico": "icono.ico"}.get(p)
        if not f:
            return self.responder(dict(error="No existe"), 404)
        tipo = {"html": "text/html", "js": "text/javascript", "css": "text/css", "svg": "image/svg+xml", "ico": "image/x-icon"}[f.rsplit(".")[-1]]
        self.responder(open(os.path.join(WEB, f), "rb").read(), tipo=tipo if f.endswith(".ico") else tipo + "; charset=utf-8")

    def do_POST(self):
        try:
            n = int(self.headers.get("Content-Length") or 0)
            b = json.loads(self.rfile.read(n) or b"{}") if n < 100_000 else None
            assert isinstance(b, dict) and "json" in (self.headers.get("Content-Type") or "")
        except (ValueError, AssertionError):
            return self.responder(dict(error="Pedido inválido"), 400)
        p = urlsplit(self.path).path
        if m := re.fullmatch(r"/api/eventos/(\d+)", p):
            return self.atender(lambda c: cambiar(c, int(m[1]), b))
        if p == "/api/recolectar":
            def f(c):
                threading.Thread(target=recolector.recolectar, daemon=True).start()
                return dict(ok=True)
            return self.atender(f)
        if p == "/api/visto":
            def w(c):
                k = (b.get("hackeo"), b.get("estafa"), b.get("entidad"))
                if not any((x["id"], y["id"], y["entidad"]) == k for x in seguimiento.hackeos(c) for y in x["casos"]):
                    raise Falla("Ese aviso ya no existe")
                c.execute("INSERT OR IGNORE INTO avisos_vistos VALUES(?,?,?)", k)
                c.commit()
                return seguimiento.hackeos(c)
            return self.atender(w)
        if p == "/api/agregar":
            def g(c):
                if not re.match(r"https?://[^/\s]+\.[^/\s]+/", str(b.get("url") or "")):
                    raise Falla("Pegá la dirección completa de la nota (https://…)")
                return recolector.agregar_url(b["url"])
            return self.atender(g)
        self.responder(dict(error="No existe"), 404)


def reloj():
    """Mientras el portal está abierto, actualiza cada 12 horas."""
    while True:
        c = base.abrir()
        u = c.execute("SELECT fin FROM ejecuciones ORDER BY id DESC LIMIT 1").fetchone()
        c.close()
        if not u or (datetime.now() - datetime.fromisoformat(u["fin"])).total_seconds() > CADA_HORAS * 3600:
            try:
                recolector.recolectar()
            except Exception as e:
                print("Falló la recolección:", repr(e), file=sys.stderr)
        time.sleep(900)


def servir():
    c = base.abrir()
    registros.activar(c)
    c.close()
    ThreadingHTTPServer.allow_reuse_address = False
    try:
        s = ThreadingHTTPServer((HOST, PUERTO), Pedido)
    except OSError:
        print("El portal ya está abierto (o el puerto está ocupado).")
        if "--sin-navegador" not in sys.argv:
            webbrowser.open(f"http://127.0.0.1:{PUERTO}")
        sys.exit(0)
    threading.Thread(target=reloj, daemon=True).start()
    print(f"Portal en http://127.0.0.1:{PUERTO}  (cerrá esta ventana para detenerlo)", flush=True)
    if "--sin-navegador" not in sys.argv:
        webbrowser.open(f"http://127.0.0.1:{PUERTO}")
    try:
        s.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    servir()
