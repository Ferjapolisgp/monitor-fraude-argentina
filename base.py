"""Base de datos local (SQLite): eventos, documentos, montos y documentos judiciales."""
import json
import os
import sqlite3
from datetime import date, timedelta

RUTA = os.environ.get("PORTAL_DB") or os.path.join(os.path.dirname(os.path.abspath(__file__)), "datos", "portal.db")
TOPE_USD = 500e6

ESQUEMA = """
CREATE TABLE IF NOT EXISTS eventos(
  id INTEGER PRIMARY KEY, pais TEXT NOT NULL DEFAULT 'AR', titulo TEXT NOT NULL, resumen TEXT, tipo TEXT, vinculo TEXT,
  fecha TEXT NOT NULL, ultima TEXT NOT NULL, estado TEXT NOT NULL DEFAULT 'pendiente',
  monto REAL, moneda TEXT, monto_usd REAL, monto_origen TEXT, frase TEXT, novedad INTEGER NOT NULL DEFAULT 0, nota TEXT);
CREATE TABLE IF NOT EXISTS documentos(
  id INTEGER PRIMARY KEY, evento_id INTEGER NOT NULL REFERENCES eventos(id), url TEXT UNIQUE NOT NULL, titulo TEXT NOT NULL,
  medio TEXT, oficial INTEGER NOT NULL DEFAULT 0, fecha TEXT NOT NULL, resumen TEXT, tipo TEXT, vinculo TEXT,
  instituciones TEXT, nom_titulo TEXT, nom_texto TEXT, propios TEXT);
CREATE TABLE IF NOT EXISTS montos(
  id INTEGER PRIMARY KEY, documento_id INTEGER NOT NULL REFERENCES documentos(id), valor REAL, moneda TEXT, rol TEXT, frase TEXT, nivel INTEGER);
CREATE TABLE IF NOT EXISTS judicial(
  id INTEGER PRIMARY KEY, clave TEXT UNIQUE, fuente TEXT, titulo TEXT, sujeto TEXT, sector TEXT, anio TEXT, url TEXT,
  estado TEXT, extracto TEXT, financiero INTEGER, visto TEXT);
CREATE TABLE IF NOT EXISTS descartados(url TEXT PRIMARY KEY, titulo TEXT, motivo TEXT, fecha TEXT);
CREATE TABLE IF NOT EXISTS ejecuciones(id INTEGER PRIMARY KEY, inicio TEXT, fin TEXT, nuevos INTEGER, novedades INTEGER, fuentes TEXT);
CREATE TABLE IF NOT EXISTS cotizaciones(fecha TEXT, moneda TEXT, ars REAL, PRIMARY KEY(fecha, moneda));
CREATE TABLE IF NOT EXISTS avisos_vistos(hackeo INTEGER, estafa INTEGER, entidad TEXT, PRIMARY KEY(hackeo, estafa, entidad));
CREATE TABLE IF NOT EXISTS historial(id INTEGER PRIMARY KEY, evento_id INTEGER NOT NULL, cuando TEXT NOT NULL, actor TEXT NOT NULL,
  accion TEXT NOT NULL, detalle TEXT NOT NULL, respaldo TEXT, deshecho INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS datos(id INTEGER PRIMARY KEY, evento_id INTEGER NOT NULL, campo TEXT NOT NULL, valor TEXT NOT NULL, fuente TEXT, cuando TEXT NOT NULL, actor TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS i_hist_ev ON historial(evento_id);
CREATE INDEX IF NOT EXISTS i_doc_ev ON documentos(evento_id);
CREATE INDEX IF NOT EXISTS i_ev_fecha ON eventos(fecha);
"""


def abrir():
    os.makedirs(os.path.dirname(RUTA), exist_ok=True)
    c = sqlite3.connect(RUTA, timeout=30)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA journal_mode=WAL")
    c.executescript(ESQUEMA)
    for tabla, columna, tipo in (("documentos", "propios", "TEXT"), ("documentos", "expuestos", "TEXT"),
                                 ("eventos", "desmentido_manual", "INTEGER"), ("eventos", "expuestos_manual", "TEXT")):
        if columna not in {r["name"] for r in c.execute(f"PRAGMA table_info({tabla})")}:
            c.execute(f"ALTER TABLE {tabla} ADD COLUMN {columna} {tipo}")
    return c


def cotizacion(c, fecha, moneda):
    """Última cotización oficial en o antes de la fecha (hasta 10 días); si no, la más próxima posterior."""
    desde = (date.fromisoformat(fecha) - timedelta(days=10)).isoformat()
    f = c.execute("SELECT ars FROM cotizaciones WHERE moneda=? AND fecha BETWEEN ? AND ? ORDER BY fecha DESC LIMIT 1",
                  (moneda, desde, fecha)).fetchone()
    return f["ars"] if f else None


