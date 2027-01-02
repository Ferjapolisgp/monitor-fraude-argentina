"""Reglas de lectura: relevancia, tipo, montos con su rol, nombres e instituciones.

No usa IA: todo lo que decide se puede leer y corregir en este archivo.
"""
import re
import unicodedata
from functools import lru_cache


def plano(s):
    s = unicodedata.normalize("NFD", s or "")
    return "".join(c for c in s if unicodedata.category(c) != "Mn").lower()


# ---------- relevancia y tipo ----------
TIPOS = [
    ("hackeo", r"hacke|ciberataque|ataque informatico|ransomware|filtracion de datos|brecha de (datos|seguridad)|vulneracion de (datos|sistemas)|robo de datos"),
    ("intermediacion", r"intermediacion financiera (no autorizada|ilegal)|cuevas? financiera|cambista|casa de cambio (ilegal|sin)|sin autorizacion del (banco central|bcra)"),
    ("lavado", r"lavado de (activos|dinero)|lavar (dinero|activos)|lavaba|blanqueo de (capitales|dinero)"),
    ("fraude", r"estafa|estafo|defraud|fraude|phishing|\bponzi\b|piramidal|sim swapping|cuento del tio|captacion (irregular|ilegal) de"),
]
PSP = r"billeteras? (virtual|digital|cripto)|\bpsp\b|proveedor(es)? de servicios? de pago|mercado ?pago|\buala\b|naranja x|personal pay|cuenta dni|(app|billetera) modo\b|\bcvu\b|fintech|pasarela de pago|homebanking|home banking|criptomoneda|criptoactivo|cripto\b|\busdt\b|bitcoin|exchange|ripio|lemon|interbanking|prex\b|brubank|belo\b|cocos\b|medios electronicos de pago|cuentas virtuales|\bcoelsa\b|prisma medios"
FINANCIERO = r"\bbancos?\b|bancari[ao]s?|financiera|tarjetas? de (credito|debito)|transferencias?|casa de cambio|entidad(es)? financiera|cooperativa de credito|mutual\b"
CONTEXTO = r"como (evitar|protegerse|prevenir|detectar|evitarl|cuidar)|consejos|que es (el|la|un)\b|capacitaci|convenio|jornadas? sobre|curso|webinar|recomendaciones|claves para|alertan por|cuidado con|memorando|especialistas participaron|taller|informe de gestion|ranking|segun un (informe|estudio|relevamiento)|aumentaron|crecieron|guia para|dossier|suscribio|firmo|firmaron|dialogo tecnico|desafio de|^alertan|^advierten|\badvierte\b|reiteran la alerta|informa que|mesa de trabajo|^sugerencias|asi funciona|como es la nueva|nueva estafa virtual|que cantidad|^guia|^pedidos de|podria irse|banco central lanzo|bcra (endurece|reforzara)|(gobierno|orden de).*\buif\b|sentencias condenatorias en|definen como|gobierno decreto|pasos para|opinion|\bpodcast\b|nuevas? (modalidad(es)? de )?(estafa|fraude) (que|con|por)|^alertas? (por|sobre)|nuevo metodo de|como identificar|que son (los|las)\b|\bmemes?\b|hashtag|prueba una herramienta|en menos de \d+ anos|la industria busca|dificiles investigaciones|critico a|cruzo a|todo sobre|se hacen pasar por|frases (tipicas )?que usan|cartas? de lectores|al tope de|modalidad de (estafa|fraude)|alerta estafas?|la hora de|que hacer si|cuidado!|podrian (ser )?estafa|estafa que circula|^.?atencion|como es la estafa|sin freno|no (respondas|contestes|caigas)|nunca deber|ordenanza|juicio politico|prometen hasta|advirtieron|recomiend|estafas? mas (comunes|frecuentes)|para no caer|evitar (estafas|ser|caer)|proyecto de ley|\bdia q\b|como denunciar|tipos de estafa|como actuan|horoscopo|^por que los|como invertir|blanco preferido|nuevas tacticas|\bfmi\b|por hora en|dijo milei|estafa del espejo|preguntas (y respuestas|frecuentes)|en aumento|crecen? (las|los)|estadistic"

