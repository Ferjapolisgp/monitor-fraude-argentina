"use strict";
// Expediente de un caso, enlaces directos y arranque del portal.
let exp = null, ultimoResultado = [];

const FILTROS = {pais: "AR", periodo: "12m", vinculo: "fin", tipo: "", texto: ""};
const vistaActual = () => document.querySelector("nav [aria-selected=true]").dataset.vista;
let leyendoRuta = true;

// La dirección guarda la sección, los filtros y el caso abierto, para poder volver o anotarla.
function anotarRuta() {
  if (leyendoRuta) return;
  const p = new URLSearchParams();
  if (vistaActual() !== "eventos") p.set("v", vistaActual());
  for (const [k, d] of Object.entries(FILTROS)) if ($("#f-" + k).value !== d) p.set(k, $("#f-" + k).value);
  if (vistaActual() === "expediente" && exp) p.set("exp", exp.id);
  const id = $("#ficha").open && $("#ficha").dataset.caso;
  if (id) p.set("caso", id);
  history.replaceState(null, "", p.size ? "#" + p : location.pathname);
}
async function leerRuta() {
  leyendoRuta = true;
  const p = new URLSearchParams(location.hash.slice(1));
  for (const [k, d] of Object.entries(FILTROS)) { const e = $("#f-" + k); e.value = p.get(k) ?? d; if (e.selectedIndex === -1) e.value = d; }
  if (/^20/.test($("#f-periodo").value)) mes = $("#f-periodo").value + "-12";
  exp = p.get("exp") ? await api("eventos/" + Number(p.get("exp"))).catch(() => null) : null;
  (document.querySelector(`nav [data-vista="${CSS.escape(p.get("v") || "eventos")}"]`) || document.querySelector("nav button")).click();
  pintar();
  if (p.get("caso")) await abrir(Number(p.get("caso"))); else if ($("#ficha").open) $("#ficha").close();
  leyendoRuta = false;
  anotarRuta();
}
async function copiarEnlace(boton, ruta) {
  await navigator.clipboard.writeText(location.origin + "/#" + ruta);
  boton.textContent = "Enlace copiado";
}
const rotuloDesmentida = d => d.manual ? "Desmentido" : "Hay una desmentida";
const textoDesmentida = d => d.titulo ? [` Informado el ${fecha(d.fecha)} por ${d.medio}: `, enlace(d.url, d.titulo), ". Leé la nota para ver quién desmiente y qué.", d.manual ? " Marcado por vos." : ""] : " Marcado por vos.";

async function abrirExpediente(id) {
  ultimoResultado = [];
  exp = id ? await api("eventos/" + id) : null;
  if ($("#ficha").open) $("#ficha").close();
  document.querySelector('nav [data-vista="expediente"]').click();
  scrollTo(0, 0);
}

async function recargar(id) {
  [ev, seg] = await Promise.all([api("eventos"), api("seguimiento")]);
  exp = id ? await api("eventos/" + id) : null;
  pintar(); expediente();
}
async function accion(b) {
  try { await api("eventos/" + exp.id, b); await recargar(exp.id); }
  catch (e) { $("#estado").textContent = e.message; alert(e.message); }
}

function formAgregar() {
  const urls = h("textarea", {"aria-label": "Enlaces, uno por línea", placeholder: "https://…\nhttps://…"});
  const t = h("input", {type: "text", placeholder: "Título", "aria-label": "Título"}), f = h("input", {type: "date", "aria-label": "Fecha"}),
    m = h("input", {type: "text", placeholder: "Medio u origen", "aria-label": "Medio u origen"}), x = h("textarea", {"aria-label": "Texto", placeholder: "Pegá el texto: sirve para sacar montos, nombres y datos expuestos. No se guarda completo."});
  const estado = h("p", {class: "suave", role: "status"}), boton = h("button", {class: "primario"}, exp ? "Sumar al expediente" : "Abrir expediente");
  return h("form", {class: "panel", onsubmit: async s => {
    s.preventDefault();
    const b = {caso: exp ? exp.id : null, urls: urls.value.split(/\s+/).filter(Boolean)};
    if (t.value.trim()) b.nota = {titulo: t.value, fecha: f.value, medio: m.value, texto: x.value};
    boton.disabled = true; estado.textContent = "Leyendo las notas…";
    try { const r = await api("expediente", b); ultimoResultado = r.resultados; await recargar(r.caso); }
    catch (e) { estado.textContent = e.message; boton.disabled = false; }
  }}, h("h3", {}, "Agregar noticias"), h("p", {class: "suave"}, "Un enlace por línea, hasta 20. Si una nota está en otro caso, se mueve a este."), urls,
    h("details", {}, h("summary", {}, "Nota manual (red social, PDF, sitio que no deja leer)"), h("div", {class: "manual"}, t, f, m, x)),
    h("div", {class: "botones"}, boton), estado,
    ultimoResultado.map(r => h("p", {class: r.estado === "error" ? "error" : "suave"}, `${r.estado}: ${r.nota}${r.aviso ? " · " + r.aviso : ""}`)));
}