def a_usd(c, valor, moneda, fecha):
    if valor is None:
        return None
    if moneda == "USD":
        return valor
    usd = cotizacion(c, fecha, "USD")
    if not usd:
        return None
    if moneda == "ARS":
        return valor / usd
    otra = cotizacion(c, fecha, moneda)
    return valor * otra / usd if otra else None


def recalcular(c, eid):
    """Rehace fechas, tipo y monto de un evento desde sus documentos. Respeta lo que fijó la persona."""
    docs = c.execute("SELECT * FROM documentos WHERE evento_id=? ORDER BY fecha, id", (eid,)).fetchall()
    if not docs:
        c.execute("DELETE FROM eventos WHERE id=?", (eid,))
        return
    ev = c.execute("SELECT * FROM eventos WHERE id=?", (eid,)).fetchone()
    # El título no cambia porque aparezca una nota más vieja: manda la oficial, si no la que ya lo nombraba
    principal = next((d for d in docs if d["oficial"]), None) or next((d for d in docs if d["titulo"] == ev["titulo"]), docs[0])
    orden = {"psp": 0, "financiero": 1, "otro": 2}
    vinculo = min((d["vinculo"] for d in docs), key=orden.get)
    fecha = docs[0]["fecha"]
    c.execute("UPDATE eventos SET titulo=?, resumen=?, tipo=?, vinculo=?, fecha=?, ultima=? WHERE id=?",
              (principal["titulo"], principal["resumen"], principal["tipo"], vinculo, fecha, docs[-1]["fecha"], eid))
    if ev["monto_origen"] == "manual":
        c.execute("UPDATE eventos SET monto_usd=? WHERE id=?", (a_usd(c, ev["monto"], ev["moneda"], fecha), eid))
        return
    # Confirmado por la persona: no cambia por notas nuevas mientras alguna del caso siga informando ese monto
    if ev["estado"] == "confirmado" and ev["monto"] is not None and c.execute(
            "SELECT 1 FROM montos m JOIN documentos d ON d.id=m.documento_id WHERE d.evento_id=? AND m.valor=? AND m.moneda=?", (eid, ev["monto"], ev["moneda"])).fetchone():
        c.execute("UPDATE eventos SET monto_usd=? WHERE id=?", (a_usd(c, ev["monto"], ev["moneda"], fecha), eid))
        return
    # Un solo monto por evento: primero fuente oficial, después el más visible (título > bajada > texto), después el mayor.
    m = c.execute("""SELECT m.*, d.oficial FROM montos m JOIN documentos d ON d.id=m.documento_id
                     WHERE d.evento_id=? AND m.rol='fraude'""", (eid,)).fetchall()
    # En un hackeo, las cifras del cuerpo suelen ser de ataques anteriores: solo valen título y bajada
    if principal["tipo"] == "hackeo":
        m = [x for x in m if x["nivel"] <= 1]
    # Una cifra enorme suele ser del fenómeno y no del caso: no suma sola, hay que cargarla desde la ficha
    m = [x for x in m if (a_usd(c, x["valor"], x["moneda"], fecha) or 0) < TOPE_USD]
    if m:
        m = min(m, key=lambda x: (-x["oficial"], x["nivel"], -(a_usd(c, x["valor"], x["moneda"], fecha) or 0)))
        c.execute("UPDATE eventos SET monto=?, moneda=?, monto_usd=?, monto_origen=?, frase=? WHERE id=?",
                  (m["valor"], m["moneda"], a_usd(c, m["valor"], m["moneda"], fecha),
                   "auto" if m["nivel"] <= 1 else "auto-texto", m["frase"], eid))
    else:
        c.execute("UPDATE eventos SET monto=NULL, moneda=NULL, monto_usd=NULL, monto_origen=NULL, frase=NULL WHERE id=?", (eid,))


def lista(s):
    return json.loads(s or "[]")


def importar(origen):
    """Copia una base existente a RUTA. No pisa una que ya tenga casos."""
    c = abrir()
    if c.execute("SELECT count(*) FROM eventos").fetchone()[0]:
        raise SystemExit("La base de destino ya tiene casos: no se reemplazó nada.")
    o = sqlite3.connect("file:" + os.path.abspath(origen).replace("\\", "/") + "?immutable=1", uri=True)
    o.backup(c)
    print("Casos importados:", c.execute("SELECT count(*) FROM eventos").fetchone()[0])
    o.close()
    c.close()


if __name__ == "__main__":
    import sys
    if len(sys.argv) != 3 or sys.argv[1] != "importar":
        raise SystemExit("Uso: python base.py importar RUTA_DE_LA_BASE")
    importar(sys.argv[2])