EXTRANJERO = r"\b(mexico|mexican[oa]s?|colombia|colombian[oa]s?|chile|chilen[oa]s?|peru|peruan[oa]s?|brasil|brasilen[oa]s?|uruguay|uruguay[oa]s?|paraguay|paraguay[oa]s?|bolivia|bolivian[oa]s?|ecuador|ecuatorian[oa]s?|venezuela|venezolan[oa]s?|espana|espanol(a|es)?|estados unidos|eeuu|ee\.? ?uu|francia|frances|corea del norte|china|india|bangladesh|panama|costa rica|guatemala|honduras|el salvador|republica dominicana|puerto rico|jp ?morgan|citigroup|bybit|binance|coinbase|europa|reino unido|italia|alemania|rusia|cuba|nicaragua|fbi|miami|nueva york|madrid|lima|bogota|santiago de chile|cdmx|sheinbaum|petro|khipu|la tercera)\b"
ARGENTINO = r"\b(argentin[oa]s?|buenos aires|caba|bonaerense|cordoba|rosario|santa fe|mendoza|tucuman|salta|jujuy|misiones|posadas|corrientes|chaco|resistencia|formosa|entre rios|parana|neuquen|rio negro|chubut|santa cruz|tierra del fuego|la pampa|san luis|san juan|la rioja|catamarca|santiago del estero|la plata|mar del plata|bahia blanca|quilmes|lomas de zamora|bcra|afip|arca|procelac|uif|comodoro py|mercado pago|banco nacion|ufeci|afa)\b"


def tipo_probable(titulo, texto=""):
    """El tipo según las palabras, aunque la nota no pase el filtro: para lo que se carga a mano."""
    return next((n for t in (plano(titulo), plano(texto)) for n, r in TIPOS if re.search(r, t)), None)


def clasificar(titulo, resumen, texto="", dominio="", oficial=False):
    """Devuelve (tipo, vinculo, motivo_descarte)."""
    t, tr = plano(titulo), plano(titulo + ". " + resumen)
    todo = plano(titulo + ". " + resumen + " " + texto)
    tipo = next((n for n, r in TIPOS if re.search(r, t)), None) or \
        next((n for n, r in TIPOS if re.search(r, tr)), None)
    # "le hackearon la cuenta y pidieron un crédito": estafa a una persona, no ataque a una entidad
    if tipo == "hackeo" and re.search(TIPOS[3][1], t) and not instituciones(titulo):
        tipo = "fraude"
    if not tipo:
        return None, None, "No trata de fraude, lavado o hackeo"
    if re.search(CONTEXTO, t):
        return None, None, "Nota de contexto, consejo o capacitación (no es un caso)"
    if re.search(r"\b(binance|bybit|coinbase|citigroup|jp ?morgan)\b", t):
        return None, None, "Empresa del exterior"
    if tipo == "fraude" and re.search(r"\ben (espana|estados unidos|ee\.? ?uu|italia|brasil|chile|uruguay|mexico|colombia|peru|miami|nueva york)\b", t):
        return None, None, "Ocurre fuera de Argentina"
    if re.search(EXTRANJERO, t) and not re.search(ARGENTINO, t):
        return None, None, "Ocurre fuera de Argentina"
    if re.search(r"\.(cl|mx|co|pe|uy|es|br|bo|py|ec|ve)$", dominio) and not re.search(ARGENTINO, t):
        return None, None, "Medio y hecho de otro país"
    if not oficial and not dominio.endswith(".ar") and not re.search(ARGENTINO, todo):
        return None, None, "Sin referencia a Argentina"
    if re.search(PSP, tr) or len(re.findall(PSP, todo)) >= 2:
        vinculo = "psp"
    elif re.search(FINANCIERO, tr) or len(re.findall(FINANCIERO, todo)) >= 3:
        vinculo = "financiero"
    else:
        vinculo = "otro"
    if tipo == "hackeo" and vinculo == "otro":
        return None, None, "Hackeo sin relación con bancos o pagos"
    if tipo == "hackeo" and not re.search(PSP + "|" + FINANCIERO, tr):
        return None, None, "Hackeo sin relación con bancos o pagos"
    if tipo == "fraude" and vinculo == "financiero" and not re.search(TIPOS[3][1] + "|" + TIPOS[0][1], t):
        return None, None, "El título no trata de un fraude"
    if vinculo == "otro" and tipo == "fraude":
        return None, None, "Fraude sin relación con bancos o pagos"
    return tipo, vinculo, None


