"use strict";
const $ = s => document.querySelector(s);
const TIPOS = {fraude: "Fraude y estafa", lavado: "Lavado de activos", hackeo: "Hackeo", intermediacion: "Intermediación no autorizada"};
const RESP = {oficial: "Fuente oficial", corroborada: "Corroborada", unica: "Una sola fuente"};
const PAIS = {AR: "Argentina"};
let ev = [], jud = null, mes = null, sel = null, modo = "dias", seg = [];

// Todo el texto externo entra como nodo de texto: nunca como HTML.
function h(t, a = {}, ...hijos) {
  const e = document.createElement(t);
  for (const [k, v] of Object.entries(a)) {
    if (k.startsWith("on")) e.addEventListener(k.slice(2), v);
    else if (v === true) e.setAttribute(k, "");
    else if (v !== false && v != null) e.setAttribute(k, v);
  }
  e.append(...hijos.flat().filter(x => x != null && x !== false));
  return e;
}
const enlace = (u, t) => /^https?:\/\//.test(u || "") ? h("a", {href: u, target: "_blank", rel: "noopener noreferrer"}, t) : h("span", {}, t);
const nf = (n, d = 0) => n.toLocaleString("es-AR", {maximumFractionDigits: d});
const corto = n => n >= 1e9 ? nf(n / 1e6) + " M" : n >= 1e6 ? nf(n / 1e6, 1) + " M" : nf(n);
const plata = (v, m) => ({ARS: "$ ", USD: "US$ ", EUR: "€ "})[m] + corto(v);
const usd = v => "US$ " + corto(v);
const fecha = f => new Date(f + "T12:00").toLocaleDateString("es-AR", {day: "numeric", month: "short", year: "numeric"});
const plano = s => (s || "").normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();
const plural = (n, a, b) => `${nf(n)} ${n === 1 ? a : b}`;

async function api(ruta, cuerpo) {
  const r = await fetch("/api/" + ruta, cuerpo && {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(cuerpo)});
  const j = await r.json();
  if (!r.ok) throw Error(j.error || "Falló el pedido");
  return j;
}

function filtrados(sinPeriodo = false) {
  const p = $("#f-periodo").value, v = $("#f-vinculo").value, t = $("#f-tipo").value, q = plano($("#f-texto").value), pais = $("#f-pais").value;
  const hoy = new Date(), d12 = new Date(hoy.getFullYear() - 1, hoy.getMonth(), hoy.getDate() + 1).toLocaleDateString("sv");
  return ev.filter(e => e.estado !== "descartado" && e.pais === pais && (!t || e.tipo === t)
    && (v === "todos" || e.vinculo === "psp" || (v === "fin" && e.vinculo === "financiero"))
    && (sinPeriodo || p === "todo" || (p === "12m" ? e.fecha >= d12 || e.seguimientos.some(s => s >= d12) : e.fecha.startsWith(p) || e.seguimientos.some(s => s.startsWith(p))))
    && (!q || plano(e.titulo + " " + e.resumen + " " + e.instituciones.join(" ")).includes(q)));
}

