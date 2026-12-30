"use strict";
// Vista Análisis. Usa los mismos filtros y funciones que portal.js.
const ORDEN = ["fraude", "lavado", "hackeo", "intermediacion"];   // orden y color fijos por tipo
const GRANDE = 1e7;
let cobertura = null;

function v(t, a = {}, ...hijos) {
  const e = document.createElementNS("http://www.w3.org/2000/svg", t);
  for (const [k, x] of Object.entries(a)) k.startsWith("on") ? e.addEventListener(k.slice(2), x) : x != null && e.setAttribute(k, x);
  e.append(...hijos.flat().filter(x => x != null));
  return e;
}
const globo = $("#globo");
function conGlobo(nodo, lineas) {
  const ver = x => {
    globo.replaceChildren(...lineas.map((l, i) => h(i ? "div" : "b", {}, l)));
    globo.hidden = false;
    const r = nodo.getBoundingClientRect(), px = x.clientX || r.left + r.width / 2, py = x.clientY || r.top;
    globo.style.left = Math.max(8, Math.min(innerWidth - globo.offsetWidth - 8, px + 14)) + "px";
    globo.style.top = Math.max(8, Math.min(innerHeight - globo.offsetHeight - 8, py - globo.offsetHeight - 10)) + "px";
  };
  nodo.addEventListener("pointermove", ver); nodo.addEventListener("focus", ver);
  nodo.addEventListener("pointerleave", () => globo.hidden = true); nodo.addEventListener("blur", () => globo.hidden = true);
  return nodo;
}

// ---------- tramos de tiempo ----------
const TRAMO = {
  semana: f => lunes(f), mes: f => f.slice(0, 7), anio: f => f.slice(0, 4),
  trimestre: f => f.slice(0, 4) + "-T" + Math.ceil(+f.slice(5, 7) / 3),
};
function rotulo(k, g, largo) {
  if (g === "anio") return k;
  if (g === "trimestre") return (largo ? "Trimestre " : "T") + k.slice(6) + " " + (largo ? k.slice(0, 4) : k.slice(2, 4));
  if (g === "semana") return largo ? `Semana ${semana(k)}, desde el ${fecha(k)}` : new Date(k + "T12:00").toLocaleDateString("es-AR", {day: "numeric", month: "short"});
  const d = new Date(k + "-01T12:00");
  return largo ? d.toLocaleDateString("es-AR", {month: "long", year: "numeric"}) : d.toLocaleDateString("es-AR", {month: "short"}) + (d.getMonth() ? "" : " " + k.slice(2, 4));
}
function rango(l) {
  const p = $("#f-periodo").value, hoy = iso(new Date());
  if (p === "12m") { const d = new Date(); return {desde: iso(new Date(d.getFullYear(), d.getMonth() - 11, 1, 12)), hasta: hoy}; }
  if (p === "todo") return {desde: l.reduce((m, e) => e.fecha < m ? e.fecha : m, hoy), hasta: hoy};
  return {desde: p + "-01-01", hasta: p + "-12-31" < hoy ? p + "-12-31" : hoy};
}
function tramos(r, g) {
  const s = new Set();
  for (let f = r.desde; f < r.hasta; f = mas(f, 7)) s.add(TRAMO[g](f));
  return [...s.add(TRAMO[g](r.hasta))];
}

