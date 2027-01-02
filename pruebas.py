"""Pruebas de las reglas.  Uso: python pruebas.py"""
import json
import sqlite3
import unittest

import base
import extraer as ex
import cruce_uif
import expediente
import recolector
import registros
from recolector import mismo_caso
from seguimiento import hackeos


# Entidades ficticias: las pruebas no afirman nada sobre empresas o personas reales
ex.INSTITUCIONES.update({"Billetera Demo": r"billetera demo", "Banco Demo": r"banco demo"})
ex.PSP += "|billetera demo"


def monto(t, rol="fraude"):
    return [(m["valor"], m["moneda"]) for m in ex.montos(t, 0) if m["rol"] == rol]


class Reglas(unittest.TestCase):
    def test_separa_multa_de_lavado(self):
        t = ("Fue condenado al pago de una multa de $191.795.772 por el lavado de activos. "
             "El condenado canalizó $95.897.886 a través de Mercado Pago.")
        self.assertEqual(monto(t), [(95897886, "ARS")])
        self.assertEqual(monto(t, "multa"), [(191795772, "ARS")])

    def test_escalas_y_monedas(self):
        self.assertEqual(monto("Estafaron por $1.500 millones"), [(1.5e9, "ARS")])
        self.assertEqual(monto("Blanquearon más de 4,4 millones de dólares"), [(4.4e6, "USD")])
        self.assertEqual(monto("acusado de estafar más de un millón de pesos"), [(1e6, "ARS")])
        self.assertEqual(monto("le robaron US$ 46.000"), [(46000, "USD")])

    def test_ignora_cifras_generales(self):
        self.assertEqual(monto("En 2026, los robos en el mundo cripto superaron los u$s 10.000 millones, más que el año anterior"), [])

    def test_equivalencia_informada(self):
        t = "El desvío asciende a los 837.166.279,48 pesos (equivalentes a poco más de 64 millones de dólares a la cotización de entonces)"
        self.assertEqual(monto(t), [(64e6, "USD")])

    def test_descarta_lo_que_no_es_un_caso(self):
        for t in ("Consejos para evitar estafas con billeteras virtuales", "Alertan sobre nuevas estafas por homebanking",
                  "Estas son las tres frases que usan los estafadores por celular", "Cartas de lectores: estafa bancaria a jubilados"):
            self.assertIsNone(ex.clasificar(t, "", dominio="x.com.ar")[0])
        self.assertIsNone(ex.clasificar("Hackeo a un banco de México", "", dominio="infobae.com")[0])

    def test_sobreseimiento(self):
        self.assertTrue(ex.sobreseimiento("Causa Demo: sobreseyeron a los acusados"))
        self.assertTrue(ex.sobreseimiento("Casación confirmó el sobreseimiento del empresario"))
        self.assertIs(ex.sobreseimiento("Anularon el sobreseimiento de un sindicalista"), False)
        self.assertIsNone(ex.sobreseimiento("La defensa pidió el sobreseimiento"))
        self.assertIsNone(ex.sobreseimiento("Rechazaron el pedido de sobreseimiento"))
        self.assertIsNone(ex.sobreseimiento("Procesaron al empresario"))

    def test_hackeo_a_una_persona_es_estafa(self):
        self.assertEqual(ex.clasificar("Doble estafa a un comerciante: le hackearon las cuentas bancarias y pidieron un crédito", "", dominio="x.com.ar")[0], "fraude")

    def test_clasifica(self):
        self.assertEqual(ex.clasificar("Hackearon a Billetera Demo: la billetera cripto frenó retiros", "", dominio="lavoz.com.ar")[:2], ("hackeo", "psp"))

    def test_funcionarios_no_unen_casos(self):
        _, n = ex.nombres("Condena", "Lo pidió el fiscal general Mario Ejemplo contra Lucas Prueba.")
        self.assertNotIn("mario ejemplo", n)
        self.assertIn("lucas prueba", n)


def nota(titulo, texto, fecha, tipo):
    t, x = ex.nombres(titulo, titulo + ". " + texto)
    d = dict(titulo=titulo, resumen="", fecha=fecha, tipo=tipo, inst=ex.instituciones(titulo + " " + texto),
             ms=[(m["valor"], m["moneda"], m["rol"], n) for n, s in enumerate((titulo, texto)) for m in ex.montos(s, n * 2)])
    guardado = dict(d, instituciones=json.dumps(d["inst"]), nom_titulo=json.dumps(sorted(t)), nom_texto=json.dumps(sorted(x)))
    return dict(d, nom_titulo=t, nom_texto=x), guardado