function resumen(l) {
  const suma = f => l.filter(f).reduce((s, e) => s + (e.monto_usd || 0), 0);
  const conf = suma(e => e.estado === "confirmado"), pend = suma(e => e.estado !== "confirmado"), tot = conf + pend, sob = suma(e => e.sobreseido);
  const con = l.filter(e => e.monto_usd), grande = con.reduce((a, e) => !a || e.monto_usd > a.monto_usd ? e : a, null);
  const tipos = Object.keys(TIPOS).map(t => [t, l.filter(e => e.tipo === t)]).filter(x => x[1].length)
    .map(([t, es]) => ({t, n: es.length, v: es.reduce((s, e) => s + (e.monto_usd || 0), 0)})).sort((a, b) => b.v - a.v);
  const max = Math.max(1, ...tipos.map(x => x.v));
  const parte = (v, c) => { const i = h("i", {class: c}); i.style.flex = v; return v ? i : null; };
  $("#resumen").replaceChildren(
    h("div", {}, h("h2", {}, "Monto vinculado a los casos · " + PAIS[$("#f-pais").value]), h("div", {class: "total"}, usd(tot)),
      h("p", {class: "suave"}, `${plural(l.length, "caso", "casos")} con actividad en el período; ${con.length} con monto informado`),
      tot ? h("div", {class: "partes", "aria-hidden": "true"}, parte(conf, ""), parte(pend, "pend")) : null,
      h("div", {class: "clave"}, h("span", {}, h("i"), "Confirmado por vos: " + usd(conf)), h("span", {}, h("i", {class: "pend"}), "Sin revisar: " + usd(pend))),
      sob ? h("p", {class: "suave"}, h("span", {class: "marca"}, "Con sobreseimiento"), ` ${usd(sob)} de este total`) : null,
      grande && tot && grande.monto_usd / tot > .4 ? h("p", {class: "suave"}, `Un solo caso explica el ${nf(100 * grande.monto_usd / tot)} % del total: `, h("a", {href: "#", onclick: x => { x.preventDefault(); abrir(grande.id); }}, grande.titulo)) : null),
    h("div", {}, h("h2", {}, "Por tipo de caso"),
      h("div", {class: "barras"}, tipos.flatMap(x => { const b = h("div", {class: "b", title: `${TIPOS[x.t]}: ${usd(x.v)} en ${plural(x.n, "caso", "casos")}`}); b.style.width = 100 * x.v / max + "%";
        return [h("span", {}, TIPOS[x.t]), h("div", {}, x.v ? b : null), h("span", {class: "n"}, (x.v ? usd(x.v) : "Sin monto") + " · " + plural(x.n, "caso", "casos"))]; })),
      h("p", {class: "suave"}, `Son los casos que detectó el portal${cobertura ? ", que recolecta desde el " + fecha(cobertura) : ""}: no son todos los que hubo.`),
      h("p", {class: "suave"}, "Cada caso suma una sola vez. No se suman multas, embargos ni dinero secuestrado. Los pesos se convierten al tipo de cambio oficial del BCRA del día de la primera noticia.")));
}

const iso = d => d.toLocaleDateString("sv");
const mas = (f, n) => { const d = new Date(f + "T12:00"); d.setDate(d.getDate() + n); return iso(d); };
const lunes = f => mas(f, -((new Date(f + "T12:00").getDay() + 6) % 7));
const finMes = m => { const [a, n] = m.split("-").map(Number); return iso(new Date(a, n, 0, 12)); };
// Semana ISO: la semana 1 es la que contiene el primer jueves del año.
function semana(lun) {
  const j = new Date(mas(lun, 3) + "T12:00"), e = new Date(j.getFullYear(), 0, 1, 12);
  return 1 + Math.floor(Math.round((j - e) / 864e5) / 7);
}
const entre = (f, r) => f >= r.desde && f <= r.hasta;
// El dinero se asigna a la fecha en que apareció el caso, así ningún monto se cuenta en dos meses.
function totales(l, r) {
  const nuevos = l.filter(e => entre(e.fecha, r));
  return {nuevos: nuevos.length, conMonto: nuevos.filter(e => e.monto_usd).length, usd: nuevos.reduce((s, e) => s + (e.monto_usd || 0), 0),
    novedades: l.reduce((s, e) => s + e.seguimientos.filter(f => entre(f, r)).length, 0)};
}
const elegido = r => !!sel && sel.desde === r.desde && sel.hasta === r.hasta;
const elegir = r => { sel = elegido(r) ? null : r; pintar(); };