function expediente() {
  const z = $("#v-expediente");
  if (!exp) {
    const buscar = h("select", {"aria-label": "Abrir un caso", onchange: () => buscar.value && abrirExpediente(Number(buscar.value))},
      h("option", {value: ""}, "Elegí un caso ya cargado…"), ev.filter(e => e.estado !== "descartado").map(e => h("option", {value: e.id}, `${fecha(e.fecha)} · ${e.titulo.slice(0, 90)}`)));
    return z.replaceChildren(h("div", {class: "exp-nuevo"}, h("h2", {}, "Expediente"), h("p", {class: "suave"}, "Abrí un caso existente o armá uno nuevo juntando sus noticias."), h("div", {class: "editor"}, buscar), formAgregar()));
  }
  const e = exp, cob = e.cobertura;
  const otros = h("select", {multiple: true, size: 6, "aria-label": "Casos a sumar"}, ev.filter(o => o.id !== e.id && o.estado !== "descartado")
    .sort((a, b) => b.instituciones.some(i => e.instituciones.includes(i)) - a.instituciones.some(i => e.instituciones.includes(i)))
    .map(o => h("option", {value: o.id}, `${fecha(o.fecha)} · ${o.titulo.slice(0, 90)}`)));
  const campo = h("select", {"aria-label": "Campo"}, e.catalogo.campos.map(x => h("option", {}, x))),
    valor = h("input", {type: "text", required: true, placeholder: "Dato", "aria-label": "Dato"}),
    fuente = h("select", {"aria-label": "Nota de donde sale"}, h("option", {value: ""}, "Sin fuente"), e.documentos.map(d => h("option", {value: d.url}, `${d.medio} · ${d.titulo.slice(0, 50)}`)));
  const tildes = Object.entries(e.catalogo.expuestos).map(([k, t]) => { const i = h("input", {type: "checkbox", value: k}); i.checked = e.expuestos.includes(k); return h("label", {class: "tilde"}, i, t); });
  const fila = (a, b) => b && b.length ? h("div", {class: "item"}, h("div", {}, h("b", {}, a + ": "), b)) : null;
  z.replaceChildren(h("div", {class: "exp-cab"}, h("div", {}, h("h2", {}, e.titulo), h("p", {class: "suave"}, `Caso ${e.id} · ${TIPOS[e.tipo]} · ${RESP[e.respaldo]} · ${e.estado}`)),
    h("div", {class: "botones"}, h("button", {onclick: () => abrir(e.id)}, "Ver ficha"), h("button", {onclick: x => copiarEnlace(x.target, "v=expediente&exp=" + e.id)}, "Copiar enlace"), h("button", {onclick: () => abrirExpediente(null)}, "Otro expediente"))),
    e.desmentida ? h("p", {class: "aviso-s"}, h("span", {class: "marca"}, rotuloDesmentida(e.desmentida)), textoDesmentida(e.desmentida)) : null,
    h("div", {class: "exp"}, h("div", {},
      formAgregar(),
      h("div", {class: "panel"}, h("h3", {}, "Sumar casos ya cargados"), h("p", {class: "suave"}, "Podés elegir varios (Ctrl + clic). Primero aparecen los que nombran la misma entidad. La unión se puede deshacer."), otros,
        h("div", {class: "botones"}, h("button", {onclick: async () => {
          const ids = [...otros.selectedOptions].map(o => Number(o.value));
          if (!ids.length) return;
          try { for (const con of ids) await api("eventos/" + e.id, {accion: "unir", con}); } catch (x) { alert(x.message); }
          await recargar(e.id);
        }}, "Unir al expediente"))),
      h("div", {class: "panel"}, h("h3", {}, `Noticias del caso (${cob.notas})`), e.documentos.map(d => h("div", {class: "item"}, h("div", {}, enlace(d.url, d.titulo), h("div", {class: "suave"}, `${fecha(d.fecha)} · ${d.medio}${d.oficial ? " · oficial" : ""}`)),
        e.documentos.length > 1 ? h("button", {onclick: () => accion({accion: "separar", documento: d.id})}, "Separar") : null)))
    ), h("div", {},
      h("div", {class: "panel"}, h("h3", {}, "Qué tan armado está"), h("p", {}, `${plural(cob.notas, "nota", "notas")} de ${plural(cob.medios, "medio", "medios")}, ${cob.oficiales} de fuente oficial · del ${fecha(cob.desde)} al ${fecha(cob.hasta)}`),
        h("p", {class: "suave"}, cob.faltan.length ? "Falta: " + cob.faltan.join(", ") + "." : "No falta ningún dato básico.")),
      h("div", {class: "panel"}, h("h3", {}, "Datos leídos de las notas"),
        fila("Monto", e.monto ? plata(e.monto, e.moneda) + (e.monto_usd && e.moneda !== "USD" ? ` (${usd(e.monto_usd)})` : "") : null),
        fila("Etapa", e.etapa), fila("Entidades", e.instituciones.join(", ")), fila("Provincias", e.provincias.join(", ")), fila("Modalidad", e.modalidades.join(", ")),
        e.montos.length ? h("details", {}, h("summary", {}, `Todas las cifras (${e.montos.length})`), e.montos.map(m => h("div", {class: "item"}, h("div", {}, h("b", {}, plata(m.valor, m.moneda)), ` · ${m.rol} · ${m.medio}`, h("div", {class: "suave"}, m.frase))))) : null),
      h("div", {class: "panel"}, h("h3", {}, "Datos clave (cargados a mano)"),
        e.datos.map(d => h("div", {class: "item"}, h("div", {}, h("b", {}, d.campo + ": "), d.valor, d.fuente ? h("div", {class: "suave"}, enlace(d.fuente, "Ver fuente")) : null),
          h("button", {onclick: () => accion({accion: "dato_borrar", dato: d.id})}, "Borrar"))),
        h("form", {class: "editor", onsubmit: x => { x.preventDefault(); accion({accion: "dato_agregar", campo: campo.value, valor: valor.value, fuente: fuente.value}); }}, campo, valor, fuente, h("button", {}, "Agregar"))),
      h("div", {class: "panel"}, h("h3", {}, "Datos expuestos"), h("p", {class: "suave"}, e.riesgo ? `Riesgo ${e.riesgo.toLowerCase()}.` : "Riesgo sin determinar: no es lo mismo que bajo.", e.expuestos_manual == null ? " Se leen solos en los hackeos; podés corregirlos." : " Fijado por vos."),
        h("div", {class: "tildes"}, tildes), h("div", {class: "botones"}, h("button", {onclick: () => accion({accion: "expuestos", valor: tildes.map(t => t.firstChild).filter(i => i.checked).map(i => i.value)})}, "Guardar"),
          e.expuestos_manual != null ? h("button", {onclick: () => accion({accion: "expuestos", valor: null})}, "Volver al automático") : null)),
      h("div", {class: "panel"}, h("h3", {}, "Desmentida"), h("div", {class: "botones"},
        h("button", {onclick: () => accion({accion: "desmentido", valor: !e.desmentida})}, e.desmentida ? "No está desmentido" : "Marcar como desmentido"),
        e.desmentido_manual != null ? h("button", {onclick: () => accion({accion: "desmentido", valor: null})}, "Volver al automático") : null)),
      h("div", {class: "panel"}, h("h3", {}, "Historial de cambios"), e.historial.length ? e.historial.map(x => h("div", {class: "item"}, h("div", {}, x.detalle, h("div", {class: "suave"}, `${new Date(x.cuando).toLocaleString("es-AR", {dateStyle: "short", timeStyle: "short"})} · ${x.actor === "mcp" ? "por Claude (MCP)" : "desde el portal"}${x.deshecho ? " · deshecho" : ""}`)),
        x.reversible && !x.deshecho ? h("button", {onclick: () => accion({accion: "deshacer", historial: x.id})}, "Deshacer") : null)) : h("p", {class: "suave"}, "Sin cambios a mano.")))));
}

$("#ficha").addEventListener("close", () => { delete $("#ficha").dataset.caso; anotarRuta(); });
addEventListener("hashchange", leerRuta);
cargar().then(leerRuta).then(vigilar).catch(e => { leyendoRuta = false; $("#estado").textContent = e.message; });