# ---------- sobreseimiento ----------
_SOBRESEE = r"sobrese(?:yeron|yo|imientos?|id[oa]s?)\b"
_ANTES = r"\W+(?:\w+\W+){0,4}?" + _SOBRESEE


def sobreseimiento(texto):
    """True: informa un sobreseimiento. False: informa que se anuló. None: no dice nada firme (pedido, rechazo, apelación)."""
    p = plano(texto)
    if re.search(r"\b(?:anul|revoc|sin efecto)\w*" + _ANTES, p):
        return False
    if re.search(r"\b(?:rechaz|deneg|neg[oa]|apel|pidi|pide|solicit|reclam|no (?:fue|fueron|seran?))\w*" + _ANTES, p):
        return None
    return True if re.search(_SOBRESEE, p) else None


# ---------- desmentida ----------
_DESMIENTE = r"desmint\w+|desmient\w+|\b(?:neg[oó]|niega\w*|negaron|descart[aoó]\w*) (?:haber sido|haber sufrido|(?:un |el |la |los |las )?(?:hackeo|ciberataque|filtracion|robo de datos|estafa|fraude|vinculo|irregularidades))"


def desmentida(texto):
    """True si la nota informa que alguien desmiente o niega el hecho. No dice quién: hay que leerla."""
    p = plano(texto)
    if re.search(r"\b(?:no|sin) (?:\w+ )?(?:desmint|desmient)", p):
        return False
    return bool(re.search(_DESMIENTE, p))


# ---------- datos expuestos ----------
EXPUESTOS = {   # clave: (etiqueta, riesgo, palabras)
    "salud": ("Datos de salud", 4, r"historias? clinicas?|datos (de salud|medicos|sanitarios)"),
    "tarjeta": ("Tarjeta de pago", 4, r"(datos|numeros?) de (las )?tarjetas?|tarjetas? de (credito|debito)|\bcvv\b"),
    "clave": ("Contraseñas o claves", 3, r"contrasenas?|credenciales|claves? (de acceso|bancarias?|personales)|\btoken(s)? de acceso"),
    "cbu": ("CBU, CVU o alias", 3, r"\bcbu\b|\bcvu\b|alias (de|bancari)"),
    "documento": ("DNI, CUIT o CUIL", 3, r"\bdni\b(?! digital)|\bcui[tl]\b|documentos? de identidad"),
    "domicilio": ("Domicilio", 2, r"domicilios?\b|direcciones (postales|particulares)"),
    "telefono": ("Teléfono", 2, r"(numeros? de )?telefonos?\b|numeros? de celular"),
    "correo": ("Correo electrónico", 1, r"correos? electronicos?|e-?mails?\b|direcciones de correo"),
}
RIESGOS = {4: "Muy alto", 3: "Alto", 2: "Medio", 1: "Bajo"}
_FUGA = r"filtr|expus|expuest|exposicion|vulner|accedi|accedieron|obtuv|obtenid|sustraj|sustraid|robaron|robo de|comprometi|brecha|publicaron|a la venta|vendian|venden"
_NEGADO = r"\bno (se )?(\w+ )?(vieron|fueron|filtr|comprometi|expus|accedi|hubo)|sin (comprometer|exponer|acceso)|a salvo"


def expuestos(texto):
    """Categorías de datos que una oración presenta como filtradas o robadas."""
    out = set()
    for oracion in re.split(r"(?<=[.;])\s+|\n", plano(texto)):
        if re.search(_FUGA, oracion) and not re.search(_NEGADO, oracion):
            out |= {k for k, (_, _, r) in EXPUESTOS.items() if re.search(r, oracion)}
    return [k for k in EXPUESTOS if k in out]


def riesgo(claves):
    """None = sin determinar (no es lo mismo que bajo)."""
    return RIESGOS.get(max((EXPUESTOS[k][1] for k in claves if k in EXPUESTOS), default=0))


# ---------- etapa judicial, modalidad y lugar (para el análisis) ----------
ETAPAS = ["Investigación", "Imputación", "Procesamiento", "Juicio", "Condena", "Sobreseimiento"]