class Agrupacion(unittest.TestCase):
    def une(self, a, b):
        return mismo_caso(nota(*a)[0], nota(*b)[1]) > 0

    def test_misma_estafa_distinto_titular(self):
        self.assertTrue(self.une(("Estafas con IA por más de $600 millones: allanamientos en Córdoba", "", "2026-12-22", "fraude"),
                                 ("Investigan estafas con SIM swapping por más de $600 millones", "", "2026-12-23", "fraude")))

    def test_hackeo_sin_nombre_en_el_titulo(self):
        self.assertTrue(self.une(("Posible hackeo a una billetera cripto argentina", "Billetera Demo frenó los retiros.", "2026-12-29", "hackeo"),
                                 ("Billetera Demo sufrió un ciberataque", "", "2026-12-30", "hackeo")))

    def test_causa_que_reaparece_un_ano_despues(self):
        self.assertTrue(self.une(("Procesan a 13 personas vinculadas al Grupo Ejemplo por lavado de activos", "Operaron 120 millones de pesos en transferencias.", "2025-09-05", "lavado"),
                                 ("Piden juicio oral a 13 imputados vinculados al Grupo Ejemplo por lavado de activos", "Movilizó 120 millones de pesos en billeteras.", "2026-09-24", "lavado")))

    def test_mencion_de_paso_no_une(self):
        self.assertFalse(self.une(("Imputaron a Carlos Demoruiz por lavado de dinero", "Declaró ante el juez.", "2026-06-01", "lavado"),
                                  ("Allanan una financiera de Rosario por maniobras con cheques", "El abogado también asistió a Carlos Demoruiz.", "2026-07-01", "lavado")))
        self.assertTrue(self.une(("Imputaron a Carlos Demoruiz por lavado de dinero", "Carlos Demoruiz declaró.", "2026-06-01", "lavado"),
                                 ("Procesaron a Carlos Demoruiz por lavado de dinero", "Carlos Demoruiz apeló.", "2026-08-01", "lavado")))

    def test_no_une_causas_parecidas(self):
        self.assertFalse(self.une(("Salta: imputaron por lavado de activos al líder de una asociación ilícita y dictaron prisión preventiva", "", "2026-10-09", "lavado"),
                                  ("Resistencia: condenaron por asociación ilícita y lavado de activos a los jefes de una organización", "", "2026-09-08", "lavado")))


class HackeoAEstafa(unittest.TestCase):
    def setUp(self):
        self.c = sqlite3.connect(":memory:")
        self.c.row_factory = sqlite3.Row
        self.c.executescript(base.ESQUEMA)
        self.alta("Billetera Demo sufrió un hackeo", "2026-03-01", "hackeo")

    def alta(self, titulo, fecha, tipo, texto="", estado="pendiente"):
        e = self.c.execute("INSERT INTO eventos(titulo,fecha,ultima,tipo,estado) VALUES(?,?,?,?,?)", (titulo, fecha, fecha, tipo, estado)).lastrowid
        self.c.execute("INSERT INTO documentos(evento_id,url,titulo,fecha,resumen,instituciones) VALUES(?,?,?,?,'',?)",
                       (e, f"u{e}", titulo, fecha, json.dumps(ex.instituciones(titulo + " " + texto))))

    def casos(self):
        return [(x["dias"], x["directa"]) for x in hackeos(self.c, "2026-04-01")[0]["casos"]]

    def test_limites_del_plazo(self):
        for f in ("2026-02-28", "2026-03-01", "2026-05-30", "2026-05-31"):   # antes, día 0, día 90, día 91
            self.alta("Estafa a clientes de Billetera Demo", f, "fraude")
        self.assertEqual(self.casos(), [(0, True), (90, True)])

    def test_que_no_avisa(self):
        self.alta("Estafa a clientes de Banco Demo", "2026-03-10", "fraude")
        self.alta("Lavado de activos con Billetera Demo", "2026-03-10", "lavado")
        self.alta("Estafa con Billetera Demo", "2026-03-10", "fraude", estado="descartado")
        self.assertEqual(self.casos(), [])

    def test_fallo_por_estafa_anterior_no_avisa(self):
        self.alta("Multaron a Billetera Demo por una estafa a un jubilado", "2026-03-13", "fraude")
        self.assertEqual(self.casos(), [(12, False)])

    def test_mencion_de_paso_queda_aparte(self):
        self.alta("Estafa con criptomonedas", "2026-03-11", "fraude", texto="También opera Billetera Demo.")
        self.assertEqual(self.casos(), [(10, False)])