function calendario(l) {
  const [a, m] = mes.split("-").map(Number), n = new Date(a, m, 0).getDate(), ini = (new Date(a, m - 1, 1).getDay() + 6) % 7;
  const nm = new Date(a, m - 1, 1).toLocaleDateString("es-AR", {month: "long", year: "numeric"}), nombre = nm[0].toUpperCase() + nm.slice(1);
  $("#mes").textContent = nombre;
  const r = {desde: mes + "-01", hasta: finMes(mes), rotulo: nombre}, t = totales(l, r), b = $("#mes-total");
  b.setAttribute("aria-pressed", String(elegido(r)));
  b.disabled = !t.nuevos && !t.novedades;
  b.onclick = () => elegir(r);
  const dato = (v, x) => h("span", {}, h("b", {}, nf(v)), " " + x);
  b.replaceChildren(h("span", {class: "mt-rot"}, "Total del mes"), h("span", {class: "mt-usd"}, usd(t.usd)),
    h("span", {class: "mt-datos"}, dato(t.nuevos, t.nuevos === 1 ? "caso nuevo" : "casos nuevos"), dato(t.conMonto, "con monto"), dato(t.novedades, t.novedades === 1 ? "novedad" : "novedades")));
  const sem = modo === "semanas";
  $("#calendario").hidden = $("#ley-dias").hidden = sem;
  $("#semanas").hidden = $("#ley-semanas").hidden = !sem;
  document.querySelectorAll("[data-modo]").forEach(x => x.setAttribute("aria-pressed", String(x.dataset.modo === modo)));
  if (sem) return semanas(l, r);
  const c = $("#calendario");
  c.replaceChildren(...["lun", "mar", "mié", "jue", "vie", "sáb", "dom"].map(d => h("div", {class: "d"}, d)), ...Array.from({length: ini}, () => h("span")));
  for (let i = 1; i <= n; i++) {
    const f = `${mes}-${String(i).padStart(2, "0")}`, d = {desde: f, hasta: f, rotulo: fecha(f)}, nu = l.filter(e => e.fecha === f).length, no = l.filter(e => e.seguimientos.includes(f)).length;
    c.append(h("button", {class: nu ? "hay" : "", disabled: !nu && !no, "aria-pressed": String(elegido(d)), "aria-label": `${fecha(f)}: ${plural(nu, "evento nuevo", "eventos nuevos")}, ${plural(no, "novedad", "novedades")}`,
      onclick: () => elegir(d)}, h("span", {}, i), h("span", {class: "cuentas"}, no ? h("span", {class: "nov"}, "+" + no) : null, nu ? h("b", {}, nu) : null)));
  }
}

function semanas(l, m) {
  const filas = [], dm = f => new Date(f + "T12:00").toLocaleDateString("es-AR", {day: "numeric", month: "short"});
  for (let f = lunes(m.desde); f <= m.hasta; f = mas(f, 7)) {
    const r = {desde: f, hasta: mas(f, 6), rotulo: `Semana ${semana(f)}`}, t = totales(l, r);
    filas.push(h("button", {class: t.nuevos ? "hay" : "", disabled: !t.nuevos && !t.novedades, "aria-pressed": String(elegido(r)), onclick: () => elegir(r)},
      h("span", {class: "s-num"}, h("b", {}, r.rotulo), h("small", {}, `${dm(r.desde)} al ${dm(r.hasta)}`)),
      h("span", {class: "s-cant"}, plural(t.nuevos, "caso nuevo", "casos nuevos"), h("small", {}, plural(t.novedades, "novedad", "novedades"))),
      h("span", {class: "s-usd"}, t.usd ? usd(t.usd) : h("small", {}, "Sin monto"))));
  }
  $("#semanas").replaceChildren(...filas);
}

function lista(periodo, todos) {
  const x = sel ? todos.filter(e => entre(e.fecha, sel) || e.seguimientos.some(f => entre(f, sel))) : periodo;
  $("#lista-titulo").textContent = sel ? `${sel.rotulo} · ${plural(x.length, "caso", "casos")}` : plural(x.length, "caso en el período", "casos en el período");
  $("#ver-todo").hidden = !sel;
  $("#lista").replaceChildren(...(x.length ? x.map(e => h("li", {}, h("button", {onclick: () => abrir(e.id)},
    h("span", {class: "tit"}, e.titulo, e.sobreseido ? h("span", {class: "marca"}, "Con sobreseimiento") : null,
      e.desmentida ? h("span", {class: "marca"}, rotuloDesmentida(e.desmentida)) : null,
      e.riesgo ? h("span", {class: "marca neutra"}, "Riesgo " + e.riesgo.toLowerCase()) : null,
      e.uif.some(u => u.nivel === "exacta" && u.directa) ? h("span", {class: "marca neutra"}, "Nombra a sancionada por UIF") : null,
      e.registros.some(u => u.tipo === "cnv" && u.nivel === "exacta" && u.directa) ? h("span", {class: "marca"}, "Nombra a alertada por CNV") : null),
    h("span", {class: "val"}, e.monto ? [plata(e.monto, e.moneda), e.moneda !== "USD" && e.monto_usd ? h("small", {}, usd(e.monto_usd)) : null] : h("small", {}, "Sin monto")),
    h("span", {class: "meta"}, `${fecha(e.fecha)} · ${TIPOS[e.tipo]} · ${RESP[e.respaldo]}`, e.fuentes > 1 ? ` · ${e.fuentes} notas` : "",
      e.estado === "confirmado" ? h("span", {class: "ok"}, " · ✓ Confirmado") : "", e.novedad ? h("span", {class: "av"}, " · ● Hay novedades") : "",
      sel && !entre(e.fecha, sel) ? " · novedad de un caso anterior" : "")))) : [h("li", {class: "suave"}, "No hay casos con estos filtros.")]));
}