def etapa(texto):
    p = plano(texto)
    if sobreseimiento(texto):
        return "Sobreseimiento"
    if re.search(r"\bpid(en|io|ieron)\W+(\w+\W+){0,4}(conden|juicio)", p):
        return "Juicio"
    if re.search(r"\bconden(aron|an|o|as|ad[oa]s?)\b", p):
        return "Condena"
    if re.search(r"juicio oral|a juicio|elevar|probation|requerimiento de elevacion|juzgara", p):
        return "Juicio"
    if re.search(r"\bproces(aron|an|o|amientos?|ad[oa]s?)\b", p):
        return "Procesamiento"
    if re.search(r"\bimput|indagatoria|formaliz|accion penal", p):
        return "Imputación"
    if re.search(r"investig|allan|denunci|detuv|detenid|detencion|desarticul|desbarat|captura", p):
        return "Investigación"
    return None


MODALIDADES = {
    "Inversión falsa o piramidal": r"piramidal|\bponzi\b|rainbow ?ex|inversores|inversion|ganancias",
    "Criptoactivos": r"cripto|bitcoin|\busdt\b",
    "Phishing o suplantación": r"phishing|pishing|falsos enlaces|hac(er|ian)se? pasar|se hacian pasar|suplanta|fake news|falsa plataforma|apariencia de la pagina",
    "SIM swapping": r"sim swap|robo de lineas|numero de telefono|clon\w+ (su |el )?celular",
    "Vaciamiento de cuentas": r"vaci(ar|aron|aban)|transferencias no autorizadas",
    "Ataque informático": r"hacke|ciberataque|ransomware",
    "Cueva o cambio ilegal": r"cuevas?\b|cambista|intermediacion financiera|cambiari",
    "Narcotráfico": r"narco|estupefaciente|cocaina|drogas",
    "Juego ilegal": r"juego (ilegal|online|virtual|clandestino)|juegos de azar ilegal|casinos? (online|ilegal)|apuestas",
    "Corrupción o fondos públicos": r"coima|cohecho|dadivas|fondos publicos|exjuez|exintendente|odebrecht|\bpami\b",
    "Sociedades y testaferros": r"testaferr|sociedades|facturas apocrifas",
    "Contrabando": r"contraband",
}


def modalidades(texto):
    p = plano(texto)
    return [k for k, r in MODALIDADES.items() if re.search(r, p)]


PROVINCIAS = {
    "CABA": r"ciudad (autonoma )?de buenos aires|\bcaba\b|porten[oa]|comodoro py",
    "Buenos Aires": r"buenos aires|bonaerense|mar del plata|la plata\b|san pedro|bahia blanca|lomas de zamora|quilmes|\bpilar\b",
    "Santa Fe": r"santa fe|rosario|reconquista", "Córdoba": r"cordob", "Mendoza": r"mendo[zc]", "Chaco": r"chaco|resistencia:|en resistencia",
    "Corrientes": r"corrientes|correntin", "Misiones": r"misiones|posadas", "Salta": r"\bsalta\b|tartagal|salten", "Jujuy": r"juj[uy]",
    "Río Negro": r"rio negro|cipolletti|general roca", "Neuquén": r"neuqu", "Santa Cruz": r"santa cruz|rio gallegos", "La Rioja": r"la rioja|riojan",
    "Tucumán": r"tucuman", "Entre Ríos": r"entre rios|entrerrian", "Chubut": r"chubut|comodoro rivadavia", "San Juan": r"\bsan juan\b", "San Luis": r"\bsan luis\b",
    "Formosa": r"formosa", "Catamarca": r"catamarca", "La Pampa": r"la pampa", "Santiago del Estero": r"santiago del estero", "Tierra del Fuego": r"tierra del fuego|ushuaia",
}


def provincias(texto):
    p, out = plano(texto), []
    if re.search(PROVINCIAS["CABA"], p):
        out.append("CABA")
        p = re.sub(r"ciudad (autonoma )?de buenos aires", "", p)
    return out + [k for k, r in PROVINCIAS.items() if k != "CABA" and re.search(r, p)]