// ---------- piezas de gráfico ----------
function tope(max) {
  if (max <= 4) return {max: Math.max(1, Math.ceil(max)), paso: 1};
  const b = 10 ** Math.floor(Math.log10(max / 4)), paso = [1, 2, 2.5, 5, 10].map(x => x * b).find(x => x * 4 >= max && (max > 20 || Number.isInteger(x)));
  return {max: Math.ceil(max / paso) * paso, paso};
}
const barra = (x, y, w, a, punta) => {   // solo la punta del dato va redondeada
  const r = punta ? Math.min(4, a, w / 2) : 0;
  return `M${x},${y + a}V${y + r}Q${x},${y} ${x + r},${y}H${x + w - r}Q${x + w},${y} ${x + w},${y + r}V${y + a}Z`;
};
function marco(ancho, ks, g, max, fmt, alto = 210) {
  const iz = 80, de = 8, ar = 10, ab = 26, t = tope(max), W = ancho - iz - de, H = alto - ar - ab, paso = W / ks.length;
  const y = n => ar + H - H * n / t.max, s = v("svg", {width: ancho, height: alto, role: "img"});
  for (let n = 0; n <= t.max + 1e-9; n += t.paso) s.append(v("line", {x1: iz, x2: ancho - de, y1: y(n), y2: y(n), class: n ? "grilla" : "base"}), v("text", {x: iz - 8, y: y(n) + 4, class: "eje", "text-anchor": "end"}, fmt(n)));
  const cada = Math.ceil(ks.length * 46 / W);
  ks.forEach((k, i) => { if ((ks.length - 1 - i) % cada === 0) s.append(v("text", {x: iz + paso * (i + .5), y: alto - 8, class: "eje", "text-anchor": "middle"}, rotulo(k, g))); });
  return {s, y, iz, paso, ar, H, base: ar + H, b: Math.min(24, paso * .7)};
}
/** filas: [{k, partes:[{clase, n}], globo:[...]}] */
function columnas(ancho, g, filas, fmt, desc) {
  const m = marco(ancho, filas.map(f => f.k), g, Math.max(...filas.map(f => f.partes.reduce((s, p) => s + p.n, 0))), fmt);
  m.s.setAttribute("aria-label", desc);
  filas.forEach((f, i) => {
    const x = m.iz + m.paso * (i + .5) - m.b / 2, ps = f.partes.filter(p => p.n), grupo = v("g", {class: "col", tabindex: 0, role: "img", "aria-label": f.globo.join(". ")});
    let ac = 0;
    ps.forEach((p, j) => {
      const y1 = m.y(ac), y0 = m.y(ac += p.n), sep = j ? 2 : 0;
      grupo.append(v("path", {d: barra(x, y0, m.b, Math.max(1.5, y1 - y0 - sep), j === ps.length - 1), class: p.clase}));
    });
    grupo.append(v("rect", {x: m.iz + m.paso * i, y: m.ar, width: m.paso, height: m.H, class: "zona"}));
    m.s.append(conGlobo(grupo, f.globo));
  });
  return m.s;
}
function linea(ancho, g, filas, fmt, desc) {
  const m = marco(ancho, filas.map(f => f.k), g, Math.max(...filas.map(f => f.n)), fmt);
  m.s.setAttribute("aria-label", desc);
  const px = i => m.iz + m.paso * (i + .5), d = filas.map((f, i) => (i ? "L" : "M") + px(i) + "," + m.y(f.n)).join("");
  m.s.append(v("path", {d: d + `V${m.base}H${px(0)}Z`, class: "area"}), v("path", {d, class: "linea"}));
  filas.forEach((f, i) => m.s.append(conGlobo(v("g", {class: "col", tabindex: 0, role: "img", "aria-label": f.globo.join(". ")},
    v("line", {x1: px(i), x2: px(i), y1: m.ar, y2: m.base, class: "cruz"}), v("circle", {cx: px(i), cy: m.y(f.n), r: 4, class: i === filas.length - 1 ? "pt fin" : "pt"}),
    v("rect", {x: m.iz + m.paso * i, y: m.ar, width: m.paso, height: m.H, class: "zona"})), f.globo)));
  return m.s;
}
/** filas: [{t, n, der, globo, clic}] */
function horizontales(filas, clase = "") {
  const max = Math.max(1, ...filas.map(f => f.n));
  return h("div", {class: "hs " + clase}, filas.map(f => {
    const b = h("i"); b.style.width = 100 * f.n / max + "%"; if (!f.n) b.style.visibility = "hidden";
    const dentro = [h("span", {class: "hs-t"}, f.t), h("span", {class: "hs-b"}, b), h("span", {class: "hs-n"}, f.der)];
    return conGlobo(f.clic ? h("button", {onclick: f.clic}, dentro) : h("div", {}, dentro), f.globo);
  }));
}
function datos(cab, filas) {
  return h("details", {}, h("summary", {}, "Ver datos"), h("div", {class: "tabla"}, h("table", {}, h("thead", {}, h("tr", {}, cab.map(c => h("th", {}, c)))), h("tbody", {}, filas.map(f => h("tr", {}, f.map(c => h("td", {}, String(c)))))))));
}
const panel = (titulo, sub, cuerpo, clase = "") => h("article", {class: "panel " + clase}, h("h3", {}, titulo), sub ? h("p", {class: "suave"}, sub) : null, cuerpo);
const suma = l => l.reduce((s, e) => s + (e.monto_usd || 0), 0);
const casos = n => plural(n, "caso", "casos");