// El resumen usa el período elegido; el calendario navega por todos los meses.
let clave = "";
function pintar() {
  const p = filtrados(), t = filtrados(true), k = JSON.stringify([sel, ...["pais", "periodo", "vinculo", "tipo", "texto"].map(i => $("#f-" + i).value)]);
  resumen(p); calendario(t); lista(p, t);
  anotarRuta();
  if (k !== clave) $("#lista").scrollTop = 0;
  clave = k;
  avisos();
  if (!$("#v-analisis").hidden) analizar();
}

const ir = (id, t) => h("a", {href: "#", onclick: x => { x.preventDefault(); abrir(id); }}, t);
const aLos = c => c.dias ? `${plural(c.dias, "día", "días")} después del hackeo` : "el mismo día del hackeo";
function avisos() {
  const l = seg.filter(k => k.activo).flatMap(k => k.casos.filter(c => c.directa && !c.visto).map(c => ({k, c})));
  $("#avisos").hidden = !l.length;
  $("#avisos").replaceChildren(...l.map(({k, c}) => h("div", {class: "aviso"}, h("div", {}, h("b", {}, `${c.entidad} aparece en una estafa ${aLos(c)}`),
    h("div", {}, "Estafa: ", ir(c.id, c.titulo)), h("div", {}, `Hackeo del ${fecha(k.fecha)}: `, ir(k.id, k.titulo)),
    h("small", {}, "Es una coincidencia de entidad y fechas, no una prueba de que un hecho causó el otro.")),
    h("button", {onclick: async () => { try { seg = await api("visto", {hackeo: k.id, estafa: c.id, entidad: c.entidad}); pintar(); } catch (e) { $("#estado").textContent = e.message; } }}, "Marcar como visto"))));
}
// Entidades del caso que la UIF sancionó: el dato y cuánto se puede confiar en la coincidencia
function sancionada(u, caso) {
  return h("div", {class: "sancion"}, h("div", {}, h("b", {}, u.entidad), h("span", {class: "suave"}, " · " + (u.nivel === "exacta" ? "coincide el nombre" : "coincidencia parcial, hay que verificarla") + (u.directa ? "" : " · mencionada en el texto, no en el título"))),
    caso ? h("div", {}, "En el caso: ", ir(caso.id, caso.titulo)) : h("div", {class: "suave"}, `Aparece como «${u.nombre}» en `, enlace(u.nota.url, u.nota.titulo)),
    h("div", {}, u.sanciones.length === 1 ? "Sanción: " : "Sanciones: ", u.sanciones.flatMap((s, i) => [i ? ", " : "", enlace(s.url, s.titulo), ` (${s.anio}${/nulidad/i.test(s.estado) ? ", " + s.estado.toLowerCase() : ""})`])));
}
const ACLARA = "La sanción es administrativa y por otro hecho. En este caso la entidad puede ser víctima, denunciante o solo el lugar de una cuenta.";
const ACLARA_REG = "Se compara por nombre y con las listas de hoy, no con las de la fecha del caso. La entidad puede ser víctima o solo el medio usado.";
function registro(u, e) {
  const cnv = u.tipo === "cnv";
  return h("div", {class: "sancion"}, h("div", {}, h("b", {}, u.entidad), ` · ${cnv ? "con alerta de la CNV" : "inscripta como PSP en el BCRA"}${u.nivel === "exacta" ? "" : " · coincidencia parcial, hay que verificarla"}`),
    h("div", {class: "suave"}, e ? [ir(e.id, e.titulo), u.directa ? "" : " · mención en el texto"] : [`Aparece como «${u.nombre}» en `, enlace(u.nota.url, u.nota.titulo)]),
    u.registros.slice(0, 4).map(r => h("div", {}, enlace(r.url, r.titulo), h("span", {class: "suave"}, cnv ? ` · ${r.lista}` : ` · ${r.sujeto} · ${r.lista}`))),
    u.registros.length > 4 ? h("div", {class: "suave"}, `y ${u.registros.length - 4} más`) : null);
}
const sinRegistro = l => `Sin coincidencia en el registro de PSP: ${l.join(", ")}. No prueba que operen sin permiso: pueden figurar con otra razón social o en el registro de cripto de la CNV, que el portal todavía no lee.`;
// Mismo bloque en la ficha del hackeo y en la vista Análisis
function plazo(k) {
  if (!k.entidades.length) return h("p", {class: "suave"}, "Sin seguimiento: ningún título nombra una entidad reconocida.");
  const b = h("i"); b.style.width = 100 * k.dia / 90 + "%";
  const dir = k.casos.filter(c => c.directa), paso = k.casos.filter(c => !c.directa);
  return h("div", {class: "plazo"}, h("div", {}, h("b", {}, k.entidades.join(", ")), k.activo ? ` · día ${k.dia} de 90, hasta el ${fecha(k.hasta)}` : ` · plazo cerrado el ${fecha(k.hasta)}`),
    h("div", {class: "medidor", "aria-hidden": "true"}, b),
    dir.length ? dir.map(c => h("div", {}, h("span", {class: "marca"}, "Estafa posterior"), " ", ir(c.id, c.titulo), h("span", {class: "suave"}, ` · ${c.entidad}, ${aLos(c)}`))) : h("div", {class: "suave"}, k.activo ? "Sin estafas posteriores hasta hoy." : "No aparecieron estafas en el plazo."),
    paso.map(c => h("div", {class: "suave"}, c.previa ? "Fallo o juicio por una estafa anterior: " : "Mención de paso en ", ir(c.id, c.titulo), ` · ${c.entidad}, ${aLos(c)}`)));
}

