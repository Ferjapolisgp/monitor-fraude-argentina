"""Portal de demostración con casos ficticios.  Uso: python demo.py   ->  http://127.0.0.1:9766

No lee ninguna fuente ni toca tu base: crea una aparte y la rehace en cada inicio.
Los casos, las personas y las entidades son inventados.
"""
import json
import os
import random
import tempfile
from datetime import date, datetime, timedelta

os.environ.setdefault("PORTAL_PUERTO", "9766")
os.environ["PORTAL_DB"] = os.path.join(tempfile.gettempdir(), "monitor-fraude-demo", "demo.db")

import app  # noqa: E402
import base  # noqa: E402
import cruce_uif  # noqa: E402
import extraer as ex  # noqa: E402
import recolector  # noqa: E402

ENTIDADES = ["Billetera Demo", "Banco Ejemplo", "PagoFicticio", "Cripto Muestra", "Banco Inventado"]
LUGARES = ["Rosario", "Córdoba", "Mendoza", "Salta", "La Plata", "Tucumán", "Neuquén", "Mar del Plata", "Posadas", "Santa Fe", "Corrientes", "San Juan"]
MEDIOS = ["Diario Ejemplo", "Agencia Ficticia", "Portal Muestra", "Radio Inventada"]
CASOS = [   # tipo, título, etapa siguiente, monto mínimo y máximo en pesos
    ("fraude", "{l}: investigan una estafa con phishing a clientes de {e}", "{l}: imputaron a tres personas por la estafa a clientes de {e}", 8e6, 4e8),
    ("fraude", "{l}: denuncian una estafa piramidal con criptomonedas", "{l}: procesaron a los organizadores de la estafa piramidal", 9e7, 6e9),
    ("fraude", "{l}: allanamientos por estafas con SIM swapping y vaciamiento de cuentas", "{l}: elevan a juicio la causa por SIM swapping", 3e7, 7e8),
    ("lavado", "{l}: investigan lavado de activos a través de billeteras virtuales", "{l}: condenaron a dos personas por lavado de activos", 2e8, 9e9),
    ("lavado", "{l}: procesan a una organización por lavado de dinero y juego ilegal", "{l}: piden juicio oral por lavado de dinero", 3e8, 5e9),
    ("intermediacion", "{l}: allanaron una cueva financiera sin autorización del BCRA", "{l}: condena por intermediación financiera no autorizada", 5e7, 9e8),
]