function porGrupo(l, f, tope = 10) {
  const m = new Map();
  for (const e of l) for (const k of f(e)) m.set(k, [...(m.get(k) || []), e]);
  return [...m].map(([t, es]) => ({t, es})).sort((a, b) => b.es.length - a.es.length || suma(b.es) - suma(a.es)).slice(0, tope)
    .map(({t, es}) => ({t, n: es.length, der: `${nf(es.length)} · ${suma(es) ? usd(suma(es)) : "sin monto"}`, globo: [t, casos(es.length), suma(es) ? usd(suma(es)) : "Sin monto informado"]}));
}

// ---------- cronología de causas ----------
function carriles(ancho, l, r) {
  const fs = l.filter(e => new Set(e.notas.map(n => n.fecha)).size > 1).sort((a, b) => b.notas.length - a.notas.length || (b.ultima > a.ultima ? 1 : -1)).slice(0, 10);
  if (!fs.length) return h("p", {class: "suave"}, "Ningún caso tiene novedades en fechas distintas con estos filtros.");
  const t0 = fs.reduce((m, e) => e.fecha < m ? e.fecha : m, r.hasta), ms = f => new Date(f + "T12:00").getTime(), a = ms(t0), z = Math.max(ms(iso(new Date())), a + 864e5);
  const iz = Math.min(330, ancho * .38), W = ancho - iz - 90, alto = fs.length * 34 + 30, x = f => iz + 8 + (W - 16) * (ms(f) - a) / (z - a);
  const s = v("svg", {width: ancho, height: alto, role: "img", "aria-label": "Cronología de las causas con más novedades"});
  for (let y = +t0.slice(0, 4); y <= new Date().getFullYear(); y++) { const f = y + "-01-01"; if (f >= t0) s.append(v("line", {x1: x(f), x2: x(f), y1: 4, y2: alto - 24, class: "grilla"}), v("text", {x: x(f), y: alto - 8, class: "eje", "text-anchor": "middle"}, y)); }
  fs.forEach((e, i) => {
    const y = i * 34 + 20, max = Math.floor(iz / 6.9), dias = Math.round((ms(e.ultima) - ms(e.fecha)) / 864e5);
    s.append(v("g", {class: "carril", tabindex: 0, role: "button", "aria-label": e.titulo, onclick: () => abrir(e.id), onkeydown: k => { if (k.key === "Enter") abrir(e.id); }},
      v("rect", {x: 0, y: y - 16, width: ancho, height: 32, class: "zona"}), v("text", {x: 0, y: y + 4, class: "c-tit"}, e.titulo.length > max ? e.titulo.slice(0, max - 1) + "…" : e.titulo),
      v("line", {x1: x(e.fecha), x2: x(e.ultima), y1: y, y2: y, class: "tramo"}),
      e.notas.map(n => conGlobo(v("circle", {cx: x(n.fecha), cy: y, r: 5, class: "nota"}), [fecha(n.fecha), n.titulo, n.medio])),
      v("text", {x: ancho, y: y + 4, class: "eje", "text-anchor": "end"}, dias > 60 ? plural(Math.round(dias / 30.4), "mes", "meses") : plural(dias, "día", "días"))));
  });
  return s;
}