async function abrir(id) {
  try { ficha(await api("eventos/" + id)); if (!$("#ficha").open) $("#ficha").showModal(); $("#ficha").scrollTop = 0; anotarRuta(); } catch (e) { $("#estado").textContent = e.message; }
}
async function cambiar(id, b) {
  try { ficha(await api("eventos/" + id, b)); [ev, seg] = await Promise.all([api("eventos"), api("seguimiento")]); pintar(); }
  catch (e) { $("#ficha-cuerpo").prepend(h("p", {class: "error", role: "alert"}, e.message)); }
}

function ficha(e) {
  $("#ficha").dataset.caso = e.id;
  const mo = h("input", {type: "text", inputmode: "decimal", placeholder: "Ej.: 95.897.886", "aria-label": "Monto"}),
    mm = h("select", {"aria-label": "Moneda"}, ["ARS", "USD", "EUR"].map(x => h("option", {}, x))), nota = h("textarea", {"aria-label": "Notas propias"});
  nota.value = e.nota || ""; mm.value = e.moneda || "ARS"; if (e.monto) mo.value = nf(e.monto, 2);
  const cerca = ev.filter(o => o.id !== e.id && o.estado !== "descartado").sort((a, b) => Math.abs(new Date(a.fecha) - new Date(e.fecha)) - Math.abs(new Date(b.fecha) - new Date(e.fecha)));
  const con = h("select", {"aria-label": "Evento a unir"}, h("option", {value: ""}, "Elegí el evento repetido…"), cerca.map(o => h("option", {value: o.id}, `${fecha(o.fecha)} · ${o.titulo.slice(0, 70)}`)));
  const origen = {manual: "Fijado por vos", auto: "Tomado del título o la bajada", "auto-texto": "Tomado del cuerpo de la nota: conviene revisarlo"}[e.monto_origen];
  $("#ficha-cuerpo").replaceChildren(...[
    h("div", {class: "f-cab"}, h("h2", {id: "ficha-titulo"}, e.titulo), h("button", {onclick: () => $("#ficha").close(), "aria-label": "Cerrar"}, "✕")),
    h("p", {class: "suave"}, `${fecha(e.fecha)} · ${TIPOS[e.tipo]} · ${RESP[e.respaldo]}${e.respaldo === "corroborada" ? ` por ${e.medios} medios` : ""}`),
    e.sobreseido ? h("p", {class: "aviso-s"}, h("span", {class: "marca"}, "Con sobreseimiento"), ` Informado el ${fecha(e.sobreseido.fecha)} por ${e.sobreseido.medio}: `, enlace(e.sobreseido.url, e.sobreseido.titulo), ". Puede alcanzar solo a algunos imputados. El monto sigue sumando en el total.") : null,
    h("div", {class: "botones"}, h("button", {class: "primario", onclick: () => abrirExpediente(e.id)}, "Abrir expediente"),
      h("button", {onclick: x => copiarEnlace(x.target, "caso=" + e.id)}, "Copiar enlace")),
    e.desmentida ? h("p", {class: "aviso-s"}, h("span", {class: "marca"}, rotuloDesmentida(e.desmentida)), textoDesmentida(e.desmentida)) : null,
    h("p", {}, e.resumen || ""),
    h("div", {class: "monto"}, e.monto ? plata(e.monto, e.moneda) : "Sin monto informado"),
    e.monto ? h("p", {class: "suave"}, e.moneda !== "USD" ? (e.monto_usd ? `${usd(e.monto_usd)} al dólar oficial de $ ${nf(e.cotizacion || 0, 2)} · ` : "Sin cotización para convertir · ") : "", origen) : null,
    e.frase ? h("p", {class: "cita"}, "«" + e.frase + "»") : null,
    h("div", {class: "botones"},
      e.estado !== "confirmado" ? h("button", {class: "primario", onclick: () => cambiar(e.id, {accion: "estado", valor: "confirmado"})}, "Confirmar caso y monto") : h("button", {onclick: () => cambiar(e.id, {accion: "estado", valor: "pendiente"})}, "Quitar confirmación"),
      e.novedad ? h("button", {onclick: () => cambiar(e.id, {accion: "estado", valor: "confirmado"})}, "Marcar novedades como vistas") : null,
      e.estado !== "descartado" ? h("button", {onclick: () => cambiar(e.id, {accion: "estado", valor: "descartado"})}, "Descartar") : h("button", {onclick: () => cambiar(e.id, {accion: "estado", valor: "pendiente"})}, "Recuperar")),
    h("h3", {}, "Corregir monto"),
    h("form", {class: "editor", onsubmit: x => { x.preventDefault(); const s = mo.value.trim(), v = s ? Number(s.replace(/\./g, "").replace(",", ".")) : null;
      if (v !== null && !Number.isFinite(v)) { mo.setCustomValidity("Escribí solo números, por ejemplo 95.897.886"); mo.reportValidity(); return; } cambiar(e.id, {accion: "monto", monto: v, moneda: mm.value}); }, oninput: () => mo.setCustomValidity("")},
      mo, mm, h("button", {}, "Guardar"), e.monto_origen === "manual" ? h("button", {type: "button", onclick: () => cambiar(e.id, {accion: "monto", automatico: true})}, "Volver al automático") : null),
    e.montos.length ? [h("h3", {}, "Todas las cifras encontradas"), e.montos.map(m => h("div", {class: "item"}, h("div", {}, h("b", {}, plata(m.valor, m.moneda)), ` · ${m.rol} · ${m.medio}`, h("div", {class: "suave"}, m.frase)),
      h("button", {onclick: () => cambiar(e.id, {accion: "monto", monto: m.valor, moneda: m.moneda, frase: m.frase})}, "Usar esta")))] : null,
    h("h3", {}, "Cronología y fuentes"), e.documentos.map(d => h("div", {class: "item"}, h("div", {}, enlace(d.url, d.titulo), h("div", {class: "suave"}, `${fecha(d.fecha)} · ${d.medio}${d.oficial ? " · oficial" : ""}`)),
      e.documentos.length > 1 ? h("button", {onclick: () => cambiar(e.id, {accion: "separar", documento: d.id})}, "Separar") : null)),
    e.relacionados.length ? [h("h3", {}, "Otros casos con la misma entidad"), h("p", {class: "suave"}, "Coincidencia de entidad, no prueba de vínculo."), e.relacionados.map(r => h("div", {class: "item"}, h("div", {}, h("a", {href: "#", onclick: x => { x.preventDefault(); abrir(r.id); }}, r.titulo), h("div", {class: "suave"}, `${fecha(r.fecha)} · ${TIPOS[r.tipo]} · ${r.comparten.join(", ")}`))))] : null,
    e.uif.length ? [h("h3", {}, "Entidades sancionadas por la UIF"), h("p", {class: "suave"}, ACLARA), e.uif.map(u => sancionada(u))] : null,
    e.registros.length || e.sin_registro.length ? [h("h3", {}, "Registro de PSP y alertas de la CNV"), h("p", {class: "suave"}, ACLARA_REG), e.registros.map(u => registro(u)), e.sin_registro.length ? h("p", {class: "suave"}, sinRegistro(e.sin_registro)) : null] : null,
    seg.filter(k => k.id === e.id).map(k => [h("h3", {}, "Estafas en los 90 días posteriores"), plazo(k)]),
    seg.flatMap(k => k.casos.filter(c => c.id === e.id).map(c => [h("h3", {}, "Hackeo previo de la misma entidad"), h("p", {}, `${c.entidad}${c.directa ? "" : c.previa ? " (fallo o juicio por una estafa anterior)" : " (mención de paso)"}, ${aLos(c)}: `, ir(k.id, k.titulo)), h("p", {class: "suave"}, "Coincidencia de entidad y fechas, no prueba de vínculo.")])),
    h("h3", {}, "Unir con otro evento"), h("div", {class: "editor"}, con, h("button", {onclick: () => con.value && cambiar(e.id, {accion: "unir", con: Number(con.value)})}, "Unir")),
    h("h3", {}, "Notas propias"), nota, h("div", {class: "botones"}, h("button", {onclick: () => cambiar(e.id, {accion: "nota", valor: nota.value})}, "Guardar nota"))].flat(4).filter(Boolean));
}

