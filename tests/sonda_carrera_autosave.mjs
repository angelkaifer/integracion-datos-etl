// Sonda de carrera de autosave: ejecuta el segmento real de guardado de
// dashboard.js con temporizadores y red controlables (promesas diferidas).
import { readFileSync } from "node:fs";
const fuente = readFileSync(new URL("../src/etlmaster/activos/dashboard.js", import.meta.url), "utf8");
const inicio = fuente.indexOf("function claveGuardado");
const fin = fuente.indexOf("function cambiar(");
if (inicio < 0 || fin < 0) throw new Error("segmento no encontrado");
const segmento = fuente.slice(inicio, fin);

let temporizadores = [], llamadas = [], diferidas = [];
const estado = { proyectoId: "proy-1", dashboard: { paneles: [] } };
const PD = { panel: null, proyectoId: "proy-1", pendientes: new Map(),
  revisiones: new Map(), colaGuardado: Promise.resolve() };
const $ = () => null;
const marcarGuardado = () => {}, pintarPestanas = () => {}, mensaje = () => {};
const definicion = () => PD.panel.definicion;
const rutaPaneles = (proyectoId) => "/api/proyectos/" + encodeURIComponent(proyectoId ?? estado.proyectoId) + "/dashboard/paneles";
function apiJson(ruta, metodo, cuerpo) {
  llamadas.push({ ruta, metodo, cuerpo: JSON.parse(JSON.stringify(cuerpo)) });
  return new Promise((resolve) => diferidas.push(() => resolve({
    id: ruta.split("/").pop(), nombre: cuerpo.nombre,
    definicion: JSON.parse(JSON.stringify(cuerpo.definicion)), guardado: true })));
}
const setTimeoutReal = setTimeout;
globalThis.setTimeout = (fn, ms) => { temporizadores.push({ fn, ms }); return temporizadores.length; };
globalThis.clearTimeout = (id) => { if (temporizadores[id - 1]) temporizadores[id - 1].fn = null; };
const { programarGuardado, vaciarGuardados, claveGuardado, adoptarRespuestaServidor } =
  eval(segmento + "\n;({ programarGuardado, vaciarGuardados, claveGuardado, adoptarRespuestaServidor });");
const disparar = async () => { const t = temporizadores.splice(0); for (const x of t) if (x.fn) x.fn(); await new Promise((r) => setTimeoutReal(r, 0)); };
const resolverRed = async () => { const d = diferidas.splice(0); for (const f of d) f(); await new Promise((r) => setTimeoutReal(r, 0)); };
const panel = (id, nombre, zoom) => ({ id, nombre, guardado: true, definicion: { piezas: [], zoom } });
const reiniciar = () => { llamadas = []; diferidas = []; temporizadores = []; PD.pendientes.clear(); PD.revisiones.clear(); PD.colaGuardado = Promise.resolve(); estado.proyectoId = "proy-1"; PD.proyectoId = "proy-1"; };

// Caso 0: editar panel A y cambiar a panel B (mismo proyecto) en el debounce.
PD.panel = panel("panel-a", "A", 1.5);
estado.dashboard.paneles = [panel("panel-a", "A", 1), panel("panel-b", "B", 1)];
programarGuardado("zoom A");
PD.panel = panel("panel-b", "B", 1);
await disparar(); await resolverRed();
const cacheTrasCambioPanel = estado.dashboard.paneles.find(p => p.id === "panel-a").definicion.zoom;
console.log("caso0 cache panel-a zoom tras cambiar de panel:", cacheTrasCambioPanel);

// Caso D1: editar A, cambiar a B dentro del debounce y editar B: se
// guardan los dos, ninguno cancela al otro.
reiniciar();
PD.panel = panel("panel-a", "A", 1.5);
estado.dashboard.paneles = [panel("panel-a", "A", 1), panel("panel-b", "B", 1)];
programarGuardado("zoom A");
PD.panel = panel("panel-b", "B", 0.5);
programarGuardado("zoom B");
await disparar(); await resolverRed(); await resolverRed();
const d1 = llamadas.map(l => l.ruta.split("/").pop() + ":" + l.cuerpo.definicion.zoom).join(" ");
console.log("casoD1 guardados:", d1);

// Caso 1: editar panel A, cambiar a panel B y de proyecto antes del debounce.
reiniciar();
PD.panel = panel("panel-a", "A", 1.5);
estado.dashboard.paneles = [panel("panel-a", "A", 1), panel("panel-b", "B", 1)];
programarGuardado("zoom A");
PD.panel = panel("panel-b", "B", 1); estado.proyectoId = "proy-2";
programarGuardado("zoom B otro proyecto");
await disparar(); await resolverRed(); await resolverRed();
const c1 = llamadas.find(l => l.ruta.includes("panel-a"));
console.log("caso1 ruta:", c1.ruta, "zoom:", c1.cuerpo.definicion.zoom);