# ---------- montos ----------
_NUM = r"(\d{1,3}(?:[.\s]\d{3})+(?:,\d+)?|\d+(?:[.,]\d+)?)"
_ESC = r"(?:\s*(mil\s+millones|millones|mill[oó]n|billones|bill[oó]n|mil|M(?=\W|$)))?"
_PRE = re.compile(r"(US\$|U\$S|u\$s|U\$D|USD|\$|€)\s*" + _NUM + _ESC, re.I)
_POS = re.compile(_NUM + _ESC + r"\s+(?:de\s+)?(pesos|d[oó]lares|euros|USDT|USD)\b", re.I)
_MULT = {"mil millones": 1e9, "millones": 1e6, "millon": 1e6, "m": 1e6, "mil": 1e3,
         "billones": 1e12, "billon": 1e12, "": 1}

# Cifras que describen el fenómeno en general o pagos sueltos: nunca son el monto del caso
GENERAL = r"mundo cripto|a nivel (mundial|global|nacional|regional)|en (todo )?el mundo|en todo el pais|ano anterior|anual|interanual|mensual|en lo que va|contratacion|deposito inicial|cuota|prioridad en|valor de mercado|capitalizacion|recompensa|binance|bybit|coinbase|jp ?morgan|fondos robados|en menos de \d+ anos|decada|pasivo de|historia cripto|patrimonio|facturacion|no lograba"

ROLES = [
    ("multa", r"multa|sancion|pena pecuniaria"),
    ("embargo", r"embarg|inhibicion|caucion|fianza"),
    ("incautado", r"secuestr|decomis|incaut|allanamiento|recuper|hallaron|encontraron|anticipo|cuotas"),
    ("fraude", r"estaf|defraud|fraud|perjuicio|perdi|lava|blanque|canaliz|maniobra|desvi|rob[oa]|sustra|vaci|hacke|movi[oe]|moviliz|circul|transfir|transfer|giro|captar|captaci|operaciones|operatoria|ilicit|le sac|deuda|credito|operaba|ingres"),
]


def _numero(n, esc):
    n = re.sub(r"\s", "", n)
    if re.fullmatch(r"\d{1,3}(\.\d{3})+(,\d+)?", n):
        n = n.replace(".", "").replace(",", ".")
    else:
        n = n.replace(",", ".")
    return float(n) * _MULT[re.sub(r"\s+", " ", plano(esc or "")).strip()]


def _rol(texto, a, b):
    """Rol según la palabra clave más cercana dentro de la misma oración."""
    ini = max([texto.rfind(p, 0, a) for p in (". ", "; ", "\n")] + [a - 140, -1])
    fin = min([x for x in (texto.find(p, b) for p in (". ", "; ", "\n")) if x >= 0] + [b + 110])
    antes, despues = plano(texto[ini + 1:a]), plano(texto[b:fin]).split(": ")[0]
    mejor, dist = "sin clasificar", 1e9
    for rol, rx in ROLES:
        for m in re.finditer(rx, antes):
            d = len(antes) - m.end()
            if d < dist:
                mejor, dist = rol, d
        m = re.search(rx, despues)
        # lo que viene después pesa menos que lo que viene antes
        if m and m.start() * 1.5 + 8 < dist:
            mejor, dist = rol, m.start() * 1.5 + 8
    if re.search(GENERAL, antes[-110:] + " " + despues[:60]):
        mejor = "contexto"
    return mejor, re.sub(r"\s+", " ", texto[max(ini + 1, a - 90):min(fin, b + 80)]).strip()