class Historia(unittest.TestCase):
    def test_filtro_por_tema(self):
        for t in ("quien es el rey las estafas el profugo", "condenaron por lavado activos a un cambista", "procesan a una banda por phishing"):
            self.assertTrue(recolector.del_tema(t), t)
        for t in ("los tres refuerzos que quiere ponzio", "apuntan a tres futbolistas por una estafa en espana", "subio el dolar"):
            self.assertFalse(recolector.del_tema(t), t)

    def test_cifra_enorme_no_suma_sola(self):
        c = sqlite3.connect(":memory:")
        c.row_factory = sqlite3.Row
        c.executescript(base.ESQUEMA)
        c.execute("INSERT INTO eventos(id,titulo,fecha,ultima) VALUES(1,'A','2026-02-01','2026-02-01')")
        c.execute("INSERT INTO documentos(id,evento_id,url,titulo,fecha,tipo,vinculo) VALUES(1,1,'u','A','2026-02-01','fraude','psp')")
        c.execute("INSERT INTO montos(documento_id,valor,moneda,rol,nivel) VALUES(1,3e9,'USD','fraude',0)")
        base.recalcular(c, 1)
        self.assertIsNone(c.execute("SELECT monto FROM eventos").fetchone()[0])

    def test_confirmado_conserva_el_monto(self):
        c = sqlite3.connect(":memory:")
        c.row_factory = sqlite3.Row
        c.executescript(base.ESQUEMA)
        c.execute("INSERT INTO eventos(id,titulo,fecha,ultima,estado,monto,moneda) VALUES(1,'A','2026-02-01','2026-02-01','confirmado',500,'USD')")
        for i, (v, f) in enumerate([(500, "2026-02-01"), (90000, "2026-01-01")], 1):
            c.execute("INSERT INTO documentos(id,evento_id,url,titulo,fecha,tipo,vinculo) VALUES(?,1,?,'A',?,'fraude','psp')", (i, str(i), f))
            c.execute("INSERT INTO montos(documento_id,valor,moneda,rol,nivel) VALUES(?,?,'USD','fraude',0)", (i, v))
        base.recalcular(c, 1)
        self.assertEqual(c.execute("SELECT monto FROM eventos").fetchone()[0], 500)
        c.execute("DELETE FROM documentos WHERE id=1")   # la nota que daba ese monto se separó
        base.recalcular(c, 1)
        self.assertEqual(c.execute("SELECT monto FROM eventos").fetchone()[0], 90000)