// Caso 2: renombrar durante un guardado en curso.
reiniciar();
PD.panel = panel("panel-a", "A", 1.5);
programarGuardado("zoom");
await disparar();                     // PUT en vuelo, sin resolver
PD.panel.nombre = "A renombrado";
programarGuardado("Renombrar panel"); // debounce durante el vuelo
await resolverRed();                  // termina el primer PUT
await disparar(); await resolverRed();
console.log("caso2 llamadas:", llamadas.map(l => l.cuerpo.nombre).join(" -> "));
console.log("caso2 nombre local:", PD.panel.nombre);
const caso2ok = PD.panel.nombre === "A renombrado" && llamadas.at(-1).cuerpo.nombre === "A renombrado";

// Caso D2: duplicar durante el debounce vacía primero lo pendiente.
reiniciar();
PD.panel = panel("panel-a", "A editado", 1.25);
programarGuardado("titulo");
const orden = [];
const vaciado = vaciarGuardados().then(() => orden.push("vaciado"));
await new Promise((r) => setTimeoutReal(r, 0));
orden.push("duplicar-pediria-ahora:" + llamadas.length);
await resolverRed(); await vaciado;
console.log("casoD2 orden:", orden.join(" -> "), "llamadas:", llamadas.length);
const d2ok = llamadas.length === 1 && llamadas[0].cuerpo.nombre === "A editado"
  && orden[0].startsWith("duplicar") && orden[1] === "vaciado";

// Caso iter2-D2: PUT en curso, duplicar espera (vaciar) y mientras se
// edita otra pieza: el vaciado también guarda esa edición antes de
// que duplicar pida nada al servidor.
reiniciar();
PD.panel = panel("panel-a", "A", 1);
PD.panel.definicion.piezas = [{ id: "p1", titulo: "Uno" }, { id: "p2", titulo: "Dos" }];
programarGuardado("titulo p1");
await disparar();                     // PUT en vuelo, sin resolver
const vaciado2 = vaciarGuardados();   // duplicar espera aquí
PD.panel.definicion.piezas[1].titulo = "Dos editado";
programarGuardado("titulo p2");       // edición mientras duplicar espera
await resolverRed();                  // termina el primer PUT
await new Promise((r) => setTimeoutReal(r, 0));
await resolverRed();                  // el vaciado guarda la edición
const vaciado2ok = await vaciado2;
const ultimoCuerpo = llamadas.at(-1).cuerpo;
console.log("casoIter2D2 llamadas:", llamadas.length,
  "ultimo titulo p2:", ultimoCuerpo.definicion.piezas[1].titulo);
const iter2d2ok = vaciado2ok === true
  && ultimoCuerpo.definicion.piezas[1].titulo === "Dos editado";

// Caso iter2-D2b: editar mientras el POST de duplicar está en curso:
// al adoptar la respuesta se conserva la edición y la duplicada.
reiniciar();
PD.panel = panel("panel-a", "A", 1);
PD.panel.definicion.piezas = [{ id: "p1", titulo: "Uno" }, { id: "p2", titulo: "Dos" }];
const base = JSON.parse(JSON.stringify(PD.panel));
const clave = claveGuardado(estado.proyectoId, PD.panel.id);
const revision = PD.revisiones.get(clave) || 0;
PD.panel.definicion.piezas[1].titulo = "Dos editado";
programarGuardado("titulo p2");
const respuesta = JSON.parse(JSON.stringify(base));
respuesta.definicion.piezas.push({ id: "p1-copia", titulo: "Uno (copia)" });
adoptarRespuestaServidor(base, clave, revision, respuesta);
const titulosFusion = PD.panel.definicion.piezas.map((p) => p.titulo).join(" | ");
console.log("casoIter2D2b fusion:", titulosFusion);
const iter2d2bok = titulosFusion === "Uno | Dos editado | Uno (copia)"
  && PD.pendientes.size === 1;  // guardado de la fusión programado
await disparar(); await resolverRed();
const cuerpoFusion = llamadas.at(-1).cuerpo;
const iter2d2cok = cuerpoFusion.definicion.piezas.map((p) => p.titulo).join(" | ")
  === "Uno | Dos editado | Uno (copia)";
console.log("casoIter2D2b guardado fusion:", iter2d2cok);

const ok = cacheTrasCambioPanel === 1.5
  && d1.includes("panel-a:1.5") && d1.includes("panel-b:0.5")
  && c1.ruta.includes("/proy-1/") && c1.cuerpo.definicion.zoom === 1.5
  && caso2ok && d2ok && iter2d2ok && iter2d2bok && iter2d2cok;
console.log(ok ? "SONDA OK" : "SONDA FALLO: carrera presente");
process.exit(ok ? 0 : 1);