def montos(texto, nivel):
    texto = re.sub(r"\b(un) (mill[oó]n)", r"1 \2", texto or "")
    texto = re.sub(r"\bmedio mill[oó]n", "500 mil", texto)
    out, usados, pos = [], [], []
    for rx, orden in ((_PRE, "pre"), (_POS, "pos")):
        for m in rx.finditer(texto):
            if any(m.start() < f and m.end() > i for i, f in usados):
                continue
            mon, n, e = (m.group(1), m.group(2), m.group(3)) if orden == "pre" else (m.group(3), m.group(1), m.group(2))
            if orden == "pre" and mon == "$" and re.match(r"\s*(?:de\s+)?d[oó]lares", texto[m.end():], re.I):
                mon = "USD"
            mon = plano(mon)
            moneda = "EUR" if mon in ("€", "euros") else "ARS" if mon in ("$", "pesos") else "USD"
            try:
                v = _numero(n, e)
            except (ValueError, KeyError):
                continue
            if v < (100 if moneda != "ARS" else 50_000) or v > (5e10 if moneda != "ARS" else 2e13):
                continue
            usados.append((m.start(), m.end()))
            rol, frase = _rol(texto, m.start(), m.end())
            out.append(dict(valor=v, moneda=moneda, rol=rol, frase=frase, nivel=nivel))
            pos.append((m.start(), m.end()))
    # "$837 millones (equivalentes a US$ 64 millones de entonces)": vale el dólar que informa la fuente
    for i, a in enumerate(out):
        for k, b in enumerate(out):
            if a["moneda"] == "ARS" and b["moneda"] == "USD" and 0 < pos[k][0] - pos[i][1] < 70 \
                    and re.search(r"equival", texto[pos[i][1]:pos[k][0]], re.I):
                b["rol"], a["rol"] = a["rol"], "equivalente"
    return out


# ---------- nombres e instituciones ----------
INSTITUCIONES = {
    "Mercado Pago": r"mercado ?pago", "Ualá": r"\buala\b", "Naranja X": r"naranja ?x\b", "Personal Pay": r"personal pay",
    "Cuenta DNI": r"cuenta dni", "MODO": r"\bapp modo\b|billetera modo", "Ripio": r"\bripio\b", "Lemon": r"\blemon\b",
    "Interbanking": r"interbanking", "Brubank": r"brubank", "Prex": r"\bprex\b", "Belo": r"billetera belo|\bbelo app\b",
    "Banco Nación": r"banco (de la )?nacion", "Banco Provincia": r"banco (de la )?provincia\b", "Banco Galicia": r"banco galicia",
    "Santander": r"santander", "BBVA": r"\bbbva\b", "Banco Macro": r"banco macro", "ICBC": r"\bicbc\b",
    "Banco Ciudad": r"banco ciudad", "Banco Masventas": r"masventas", "Sur Finanzas": r"sur finanzas",
    "Generación Zoe": r"generacion zoe", "Coelsa": r"coelsa", "Prisma": r"prisma medios", "Banco Industrial": r"\bbind\b|banco industrial", "HSBC": r"\bhsbc\b",
    "Banco Credicoop": r"credicoop", "Banco Patagonia": r"banco patagonia", "Banco Supervielle": r"supervielle",
    "RainbowEx": r"rainbow ?ex", "$LIBRA": r"\$libra|(causa|caso|comision|token) libra|cripto ?gate",
}

MARCAS = {}

# Nombres que identifican un caso por sí solos, sin importar cuánto tiempo pase entre notas
CASOS = {"RainbowEx", "$LIBRA", "Sur Finanzas", "Generación Zoe"}


@lru_cache(20000)
def _instituciones(texto):
    p = plano(texto)
    return tuple(sorted({k for k, r in INSTITUCIONES.items() if re.search(r, p)} | {k for k, r in MARCAS.items() if r.search(texto)}))


def reconocer(marcas):
    """Entidades del registro del BCRA, que se suman a INSTITUCIONES. Acá importan las mayúsculas."""
    MARCAS.clear()
    MARCAS.update({k: re.compile(r) for k, r in marcas.items()})
    _instituciones.cache_clear()


def instituciones(texto):
    return list(_instituciones(texto))