const enCasos = id => ev.filter(e => e.estado !== "descartado" && (e.uif.some(u => u.sanciones.some(s => s.id === id)) || e.registros.some(u => u.registros.some(s => s.id === id))));
function judicial() {
  const f = $("#j-fuente").value, s = $("#j-fin").value, q = plano($("#j-texto").value);
  const l = jud.filter(d => (!f || d.fuente === f) && (!s || (s === "casos" ? enCasos(d.id).length : d.financiero)) && (!q || plano([d.titulo, d.sujeto, d.sector, d.extracto, d.anio].join(" ")).includes(q)));
  $("#j-cuenta").textContent = plural(l.length, "documento", "documentos") + (l.length > 300 ? " (se muestran 300)" : "");
  $("#j-filas").replaceChildren(...l.slice(0, 300).map(d => h("tr", {}, h("td", {}, d.anio || "s/f"), h("td", {}, enlace(d.url, d.titulo), h("div", {class: "suave"}, d.fuente)), h("td", {}, d.sujeto || d.extracto, d.fuente.startsWith("BCRA") && d.extracto && d.extracto !== d.sujeto ? h("div", {class: "suave"}, d.extracto) : null, enCasos(d.id).map(e => h("div", {class: "suave"}, "Nombrada en: ", ir(e.id, e.titulo)))), h("td", {}, d.sector), h("td", {}, d.estado))));
}