class Registros(unittest.TestCase):
    def setUp(self):
        self.c = sqlite3.connect(":memory:")
        self.c.row_factory = sqlite3.Row
        self.c.executescript(base.ESQUEMA)
        self.c.execute("INSERT INTO eventos(id,titulo,fecha,ultima) VALUES(1,'Caso','2026-01-01','2026-01-01')")

    def caso(self, titulo, texto="", bcra=(), cnv=()):
        for t in ("judicial", "documentos"):
            self.c.execute("DELETE FROM " + t)
        if bcra:
            registros._guardar(self.c, registros.BCRA, "bcra|", [(f"bcra|{i}", "PSP", leg, "Cuentas de pago", "", "u", "Inscripto", m) for i, (leg, m) in enumerate(bcra)])
        if cnv:
            registros._guardar(self.c, registros.CNV, "cnv|x|", [(f"cnv|x|{i}", "R", s, "Cese", "2026", "u", est, d) for i, (s, est, d) in enumerate(cnv)])
        self.c.execute("INSERT INTO documentos(evento_id,url,titulo,fecha,resumen,propios) VALUES(1,'u',?,'2026-01-01','',?)", (titulo, json.dumps(cruce_uif.propios(texto))))
        return [(u["tipo"], u["entidad"], u["nivel"]) for u in registros.cruzar(self.c).get(1, [])]

    def test_marca_comun_no_coincide(self):
        psp = [("Uno Demo S.A.", "COIN"), ("Dos Demo S.A.", "Lista"), ("Tres Demo S.A.", "FictiPay")]
        self.assertEqual(self.caso("La Lista de estafas con COIN y pagos", bcra=psp), [])
        self.assertEqual(self.caso("Estafa a clientes de FictiPay", bcra=psp), [("bcra", "FictiPay", "exacta")])

    def test_banco_con_y_no_coincide_con_la_ciudad(self):
        cnv = [("BANCO DE MUESTRA Y BUENOS AIRES S.A.U.", "Vigente", "")]
        self.assertEqual(self.caso("Una estafa en Buenos Aires", "La Ciudad de Buenos Aires informó", cnv=cnv), [])

    def test_personas_y_levantadas_no_se_cruzan(self):
        cnv = [("PEREZ FICTICIO, JUAN CARLOS", "Vigente", ""), ("Zoilo INVENTADO MUESTRA S/ POSIBLE OFERTA", "Vigente", "se intimó al Sr. Zoilo INVENTADO MUESTRA al cese"),
               ("RINDE FICTICIO CAPITAL S/ OFERTA", "Levantada", "")]
        self.assertEqual(self.caso("Zoilo Inventado Muestra y Rinde Ficticio Capital", "Juan Carlos Perez Ficticio", cnv=cnv), [])

    def test_alerta_vigente(self):
        cnv = [("Expte 1/2026 “RINDE FICTICIO CAPITAL Y OTROS S/ POSIBLE OFERTA PÚBLICA IRREGULAR”", "Vigente", "")]
        self.assertEqual(self.caso("Denuncian a Rinde Ficticio Capital por estafa", cnv=cnv), [("cnv", "RINDE FICTICIO CAPITAL", "exacta")])

    def test_no_guarda_documentos_de_personas(self):
        self.assertNotRegex(registros.sin_documento("Sr. Juan FICTICIO (D.N.I. N° 11.222.333), DEMO S.A. (C.U.I.T. N° 30-11222333-9)"), r"\d{3}")

    def test_lista_incompleta_no_borra(self):
        fila = lambda i: (f"cnv|x|{i}", "R", f"Demo {i}", "Cese", "2026", "u", "Vigente", "")
        registros._guardar(self.c, registros.CNV, "cnv|x|", [fila(i) for i in range(10)])
        with self.assertRaises(ValueError):
            registros._guardar(self.c, registros.CNV, "cnv|x|", [fila(1)])
        registros._guardar(self.c, registros.CNV, "cnv|x|", [fila(i) for i in range(9)])
        self.assertEqual([r[0] for r in self.c.execute("SELECT clave FROM judicial WHERE estado=?", (registros.FUERA,))], ["cnv|x|9"])

    def test_orden_levantada(self):
        base_ = dict(Fecha="/Date(1700000000000)/", NroReso="R1", Persona="DEMO S.A.", Descripcion="se intimó", Link=None, TipoResoDescripcion="Resolución de Cese")
        self.assertEqual([f[6] for f in registros.filas_ceses([dict(base_, RelacionReso=None), dict(base_, RelacionReso="Levantamiento")])], ["Vigente", "Levantada"])


class CruceUIF(unittest.TestCase):
    def setUp(self):
        self.c = sqlite3.connect(":memory:")
        self.c.row_factory = sqlite3.Row
        self.c.executescript(base.ESQUEMA)
        for i, (s, est) in enumerate([("GUTIERREZ FROZ CAMBIOS S.A.", "Firme"), ("COOPERATIVA DE CREDITO CONSUMO Y VIVIENDA EJEMPLAR LTDA", "Firme"), ("Banco Demo S.A", "Firme"),
                                      ("CAMBIO INTERNACIONAL S.A.", "Firme"), ("Demotix S.R.L.", "Firme"), ("Daniel Ficticio", "Firme"), ("GLC", "Firme"), ("Demoshop S.A", "Nulidad total")]):
            self.c.execute("INSERT INTO judicial(clave,fuente,titulo,sujeto,anio,url,estado,sector) VALUES(?,'UIF · Sanciones',?,?,'2023','u',?,'')", (str(i), f"R{i}", s, est))

    def ver(self, texto):
        self.c.execute("DELETE FROM documentos")
        self.c.execute("INSERT INTO documentos(evento_id,url,titulo,fecha,resumen,propios) VALUES(1,'u','Caso','2026-01-01','',?)", (json.dumps(cruce_uif.propios(texto)),))
        return [(x["entidad"], x["nivel"]) for x in cruce_uif.cruzar(self.c).get(1, [])]

    def test_nombre_completo(self):
        self.assertEqual(self.ver("Allanaron la firma Gutiérrez Froz Cambios S.A. en Rosario."), [("GUTIERREZ FROZ CAMBIOS S.A.", "exacta")])
        self.assertEqual(self.ver("Giraron el dinero a Demotix SRL, según la causa."), [("Demotix S.R.L.", "exacta")])
        self.assertEqual(self.ver("Tenía una cuenta en el Banco Demo."), [("Banco Demo", "exacta")])

    def test_parcial(self):
        self.assertEqual(self.ver("Usaban la cooperativa de crédito Ejemplar para cobrar."), [("COOPERATIVA DE CREDITO CONSUMO Y VIVIENDA EJEMPLAR LTDA", "parcial")])
        self.assertEqual(self.ver("Declaró Juan Gutiérrez Froz."), [("GUTIERREZ FROZ CAMBIOS S.A.", "parcial")])

    def test_no_senala_por_parecido(self):
        for t in ("Condenaron a Pedro Ficticio Froz.", "El club Ejemplar ganó.", "Detuvieron a Daniel Ficticio.", "El Cambio Internacional de divisas bajó.", "Investigan a Demoshop S.A. por estafas.", "Demotix fue mencionada."):
            self.assertEqual(self.ver(t), [], t)