function analizar() {
  const zona = $("#a-graficos"), g = $("#a-grupo").value, ocultar = $("#a-grandes").checked, hoy = iso(new Date());
  const antes = filtrados(), fuera = antes.filter(e => e.monto_usd > GRANDE), l = ocultar ? antes.filter(e => !(e.monto_usd > GRANDE)) : antes;
  const r = rango(l), ks = tramos(r, g), nuevos = l.filter(e => entre(e.fecha, r)), actual = TRAMO[g](hoy);
  const ancho = Math.max(320, zona.clientWidth - 42), medio = innerWidth > 1000 ? Math.floor((zona.clientWidth - 20) / 2) - 42 : ancho;
  const largo = k => rotulo(k, g, true).replace(/^./, c => c.toUpperCase()) + (k === actual ? " (en curso)" : "");
  const filas = ks.map(k => { const es = nuevos.filter(e => TRAMO[g](e.fecha) === k); return {k, es, usd: suma(es), nov: l.reduce((s, e) => s + e.seguimientos.filter(f => entre(f, r) && TRAMO[g](f) === k).length, 0)}; });
  const con = l.filter(e => e.monto_usd).sort((a, b) => b.monto_usd - a.monto_usd), total = suma(l);

  // lecturas
  const L = [], n = con.length, mediana = n ? (con[Math.floor((n - 1) / 2)].monto_usd + con[Math.floor(n / 2)].monto_usd) / 2 : 0;
  if (n >= 3) {
    L.push([usd(mediana), "es el monto del caso típico (mediana)", `El promedio es ${usd(total / n)}: lo inflan pocos casos muy grandes.`]);
    L.push([nf(100 * suma(con.slice(0, 3)) / total) + " %", "del dinero está en 3 casos", `Sobre ${n} casos con monto informado.`]);
  }
  const prev = filas.slice(-7, -1), ult = filas.at(-1), nombreG = {semana: "semanas", mes: "meses", trimestre: "trimestres", anio: "años"}[g];
  if (prev.length >= 2) L.push([nf(ult.es.length), `casos nuevos en ${rotulo(ult.k, g, true).toLowerCase()}${ult.k === actual ? ", en curso" : ""}`, `Promedio de los ${prev.length} ${nombreG} anteriores: ${nf(prev.reduce((s, f) => s + f.es.length, 0) / prev.length, 1)}.`]);
  const cond = l.filter(e => e.etapa === "Condena").length, conE = l.filter(e => e.etapa).length;
  if (conE) L.push([`${cond} de ${conE}`, "casos llegaron a una condena", "Penal o civil, según lo que informan las notas."]);
  $("#a-lecturas").replaceChildren(...L.map(([a, b, c]) => h("div", {}, h("strong", {}, a), h("span", {}, b), h("small", {}, c))));

  if (!l.length) return zona.replaceChildren(h("p", {class: "suave"}, "No hay casos con estos filtros."));
  const P = [];
  P.push(h("p", {class: "cobertura"}, h("b", {}, "Cómo leer las tendencias. "), `El portal empezó a recolectar el ${cobertura ? fecha(cobertura) : "primer día de uso"}. Lo anterior viene de búsquedas hacia atrás y está incompleto, así que una suba puede reflejar más cobertura y no más delito.`,
    ocultar && fuera.length ? ` ${fuera.length === 1 ? "Queda oculto" : "Quedan ocultos"} ${casos(fuera.length)} por ${usd(suma(fuera))}.` : ""));

  // dinero en el tiempo
  const acum = $("#a-dinero").value === "acumulado"; let ac = 0;
  const viejos = l.length - nuevos.length, notaV = viejos ? ` ${viejos === 1 ? "Queda afuera 1 caso que empezó" : `Quedan afuera ${viejos} casos que empezaron`} antes del período y tuvo novedades en él.`.replace("casos que empezaron antes del período y tuvo", "casos que empezaron antes del período y tuvieron") : "";
  const principal = f => { const m = f.es.filter(e => e.monto_usd).sort((a, b) => b.monto_usd - a.monto_usd)[0]; return m ? "Mayor: " + m.titulo.slice(0, 90) : null; };
  const cuerpoD = acum ? linea(ancho, g, filas.map(f => ({k: f.k, n: ac += f.usd, globo: [largo(f.k), "Acumulado: " + usd(ac), "Suma en el tramo: " + usd(f.usd)]})), n => n ? usd(n) : "0", "Dinero acumulado")
    : columnas(ancho, g, filas.map(f => ({k: f.k, partes: [{clase: "s1", n: f.usd}], globo: [largo(f.k), usd(f.usd), casos(f.es.length), principal(f)].filter(Boolean)})), n => n ? usd(n) : "0", "Dinero por fecha");
  P.push(panel(acum ? "Dinero acumulado" : "Dinero vinculado a casos nuevos", "En dólares, por fecha de la primera noticia." + notaV, [cuerpoD, datos(["Fecha", "Monto", "Casos nuevos"], filas.map(f => [largo(f.k), usd(f.usd), f.es.length]))], "ancho"));

  // casos por tipo
  const tipos = ORDEN.filter(t => nuevos.some(e => e.tipo === t)), cuenta = (f, t) => f.es.filter(e => e.tipo === t).length;
  P.push(panel("Casos nuevos por tipo", "Por fecha de la primera noticia.", [
    h("div", {class: "claves"}, tipos.map(t => h("span", {}, h("i", {class: "k" + (ORDEN.indexOf(t) + 1)}), TIPOS[t]))),
    columnas(medio, g, filas.map(f => ({k: f.k, partes: ORDEN.map((t, i) => ({clase: "s" + (i + 1), n: cuenta(f, t)})), globo: [largo(f.k), casos(f.es.length), ...tipos.filter(t => cuenta(f, t)).map(t => `${TIPOS[t]}: ${cuenta(f, t)}`)]})), nf, "Casos nuevos por tipo"),
    datos(["Fecha", ...tipos.map(t => TIPOS[t])], filas.map(f => [largo(f.k), ...tipos.map(t => cuenta(f, t))]))]));
  P.push(panel("Movimiento de causas abiertas", "Días con novedades de casos que ya estaban registrados.", [
    columnas(medio, g, filas.map(f => ({k: f.k, partes: [{clase: "s1", n: f.nov}], globo: [largo(f.k), plural(f.nov, "novedad", "novedades")]})), nf, "Novedades por fecha"),
    datos(["Fecha", "Novedades"], filas.map(f => [largo(f.k), f.nov]))]));

  P.push(panel("Cronología de las causas con más novedades", "Cada punto es una nota; a la derecha, el tiempo entre la primera y la última. Hacé clic para abrir el caso.", carriles(ancho, l, r), "ancho"));

  P.push(panel("Del hackeo a la estafa", "Cada entidad hackeada se sigue durante 90 días para ver si aparece en estafas nuevas. No depende de los filtros de arriba. Una coincidencia no prueba que un hecho causó el otro.",
    seg.length ? h("div", {class: "seg"}, seg.map(k => h("div", {}, h("div", {}, ir(k.id, k.titulo), h("span", {class: "suave"}, " · " + fecha(k.fecha))), plazo(k)))) : h("p", {class: "suave"}, "Todavía no hay hackeos registrados."), "ancho"));

  const cruces = l.flatMap(e => e.uif.map(u => ({e, u})));
  P.push(panel("Entidades de los casos sancionadas por la UIF", ACLARA + " Solo se comparan empresas: casi la mitad de las sanciones publica iniciales y no se puede cruzar.",
    cruces.length ? h("div", {class: "seg"}, cruces.map(({e, u}) => sancionada(u, e))) : h("p", {class: "suave"}, "Ninguna coincidencia con estos filtros."), "ancho"));

  const alertas = l.flatMap(e => e.registros.filter(u => u.tipo === "cnv").map(u => ({e, u})));
  P.push(panel("Entidades de los casos con alerta de la CNV", ACLARA_REG + " Incluye órdenes de cese vigentes, denuncias penales y listas de no inscriptos. Las personas no se cruzan.",
    alertas.length ? h("div", {class: "seg"}, alertas.map(({e, u}) => registro(u, e))) : h("p", {class: "suave"}, "Ninguna coincidencia con estos filtros."), "ancho"));
  const psp = porGrupo(l, e => e.registros.filter(u => u.tipo === "bcra").map(u => u.entidad)), faltan = [...new Set(l.flatMap(e => e.sin_registro))].sort();
  P.push(panel("Casos que nombran a un PSP inscripto en el BCRA", "La inscripción es la de hoy. Que se lo nombre no implica responsabilidad.", [psp.length ? horizontales(psp) : h("p", {class: "suave"}, "Ninguno con estos filtros."), faltan.length ? h("p", {class: "suave"}, sinRegistro(faltan)) : null]));

  // concentración y tamaño
  let s = 0;
  P.push(panel("Dónde se concentra el dinero", "Los casos con mayor monto y el porcentaje que acumulan.", con.length ? horizontales(con.slice(0, 8).map(e => { s += e.monto_usd; return {t: e.titulo, n: e.monto_usd, der: `${usd(e.monto_usd)} · ${nf(100 * s / total, 1)} %`,
    globo: [e.titulo, usd(e.monto_usd), `Hasta acá: ${nf(100 * s / total, 1)} % del total`, e.sobreseido ? "Con sobreseimiento" : e.estado === "confirmado" ? "Confirmado" : "Sin revisar"], clic: () => abrir(e.id)}; }), "largos") : h("p", {class: "suave"}, "No hay montos informados.")));
  const rs = [["Hasta US$ 10.000", 0, 1e4], ["US$ 10.000 a 100.000", 1e4, 1e5], ["US$ 100.000 a 1 M", 1e5, 1e6], ["US$ 1 M a 10 M", 1e6, 1e7], ["Más de US$ 10 M", 1e7, Infinity]].map(([t, a, b]) => { const es = con.filter(e => e.monto_usd > a && e.monto_usd <= b); return {t, n: es.length, der: `${nf(es.length)} · ${es.length ? usd(suma(es)) : "—"}`, globo: [t, casos(es.length), usd(suma(es))]}; });
  P.push(panel("Tamaño de los casos", `Cantidad de casos según su monto. ${casos(l.length - con.length)} sin monto informado.`, horizontales(rs)));

  // recorrido judicial
  const ET = ["Investigación", "Imputación", "Procesamiento", "Juicio", "Condena", "Sobreseimiento"];
  P.push(panel("Etapa judicial", "La más avanzada que informan las notas de cada caso.", horizontales([...ET.map(t => [t, l.filter(e => e.etapa === t)]), ["Sin dato", l.filter(e => !e.etapa)]].map(([t, es]) => ({t, n: es.length, der: `${nf(es.length)} · ${suma(es) ? usd(suma(es)) : "sin monto"}`, globo: [t, casos(es.length), ...es.slice(0, 4).map(e => "· " + e.titulo.slice(0, 80))]})))));
  P.push(panel("Modalidad", "Un caso puede tener más de una; por eso no se suman entre sí.", horizontales(porGrupo(l, e => e.modalidades, 12))));
  const sinP = l.filter(e => !e.provincias.length).length;
  P.push(panel("Dónde ocurre", `Provincias nombradas en el título o la bajada. ${casos(sinP)} sin provincia informada.`, horizontales(porGrupo(l, e => e.provincias))));
  const ent = porGrupo(l, e => e.instituciones);
  P.push(panel("Entidades nombradas en los títulos", "Que se la nombre no implica responsabilidad: puede ser víctima, medio usado o denunciante.", ent.length ? horizontales(ent) : h("p", {class: "suave"}, "Ninguna con estos filtros.")));

  // sanciones UIF
  if (jud) {
    const u = jud.filter(d => d.fuente.startsWith("UIF") && /^\d{4}$/.test(d.anio)), as = u.map(d => +d.anio), y0 = Math.min(...as), y1 = Math.max(...as);
    const fu = Array.from({length: y1 - y0 + 1}, (_, i) => String(y0 + i)).map(k => { const d = u.filter(x => x.anio === k); return {k, f: d.filter(x => x.financiero).length, o: d.filter(x => !x.financiero).length}; });
    P.push(panel("Sanciones de la UIF por año", "Resoluciones publicadas por el organismo. No dependen de los filtros de arriba ni de la cobertura de prensa.", [
      h("div", {class: "claves"}, h("span", {}, h("i", {class: "k1"}), "Pagos y sistema financiero"), h("span", {}, h("i", {class: "k2"}), "Otros sujetos obligados")),
      columnas(ancho, "anio", fu.map(f => ({k: f.k, partes: [{clase: "s1", n: f.f}, {clase: "s2", n: f.o}], globo: [f.k, plural(f.f + f.o, "sanción", "sanciones"), `Pagos y sistema financiero: ${f.f}`, `Otros: ${f.o}`]})), nf, "Sanciones UIF por año"),
      datos(["Año", "Pagos y sistema financiero", "Otros"], fu.map(f => [f.k, f.f, f.o]))], "ancho"));
  }
  zona.replaceChildren(...P);
  if (!jud || !cobertura) Promise.all([jud || api("judicial"), api("fuentes")]).then(([j, f]) => { jud = j; cobertura = f.desde || hoy; analizar(); }).catch(e => { $("#estado").textContent = e.message; });
}
for (const i of ["grupo", "dinero", "grandes"]) $("#a-" + i).addEventListener("input", analizar);
let espera, anchoPrevio = innerWidth;
addEventListener("resize", () => { clearTimeout(espera); espera = setTimeout(() => { if (innerWidth !== anchoPrevio && !$("#v-analisis").hidden) { anchoPrevio = innerWidth; analizar(); } }, 150); });