_GENERICO = set("""ministerio corte suprema justicia banco central republica argentina nacion buenos aires codigo penal
procesal federal fiscal fiscalia fiscales unidad procuraduria criminalidad economica camara tribunal juzgado policia
gendarmeria prefectura aduana estado general provincia ciudad santa cruz fe san luis juan mar plata bahia blanca lomas
zamora entre rios rio negro mercado pago cuenta dni direccion secretaria informacion financiera uif procelac ufeci
estados unidos la el los las un una por en con para segun tras como que investigan detuvieron condenaron procesaron
pagina caso diario lavado activos estafa hackeo billeteras virtuales fuerza agencia administracion comodoro py seguridad oral superior
jefe gobierno cordoba mendoza rosario tucuman salta jujuy misiones neuquen whatsapp instagram facebook google telegram
toyota hilux volkswagen ford lunes martes miercoles jueves viernes sabado domingo enero febrero marzo abril mayo junio
julio agosto septiembre octubre noviembre diciembre ley noticias infobae clarin nacional publico area litigio casos
sencillos investigacion investigaciones defensa consejo ampliar video fotos resistencia reconquista corrientes chaco roca milei javier karina kirchner cristina kicillof macri trump control aduanero complejos poder ejecutivo oficina departamento avanza crimen
organizado judicial judiciales concejo deliberante complejo penitenciario penitenciaria establecimiento boletin oficial trata personas home banking santiago
estero patronato procedimientos decomiso bienes granadero baigorria capitan bermudez venado tuerto santo tome marcos paz yrigoyen delitos economicos telematicos
narcocriminalidad libertad mercedes benz operacion caso causa casacion menores tren aragua""".split())
_CARGO = r"(juez[a]?|jueces|juezas|fiscal(es)?|auxiliar(es)?|defensor[a]?|camarista[s]?|secretari[oa]|magistrad[oa]s?|procurador[a]?|abogad[oa]s?|integrad[oa] por|ministr[oa]|comisari[oa]|titular|a cargo de|por rosario|vocal(es)?)"
_NOMBRE = re.compile(r"\b[A-ZÁÉÍÓÚÑ][a-záéíóúñü]{2,}(?:\s+(?:(?:de|del|la)\s+)?[A-ZÁÉÍÓÚÑ][a-záéíóúñü]{2,}){1,3}")


def nombres(titulo, texto):
    """Nombres propios de los involucrados (excluye funcionarios judiciales)."""
    en_titulo, en_texto = set(), set()
    for m in re.finditer(r"[A-ZÁÉÍÓÚÑ][\wáéíóúñü]{3,}", titulo):
        w = plano(m.group())
        previo = titulo[:m.start()].rstrip()
        if not previo or previo[-1] in ".:¿¡\"“|-" or w in _GENERICO:
            continue
        if re.search(_CARGO + r"\W+(\w+\W+){0,2}$", plano(titulo[:m.start()])):
            continue
        en_titulo.add(w)
    for m in _NOMBRE.finditer(texto[:6000]):
        ps = [w for w in plano(m.group()).split() if w not in ("de", "del", "la")]
        if any(w in _GENERICO for w in ps):
            continue
        if re.search(_CARGO + r"\W+(\w+\W+){0,3}$", plano(texto[max(0, m.start() - 60):m.start()])):
            continue
        en_texto.add(ps[0] + " " + ps[-1])
    return en_titulo, en_texto


_VACIAS = set("para por con sin una unos unas los las del que como tras desde hasta entre sobre este esta fue son mas sus ante contra".split())


# Vocabulario judicial y del tema: que dos títulos lo compartan no dice nada del caso
_COMUN = {w[:6] for w in """activos asociacion ilicita autorizada intermediacion financiera organizacion dedicada allanamientos
detenidos detenciones detuvieron investigacion investigan prision preventiva imputaron imputados imputacion lider liderar dictaron
cuatro cinco tres personas persona condenaron condena condenas procesaron procesan procesamientos lavado dinero estafa estafas
estafar inversiones inversion inversores transferencias millones pesos dolares virtual virtuales digital billetera billeteras
banco bancaria bancarias cuenta cuentas fraude causa juicio oral piden pidieron justicia fiscal juez presunta presunto presuntos
ilegal ilegales contra anos meses drogas narcotrafico narcocriminal trafico estupefacientes acusados acusado acusadas criminal
integrantes integrar vinculada vinculado vinculadas vinculados mercado pago cripto criptomonedas criptomoneda tarjetas nueva nuevas
nuevo nuevos formalizan ordenaron rosario resistencia corrientes cordoba mendoza santa buenos aires salta mar plata argentina
empresario empresa cueva cuevas denuncia operaba detenido hackeo ciberataque ataque hacker pedia vaciar ampliar ampliaron
sociedad sociedades jefe jefes domiciliaria banda operacion""".split()}


@lru_cache(20000)
def raices(titulo):
    return frozenset({w[:6] for w in re.findall(r"[a-z0-9]{3,}", plano(titulo)) if w not in _VACIAS})