class Expediente(unittest.TestCase):
    def setUp(self):
        self.c = sqlite3.connect(":memory:")
        self.c.row_factory = sqlite3.Row
        self.c.executescript(base.ESQUEMA)
        for col in ("documentos ADD COLUMN expuestos TEXT", "eventos ADD COLUMN desmentido_manual INTEGER", "eventos ADD COLUMN expuestos_manual TEXT"):
            self.c.execute("ALTER TABLE " + col)

    def caso(self, titulo, **campos):
        eid = self.c.execute("INSERT INTO eventos(titulo,fecha,ultima) VALUES(?,'2026-01-01','2026-01-01')", (titulo,)).lastrowid
        self.c.execute("INSERT INTO documentos(evento_id,url,titulo,fecha,resumen,tipo,vinculo) VALUES(?,?,?,'2026-01-01','','fraude','psp')", (eid, titulo, titulo))
        for k, v in campos.items():
            self.c.execute(f"UPDATE eventos SET {k}=? WHERE id=?", (v, eid))
        return eid

    def ver(self, eid):
        return self.c.execute("SELECT * FROM eventos WHERE id=?", (eid,)).fetchone()

    def test_unir_conserva_lo_cargado_a_mano_y_se_deshace(self):
        a = self.caso("Caso A", nota="nota a")
        b = self.caso("Caso B", nota="nota b", estado="confirmado", monto=500.0, moneda="USD", monto_origen="manual")
        expediente.cambiar(self.c, self.ver(b), dict(accion="dato_agregar", campo="Entidad", valor="Banco Demo"), "portal")
        expediente.cambiar(self.c, self.ver(a), dict(accion="unir", con=b), "portal")
        self.assertIsNone(self.ver(b))
        self.assertEqual((self.ver(a)["nota"], self.ver(a)["monto"], self.ver(a)["monto_origen"]), ("nota a\n\nnota b", 500, "manual"))
        h = self.c.execute("SELECT id FROM historial WHERE accion='unir'").fetchone()[0]
        expediente.cambiar(self.c, self.ver(a), dict(accion="deshacer", historial=h), "mcp")
        self.assertEqual((self.ver(a)["nota"], self.ver(a)["monto"]), ("nota a", None))
        self.assertEqual((self.ver(b)["nota"], self.ver(b)["estado"], self.ver(b)["monto"]), ("nota b", "confirmado", 500))
        self.assertEqual(self.c.execute("SELECT evento_id FROM datos").fetchone()[0], b)
        with self.assertRaises(ValueError):
            expediente.cambiar(self.c, self.ver(a), dict(accion="deshacer", historial=h), "portal")

    def test_desmentida(self):
        self.assertTrue(ex.desmentida("Billetera Demo desmintió haber sufrido un hackeo"))
        self.assertTrue(ex.desmentida("Banco Demo negó el ciberataque"))
        self.assertFalse(ex.desmentida("Banco Demo no desmintió la filtración"))
        self.assertFalse(ex.desmentida("El acusado negó conocer a la víctima"))

    def test_datos_expuestos_y_riesgo(self):
        self.assertEqual(ex.expuestos("Se filtraron correos electrónicos y DNI de clientes."), ["documento", "correo"])
        self.assertEqual(ex.expuestos("No se vieron comprometidas las contraseñas ni hubo robo de tarjetas de crédito."), [])
        self.assertEqual(ex.expuestos("Estafaban con tarjetas de crédito."), [])
        self.assertEqual(ex.riesgo(["correo", "tarjeta"]), "Muy alto")
        self.assertIsNone(ex.riesgo([]))

    def test_tipo_de_una_nota_cargada_a_mano(self):
        self.assertEqual(ex.tipo_probable("Billetera Demo: filtran datos tras un hackeo"), "hackeo")
        self.assertIsNone(ex.tipo_probable("Comunicado de Billetera Demo"))

    def test_no_lee_direcciones_internas(self):
        for u in ("http://127.0.0.1:9765/api/eventos", "http://192.168.0.1/", "file:///etc/passwd"):
            self.assertFalse(expediente._publica(u), u)


if __name__ == "__main__":
    unittest.main()