async function fuentes() {
  const f = await api("fuentes"), u = f.ultima;
  $("#f-ultima").replaceChildren(u ? h("div", {}, h("p", {class: "suave"}, `${new Date(u.fin).toLocaleString("es-AR")} · ${plural(u.nuevos, "evento nuevo", "eventos nuevos")} · ${plural(u.novedades, "novedad", "novedades")} de casos existentes`),
    h("div", {class: "tabla"}, h("table", {}, h("tbody", {}, Object.entries(u.fuentes).map(([k, v]) => h("tr", {}, h("td", {}, k), h("td", {class: /ERROR|fallas/.test(v) ? "error" : ""}, v))))))) : "Todavía no se hizo ninguna.");
  $("#f-desc").replaceChildren(...f.descartados.map(d => h("tr", {}, h("td", {}, d.fecha ? fecha(d.fecha) : ""), h("td", {}, enlace(d.url, d.titulo || d.url)), h("td", {}, d.motivo))));
}

async function vigilar() {
  const f = await api("fuentes"), a = f.estado.activo;
  $("#actualizar").disabled = a;
  $("#estado").textContent = a ? f.estado.paso + "…" : f.ultima ? "Actualizado " + new Date(f.ultima.fin).toLocaleString("es-AR", {dateStyle: "short", timeStyle: "short"}) : "";
  if (!a && vigilar.antes) jud = null;
  if (a) setTimeout(() => vigilar().then(() => {}), 2000); else if (vigilar.antes) await cargar();
  vigilar.antes = a;
}