def crear():
    os.makedirs(os.path.dirname(base.RUTA), exist_ok=True)
    for f in ("", "-wal", "-shm"):
        if os.path.exists(base.RUTA + f):
            os.remove(base.RUTA + f)
    ex.INSTITUCIONES.update({e: ex.plano(e) for e in ENTIDADES})
    c, azar, hoy = base.abrir(), random.Random(12), date.today()
    for i in range(800):   # tipo de cambio inventado, con suba pareja
        c.execute("INSERT INTO cotizaciones VALUES(?,?,?)", ((hoy - timedelta(days=i)).isoformat(), "USD", 1600 - i * .8))

    def nota(ev, titulo, dias, tipo, vinculo="psp", monto=None, oficial=0, resumen="Caso ficticio creado para la demostración."):
        f = (hoy - timedelta(days=dias)).isoformat()
        ev = ev or c.execute("INSERT INTO eventos(titulo,fecha,ultima) VALUES(?,?,?)", (titulo, f, f)).lastrowid
        n = c.execute("SELECT count(*) FROM documentos").fetchone()[0]
        d = c.execute("""INSERT INTO documentos(evento_id,url,titulo,medio,oficial,fecha,resumen,tipo,vinculo,instituciones,nom_titulo,nom_texto,propios)
                         VALUES(?,?,?,?,?,?,?,?,?,?,'[]','[]',?)""",
                      (ev, f"https://ejemplo.invalid/nota/{n}", titulo, "Fiscalía Ficticia" if oficial else azar.choice(MEDIOS), oficial, f, resumen, tipo, vinculo,
                       json.dumps(ex.instituciones(titulo), ensure_ascii=False), json.dumps(cruce_uif.propios(titulo + ". " + resumen), ensure_ascii=False))).lastrowid
        if monto:
            c.execute("INSERT INTO montos(documento_id,valor,moneda,rol,frase,nivel) VALUES(?,?,?,?,?,1)",
                      (d, monto, "ARS", "fraude", f"el perjuicio estimado es de $ {monto / 1e6:,.0f} millones".replace(",", ".")))
        base.recalcular(c, ev)
        return ev

    for i in range(84):
        tipo, titulo, sigue, a, b = CASOS[i % len(CASOS)]
        v = dict(l=azar.choice(LUGARES), e=azar.choice(ENTIDADES))
        dias = int(azar.random() ** 1.5 * 700)
        ev = nota(None, titulo.format(**v), dias, tipo, azar.choice(["psp", "psp", "financiero"]),
                  round(a * (b / a) ** azar.random(), -6) if azar.random() < .72 else None, int(azar.random() < .35))
        for _ in range(azar.choice([0, 0, 1, 1, 2, 3])):
            dias = int(dias * azar.uniform(.3, .9))
            nota(ev, sigue.format(**v), dias, tipo, oficial=int(azar.random() < .4))
        if azar.random() < .4:
            c.execute("UPDATE eventos SET estado='confirmado' WHERE id=?", (ev,))
    # un hackeo y una estafa posterior a la misma entidad: muestra el aviso de 90 días
    h = nota(None, "Billetera Demo sufrió un ciberataque y suspendió los retiros", 31, "hackeo")
    nota(h, "Billetera Demo restableció el servicio tras el ciberataque", 28, "hackeo")
    nota(None, "Córdoba: estafa a clientes de Billetera Demo con mensajes falsos", 9, "fraude", monto=48e6, resumen="Caso ficticio. Se hacían pasar por el soporte de la billetera.")
    nota(None, "Banco Ejemplo investiga un ataque informático a sus sistemas", 160, "hackeo", "financiero")
    s = nota(None, "Rosario: investigan lavado de activos con Cambio Muestra S.A.", 55, "lavado", "financiero", 2.4e9, 1, "Caso ficticio que nombra a la firma Cambio Muestra S.A.")
    nota(s, "Rosario: sobreseyeron a uno de los acusados por lavado de activos", 6, "lavado", "financiero")
    for i, (suj, sec) in enumerate([("Cambio Muestra S.A.", "Entidades financieras y cambiarias"), ("Cooperativa de Crédito Ejemplar Ltda.", "Asociaciones mutuales y cooperativas"),
                                    ("Remesas Ficticias S.R.L.", "Remesadoras de fondos"), ("Banco Inventado S.A.", "Entidades financieras y cambiarias")] * 4):
        c.execute("""INSERT INTO judicial(clave,fuente,titulo,sujeto,sector,anio,url,estado,extracto,financiero,visto) VALUES(?,?,?,?,?,?,?,?,'',1,?)""",
                  (f"demo{i}", "UIF · Sanciones", f"Resolución ficticia N° {i + 1}", suj, sec, str(hoy.year - i // 3), "https://ejemplo.invalid/sancion", "Firme", hoy.isoformat()))
    c.execute("""INSERT INTO judicial(clave,fuente,titulo,sujeto,sector,anio,url,estado,extracto,financiero,visto) VALUES
                 ('bcra|1','BCRA · Registro de PSP','PSP N° 1','Billetera Demo S.A.','Cuentas de pago','','https://ejemplo.invalid/psp','Inscripto','Billetera Demo',1,'')""")
    c.execute("""INSERT INTO judicial(clave,fuente,titulo,sujeto,sector,anio,url,estado,extracto,financiero,visto) VALUES
                 ('cnv|cese|1','CNV · Alertas','Resolución ficticia 77',?,'Cese o advertencia',?,'https://ejemplo.invalid/cnv','Vigente','',1,'')""", ("Rinde Muestra Capital", str(hoy.year)))
    nota(None, "Mendoza: denuncian una estafa con inversiones de Rinde Muestra Capital", 2, "fraude", monto=310e6)
    ahora = datetime.now().isoformat(timespec="seconds")
    c.execute("INSERT INTO ejecuciones(inicio,fin,nuevos,novedades,fuentes) VALUES(?,?,?,?,?)", (ahora, ahora, 0, 0, json.dumps({"Datos ficticios": "demostración"})))
    c.commit()
    c.close()


if __name__ == "__main__":
    recolector.recolectar = lambda historico=False: None   # la demo nunca lee noticias reales
    crear()
    print("DEMOSTRACIÓN: todos los casos son ficticios.", flush=True)
    app.servir()