async function cargar() {
  let f;
  [ev, seg, f] = await Promise.all([api("eventos"), api("seguimiento"), api("fuentes")]);
  cobertura = f.desde || cobertura;
  const anios = [...new Set(ev.flatMap(e => [e.fecha, ...e.seguimientos]).map(f => f.slice(0, 4)))].sort().reverse(), p = $("#f-periodo"), v = p.value;
  p.replaceChildren(h("option", {value: "12m"}, "Últimos 12 meses"), ...anios.map(a => h("option", {}, a)), h("option", {value: "todo"}, "Todo"));
  p.value = v || "12m";
  const ps = [...new Set(["AR", ...ev.map(e => e.pais)])];
  $("#f-pais").replaceChildren(...ps.map(x => h("option", {value: x}, PAIS[x] || x)));
  mes = mes || new Date().toLocaleDateString("sv").slice(0, 7);
  pintar();
}

const mover = n => { const [a, m] = mes.split("-").map(Number); mes = new Date(a, m - 1 + n, 1).toLocaleDateString("sv").slice(0, 7); sel = null; pintar(); };
$("#mes-ant").onclick = () => mover(-1); $("#mes-sig").onclick = () => mover(1);
$("#ver-todo").onclick = () => { sel = null; pintar(); };
document.querySelectorAll("[data-modo]").forEach(b => b.onclick = () => { modo = b.dataset.modo; sel = null; pintar(); });
$("#f-tipo").append(...Object.entries(TIPOS).map(([k, v]) => h("option", {value: k}, v)));
for (const i of ["pais", "periodo", "vinculo", "tipo", "texto"]) $("#f-" + i).addEventListener("input", () => { sel = null; if (/^20/.test($("#f-periodo").value) && !mes.startsWith($("#f-periodo").value)) mes = $("#f-periodo").value + "-12"; pintar(); });
for (const i of ["fuente", "fin", "texto"]) $("#j-" + i).addEventListener("input", judicial);
$("#actualizar").onclick = async () => { $("#actualizar").disabled = true; await api("recolectar", {}); vigilar.antes = true; setTimeout(vigilar, 400); };
$("#ficha").addEventListener("click", x => { if (x.target === $("#ficha")) $("#ficha").close(); });
$("#alta").onsubmit = async x => {
  x.preventDefault(); $("#alta-res").textContent = "Leyendo la nota…";
  try { const r = await api("agregar", {url: $("#alta-url").value}); await cargar();
    $("#alta-res").textContent = {nuevo: "Se creó un evento nuevo.", novedad: "Se sumó como novedad a un caso que ya existía.", repetida: "Esa nota ya estaba cargada."}[r.estado] || "No se agregó: " + r.motivo; if (r.evento) abrir(r.evento); }
  catch (e) { $("#alta-res").textContent = e.message; }
};
document.querySelectorAll("nav button").forEach(b => b.onclick = async () => {
  document.querySelectorAll("nav button").forEach(o => { o.setAttribute("aria-selected", String(o === b)); $("#v-" + o.dataset.vista).hidden = o !== b; });
  $("#filtros-casos").hidden = !["eventos", "analisis"].includes(b.dataset.vista);
  if (b.dataset.vista === "analisis") analizar();
  if (b.dataset.vista === "judicial") { jud = jud || await api("judicial"); judicial(); }
  if (b.dataset.vista === "fuentes") fuentes();
  if (b.dataset.vista === "expediente") expediente();
  anotarRuta();
});
