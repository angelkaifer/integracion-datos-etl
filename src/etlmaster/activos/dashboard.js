/* Dashboard F1 · Panel guiado (propuesta A) con los puntos fuertes de
   B/C/D como modos de vista del mismo panel: taller (inspector al
   editar), historia (lectura en capítulos) y mando (alertas primero,
   densidad alta). Lienzo libre en rejilla de 12 columnas con imán
   suave (GridStack vendorizado), gráficos con ECharts vendorizado,
   sin CDN. Ver no es editar: la composición vive detrás de «Editar
   panel». Guardado automático con historial de versiones en el
   servidor; deshacer local con Ctrl+Z. */
"use strict";
const PanelDashboard = (() => {
  const PD = {
    panel: null,          // panel activo {id,nombre,definicion,guardado}
    proyectoId: null,     // proyecto al que pertenece el panel activo
    editando: false,
    seleccionada: null,   // id de pieza elegida
    rejilla: null,        // instancia GridStack
    graficos: [],         // instancias ECharts vivas
    historial: [],        // definiciones anteriores (deshacer)
    // Guardados pendientes por proyecto+panel: editar otro panel u
    // otro proyecto nunca cancela el guardado pendiente del anterior.
    pendientes: new Map(),
    // Revisión de la última foto programada por proyecto+panel: una
    // foto vieja que falla no se reintenta si ya hay una más nueva.
    revisiones: new Map(),
    colaGuardado: Promise.resolve(),
    guiaPaso: 0,
    guiaPara: null,       // panel cuya guía se está enseñando
    guiaManual: false,    // pedida con «Repetir la visita guiada»
  };
  const MODOS = {
    panel: "Panel guiado",
    historia: "Historia (leer y compartir)",
    mando: "Centro de mando",
    taller: "Taller (inspector)",
  };

  function definicion() { return PD.panel.definicion; }
  function piezas() { return definicion().piezas || []; }
  function piezaPorId(id) { return piezas().find((p) => p.id === id) || null; }
  function informeDe(pieza) {
    const informes = (estado.dashboard && estado.dashboard.informes) || [];
    return informes.find((i) => i.id === pieza.informe_id) || null;
  }
  function rutaPaneles(proyectoId) {
    return "/api/proyectos/" +
      encodeURIComponent(proyectoId || estado.proyectoId) +
      "/dashboard/paneles";
  }

  /* ---------- Guardado automático y deshacer ---------- */
  function marcarGuardado(texto) {
    const zona = $("dashboard-guardado");
    if (zona) zona.textContent = texto;
  }
  function fotoParaDeshacer() {
    PD.historial.push(JSON.stringify(definicion()));
    if (PD.historial.length > 50) PD.historial.shift();
    actualizarDeshacer();
  }
  function actualizarDeshacer() {
    const boton = $("dashboard-deshacer");
    if (boton) boton.disabled = !PD.historial.length;
  }
  function deshacer() {
    const anterior = PD.historial.pop();
    if (!anterior) return;
    PD.panel.definicion = JSON.parse(anterior);
    actualizarDeshacer();
    pintarContexto();
    pintarPropuestas();
    quizaPrimeraVisita();
    pintarLienzo();
    programarGuardado("Deshacer");
    anunciar("Cambio deshecho.");
  }
  function claveGuardado(proyectoId, panelId) {
    return String(proyectoId) + "|" + String(panelId);
  }
  function programarGuardado(motivo) {
    if (!PD.panel) return;
    marcarGuardado("Guardando…");
    /* Foto del panel Y del proyecto al programar, con temporizador
       propio por proyecto+panel: cambiar de panel o de proyecto y
       editar allí no cancela ni desvía este guardado. */
    const clave = claveGuardado(estado.proyectoId, PD.panel.id);
    const revision = (PD.revisiones.get(clave) || 0) + 1;
    PD.revisiones.set(clave, revision);
    const entrada = {
      panel: JSON.parse(JSON.stringify(PD.panel)),
      proyectoId: estado.proyectoId,
      motivo: motivo || "Guardado automático",
      temporizador: null,
      clave,
      revision,
    };
    const anterior = PD.pendientes.get(clave);
    if (anterior) clearTimeout(anterior.temporizador);
    entrada.temporizador = setTimeout(() => {
      PD.pendientes.delete(clave);
      encolarGuardado(entrada);
    }, 600);
    PD.pendientes.set(clave, entrada);
  }
  function encolarGuardado(entrada) {
    // Cola en serie: dos guardados nunca se pisan en el servidor.
    PD.colaGuardado = PD.colaGuardado.then(() => guardar(entrada));
    return PD.colaGuardado;
  }
  async function vaciarGuardados() {
    /* Antes de duplicar, copiar, borrar o restaurar: lo pendiente se
       guarda primero, para que la acción del servidor parta de la
       composición que la persona está viendo. Si mientras un guardado
       está en curso se sigue editando, esa edición también se vacía:
       se repite hasta que no queda nada pendiente ni en la cola. */
    for (let vuelta = 0; vuelta < 100; vuelta += 1) {
      const entradas = [...PD.pendientes.values()];
      PD.pendientes.clear();
      for (const entrada of entradas) {
        clearTimeout(entrada.temporizador);
        encolarGuardado(entrada);
      }
      const cola = PD.colaGuardado;
      const ok = await cola;
      if (ok === false) return false;
      if (!PD.pendientes.size && PD.colaGuardado === cola) return true;
    }
    return true;
  }
  function fusionarEdiciones(base, local, respuesta) {
    /* Ediciones hechas mientras una acción del servidor (duplicar,
       restaurar) estaba en curso: se aplican sobre su respuesta en
       vez de perderse al adoptarla. Lo que la acción añadió y no
       estaba en la base (la pieza duplicada) se conserva. */
    const fusionado = JSON.parse(JSON.stringify(respuesta));
    if (local.nombre !== base.nombre) fusionado.nombre = local.nombre;
    const defBase = base.definicion || {};
    const defLocal = local.definicion || {};
    const defFusion = fusionado.definicion;
    if (defLocal.modo_vista !== defBase.modo_vista) {
      defFusion.modo_vista = defLocal.modo_vista;
    }
    if (defLocal.zoom !== defBase.zoom) defFusion.zoom = defLocal.zoom;
    for (const campo of ["piezas", "filtros"]) {
      const enBase = new Map((defBase[campo] || []).map((p) => [p.id, p]));
      const enLocal = new Map((defLocal[campo] || []).map((p) => [p.id, p]));
      const salida = [];
      for (const pieza of defFusion[campo] || []) {
        if (enBase.has(pieza.id) && !enLocal.has(pieza.id)) continue;
        const editada = enLocal.get(pieza.id);
        salida.push(editada &&
          JSON.stringify(editada) !== JSON.stringify(enBase.get(pieza.id))
          ? JSON.parse(JSON.stringify(editada)) : pieza);
      }
      for (const pieza of defLocal[campo] || []) {
        if (!enBase.has(pieza.id) &&
            !salida.some((p) => p.id === pieza.id)) {
          salida.push(JSON.parse(JSON.stringify(pieza)));
        }
      }
      defFusion[campo] = salida;
    }
    return fusionado;
  }
  function adoptarRespuestaServidor(base, clave, revision, respuesta) {
    if ((PD.revisiones.get(clave) || 0) === revision) {
      PD.panel = respuesta;
      return;
    }
    // Se editó mientras la acción esperaba: la foto pendiente de esa
    // edición no conoce la respuesta (p. ej. la pieza duplicada) y la
    // pisaría; se cancela y se guarda la composición fusionada.
    const pendiente = PD.pendientes.get(clave);
    if (pendiente) {
      clearTimeout(pendiente.temporizador);
      PD.pendientes.delete(clave);
    }
    PD.panel = fusionarEdiciones(base, PD.panel, respuesta);
    programarGuardado("Conservar ediciones hechas mientras guardaba");
  }
  async function asegurarPanelGuardado() {
    let ok = await vaciarGuardados();
    if (ok && PD.panel && !PD.panel.guardado) {
      const clave = claveGuardado(estado.proyectoId, PD.panel.id);
      ok = await encolarGuardado({
        panel: JSON.parse(JSON.stringify(PD.panel)),
        proyectoId: estado.proyectoId,
        motivo: "Guardar panel",
        temporizador: null,
        clave,
        revision: PD.revisiones.get(clave) || 0,
      });
    }
    return ok;
  }
  function actualizarCachePaneles(guardado, proyectoId) {
    if (proyectoId !== estado.proyectoId || !estado.dashboard) return;
    const paneles = estado.dashboard.paneles || (estado.dashboard.paneles = []);
    const indice = paneles.findIndex((p) => p.id === guardado.id);
    const copia = JSON.parse(JSON.stringify(guardado));
    if (indice >= 0) paneles[indice] = copia; else paneles.push(copia);
  }
  async function guardar(entrada) {
    const panel = entrada.panel;
    const proyectoId = entrada.proyectoId;
    try {
      let guardado;
      if (!panel.guardado) {
        guardado = await apiJson(rutaPaneles(proyectoId), "POST", {
          nombre: panel.nombre, definicion: panel.definicion,
        });
        // El panel por defecto nace con id real: las fotos pendientes
        // del mismo panel apuntan ya a ese id, no crean otro panel.
        for (const pendiente of PD.pendientes.values()) {
          if (pendiente.proyectoId === proyectoId &&
              pendiente.panel.id === panel.id) {
            pendiente.panel.id = guardado.id;
            pendiente.panel.guardado = true;
          }
        }
        if (PD.panel && PD.panel.id === panel.id &&
            PD.proyectoId === proyectoId &&
            proyectoId === estado.proyectoId) {
          PD.panel.id = guardado.id;
          PD.panel.guardado = true;
        }
      } else {
        guardado = await apiJson(
          rutaPaneles(proyectoId) + "/" + encodeURIComponent(panel.id), "PUT",
          { nombre: panel.nombre, definicion: panel.definicion,
            motivo: entrada.motivo });
      }
      actualizarCachePaneles(guardado, proyectoId);
      const esActivo = PD.panel && PD.panel.id === guardado.id &&
        PD.proyectoId === proyectoId && proyectoId === estado.proyectoId;
      if (esActivo) {
        const localIgualAFoto =
          PD.panel.nombre === panel.nombre &&
          JSON.stringify(definicion()) === JSON.stringify(panel.definicion);
        if (localIgualAFoto) {
          // Sin ediciones nuevas: se adopta lo normalizado por el
          // servidor y se repinta si la normalización cambió algo
          // (p. ej. el formato de una cifra): lo que se lee es lo
          // guardado, no el formateado local provisional.
          const normalizadoDifiere =
            JSON.stringify(guardado.definicion) !==
            JSON.stringify(panel.definicion);
          PD.panel = guardado;
          if (normalizadoDifiere) pintarLienzo();
        }
        // Si se siguió editando mientras guardaba, lo local manda y su
        // propio guardado pendiente lo persiste; nunca se re-guarda una
        // foto vieja encima de una edición posterior.
        pintarPestanas();
      }
      marcarGuardado("Guardado automático · " +
        new Date().toLocaleTimeString("es-ES", { hour: "2-digit", minute: "2-digit" }));
      return true;
    } catch (error) {
      // Una foto ya superada por otra más nueva del mismo panel no se
      // reintenta: la nueva lleva la composición completa y reintentar
      // la vieja pisaría ediciones posteriores (o una duplicada).
      if (entrada.clave &&
          (PD.revisiones.get(entrada.clave) || 0) > entrada.revision) {
        return true;
      }
      // El guardado fallido vuelve a pendientes: no se pierde en
      // silencio y la siguiente acción lo reintenta antes de seguir.
      entrada.temporizador = null;
      PD.pendientes.set(claveGuardado(proyectoId, panel.id), entrada);
      marcarGuardado("No se ha podido guardar: " + error.message);
      mensaje("mensaje-informes", error.message, "fallo");
      return false;
    }
  }
  function cambiar(mutacion, motivo) {
    fotoParaDeshacer();
    mutacion(definicion());
    // Contexto, propuestas y guía siguen al panel también tras
    // cambiarlo: borrarlo todo no deja la cabecera de su salida.
    // Antes del lienzo, para medirlo con la cabecera real.
    pintarContexto();
    pintarPropuestas();
    quizaPrimeraVisita();
    pintarLienzo();
    programarGuardado(motivo || "Guardado automático");
  }

  /* ---------- Contenido de cada pieza ---------- */
  function contenidoInforme(pieza) {
    const informe = informeDe(pieza);
    if (!informe) {
      return '<p class="suave">Esta pieza apuntaba a un resultado que ya no ' +
        "está en el proyecto. Quítala del panel o enlaza otra desde " +
        "«Añadir una pieza».</p>";
    }
    const tabla = informe.tabla || { columnas: [], filas: [] };
    const columnas = (tabla.columnas || []).map((c) =>
      typeof c === "string" ? { nombre: c } : c);
    const avisos = (informe.avisos && informe.avisos.length
      ? informe.avisos : (informe.aviso ? [informe.aviso] : []))
      .map(avisoConAccionesRHtml).join("");
    const estadoDatos = informe.estado_datos || {};
    const fecha = estadoDatos.ejecutado_en ? fechaLegible(estadoDatos.ejecutado_en) : "";
    const textoEstado = estadoDatos.codigo === "actual"
      ? "✓ Al día" + (fecha ? " · cifras del " + fecha : "")
      : (estadoDatos.etiqueta || "Sin ejecutar") + (fecha ? " · " + fecha : "");
    let html = '<p class="informe-resumen">' +
      escapar(informe.procedencia_texto || "") + "</p>" +
      '<p><span class="distintivo estado-' + escapar(estadoDatos.codigo || "") +
      '">' + escapar(textoEstado) + "</span></p>" + avisos;
    if (informe.resumen_texto) {
      html += '<p class="resumen-textual">' + escapar(informe.resumen_texto) + "</p>";
    }
    if (informe.texto) {
      html += '<div class="banco-texto-resultado">' + escapar(informe.texto) + "</div>";
    }
    if (informe.grafico_banco) html += graficoBancoHtml(informe.grafico_banco);
    else if (informe.grafico) html += graficoInformeHtml(informe);
    // Resumen de una pantalla: la tabla exacta completa y la
    // exportación viven plegadas en el detalle, no dentro del resumen.
    const numFilas = (tabla.filas || []).length;
    html += '<details class="pieza-detalle"><summary>Ver el detalle y exportar' +
      (columnas.length ? " · tabla exacta (" + numFilas +
        (numFilas === 1 ? " fila" : " filas") + ")" : "") + "</summary>";
    if (informe.clase_dashboard !== "texto" && columnas.length) {
      html += '<div class="tabla-envoltura" tabindex="0" role="region" ' +
        'aria-label="Tabla exacta del informe «' + escapar(pieza.titulo) + ' (detalle fuera ' +
        'del resumen)">' + tablaInformeHtml(informe, columnas, tabla.filas) + "</div>";
    }
    html += '<div class="fila-botones pieza-acciones-ver">' +
      '<button type="button" class="boton secundario" data-descargar-pdf="' +
      escapar(informe.id) + '">Descargar para enseñar (PDF)</button>' +
      (informe.tipo === "pieza" && informe.pieza_id
        ? '<button type="button" class="boton secundario" data-ver-pieza-banco="' +
          escapar(informe.pieza_id) + '">Ver la pieza en el banco</button>'
        : '<button type="button" class="boton secundario" data-editar-informe="' +
          escapar(informe.id) + '" aria-label="Editar el informe «' +
          escapar(informe.nombre) + '»">Editar informe</button>') +
      (informe.roto && informe.tipo !== "pieza"
        ? '<button type="button" class="boton secundario" data-ir-trabajo="1">' +
          "Corregir en Trabajo</button>" : "") + "</div>" +
      '<div class="fila-botones"><span><strong>Exportar copia fija de hoy (copia congelada):</strong></span>' +
      FORMATOS_DESCARGA.map((formato) =>
        '<button type="button" class="boton secundario" data-exportar-copia="' +
        escapar(informe.id) + '" data-formato="' + formato.id + '">' +
        etiquetaFormato(formato) + "</button>").join("") +
      '<button type="button" class="boton secundario" data-copia-bd="' +
      escapar(informe.id) + '">Base de datos</button></div>' +
      ((informe.copias || []).length
        ? "<h4>Copias fijas de hoy</h4><ul class='limpia'>" +
          informe.copias.map((copia) => "<li>" +
            escapar(fechaLegible(copia.fecha)) + " · " +
            escapar(copia.destino) + "</li>").join("") + "</ul>"
        : "") + "</details>";
    return html;
  }
  function contenidoPropia(pieza) {
    const datos = pieza.datos || {};
    if (datos.aviso) {
      return '<p class="pieza-aviso" role="alert">⚠ ' + escapar(datos.texto || "") + "</p>";
    }
    if (pieza.tipo === "texto") {
      return '<p class="pieza-texto">' + escapar(datos.texto || "") + "</p>";
    }
    if (pieza.tipo === "indicador") {
      const comp = datos.comparacion || {};
      if (datos.sin_datos || datos.valor === null || datos.valor === undefined) {
        // Periodo sin valores (D2): «Sin datos», nunca un cero
        // medido ni una caída del 100 %.
        return '<div class="pieza-indicador"><span class="indicador-valor">' +
          "Sin datos</span>" +
          '<span class="indicador-comparacion neutra" title="' +
          escapar(comp.etiqueta || datos.resumen || "") + '">— ' +
          escapar(datos.resumen || comp.etiqueta || "sin valores en el periodo") +
          "</span></div>";
      }
      const ocultar = pieza.opciones && pieza.opciones.ocultar_comparacion;
      let comparacion = "";
      if (!ocultar && (comp.valor_anterior === null || comp.valor_anterior === undefined)) {
        // Sin anterior no se inventa: se declara por qué, en neutro.
        const etiquetaComp = comp.etiqueta || "";
        const corta = etiquetaComp.includes("ya no existe")
          ? "periodo caducado: todo, sin comparación"
          : etiquetaComp.startsWith("todo el periodo")
          ? "todo el periodo, sin comparación"
          : etiquetaComp.startsWith("solo hay un periodo")
            ? "solo un periodo, sin anterior"
            : etiquetaComp.startsWith("es el primer periodo")
              ? "primer periodo, sin anterior"
              : etiquetaComp.includes("muestra")
                ? "muestra guardada, sin comparación"
                : etiquetaComp.includes("rota")
                  ? "temporal rota, sin comparación"
                  : etiquetaComp.includes("no tiene valores")
                    ? "anterior sin valores, sin comparación"
                    : etiquetaComp.startsWith("sin columna temporal")
                      ? "sin columna temporal"
                      : "sin periodo anterior";
        comparacion = '<span class="indicador-comparacion neutra" title="' +
          escapar(comp.etiqueta || "sin periodo anterior con el que comparar") +
          '">— ' + corta + "</span>";
      } else if (!ocultar) {
        const variacion = comp.variacion_absoluta || 0;
        const neutra = variacion === 0;
        const sube = variacion > 0;
        comparacion = '<span class="indicador-comparacion' +
          (neutra ? " neutra" : "") + '">' +
          (neutra ? "● " : sube ? "▲ " : "▼ ") +
          escapar(comp.variacion_formateada || "") +
          (comp.variacion_porcentual !== null && comp.variacion_porcentual !== undefined
            ? " (" + escapar(comp.variacion_porcentual.toLocaleString("es-ES",
                { minimumFractionDigits: 1, maximumFractionDigits: 1,
                  useGrouping: "always" })) + " %)"
            : "") + (neutra
            ? " igual que anterior"
            : " " + escapar((comp.etiqueta || "vs. periodo anterior")
                .replace("vs. periodo anterior", "vs. anterior"))) +
          "</span>";
      }
      return '<div class="pieza-indicador"><span class="indicador-valor">' +
        escapar(datos.valor_formateado || String(datos.valor)) + "</span>" +
        (datos.etiqueta ? '<span class="suave">' + escapar(datos.etiqueta) + "</span>" : "") +
        comparacion + "</div>";
    }
    if (pieza.tipo === "alerta") {
      const icono = datos.nivel === "rojo" ? "⛔" : datos.nivel === "ambar" ? "⚠" : "✓";
      const palabra = datos.nivel === "rojo" ? "Rojo" : datos.nivel === "ambar" ? "Ámbar" : "Verde";
      return '<div class="pieza-alerta nivel-' + escapar(datos.nivel || "ambar") +
        '"><strong>' + icono + " " + palabra + " · " + escapar(datos.mensaje || "") +
        "</strong>" + (datos.detalle ? "<p>" + escapar(datos.detalle) + "</p>" : "") + "</div>";
    }
    if (pieza.tipo === "grafico") {
      const notaMapa = datos.tipo_grafico === "mapa"
        ? '<p class="suave nota-mapa">' +
          ((datos.resumen || "").startsWith("Periodo elegido caducado")
            ? "Mapa pendiente: barras ordenadas, sin fingir el mapa."
            : "Mapa pendiente de productor geográfico: barras ordenadas, " +
              "sin fingir el mapa.") + "</p>"
        : "";
      const notaTexto = (datos.resumen || "").startsWith("Todo el rango")
        ? "Todo el rango: el filtro no recorta la tendencia."
        : datos.resumen;
      const notaTop = datos.resumen
        ? '<p class="suave nota-mapa" title="' + escapar(datos.resumen) + '">' +
          escapar(notaTexto) + "</p>" : "";
      return notaMapa + notaTop +
        '<div class="pieza-grafico" data-grafico-pieza="' + escapar(pieza.id) +
        '" role="img" aria-label="Gráfico «' + escapar(pieza.titulo) +
        '». Los valores exactos están en su tabla."></div>';
    }
    if (pieza.tipo === "tabla" && datos.columnas) {
      const filas = datos.filas || [];
      const cuentas = datos.cuentas || {};
      const total = cuentas.filas_entrada;
      const esMuestra = typeof total === "number" && total > filas.length;
      const resumenVisible = (datos.resumen || "").replace(
        /^El periodo elegido \(«[^»]*»\) ya no existe en los datos: se enseña todo el periodo, sin comparación\. /,
        "Periodo caducado: todo. ")
        .replace(/ de todo el periodo \(\d+ en la salida\)/, "");
      let html = (datos.resumen
        ? '<p class="suave resumen-detalle" title="' + escapar(datos.resumen) +
          '">' + escapar(resumenVisible) + "</p>" : "") +
        '<div class="tabla-envoltura" tabindex="0" role="region" aria-label="Tabla «' +
        escapar(pieza.titulo) + '">' +
        tablaHtml(datos.columnas, filas.slice(0, 8)) + "</div>";
      if (filas.length > 8 || esMuestra) {
        html += '<details class="pieza-detalle"><summary>' +
          (esMuestra
            ? "Ver la muestra guardada (" + filas.length + " de " +
              Number(total).toLocaleString("es-ES") + " filas)"
            : "Ver todas las filas (" + filas.length + ")") +
          '</summary><div class="tabla-envoltura" tabindex="0" ' +
          'role="region" aria-label="Tabla completa «' + escapar(pieza.titulo) +
          '">' + tablaHtml(datos.columnas, filas) + "</div></details>";
      }
      return html;
    }
    if (pieza.tipo === "filtro") {
      return '<p class="suave">Filtro de ' + escapar(datos.tipo_filtro || "") +
        ": vive en la barra de filtros de arriba.</p>";
    }
    return '<p class="suave">Pieza sin contenido que enseñar todavía.</p>';
  }
  function barraEdicion(pieza) {
    if (!PD.editando) {
      return '<button type="button" class="boton secundario boton-pieza-completa" ' +
        'data-completa="' + escapar(pieza.id) + '" aria-label="Pantalla completa: «' +
        escapar(pieza.titulo) + '" title="Pantalla completa">⛶</button>';
    }
    return '<div class="pieza-barra-edicion">' +
      '<span class="pieza-asa" aria-hidden="true">⠿ mover</span>' +
      '<label class="solo-lector" for="titulo-pieza-' + escapar(pieza.id) +
      '">Título de la pieza</label>' +
      '<input type="text" id="titulo-pieza-' + escapar(pieza.id) +
      '" maxlength="200" value="' + escapar(pieza.titulo) +
      '" data-titulo-pieza="' + escapar(pieza.id) + '">' +
      '<button type="button" class="boton secundario" data-modificar="' +
      escapar(pieza.id) + '">Modificar</button>' +
      '<button type="button" class="boton secundario" data-duplicar-pieza="' +
      escapar(pieza.id) + '">Duplicar</button>' +
      '<button type="button" class="boton secundario" data-bloquear="' +
      escapar(pieza.id) + '" aria-pressed="' + String(Boolean(pieza.bloqueada)) + '">' +
      (pieza.bloqueada ? "Desbloquear" : "Bloquear") + "</button>" +
      '<button type="button" class="boton secundario" data-completa="' +
      escapar(pieza.id) + '">Pantalla completa</button>' +
      '<button type="button" class="boton peligro" data-quitar-pieza="' +
      escapar(pieza.id) + '"' +
      (pieza.bloqueada
        ? ' disabled title="Bloqueada: desbloquéala primero para quitarla"'
        : "") + ">Quitar</button></div>";
  }
  function procedenciaHtml(pieza) {
    const procedencia = pieza.opciones && pieza.opciones.procedencia;
    if (!procedencia) return "";
    const exacta = pieza.datos && pieza.datos.tabla_exacta;
    return '<details class="procedencia"><summary>De dónde sale</summary>' +
      "<p>" + escapar(procedencia) + "</p>" +
      (exacta
        ? '<p><strong>Tabla exacta (' + (exacta.filas || []).length +
          ' filas)</strong></p><div class="tabla-envoltura" tabindex="0" ' +
          'role="region" aria-label="Tabla exacta">' +
          tablaHtml(exacta.columnas, exacta.filas) + "</div>"
        : "") + "</details>";
  }
  function htmlPieza(pieza) {
    return '<article class="tarjeta pieza-dashboard' +
      (pieza.opciones && pieza.opciones.arranque ? " pieza-arranque" : "") +
      (pieza.bloqueada ? " bloqueada" : "") +
      (PD.seleccionada === pieza.id ? " seleccionada" : "") +
      '" data-pieza="' + escapar(pieza.id) + '" tabindex="0" aria-label="Pieza «' +
      escapar(pieza.titulo) + '»">' +
      "<h3>" + escapar(pieza.titulo) +
      (pieza.informe_id ? ' <span class="chip-anadido">Añadido por ti</span>' : "") +
      (pieza.bloqueada ? ' <span class="etiqueta">bloqueada</span>' : "") + "</h3>" +
      barraEdicion(pieza) +
      '<div class="pieza-cuerpo">' +
      (pieza.informe_id ? contenidoInforme(pieza) : contenidoPropia(pieza)) +
      procedenciaHtml(pieza) +
      "</div></article>";
  }

  /* ---------- Gráficos ECharts ---------- */
  function pintarGraficos() {
    for (const grafico of PD.graficos) {
      try { grafico.__observador?.disconnect(); } catch (e) { /* ya fuera */ }
      try { grafico.dispose(); } catch (e) { /* ya fuera */ }
    }
    PD.graficos = [];
    if (!window.echarts) return;
    document.querySelectorAll("[data-grafico-pieza]").forEach((nodo) => {
      const pieza = piezaPorId(nodo.dataset.graficoPieza);
      if (!pieza) return;
      const datos = pieza.datos || {};
      const puntos = datos.puntos || [];
      // El gráfico sigue el tema de la app en todos los modos,
      // también en mando: nada de forzar oscuro sobre tema claro.
      const oscuro = document.documentElement.dataset.temaEfectivo === "oscuro";
      const grafico = window.echarts.init(nodo, oscuro ? "dark" : null);
      const categorias = [...new Set(puntos.map((p) => String(p.x)))];
      const seriesNombres = [...new Set(puntos.map((p) => p.serie || pieza.titulo))];
      let opcion;
      if (datos.tipo_grafico === "anillo") {
        const totalAnillo = puntos.reduce((suma, p) => suma + (Number(p.y) || 0), 0);
        opcion = { tooltip: {},
          series: [{ type: "pie", radius: ["28%", "44%"], center: ["50%", "50%"],
            label: { show: true, fontSize: 10, formatter: (param) =>
              param.name + "\n" + Number(param.value).toLocaleString("es-ES") +
              (totalAnillo ? " (" + (100 * param.value / totalAnillo)
                .toLocaleString("es-ES", { maximumFractionDigits: 1 }) + " %)" : "") },
            data: puntos.map((p) => ({ name: String(p.x), value: p.y })) }] };
      } else if (datos.tipo_grafico === "dispersion") {
        opcion = { xAxis: {}, yAxis: {}, tooltip: {},
          series: [{ type: "scatter", data: puntos.map((p) => [p.x, p.y]) }] };
      } else if (datos.tipo_grafico === "mapa_calor") {
        const ys = [...new Set(puntos.map((p) => String(p.y)))];
        opcion = { xAxis: { type: "category", data: categorias },
          yAxis: { type: "category", data: ys }, visualMap: { calculable: true },
          series: [{ type: "heatmap", data: puntos.map((p) =>
            [categorias.indexOf(String(p.x)), ys.indexOf(String(p.y)),
             (p.extras && p.extras.valor) || 0]) }] };
      } else {
        // Pieza baja (una pantalla a 768): pocas marcas en los ejes
        // y letra pequeña, o las etiquetas se apilan solapadas. La
        // tendencia enseña unas seis fechas en horizontal, no todas
        // en diagonal pisándose.
        const altoGrafico = nodo.clientHeight || 120;
        const esLinea = datos.tipo_grafico === "linea";
        opcion = {
          // containLabel ya reserva sitio para las etiquetas:
          // márgenes grandes además dejaban el plot en 10 px y las
          // barras como una raya contra el eje.
          grid: { top: esLinea ? 6 : 14, bottom: 2, left: 2, right: 10,
            containLabel: true },
          tooltip: {}, legend: seriesNombres.length > 1 ? {} : undefined,
          xAxis: { type: "category", data: categorias, boundaryGap: !esLinea,
            axisLabel: { fontSize: 9.5, hideOverlap: true,
              interval: esLinea
                ? Math.max(0, Math.ceil(categorias.length / 6) - 1)
                : categorias.length > 12
                  ? Math.ceil(categorias.length / 12) - 1 : 0,
              rotate: !esLinea && categorias.length > 6 ? 24 : 0,
              width: esLinea ? 74 : 64, overflow: "truncate",
              formatter: esLinea
                ? (valor) => String(valor).replace(/^Sem\. /, "")
                : undefined } },
          yAxis: { splitNumber: altoGrafico < 90 ? 1 : altoGrafico < 140 ? 2 : 3,
            // Aire sobre la barra mayor para su cifra: sin él la
            // etiqueta se corta contra el borde de la pieza.
            max: (() => {
              const mayor = Math.max(
                ...puntos.map((p) => Number(p.y) || 0), 0);
              if (!mayor) return undefined;
              const bruto = mayor * (esLinea ? 1.15 : 1.18);
              const paso = 10 ** Math.max(0, Math.floor(Math.log10(bruto)) - 1);
              return Math.ceil(bruto / paso) * paso;
            })(),
            axisLabel: { fontSize: 9.5, hideOverlap: true } },
          series: seriesNombres.map((nombre) => ({
            name: nombre,
            type: datos.tipo_grafico === "linea" ? "line" : "bar",
            // La cifra dentro de la barra, arriba: encima se
            // cortaba contra la nota en la pieza baja del mapa.
            // La cifra encima de la barra, fuera: dentro de una
            // barra corta (top 10 contra «Otros») no se leía.
            label: datos.tipo_grafico === "linea" ? undefined
              : { show: true, position: "top", fontSize: 9.5,
                  formatter: (param) =>
                  param.value === null || param.value === undefined
                    ? "sin datos"
                    : Number(param.value).toLocaleString("es-ES") },
            stack: datos.tipo_grafico === "barras_apiladas" ? "total" : undefined,
            data: categorias.map((categoria) => {
              const punto = puntos.find((p) => String(p.x) === categoria &&
                (p.serie || pieza.titulo) === nombre);
              return punto ? punto.y : null;
            }),
          })),
        };
      }
      // Sin animación: la cifra se lee al instante y ninguna
      // captura pilla las barras a medio crecer.
      opcion.animation = false;
      opcion.textStyle = {
        fontSize: Math.round(12 * (definicion().zoom || 1)) };
      grafico.setOption(opcion);
      PD.graficos.push(grafico);
      // La rejilla asienta su altura después de pintar: sin esto el
      // gráfico nace en el hueco mínimo y queda aplastado (barras
      // invisibles y etiquetas pisadas a 9 piezas).
      if (window.ResizeObserver) {
        const observador = new ResizeObserver(() => {
          try { grafico.resize(); } catch (e) { observador.disconnect(); }
        });
        observador.observe(nodo);
        grafico.__observador = observador;
      }
    });
  }

  /* ---------- Lienzo ---------- */
  function ordenLectura(lista) {
    return [...lista].sort((a, b) =>
      a.posicion.y - b.posicion.y || a.posicion.x - b.posicion.x);
  }
  function capitulosHistoria() {
    /* La historia se lee en capítulos siempre: si el panel trae
       textos de capítulo («1 · Qué pasó») mandan ellos; si no, el
       modo agrupa las piezas genéricas por la pregunta que responden. */
    const lista = ordenLectura(piezas());
    const esCapitulo = (pieza) =>
      pieza.tipo === "texto" && /^\d+\s*·/.test(pieza.titulo);
    if (lista.some(esCapitulo)) {
      const capitulos = [];
      // Un capítulo de texto sin piezas detrás también se lee: su
      // título y su intro son contenido (plantilla historia). Solo el
      // «Resumen» inicial vacío, antes del primer capítulo, no sale.
      let actual = { titulo: "Resumen", intro: "", piezas: [], deCapitulo: false };
      for (const pieza of lista) {
        if (esCapitulo(pieza)) {
          if (actual.deCapitulo || actual.piezas.length) capitulos.push(actual);
          actual = {
            titulo: pieza.titulo.replace(/^\d+\s*·\s*/, ""),
            intro: (pieza.datos && pieza.datos.texto) || "",
            piezas: [],
            deCapitulo: true,
          };
        } else {
          actual.piezas.push(pieza);
        }
      }
      if (actual.deCapitulo || actual.piezas.length) capitulos.push(actual);
      return capitulos;
    }
    const grupos = [
      ["Qué pasó", "Alertas y cifras con su comparación, primero.", ["alerta", "indicador"]],
      ["Por qué", "La evolución y el reparto que lo explican.", ["grafico"]],
      ["Qué mirar", "Conclusiones y lo que pide acción.", ["texto"]],
      ["El detalle", "La tabla donde se comprueba que las cifras cuadran.", ["tabla", "filtro"]],
    ];
    const usadas = new Set();
    const capitulos = grupos.map(([titulo, intro, tipos]) => {
      const delGrupo = lista.filter((pieza) => tipos.includes(pieza.tipo));
      delGrupo.forEach((pieza) => usadas.add(pieza.id));
      return { titulo, intro, piezas: delGrupo };
    }).filter((capitulo) => capitulo.piezas.length);
    const resto = lista.filter((pieza) => !usadas.has(pieza.id));
    if (resto.length) {
      capitulos.push({ titulo: "El detalle", intro: "", piezas: resto });
    }
    return capitulos;
  }
  function pintarLienzo() {
    const zona = $("dashboard-lienzo");
    if (!zona || !PD.panel) return;
    const modo = definicion().modo_vista;
    zona.className = "dashboard-lienzo modo-" + modo +
      (PD.editando ? " editando" : "");
    zona.style.setProperty("--zoom-panel", String(definicion().zoom || 1));
    pintarFiltros();
    if (PD.rejilla) { try { PD.rejilla.destroy(false); } catch (e) { /* sin rejilla */ } PD.rejilla = null; }
    if (!piezas().length) {
      const arranque = estado.dashboard && estado.dashboard.arranque;
      const primerPaso = arranque && !arranque.hay_datos && arranque.motivo
        ? arranque.motivo
        : "Compone la pantalla desde tus salidas finales en «Calcular», " +
          "envía un resultado desde el banco en «4 · Salida e informes» o " +
          "añade tu primera pieza: en minutos tienes un resumen para enseñar.";
      zona.innerHTML = '<div class="tarjeta dashboard-vacio"><h3>Panel en blanco</h3>' +
        "<p>" + escapar(primerPaso) + "</p>" +
        '<button type="button" class="boton" id="dashboard-vacio-anadir">' +
        (PD.editando ? "Añadir una pieza" : "Editar panel") + "</button></div>";
      const boton = $("dashboard-vacio-anadir");
      if (boton) boton.addEventListener("click", () => {
        if (PD.editando) abrirCatalogo();
        else $("dashboard-editar").click();
      });
      pintarInspector();
      // El aviso de panel largo es de este panel, no del anterior:
      // un lienzo en blanco (o corto) nunca lo hereda.
      declararUnaPantalla(zona);
      return;
    }
    if (modo === "historia" && !PD.editando) {
      zona.innerHTML = '<div class="dashboard-historia">' +
        capitulosHistoria().map((capitulo) =>
          '<section class="capitulo-historia"><h2>' +
          escapar(capitulo.titulo) + "</h2>" +
          (capitulo.intro ? '<p class="suave">' + escapar(capitulo.intro) + "</p>" : "") +
          capitulo.piezas.map(htmlPieza).join("") + "</section>").join("") +
        "</div>";
    } else {
      let lista = piezas();
      if (modo === "mando" && !PD.editando) {
        const ordenadas = [...piezas()].sort((a, b) =>
          (b.tipo === "alerta") - (a.tipo === "alerta") ||
          a.posicion.y - b.posicion.y || a.posicion.x - b.posicion.x);
        let x = 0; let y = 0; let altoFila = 0;
        lista = ordenadas.map((pieza) => {
          const ancho = pieza.tipo === "alerta" ? 12 : pieza.posicion.ancho;
          if (x + ancho > 12) { x = 0; y += altoFila; altoFila = 0; }
          const vista = { ...pieza, posicion: { x, y, ancho, alto: pieza.posicion.alto } };
          x += ancho; altoFila = Math.max(altoFila, pieza.posicion.alto);
          return vista;
        });
      }
      zona.innerHTML = '<div class="grid-stack" id="dashboard-rejilla">' +
        lista.map((pieza) =>
          '<div class="grid-stack-item" gs-id="' + escapar(pieza.id) +
          '" gs-x="' + pieza.posicion.x + '" gs-y="' + pieza.posicion.y +
          '" gs-w="' + pieza.posicion.ancho + '" gs-h="' + pieza.posicion.alto + '"' +
          (pieza.bloqueada ? ' gs-locked="true" gs-no-move="true" gs-no-resize="true"' : "") +
          '><div class="grid-stack-item-content">' + htmlPieza(pieza) +
          "</div></div>").join("") + "</div>";
      if (window.GridStack) {
        PD.rejilla = window.GridStack.init({
          column: 12,
          // En lectura la celda es compacta para que las plantillas
          // quepan en una pantalla también a 1366×768, con la cifra
          // y su comparación visibles. Editando, la celda crece: la
          // barra de edición de cada pieza necesita sitio sin tapar
          // ni recortar su contenido.
          cellHeight: (() => {
            const base = Math.round((modo === "mando" ? 42 : 52) *
              (definicion().zoom || 1) * (PD.editando ? 1.4 : 1));
            if (PD.editando || modo === "historia") return base;
            // El mapa compacta su celda para caber en la primera
            // pantalla (también con una propuesta aceptada), con
            // suelo legible: si ni así cabe, se declara largo.
            const filas = lista.reduce((max, pieza) =>
              Math.max(max, pieza.posicion.y + pieza.posicion.alto), 0);
            if (!filas) return base;
            const disponible = window.innerHeight -
              zona.getBoundingClientRect().top - 20;
            // La celda que cabe en una pantalla también con 9
            // piezas (11 filas), con suelo legible: si ni así
            // cabe, se declara panel largo.
            return Math.max(34,
              Math.min(base, Math.floor(disponible / filas)));
          })(),
          margin: 8,
          float: true,
          animate: !window.matchMedia("(prefers-reduced-motion: reduce)").matches,
          draggable: { handle: ".pieza-asa" },
          resizable: { handles: "se" },
          staticGrid: !PD.editando,
        }, "#dashboard-rejilla");
        PD.rejilla.on("change", (_evento, nodos) => {
          if (!PD.editando) return;
          fotoParaDeshacer();
          for (const nodo of nodos || []) {
            const pieza = piezaPorId(nodo.id);
            if (pieza && !pieza.bloqueada) {
              pieza.posicion = { x: nodo.x, y: nodo.y, ancho: nodo.w, alto: nodo.h };
            }
          }
          programarGuardado("Mover o redimensionar piezas");
        });
      }
    }
    enlazarPiezas(zona);
    pintarGraficos();
    // ECharts nace antes de que la rejilla asiente su altura: al
    // siguiente frame cada gráfico se ajusta a su hueco real.
    requestAnimationFrame(() => {
      for (const grafico of PD.graficos) {
        try { grafico.resize(); } catch (e) { /* ya fuera */ }
      }
    });
    pintarInspector();
    actualizarDeshacer();
    declararUnaPantalla(zona);
  }
  function pintarFiltros() {
    const barra = $("dashboard-filtros");
    if (!barra) return;
    const filtros = definicion().filtros || [];
    barra.hidden = !filtros.length;
    const quitar = (filtro) => PD.editando
      ? '<button type="button" class="boton secundario" data-quitar-filtro="' +
        escapar(filtro.id) + '">Quitar filtro</button>' : "";
    barra.innerHTML = "<strong>Filtros</strong>" + filtros.map((filtro) => {
      const datos = filtro.datos || {};
      // Filtro roto (p. ej. afectada inexistente): su aviso se ve
      // en la barra, nunca un «Sin filtrar» en silencio.
      if (datos.aviso) {
        return '<span class="filtro-aviso" role="alert">⚠ ' +
          escapar(filtro.titulo) + ": " + escapar(datos.texto || "") +
          "</span>" + quitar(filtro);
      }
      if (datos.tipo_filtro === "rango") {
        const limites = datos.limites || {};
        const sel = datos.seleccion || {};
        const paso = limites.paso ? ' step="' + limites.paso + '"' : "";
        return '<span class="filtro-rango"><strong>' + escapar(filtro.titulo) +
          "</strong> entre " + escapar(String(limites.minimo)) + " y " +
          escapar(String(limites.maximo)) +
          ' <label>desde <input type="number" data-filtro-rango-desde="' +
          escapar(filtro.id) + '" min="' + limites.minimo + '" max="' +
          limites.maximo + '"' + paso + ' value="' +
          (sel.desde !== undefined ? sel.desde : "") + '"></label>' +
          ' <label>hasta <input type="number" data-filtro-rango-hasta="' +
          escapar(filtro.id) + '" min="' + limites.minimo + '" max="' +
          limites.maximo + '"' + paso + ' value="' +
          (sel.hasta !== undefined ? sel.hasta : "") + '"></label>' +
          (datos.seleccion
            ? ' <button type="button" class="boton secundario" ' +
              'data-filtro-limpiar="' + escapar(filtro.id) +
              '">Sin filtrar</button>' : "") + "</span>" + quitar(filtro);
      }
      if (datos.tipo_filtro === "categoria") {
        const elegidas = Array.isArray(datos.seleccion)
          ? datos.seleccion.map(String) : [];
        return '<span class="filtro-categoria"><strong>' +
          escapar(filtro.titulo) + "</strong> " +
          (datos.opciones || []).map((opcion) =>
            '<label><input type="checkbox" data-filtro-categoria="' +
            escapar(filtro.id) + '" value="' + escapar(String(opcion.valor)) +
            '"' + (elegidas.includes(String(opcion.valor)) ? " checked" : "") +
            "> " + escapar(opcion.etiqueta) + "</label>").join(" ") +
          (elegidas.length ? "" : ' <span class="suave">(todas)</span>') +
          "</span>" + quitar(filtro);
      }
      const listaOpciones = datos.opciones || [];
      const hayTodo = listaOpciones.some((opcion) =>
        String(opcion.valor) === "todo");
      // Sin selección guardada, «Todo» es lo que se enseña: se
      // marca esa opción, sin un «Sin filtrar» que la duplique.
      const seleccionEfectiva = datos.seleccion === null ||
        datos.seleccion === undefined || datos.seleccion === ""
        ? (hayTodo ? "todo" : "") : String(datos.seleccion);
      const caducada = seleccionEfectiva &&
        !listaOpciones.some((opcion) =>
          String(opcion.valor) === seleccionEfectiva);
      const opciones = (caducada
        ? '<option value="' + escapar(seleccionEfectiva) + '" selected>' +
          "El periodo elegido («" + escapar(seleccionEfectiva) +
          "») ya no existe: se enseña todo</option>" : "") +
        listaOpciones.map((opcion) =>
          '<option value="' + escapar(String(opcion.valor)) + '"' +
          (seleccionEfectiva === String(opcion.valor) ? " selected" : "") +
          ">" + escapar(opcion.etiqueta) + "</option>").join("");
      const opcionElegida = listaOpciones.find((opcion) =>
        String(opcion.valor) === seleccionEfectiva);
      const esCaducada = caducada || Boolean(opcionElegida &&
        String(opcionElegida.etiqueta).includes("(caducado)"));
      const avisoFiltro = (datos.avisos || [])[0] || "";
      return "<label>" + escapar(filtro.titulo) +
        ' <select data-filtro-panel="' + escapar(filtro.id) + '"' +
        (esCaducada ? ' class="filtro-caducado"' : "") +
        (avisoFiltro ? ' title="' + escapar(avisoFiltro) + '"' : "") + ">" +
        (hayTodo ? "" : '<option value="">Sin filtrar</option>') +
        opciones + "</select></label>" +
        quitar(filtro);
    }).join("") + (filtros.length &&
        !filtros.some((f) => f.opciones && f.opciones.arranque)
      ? '<span class="suave">La selección se guarda con el panel; el recálculo ' +
        "de las piezas afectadas llega en la fase de interacción.</span>" : "");
    barra.querySelectorAll("[data-filtro-panel]").forEach((selector) =>
      selector.addEventListener("change", async () => {
        const filtroActual = definicion().filtros.find(
          (f) => f.id === selector.dataset.filtroPanel);
        const esArranque = filtroActual && filtroActual.opciones &&
          filtroActual.opciones.arranque;
        cambiar((def) => {
          const filtro = def.filtros.find((f) => f.id === selector.dataset.filtroPanel);
          if (filtro) filtro.datos.seleccion = selector.value || null;
        }, "Cambiar periodo");
        if (esArranque) {
          // El periodo recalcula las cifras en el servidor desde la
          // salida: se guarda y se vuelve a cargar el panel.
          if (await asegurarPanelGuardado()) await cargarInformes();
        }
      }));
    barra.querySelectorAll("[data-filtro-categoria]").forEach((casilla) =>
      casilla.addEventListener("change", () => {
        const marcadas = [...barra.querySelectorAll(
          '[data-filtro-categoria="' + CSS.escape(casilla.dataset.filtroCategoria) +
          '"]:checked')].map((c) => {
            const filtro = definicion().filtros.find(
              (f) => f.id === casilla.dataset.filtroCategoria);
            const opcion = ((filtro && filtro.datos.opciones) || [])
              .find((o) => String(o.valor) === c.value);
            return opcion ? opcion.valor : c.value;
          });
        cambiar((def) => {
          const filtro = def.filtros.find(
            (f) => f.id === casilla.dataset.filtroCategoria);
          if (filtro) filtro.datos.seleccion = marcadas.length ? marcadas : null;
        }, "Cambiar filtro");
      }));
    const guardarRango = (idFiltro) => {
      const desde = barra.querySelector(
        '[data-filtro-rango-desde="' + CSS.escape(idFiltro) + '"]');
      const hasta = barra.querySelector(
        '[data-filtro-rango-hasta="' + CSS.escape(idFiltro) + '"]');
      if (!desde || !hasta || desde.value === "" || hasta.value === "") return;
      cambiar((def) => {
        const filtro = def.filtros.find((f) => f.id === idFiltro);
        if (filtro) filtro.datos.seleccion = {
          desde: Number(desde.value), hasta: Number(hasta.value) };
      }, "Cambiar filtro");
    };
    barra.querySelectorAll("[data-filtro-rango-desde],[data-filtro-rango-hasta]")
      .forEach((entrada) => entrada.addEventListener("change", () =>
        guardarRango(entrada.dataset.filtroRangoDesde ||
          entrada.dataset.filtroRangoHasta)));
    barra.querySelectorAll("[data-filtro-limpiar]").forEach((boton) =>
      boton.addEventListener("click", () => {
        cambiar((def) => {
          const filtro = def.filtros.find(
            (f) => f.id === boton.dataset.filtroLimpiar);
          if (filtro) filtro.datos.seleccion = null;
        }, "Cambiar filtro");
      }));
    barra.querySelectorAll("[data-quitar-filtro]").forEach((boton) =>
      boton.addEventListener("click", () => {
        cambiar((def) => {
          def.filtros = def.filtros.filter((f) => f.id !== boton.dataset.quitarFiltro);
        }, "Quitar filtro");
      }));
  }
  function declararUnaPantalla(zona) {
    // Resumen y plantillas nacen en una pantalla; un panel libre
    // puede crecer (libertad de composición), pero se declara.
    const aviso = $("dashboard-una-pantalla");
    if (!aviso) return;
    // El propio aviso ocupa una fila de la barra y empuja el lienzo:
    // se mide sin su altura, o un panel que cabe seguiría declarado
    // largo por el aviso heredado del panel anterior.
    const altoAviso = aviso.hidden
      ? 0 : aviso.getBoundingClientRect().height + 10;
    const fin = zona.getBoundingClientRect().bottom + window.scrollY -
      altoAviso;
    const crece = !PD.editando && piezas().length &&
      fin > window.innerHeight + 4;
    aviso.hidden = !crece;
    if (crece) {
      aviso.textContent = "Panel largo: crece más de una pantalla y se " +
        "lee bajando (libertad de composición). El resumen en una " +
        "pantalla es la plantilla «Resumen para enseñar».";
    }
  }
  const NOMBRES_TIPO = {
    indicador: "Indicador", grafico: "Gráfico", tabla: "Tabla de detalle",
    texto: "Texto", alerta: "Alerta", filtro: "Filtro",
  };
  function pintarInspector() {
    const zona = $("dashboard-inspector");
    if (!zona) return;
    // El inspector es un control de composición del taller: solo al
    // editar. En lectura el panel se lee sin controles de composición,
    // también en modo taller. Fuera del taller no aparece.
    const visible = definicion().modo_vista === "taller" && PD.editando;
    zona.hidden = !visible;
    if (!visible) return;
    let pieza = piezaPorId(PD.seleccionada);
    if (!pieza && piezas().length) {
      pieza = ordenLectura(piezas())[0];
      PD.seleccionada = pieza.id;
    }
    if (!pieza) {
      zona.innerHTML = "<h3>Inspector</h3><p class='suave'>Añade una pieza " +
        "editando el panel y aquí verás su título, posición, tamaño y bloqueo.</p>";
      return;
    }
    const editable = PD.editando;
    const posicionBloqueada = !editable || pieza.bloqueada;
    const origen = pieza.informe_id
      ? "Resultado enviado al dashboard"
      : "Pieza propia del panel";
    zona.innerHTML = "<h3>Inspector · " + escapar(pieza.titulo) + "</h3>" +
      '<p class="suave inspector-origen">' +
      escapar(NOMBRES_TIPO[pieza.tipo] || pieza.tipo) + " · " + origen +
      (editable ? "" : " · Estás leyendo: pulsa «Editar panel» para ajustar.") +
      "</p>" +
      '<label>Título <input type="text" maxlength="200" value="' +
      escapar(pieza.titulo) + '" data-inspector-titulo' +
      (editable ? "" : " disabled") + "></label>" +
      ["x", "y", "ancho", "alto"].map((campo) =>
        '<label>' + campo + ' <input type="number" min="0" max="24" value="' +
        pieza.posicion[campo] + '" data-inspector="' + campo + '"' +
        (posicionBloqueada ? " disabled" : "") + "></label>").join("") +
      '<label><input type="checkbox" data-inspector-bloqueada' +
      (pieza.bloqueada ? " checked" : "") + (editable ? "" : " disabled") +
      "> Bloqueada</label>" +
      (pieza.bloqueada
        ? '<p class="suave">Bloqueada: ni el lienzo ni el servidor la ' +
          "mueven ni la redimensionan. Desbloquéala para colocarla.</p>" : "") +
      (editable
        ? '<span class="fila-botones">' +
          '<button type="button" class="boton secundario" data-inspector-modificar>' +
          "Modificar</button>" +
          '<button type="button" class="boton secundario" data-inspector-duplicar>' +
          "Duplicar</button></span>"
        : "");
    const titulo = zona.querySelector("[data-inspector-titulo]");
    if (titulo) titulo.addEventListener("change", () => {
      const nuevo = titulo.value.trim();
      if (!nuevo) { mensaje("mensaje-informes", "Pon un título a la pieza.", "fallo"); return; }
      cambiar((def) => {
        const destino = def.piezas.find((p) => p.id === pieza.id);
        if (destino) destino.titulo = nuevo;
      }, "Renombrar pieza en el inspector");
    });
    zona.querySelectorAll("[data-inspector]").forEach((entrada) =>
      entrada.addEventListener("change", () => {
        cambiar((def) => {
          const destino = def.piezas.find((p) => p.id === pieza.id);
          if (destino && !destino.bloqueada) {
            destino.posicion[entrada.dataset.inspector] = Number(entrada.value);
          }
        }, "Ajustar pieza en el inspector");
      }));
    const casilla = zona.querySelector("[data-inspector-bloqueada]");
    if (casilla) casilla.addEventListener("change", () => {
      cambiar((def) => {
        const destino = def.piezas.find((p) => p.id === pieza.id);
        if (destino) destino.bloqueada = casilla.checked;
      }, "Bloquear o desbloquear pieza");
    });
    const modificar = zona.querySelector("[data-inspector-modificar]");
    if (modificar) modificar.addEventListener("click", () => abrirModificar(pieza.id));
    const duplicar = zona.querySelector("[data-inspector-duplicar]");
    if (duplicar) duplicar.addEventListener("click", () => duplicarPieza(pieza.id));
  }
  async function duplicarPieza(piezaId) {
    // Primero lo pendiente: duplicar durante el debounce no puede
    // revertir la edición que aún no había llegado al servidor.
    if (!await asegurarPanelGuardado()) return;
    try {
      fotoParaDeshacer();
      const base = JSON.parse(JSON.stringify(PD.panel));
      const clave = claveGuardado(estado.proyectoId, PD.panel.id);
      const revision = PD.revisiones.get(clave) || 0;
      const respuesta = await apiJson(rutaPaneles() + "/" +
        encodeURIComponent(PD.panel.id) + "/piezas/" +
        encodeURIComponent(piezaId) + "/duplicar", "POST", {});
      // Editar mientras duplicar espera no pierde la edición.
      adoptarRespuestaServidor(base, clave, revision, respuesta);
      pintarLienzo();
      marcarGuardado("Pieza duplicada y guardada.");
    } catch (error) { mensaje("mensaje-informes", error.message, "fallo"); }
  }
  function compactarTrasBorrar(def) {
    // Borrar no deja huecos: gravedad hacia arriba hasta punto
    // fijo y, si una pieza queda encajada bajo otra, se corre a
    // la izquierda cuando eso le permite subir. Las bloqueadas
    // no se mueven y actúan de suelo.
    const solapan = (a, b) => a.x < b.x + b.ancho && b.x < a.x + a.ancho &&
      a.y < b.y + b.alto && b.y < a.y + a.alto;
    const choca = (pieza, posicion) => def.piezas.some((otra) =>
      otra !== pieza && solapan(posicion, otra.posicion));
    let cambio = true;
    while (cambio) {
      cambio = false;
      const ordenadas = [...def.piezas].sort((a, b) =>
        a.posicion.y - b.posicion.y || a.posicion.x - b.posicion.x);
      for (const pieza of ordenadas) {
        if (pieza.bloqueada) continue;
        while (pieza.posicion.y > 0 &&
            !choca(pieza, { ...pieza.posicion, y: pieza.posicion.y - 1 })) {
          pieza.posicion.y -= 1;
          cambio = true;
        }
        // Encajada: probar columnas a la izquierda desde las que
        // sí pueda subir; solo se mueve si gana altura.
        for (let x = pieza.posicion.x - 1; x >= 0; x -= 1) {
          const candidata = { ...pieza.posicion, x };
          if (!choca(pieza, candidata) &&
              !choca(pieza, { ...candidata, y: candidata.y - 1 }) &&
              candidata.y > 0) {
            pieza.posicion.x = x;
            cambio = true;
            break;
          }
        }
      }
    }
  }
  function quitarPieza(piezaId) {
    cambiar((def) => {
      def.piezas = def.piezas.filter((p) => p.id !== piezaId);
      compactarTrasBorrar(def);
    }, "Quitar pieza");
  }
  function enlazarPiezas(zona) {
    zona.querySelectorAll("[data-pieza]").forEach((tarjeta) => {
      tarjeta.addEventListener("click", () => {
        PD.seleccionada = tarjeta.dataset.pieza;
        zona.querySelectorAll("[data-pieza]").forEach((otra) =>
          otra.classList.toggle("seleccionada", otra === tarjeta));
        pintarInspector();
      });
    });
    zona.querySelectorAll("[data-descargar-pdf]").forEach((boton) =>
      boton.addEventListener("click", (evento) => {
        evento.stopPropagation();
        exportarCopia(boton.dataset.descargarPdf, "pdf");
      }));
    zona.querySelectorAll("[data-editar-informe]").forEach((boton) =>
      boton.addEventListener("click", (evento) => {
        evento.stopPropagation();
        editarInforme(boton.dataset.editarInforme);
      }));
    zona.querySelectorAll("[data-ir-trabajo]").forEach((boton) =>
      boton.addEventListener("click", () => mostrarEtapa("trabajo")));
    zona.querySelectorAll("[data-exportar-copia]").forEach((boton) =>
      boton.addEventListener("click", (evento) => {
        evento.stopPropagation();
        exportarCopia(boton.dataset.exportarCopia, boton.dataset.formato);
      }));
    zona.querySelectorAll("[data-copia-bd]").forEach((boton) =>
      boton.addEventListener("click", (evento) => {
        evento.stopPropagation();
        abrirCopiaBd(boton.dataset.copiaBd);
      }));
    zona.querySelectorAll("[data-ver-pieza-banco]").forEach((boton) =>
      boton.addEventListener("click", (evento) => {
        evento.stopPropagation();
        estado.bancoPiezaPendiente = boton.dataset.verPiezaBanco;
        mostrarEtapa("salida");
      }));
    zona.querySelectorAll("[data-completa]").forEach((boton) =>
      boton.addEventListener("click", (evento) => {
        evento.stopPropagation();
        const tarjeta = zona.querySelector(
          '[data-pieza="' + CSS.escape(boton.dataset.completa) + '"]');
        if (tarjeta && tarjeta.requestFullscreen) tarjeta.requestFullscreen();
      }));
    zona.querySelectorAll("[data-titulo-pieza]").forEach((entrada) =>
      entrada.addEventListener("change", () => {
        const titulo = entrada.value.trim();
        if (!titulo) { mensaje("mensaje-informes", "Pon un título a la pieza.", "fallo"); return; }
        cambiar((def) => {
          const destino = def.piezas.find((p) => p.id === entrada.dataset.tituloPieza);
          if (destino) destino.titulo = titulo;
        }, "Renombrar pieza");
      }));
    zona.querySelectorAll("[data-quitar-pieza]").forEach((boton) =>
      boton.addEventListener("click", () => {
        const pieza = piezaPorId(boton.dataset.quitarPieza);
        if (!confirm("¿Quitar del dashboard «" + (pieza ? pieza.titulo : "") +
          "» en este panel? El resultado sigue en el proyecto y podrás " +
          "volver a añadirlo.")) return;
        quitarPieza(boton.dataset.quitarPieza);
      }));
    zona.querySelectorAll("[data-bloquear]").forEach((boton) =>
      boton.addEventListener("click", () => {
        cambiar((def) => {
          const destino = def.piezas.find((p) => p.id === boton.dataset.bloquear);
          if (destino) destino.bloqueada = !destino.bloqueada;
        }, "Bloquear o desbloquear pieza");
      }));
    zona.querySelectorAll("[data-duplicar-pieza]").forEach((boton) =>
      boton.addEventListener("click", () =>
        duplicarPieza(boton.dataset.duplicarPieza)));
    zona.querySelectorAll("[data-modificar]").forEach((boton) =>
      boton.addEventListener("click", () => abrirModificar(boton.dataset.modificar)));
  }

  /* ---------- Catálogo emergente por tareas ---------- */
  function huecoLibre(ancho, alto) {
    // Primer hueco libre de la rejilla (lectura): una propuesta
    // aceptada nace en pantalla compactando, no debajo del mapa.
    const ocupadas = piezas().map((p) => p.posicion);
    const libre = (x, y) => !ocupadas.some((o) =>
      x < o.x + o.ancho && o.x < x + ancho && y < o.y + o.alto && o.y < y + alto);
    const fondo = ocupadas.reduce((max, o) => Math.max(max, o.y + o.alto), 0);
    for (let y = 0; y <= fondo; y += 1) {
      for (let x = 0; x + ancho <= 12; x += 1) {
        if (libre(x, y)) return { x, y, ancho, alto };
      }
    }
    return { x: 0, y: fondo, ancho, alto };
  }
  function anadirPieza(pieza) {
    cambiar((def) => { def.piezas.push(pieza); }, "Añadir pieza");
    PD.seleccionada = pieza.id;
    anunciar("Pieza «" + pieza.titulo + "» añadida al panel.");
  }
  function idNuevo(prefijo) {
    return prefijo + "-" + Math.random().toString(36).slice(2, 10);
  }
  function idPiezaInforme(informeId) {
    const base = "informe-" + String(informeId).replace(/[^A-Za-z0-9_-]/g, "-").slice(0, 70);
    const usados = new Set(piezas().map((p) => p.id));
    let id = base;
    let sufijo = 2;
    while (usados.has(id)) { id = base.slice(0, 76) + "-" + sufijo; sufijo += 1; }
    return id;
  }
  function abrirCatalogo() {
    const dialogo = $("dialogo-catalogo-dashboard");
    const informes = (estado.dashboard && estado.dashboard.informes) || [];
    const enPanel = new Set(piezas().map((p) => p.informe_id).filter(Boolean));
    const disponibles = informes.filter((i) => !enPanel.has(i.id));
    $("catalogo-dashboard-informes").innerHTML = disponibles.length
      ? disponibles.map((informe) =>
          '<button type="button" class="boton secundario" data-anadir-informe="' +
          escapar(informe.id) + '">' + escapar(informe.nombre) + "</button>").join("")
      : '<p class="suave">No hay resultados enviados fuera del panel. ' +
        "Constrúyelos en el banco de «4 · Salida e informes» y envíalos aquí.</p>";
    dialogo.querySelectorAll("[data-anadir-informe]").forEach((boton) =>
      boton.addEventListener("click", () => {
        const informe = informes.find((i) => i.id === boton.dataset.anadirInforme);
        anadirPieza({
          // Id de pieza saneado y único; la referencia al informe va
          // tal cual, que sanearla rompería el enlace con su tarjeta.
          id: idPiezaInforme(informe.id), tipo: "tabla", titulo: informe.nombre,
          posicion: huecoLibre(6, 4), bloqueada: false,
          informe_id: informe.id, datos: {}, opciones: {},
        });
        dialogo.close();
      }));
    if (!dialogo.open) dialogo.showModal();
  }
  function anadirPropia(clave) {
    const plantillas = {
      indicador: { tipo: "indicador", titulo: "Cifra importante",
        // 4×3: cifra, etiqueta y comparación visibles sin scroll
        // interno, también con la barra de edición encima.
        posicion: huecoLibre(4, 3),
        datos: { valor: 0, valor_anterior: 0, formato: "numero",
          etiqueta: "Edítala en «Modificar»" } },
      grafico: { tipo: "grafico", titulo: "Cómo va en el tiempo",
        posicion: huecoLibre(6, 4),
        datos: { avisos: [], supuestos: [], resumen: null, cuentas: null,
          cifra: null, tipo_grafico: "linea", columna_x: "Periodo",
          columna_y: "Valor", columna_grupo: null, extras: {},
          tabla_exacta: null,
          puntos: [{ x: "Ene", y: 0, serie: null, extras: {} },
                   { x: "Feb", y: 0, serie: null, extras: {} }] } },
      tabla: { tipo: "tabla", titulo: "Detalle", posicion: huecoLibre(6, 4),
        datos: { avisos: [], supuestos: [], resumen: null, cuentas: null,
          cifra: null, columnas: [{ nombre: "Concepto", tipo: "texto" },
            { nombre: "Valor", tipo: "numero" }],
          filas: [{ Concepto: "Ejemplo", Valor: 0 }] } },
      alerta: { tipo: "alerta", titulo: "Que me avise", posicion: huecoLibre(6, 2),
        datos: { nivel: "ambar", mensaje: "Escribe qué hay que mirar",
          detalle: "El semáforo avisa con icono, palabra y color." } },
      texto: { tipo: "texto", titulo: "Conclusión", posicion: huecoLibre(12, 2),
        datos: { texto: "Escribe la conclusión en lenguaje de negocio." } },
    };
    if (clave === "filtro") {
      cambiar((def) => {
        def.filtros = def.filtros || [];
        def.filtros.push({
          id: idNuevo("filtro"), tipo: "filtro", titulo: "Periodo",
          posicion: { x: 0, y: 0, ancho: 3, alto: 2 }, bloqueada: false,
          informe_id: null,
          datos: { tipo_filtro: "periodo", seleccion: null, afectadas: [],
            opciones: [{ valor: "30d", etiqueta: "Últimos 30 días" },
                       { valor: "mes", etiqueta: "Este mes" },
                       { valor: "trimestre", etiqueta: "Este trimestre" }] },
          opciones: {},
        });
      }, "Añadir filtro");
      return;
    }
    const base = plantillas[clave];
    if (base) anadirPieza({ ...base, id: idNuevo(clave), bloqueada: false,
      informe_id: null, opciones: {} });
  }

  /* ---------- Modificar pieza ---------- */
  function abrirModificar(piezaId) {
    const pieza = piezaPorId(piezaId);
    if (!pieza) return;
    PD.seleccionada = piezaId;
    const dialogo = $("dialogo-modificar-pieza");
    const datos = pieza.datos || {};
    let campos = "";
    if (pieza.informe_id) {
      campos = '<p class="suave">La cifra la calcula su resultado enviado; ' +
        "aquí solo cambias cómo se presenta en el panel. Modificar la " +
        "pieza desde su productor llega en la fase de interacción (F3).</p>";
    } else if (pieza.tipo === "texto") {
      campos = '<label>Texto<textarea id="modificar-texto" rows="4">' +
        escapar(datos.texto || "") + "</textarea></label>";
    } else if (pieza.tipo === "alerta") {
      campos = '<label>Nivel<select id="modificar-nivel">' +
        ["verde", "ambar", "rojo"].map((nivel) =>
          '<option value="' + nivel + '"' +
          (datos.nivel === nivel ? " selected" : "") + ">" + nivel + "</option>").join("") +
        '</select></label><label>Mensaje<input id="modificar-mensaje" value="' +
        escapar(datos.mensaje || "") + '"></label>' +
        '<label>Detalle<input id="modificar-detalle" value="' +
        escapar(datos.detalle || "") + '"></label>';
    } else if (pieza.tipo === "indicador") {
      campos = '<label>Valor<input id="modificar-valor" type="number" step="any" value="' +
        escapar(String(datos.valor ?? 0)) + '"></label>' +
        '<label>Valor anterior u objetivo<input id="modificar-anterior" ' +
        'type="number" step="any" value="' +
        escapar(String((datos.comparacion || {}).valor_anterior ?? 0)) + '"></label>' +
        '<label>Formato<select id="modificar-formato">' +
        ["numero", "moneda", "porcentaje"].map((formato) =>
          '<option value="' + formato + '"' +
          (datos.formato === formato ? " selected" : "") + ">" + formato +
          "</option>").join("") + "</select></label>";
    } else {
      campos = '<p class="suave">Esta pieza se alimenta de su productor; ' +
        "moverla, redimensionarla, bloquearla y renombrarla ya es " +
        "componerla. Modificarla desde su productor llega en la fase " +
        "de interacción (F3).</p>";
    }
    $("modificar-pieza-campos").innerHTML = campos;
    $("modificar-pieza-titulo").textContent = "Modificar «" + pieza.titulo + "»";
    dialogo.dataset.pieza = piezaId;
    if (!dialogo.open) dialogo.showModal();
  }
  function guardarModificar() {
    const dialogo = $("dialogo-modificar-pieza");
    const piezaId = dialogo.dataset.pieza;
    cambiar((def) => {
      const destino = def.piezas.find((p) => p.id === piezaId);
      if (!destino || destino.informe_id) return;
      if (destino.tipo === "texto") {
        destino.datos = { texto: $("modificar-texto").value };
      } else if (destino.tipo === "alerta") {
        destino.datos = { nivel: $("modificar-nivel").value,
          mensaje: $("modificar-mensaje").value,
          detalle: $("modificar-detalle").value || null };
      } else if (destino.tipo === "indicador") {
        const valor = Number($("modificar-valor").value);
        const anterior = Number($("modificar-anterior").value);
        const formato = $("modificar-formato").value;
        const decimales = formato === "porcentaje" ? 1 : 2;
        // useGrouping «always»: en es-ES el agrupado por defecto
        // omite el separador en cifras de cuatro dígitos («1234,5»)
        // y el servidor normaliza a «1.234,5»; el formato local
        // tiene que decir lo mismo que el guardado.
        const formatear = (n, conSigno) => n.toLocaleString("es-ES", {
          minimumFractionDigits: decimales, maximumFractionDigits: decimales,
          useGrouping: "always",
          signDisplay: conSigno ? "always" : "auto" }) +
          (formato === "moneda" ? " €" : formato === "porcentaje" ? " %" : "");
        // Formateado local inmediato: la cifra se lee bien sin
        // esperar a que el servidor normalice y se repinte.
        destino.datos = { valor, valor_anterior: anterior, formato,
          // La moneda solo viaja con formato moneda.
          moneda: formato === "moneda" ? "EUR" : null,
          etiqueta: (destino.datos || {}).etiqueta || null,
          valor_formateado: formatear(valor, false),
          comparacion: { valor_anterior: anterior,
            variacion_absoluta: valor - anterior,
            variacion_formateada: formatear(valor - anterior, true),
            variacion_porcentual: anterior
              ? (valor - anterior) / Math.abs(anterior) * 100 : null,
            etiqueta: "vs. periodo anterior" } };
      }
    }, "Modificar pieza");
    dialogo.close();
  }

  /* ---------- Barra del panel: pestañas y acciones ---------- */
  function limpiarMensajeHeredado() {
    // El mensaje (con el título del panel anterior dentro) y el
    // «guardado» son del panel que se estaba mirando: al cambiar de
    // panel o de proyecto no se heredan.
    const caja = $("mensaje-informes");
    if (caja) { caja.textContent = ""; caja.className = "mensaje"; }
    marcarGuardado("");
    const aviso = $("dashboard-una-pantalla");
    if (aviso) aviso.hidden = true;
  }
  function pintarPestanas() {
    const zona = $("dashboard-paneles");
    if (!zona || !estado.dashboard) return;
    const paneles = estado.dashboard.paneles || [];
    zona.innerHTML = paneles.map((panel) =>
      '<button type="button" class="boton secundario pestana-panel' +
      (PD.panel && panel.id === PD.panel.id ? " activa" : "") +
      '" data-panel="' + escapar(panel.id) + '" aria-pressed="' +
      String(Boolean(PD.panel && panel.id === PD.panel.id)) + '">' +
      escapar(panel.nombre) + "</button>").join("");
    zona.querySelectorAll("[data-panel]").forEach((boton) =>
      boton.addEventListener("click", () => {
        const panel = paneles.find((p) => p.id === boton.dataset.panel);
        if (panel) {
          const pendiente = PD.pendientes.get(
            claveGuardado(estado.proyectoId, panel.id));
          PD.panel = JSON.parse(JSON.stringify(
            pendiente ? pendiente.panel : panel));
          PD.historial = [];
          PD.seleccionada = null;
          limpiarMensajeHeredado();
          pintarTodo();
        }
      }));
    const titulo = $("dashboard-nombre-panel");
    if (titulo && PD.panel && document.activeElement !== titulo) {
      titulo.value = PD.panel.nombre;
    }
    const modo = $("dashboard-modo");
    if (modo && PD.panel) modo.value = definicion().modo_vista;
    const zoom = $("dashboard-zoom");
    if (zoom && PD.panel) zoom.value = String(definicion().zoom || 1);
  }
  function pintarTodo() {
    pintarPestanas();
    pintarContexto();
    pintarPropuestas();
    // La guía entra o se va antes de medir el lienzo: la celda
    // compacta con la cabecera real, no con la del panel anterior.
    quizaPrimeraVisita();
    pintarLienzo();
    const botonEditar = $("dashboard-editar");
    if (botonEditar) {
      botonEditar.textContent = PD.editando ? "Terminar de editar" : "Editar panel";
      botonEditar.setAttribute("aria-pressed", String(PD.editando));
    }
    document.querySelectorAll(".solo-edicion-dashboard").forEach((nodo) => {
      nodo.hidden = !PD.editando;
    });
  }
  async function accionPanel(accion) {
    try {
      if (accion === "nuevo") { abrirPlantillas(); return; }
      if (!await asegurarPanelGuardado()) return;
      if (accion === "duplicar") {
        const copia = await apiJson(rutaPaneles() + "/" +
          encodeURIComponent(PD.panel.id) + "/duplicar", "POST", {});
        mensaje("mensaje-informes", "Panel duplicado: «" + copia.nombre + "».", "exito");
        await cargarInformes();
      } else if (accion === "borrar") {
        if (!confirm("¿Borrar el panel «" + PD.panel.nombre +
          "»? Sus piezas y su historial de versiones se van con él; " +
          "los resultados del proyecto no se tocan.")) return;
        await api(rutaPaneles() + "/" + encodeURIComponent(PD.panel.id),
          { method: "DELETE" });
        PD.panel = null;
        await cargarInformes();
      } else if (accion === "copiar") {
        const destino = $("dashboard-copiar-destino").value;
        if (!destino) {
          mensaje("mensaje-informes", "Elige primero el proyecto destino.", "fallo");
          return;
        }
        const copia = await apiJson(rutaPaneles() + "/" +
          encodeURIComponent(PD.panel.id) + "/copiar", "POST",
          { proyecto_destino_id: destino });
        mensaje("mensaje-informes",
          "Panel copiado al otro proyecto como «" + copia.nombre +
          "», sin cifras de este proyecto.", "exito");
      } else if (accion === "historial") {
        await abrirHistorial();
      }
    } catch (error) { mensaje("mensaje-informes", error.message, "fallo"); }
  }
  function abrirPlantillas() {
    const dialogo = $("dialogo-plantillas-panel");
    const plantillas = (estado.dashboard && estado.dashboard.plantillas_panel) || [];
    $("plantillas-panel-lista").innerHTML = plantillas.map((plantilla) =>
      '<button type="button" class="boton secundario plantilla-panel" ' +
      'data-plantilla-panel="' + escapar(plantilla.clave) + '"><strong>' +
      escapar(plantilla.nombre) + "</strong><span>" +
      escapar(plantilla.descripcion) + "</span></button>").join("");
    dialogo.querySelectorAll("[data-plantilla-panel]").forEach((boton) =>
      boton.addEventListener("click", async () => {
        try {
          const creado = await apiJson(rutaPaneles(), "POST",
            { plantilla: boton.dataset.plantillaPanel });
          dialogo.close();
          await cargarInformes();
          const paneles = estado.dashboard.paneles || [];
          const panel = paneles.find((p) => p.id === creado.id);
          if (panel) { PD.panel = JSON.parse(JSON.stringify(panel)); pintarTodo(); }
          mensaje("mensaje-informes",
            "Panel «" + creado.nombre + "» creado desde plantilla.", "exito");
        } catch (error) { mensaje("mensaje-informes", error.message, "fallo"); }
      }));
    if (!dialogo.open) dialogo.showModal();
  }
  async function abrirHistorial() {
    const dialogo = $("dialogo-historial-panel");
    const versiones = await api(rutaPaneles() + "/" +
      encodeURIComponent(PD.panel.id) + "/versiones");
    $("historial-panel-lista").innerHTML = versiones.length
      ? versiones.map((version) =>
          "<li>" + escapar(fechaLegible(version.creada_en)) + " · " +
          escapar(version.motivo || "Guardado automático") + " · " +
          version.num_piezas + " piezas " +
          '<button type="button" class="boton secundario" data-restaurar="' +
          escapar(version.id) + '">Volver a esta versión</button></li>').join("")
      : '<li class="suave">Todavía no hay versiones anteriores: cada ' +
        "guardado automático deja aquí la composición previa.</li>";
    dialogo.querySelectorAll("[data-restaurar]").forEach((boton) =>
      boton.addEventListener("click", async () => {
        try {
          if (!await vaciarGuardados()) return;
          fotoParaDeshacer();
          const base = JSON.parse(JSON.stringify(PD.panel));
          const clave = claveGuardado(estado.proyectoId, PD.panel.id);
          const revision = PD.revisiones.get(clave) || 0;
          const respuesta = await apiJson(rutaPaneles() + "/" +
            encodeURIComponent(PD.panel.id) + "/versiones/" +
            encodeURIComponent(boton.dataset.restaurar) + "/restaurar", "POST", {});
          adoptarRespuestaServidor(base, clave, revision, respuesta);
          dialogo.close();
          pintarTodo();
          mensaje("mensaje-informes", "Versión restaurada.", "exito");
        } catch (error) { mensaje("mensaje-informes", error.message, "fallo"); }
      }));
    if (!dialogo.open) dialogo.showModal();
  }


  /* ---------- Arranque F2: contexto, propuestas y primera visita ---------- */
  function salidaDelPanel() {
    // La salida de la que habla ESTE panel: la guardada en su
    // memoria de arranque o la de sus piezas; tras borrarlo todo
    // (sin piezas) no habla de ninguna.
    const memoria = definicion().arranque;
    if (memoria && memoria.salida_id && piezas().length) {
      return memoria.salida_id;
    }
    const conReceta = piezas().find((pieza) =>
      pieza.opciones && pieza.opciones.arranque &&
      pieza.opciones.arranque.salida_id);
    return conReceta ? conReceta.opciones.arranque.salida_id : null;
  }
  function arranqueActual() {
    const arranque = (estado.dashboard && estado.dashboard.arranque) || null;
    if (!arranque) return null;
    const salidaId = salidaDelPanel();
    const propio = salidaId && arranque.por_salida
      ? arranque.por_salida[salidaId] : null;
    if (propio) {
      // Contexto, perfil (guía) y propuestas de la salida del
      // panel que se mira, no de la principal del proyecto.
      return { ...arranque, ...propio, salidas: arranque.salidas };
    }
    if (salidaId) return arranque;
    // Panel en blanco o manual: sin contexto ni propuestas de otra
    // salida; solo el motivo si aún no hay datos que componer.
    return { ...arranque, hay_datos: false, contexto: null,
      perfil: null, propuestas: [] };
  }
  function pintarContexto() {
    const zona = $("dashboard-contexto");
    if (!zona) return;
    const arranque = arranqueActual();
    const esArranque = definicion().arranque ||
      piezas().some((pieza) => pieza.opciones && pieza.opciones.arranque);
    const texto = $("dashboard-contexto-texto");
    if (!arranque || !arranque.hay_datos || !esArranque) {
      // Sin contexto de arranque el filtro sigue viviendo en la fila.
      zona.hidden = !definicion().filtros.length;
      if (texto) texto.innerHTML = "";
      return;
    }
    const contexto = arranque.contexto || {};
    const alerta = contexto.alerta || { nivel: "verde", mensaje: "Sin alertas" };
    const salidas = arranque.salidas || [];
    zona.hidden = false;
    texto.innerHTML = "<strong>" + escapar(contexto.que_se_mira || "") + "</strong>" +
      "<span>" + escapar(contexto.periodo || "") + "</span>" +
      (salidas.length > 1
        ? '<span title="Salidas finales: ' +
          escapar(salidas.map((sal) => sal.nombre).join(" · ")) +
          '">+' + (salidas.length - 1) +
          (salidas.length - 1 === 1 ? " salida más" : " salidas más") +
          " en Calcular</span>"
        : "") +
      "<span>Frescura: " + escapar((contexto.frescura || "").replace("Ejecutado y al día", "al día")) + "</span>" +
      '<span class="chip-alerta nivel-' + escapar(alerta.nivel) + '">' +
      escapar(alerta.mensaje) + "</span>" +
      (contexto.procedencia
        ? '<details class="procedencia"><summary>De dónde sale</summary><p>' +
          escapar(contexto.procedencia) + "</p></details>" : "");
  }
  function propuestasVisibles() {
    const arranque = arranqueActual();
    if (!arranque || !arranque.hay_datos) return [];
    const descartadas = new Set(
      (definicion().arranque && definicion().arranque.descartadas) || []);
    const recetaEnPanel = new Map(piezas().map((pieza) => [pieza.id,
      (pieza.opciones && pieza.opciones.arranque) || {}]));
    const columnasVistas = new Set(
      [...recetaEnPanel.values()].map((r) => r.columna).filter(Boolean));
    return (arranque.propuestas || []).filter((propuesta) => {
      if (descartadas.has(propuesta.clave)) return false;
      const receta = (propuesta.pieza.opciones &&
        propuesta.pieza.opciones.arranque) || {};
      const columna = receta.columna;
      if (propuesta.cambia) {
        // Ya aplicada (D4): la pieza destino ya tiene ese rol y esa
        // columna (p. ej. el mapa de provincia tras «Cambiar»); la
        // propuesta desaparece y no se puede re-aplicar.
        const actual = recetaEnPanel.get(propuesta.cambia) || {};
        if (actual.rol === receta.rol && actual.columna === columna) return false;
        // Cambiar solo si la columna nueva no se ve ya en otra pieza
        // (la misma columna en la pieza destino sí puede cambiar de
        // desglose a mapa).
        return !columna || !columnasVistas.has(columna) ||
          actual.columna === columna;
      }
      return !piezaPorId(propuesta.pieza.id) &&
        (!columna || !columnasVistas.has(columna));
    });
  }
  function pintarPropuestas() {
    const zona = $("dashboard-propuestas");
    if (!zona) return;
    const arranque = arranqueActual();
    if (!arranque || !arranque.hay_datos) {
      // Panel en blanco o manual con salidas listas: componer
      // sigue ofrecido, sin propuestas de otra salida.
      const salidasListas = ((arranque && arranque.salidas) || [])
        .filter((salida) => salida.con_filas);
      zona.innerHTML = salidasListas.length
        ? "<h3>Tus salidas finales: componer desde…</h3>" +
          '<div class="salidas-arranque">' + salidasListas.map((salida) =>
            '<button type="button" class="boton secundario" data-componer-salida="' +
            escapar(salida.id) + '">' + escapar(salida.nombre) + " · " +
            Number(salida.num_filas || 0).toLocaleString("es-ES") +
            "</button>").join("") + "</div>"
        : arranque && arranque.motivo
          ? '<p class="suave">' + escapar(arranque.motivo) + "</p>" : "";
      zona.querySelectorAll("[data-componer-salida]").forEach((boton) =>
        boton.addEventListener("click", () =>
          componerDesdeSalida(boton.dataset.componerSalida)));
      return;
    }
    const propuestas = propuestasVisibles();
    const salidas = arranque.salidas || [];
    const listaSalidas = salidas.length > 1
      ? "<h3>Tus salidas finales: componer desde…</h3>" +
        '<div class="salidas-arranque">' + salidas.map((salida) =>
          '<button type="button" class="boton secundario" data-componer-salida="' +
          escapar(salida.id) + '"' + (salida.con_filas ? "" : " disabled") +
          ' title="' + escapar(salida.nombre) + ": " +
          Number(salida.num_filas || 0).toLocaleString("es-ES") + " filas" +
          (salida.principal ? " · estás mirando esta" : "") +
          (salida.con_filas ? "" : " · sin filas guardadas") + '">' +
          escapar(salida.nombre) + " · " +
          Number(salida.num_filas || 0).toLocaleString("es-ES") +
          (salida.principal ? " ✓" : "") + "</button>"
        ).join("") + "</div>"
      : "";
    zona.innerHTML = listaSalidas + (propuestas.length
      ? "<h3>Propuestas según tus datos</h3>" + propuestas.map((propuesta) =>
          '<div class="propuesta-arranque"><strong>' +
          escapar(propuesta.titulo) + "</strong><p class='suave'>" +
          escapar(propuesta.motivo) + "</p>" +
          '<span class="fila-botones">' +
          '<button type="button" class="boton secundario" data-aceptar-propuesta="' +
          escapar(propuesta.clave) + '">' +
          (propuesta.cambia ? "Cambiar" : "Añadir") + "</button>" +
          '<button type="button" class="boton secundario" data-quitar-propuesta="' +
          escapar(propuesta.clave) + '">Quitar propuesta</button></span></div>'
        ).join("")
      : '<p class="suave">Sin propuestas nuevas: el armazón ya cubre ' +
        "lo que tus datos dan de sí.</p>");
    zona.querySelectorAll("[data-componer-salida]").forEach((boton) =>
      boton.addEventListener("click", () =>
        componerDesdeSalida(boton.dataset.componerSalida)));
    zona.querySelectorAll("[data-aceptar-propuesta]").forEach((boton) =>
      boton.addEventListener("click", () =>
        aceptarPropuesta(boton.dataset.aceptarPropuesta)));
    zona.querySelectorAll("[data-quitar-propuesta]").forEach((boton) =>
      boton.addEventListener("click", () =>
        quitarPropuesta(boton.dataset.quitarPropuesta)));
  }
  async function aceptarPropuesta(clave) {
    const propuesta = propuestasVisibles().find((p) => p.clave === clave);
    if (!propuesta) return;
    const pieza = JSON.parse(JSON.stringify(propuesta.pieza));
    cambiar((def) => {
      def.arranque = def.arranque || {
        salida_id: pieza.opciones.arranque.salida_id,
        primera_visita_hecha: false, descartadas: [],
      };
      if (propuesta.cambia) {
        const indice = def.piezas.findIndex((p) => p.id === propuesta.cambia);
        if (indice >= 0) {
          pieza.posicion = def.piezas[indice].posicion;
          def.piezas[indice] = pieza;
        } else {
          def.piezas.push(pieza);
        }
      } else {
        pieza.posicion = huecoLibre(pieza.posicion.ancho, pieza.posicion.alto);
        def.piezas.push(pieza);
      }
    }, propuesta.cambia ? "Cambiar desglose" : "Añadir propuesta del arranque");
    anunciar("Propuesta «" + propuesta.titulo + "» en tu panel.");
    cerrarMenus();
    // La cifra se recalcula en el servidor desde la salida.
    if (await asegurarPanelGuardado()) await cargarInformes();
  }
  function quitarPropuesta(clave) {
    cambiar((def) => {
      def.arranque = def.arranque || {
        salida_id: null, primera_visita_hecha: false, descartadas: [],
      };
      if (!def.arranque.descartadas.includes(clave)) {
        def.arranque.descartadas.push(clave);
      }
    }, "Quitar propuesta del arranque");
    pintarPropuestas();
  }
  function pasosGuia() {
    // La visita habla de esta pantalla, no de una genérica: sin
    // columna temporal no promete tendencia ni filtro de periodo.
    const arranque = arranqueActual() || {};
    const perfil = arranque.perfil || {};
    const hayTendencia = piezas().some((pieza) =>
      pieza.opciones && pieza.opciones.arranque &&
      pieza.opciones.arranque.rol === "tendencia");
    const hayFiltro = (definicion().filtros || []).length > 0;
    const desglose = piezas().find((pieza) =>
      pieza.opciones && pieza.opciones.arranque &&
      ["desglose", "segunda_dimension", "geo"].includes(
        pieza.opciones.arranque.rol));
    const propuestas = propuestasVisibles();
    const rota = perfil.temporal_rota;
    return [
      ["Esto es lo que importa",
       hayFiltro
         ? "Arriba, las cifras con su comparación contra el periodo " +
           "anterior. La cabecera dice qué miras, de qué periodo y " +
           "cuándo se actualizó."
         : rota
           ? "Arriba, las cifras de «" + (perfil.nombre || "tu salida") +
             "». La columna temporal «" + rota.nombre + "» está rota (" +
             Math.round(rota.pct_vacios || 0) + " % vacía): sin filtro de " +
             "periodo ni comparación fiable, y cada indicador lo declara " +
             "en vez de inventarlo."
           : "Arriba, las cifras de «" + (perfil.nombre || "tu salida") +
             "». Sin columna temporal no hay periodo anterior con el " +
             "que comparar, y cada indicador lo declara en vez de " +
             "inventarlo. La cabecera dice qué miras y cuándo se actualizó."],
      ["El mapa de tu información",
       (hayTendencia
         ? "La tendencia enseña cómo va en el tiempo"
         : "Sin tendencia que enseñar, el desglose manda") +
       (desglose
         ? " y «" + desglose.titulo + "» dice qué parte tira del resultado. "
         : ". ") +
       "Cada cifra dice de dónde sale a un clic, en «De dónde sale»."],
      ["Comprueba y ajusta",
       "La tabla de detalle es donde las cifras cuadran" +
       (hayFiltro
         ? ". El filtro de periodo recalcula la pantalla"
         : "") +
       (propuestas.length
         ? "; en «Calcular» hay propuestas según tus datos para " +
           "añadir, quitar o cambiar."
         : "; en «Calcular» puedes componer de nuevo desde tus salidas.")],
      ["Haz tu primer resultado",
       propuestas.length
         ? "Acepta una propuesta, cambia el desglose o quita una " +
           "pieza: la pantalla pasa a ser tuya. Todo se deshace con " +
           "Ctrl+Z y también puedes borrarlo todo y empezar en blanco."
         : "Ya no quedan propuestas nuevas: entra en «Editar» y " +
           "mueve, quita o añade una pieza para hacer la pantalla " +
           "tuya. Todo se deshace con Ctrl+Z."],
    ];
  }
  function pintarGuia() {
    const zona = $("dashboard-guia");
    if (!zona) return;
    const pasos = pasosGuia();
    const paso = pasos[PD.guiaPaso];
    if (!paso) { zona.hidden = true; return; }
    const ultima = PD.guiaPaso === pasos.length - 1;
    const propuesta = propuestasVisibles()[0];
    zona.hidden = false;
    zona.innerHTML = "<h3>Primera visita · " + (PD.guiaPaso + 1) + " de " +
      pasos.length + ": " + escapar(paso[0]) + "</h3><p>" +
      escapar(paso[1]) + "</p>" +
      '<div class="fila-botones">' +
      (ultima && propuesta
        ? '<button type="button" class="boton" data-guia-aceptar="' +
          escapar(propuesta.clave) + '">' +
          (propuesta.cambia ? "Cambiar a «" : "Añadir «") +
          escapar(propuesta.titulo) + "»</button>"
        : ultima
          ? '<button type="button" class="boton" data-guia-editar="1">' +
            "Hacerla mía: editar el panel</button>"
          : "") +
      (ultima
        ? '<button type="button" class="boton" data-guia-fin="1">Terminar</button>'
        : '<button type="button" class="boton" data-guia-siguiente="1">Siguiente</button>') +
      '<button type="button" class="boton secundario" data-guia-saltar="1">' +
      "Saltar la visita</button></div>";
    const siguiente = zona.querySelector("[data-guia-siguiente]");
    if (siguiente) siguiente.addEventListener("click", () => {
      PD.guiaPaso += 1; pintarGuia();
      // El paso puede crecer (botones): el lienzo recompacta.
      pintarLienzo();
    });
    const aceptar = zona.querySelector("[data-guia-aceptar]");
    if (aceptar) aceptar.addEventListener("click", async () => {
      await aceptarPropuesta(aceptar.dataset.guiaAceptar);
      terminarGuia();
    });
    const editar = zona.querySelector("[data-guia-editar]");
    if (editar) editar.addEventListener("click", () => {
      terminarGuia();
      if (!PD.editando) $("dashboard-editar").click();
    });
    zona.querySelectorAll("[data-guia-fin],[data-guia-saltar]").forEach((boton) =>
      boton.addEventListener("click", terminarGuia));
  }
  function terminarGuia() {
    const zona = $("dashboard-guia");
    if (zona) zona.hidden = true;
    PD.guiaPara = null;
    PD.guiaManual = false;
    // La guía vive en el flujo: al irse, el mapa recupera su celda.
    pintarLienzo();
    if (definicion().arranque && !definicion().arranque.primera_visita_hecha) {
      cambiar((def) => {
        if (def.arranque) def.arranque.primera_visita_hecha = true;
      }, "Primera visita guiada");
    }
  }
  function claveGuia() {
    return estado.proyectoId + "|" + (PD.panel && PD.panel.id);
  }
  function abrirGuia(manual) {
    PD.guiaPaso = 0;
    PD.guiaPara = claveGuia();
    PD.guiaManual = Boolean(manual);
    pintarGuia();
    // Con la guía en el flujo el lienzo compacta su celda para
    // seguir cabiendo en la primera pantalla sin tapar nada.
    pintarLienzo();
  }
  function quizaPrimeraVisita() {
    const arranque = arranqueActual();
    const memoria = definicion().arranque;
    const toca = Boolean(arranque && arranque.hay_datos && memoria &&
      !memoria.primera_visita_hecha && piezas().length);
    if (!toca) {
      // La guía es de un panel: al cambiar a otro que ya la hizo
      // (o a uno en blanco) se va, no reaparece con texto ajeno.
      // Solo se queda si se pidió repetirla en este mismo panel.
      if (!(PD.guiaManual && PD.guiaPara === claveGuia())) {
        const zona = $("dashboard-guia");
        if (zona) zona.hidden = true;
        PD.guiaPara = null;
        PD.guiaManual = false;
      }
      return;
    }
    if (PD.guiaPara === claveGuia()) return;
    abrirGuia(false);
  }
  function cerrarMenus() {
    document.querySelectorAll("[data-menu-dashboard]").forEach((boton) => {
      boton.setAttribute("aria-expanded", "false");
      const menu = $("menu-dashboard-" + boton.dataset.menuDashboard);
      if (menu) menu.hidden = true;
    });
  }

  /* ---------- Entrada: pintar desde el dashboard cargado ---------- */
  function pintar(dashboard) {
    const paneles = dashboard.paneles || [];
    // El panel activo pertenece a un proyecto: al cambiar de proyecto
    // nunca se conserva el anterior, aunque ambos tengan panel por
    // defecto con el mismo id «por-defecto» (contaminaría el destino
    // con piezas del origen al editar y guardar allí).
    const cambioProyecto = PD.proyectoId !== estado.proyectoId;
    if (cambioProyecto || !PD.panel ||
        !paneles.some((p) => p.id === PD.panel.id)) {
      const primero = paneles.length ? paneles[0] : null;
      const pendiente = primero
        ? PD.pendientes.get(claveGuardado(estado.proyectoId, primero.id))
        : null;
      PD.panel = pendiente
        ? JSON.parse(JSON.stringify(pendiente.panel))
        : (primero ? JSON.parse(JSON.stringify(primero)) : null);
      PD.historial = [];
      PD.seleccionada = null;
      limpiarMensajeHeredado();
    } else if (!PD.editando) {
      const pendiente = PD.pendientes.get(
        claveGuardado(estado.proyectoId, PD.panel.id));
      if (pendiente) {
        PD.panel = JSON.parse(JSON.stringify(pendiente.panel));
      } else {
        const fresco = paneles.find((p) => p.id === PD.panel.id);
        if (fresco) PD.panel = JSON.parse(JSON.stringify(fresco));
      }
    }
    PD.proyectoId = estado.proyectoId;
    const destino = $("dashboard-copiar-destino");
    if (destino && typeof proyectosCache !== "undefined") {
      destino.innerHTML = '<option value="">Copiar a otro proyecto…</option>' +
        proyectosCache.filter((p) => !p.eliminado_en).filter((p) => p.id !== estado.proyectoId)
          .map((p) => '<option value="' + escapar(p.id) + '">' +
            escapar(p.nombre) + "</option>").join("");
    }
    const conservadas = (dashboard.copias_conservadas || []);
    const zonaCopias = $("dashboard-copias-conservadas");
    if (zonaCopias) {
      zonaCopias.innerHTML = conservadas.length
        ? '<div class="tarjeta copias-conservadas"><h3>Copias fijas de hoy conservadas</h3>' +
          "<p class='suave'>El registro de sus copias fijas de hoy se conserva.</p><ul class='limpia'>" + conservadas.map((copia) =>
            "<li>«" + escapar(copia.informe_nombre || "Informe eliminado") +
            "» · " + escapar(fechaLegible(copia.fecha)) + " · " +
            escapar(copia.destino) + "</li>").join("") + "</ul></div>"
        : "";
    }
    pintarTodo();
  }
  async function cargarCalidad() {
    const zona = $("calidad-proyecto-activo");
    if (!zona || !estado.proyectoId) { if (zona) zona.hidden = true; return; }
    try {
      // Payload propio de calidad: sin paneles ni informes, y sin
      // pisar el dashboard cargado de la pestaña Dashboard.
      const calidad = await api("/api/proyectos/" +
        encodeURIComponent(estado.proyectoId) + "/dashboard/calidad");
      pintarCalidadProyecto(calidad);
    } catch (error) { zona.hidden = true; }
  }

  /* ---------- Enlaces de la barra y atajos ---------- */
  async function componerDesdeSalida(salidaId) {
    // Componer un panel nuevo desde la salida elegida (D7): sin
    // elección, desde la principal; el resto de salidas se ofrece
    // en «Calcular» con su nombre y sus filas.
    cerrarMenus();
    try {
      if (!await asegurarPanelGuardado()) return;
      const creado = await apiJson(
        "/api/proyectos/" + encodeURIComponent(estado.proyectoId) +
        "/dashboard/arranque", "POST",
        salidaId ? { salida_id: salidaId } : {});
      await cargarInformes();
      const paneles = estado.dashboard.paneles || [];
      const panel = paneles.find((p) => p.id === creado.id);
      if (panel) {
        PD.panel = JSON.parse(JSON.stringify(panel));
        PD.historial = [];
        limpiarMensajeHeredado();
        // El mensaje empuja el lienzo: nace antes de medirlo.
        mensaje("mensaje-informes",
          "Panel compuesto desde tus salidas: «" + creado.nombre + "».", "exito");
        pintarTodo();
      }
    } catch (error) { mensaje("mensaje-informes", error.message, "fallo"); }
  }
  function enlazar() {
    const editar = $("dashboard-editar");
    if (!editar || editar.dataset.enlazado) return;
    editar.dataset.enlazado = "1";
    editar.addEventListener("click", () => {
      PD.editando = !PD.editando;
      pintarTodo();
      anunciar(PD.editando
        ? "Modo edición: rejilla de 12 columnas, catálogo y asas a la vista."
        : "Modo lectura: el panel se lee como un informe terminado.");
    });
    $("dashboard-anadir").addEventListener("click", abrirCatalogo);
    document.querySelectorAll("[data-menu-dashboard]").forEach((boton) =>
      boton.addEventListener("click", (evento) => {
        evento.stopPropagation();
        const menu = $("menu-dashboard-" + boton.dataset.menuDashboard);
        const abrir = menu.hidden;
        cerrarMenus();
        menu.hidden = !abrir;
        if (abrir) {
          // El desplegable se acota a la pantalla desde donde está
          // ahora; si la página se desplaza con el menú abierto, se
          // reacota, o quedaría cortado con scroll interno aunque
          // ya quepa entero (Editar en edición a 768).
          const acotar = () => {
            const alto = window.innerHeight -
              menu.getBoundingClientRect().top - 12;
            menu.style.maxHeight = Math.max(180, alto) + "px";
          };
          acotar();
          const alDesplazar = () => {
            if (menu.hidden) {
              window.removeEventListener("scroll", alDesplazar, true);
              return;
            }
            acotar();
          };
          window.addEventListener("scroll", alDesplazar, true);
        }
        boton.setAttribute("aria-expanded", String(abrir));
      }));
    document.addEventListener("click", (evento) => {
      if (!evento.target.closest(".menu-flotante")) cerrarMenus();
    });
    $("dashboard-arranque").addEventListener("click", () =>
      componerDesdeSalida(null));
    $("dashboard-traer-catalogo").addEventListener("click", () => {
      cerrarMenus();
      if (!PD.editando) $("dashboard-editar").click();
      abrirCatalogo();
    });
    $("dashboard-repetir-visita").addEventListener("click", () => {
      cerrarMenus();
      abrirGuia(true);
    });
    $("dashboard-borrar-todo").addEventListener("click", () => {
      cerrarMenus();
      if (!confirm("¿Borrar todas las piezas y empezar en blanco? " +
        "Se puede deshacer con Ctrl+Z.")) return;
      cambiar((def) => {
        def.piezas = [];
        def.filtros = [];
      }, "Borrar todo y empezar en blanco");
    });
    $("dashboard-deshacer").addEventListener("click", deshacer);
    $("dashboard-nombre-panel").addEventListener("change", (evento) => {
      const nombre = evento.target.value.trim();
      if (!nombre) return;
      PD.panel.nombre = nombre;
      programarGuardado("Renombrar panel");
      pintarPestanas();
    });
    $("dashboard-modo").addEventListener("change", (evento) => {
      cambiar((def) => { def.modo_vista = evento.target.value; },
        "Cambiar modo de vista");
    });
    $("dashboard-zoom").addEventListener("change", (evento) => {
      cambiar((def) => { def.zoom = Number(evento.target.value); }, "Cambiar zoom");
    });
    document.querySelectorAll("[data-accion-panel]").forEach((boton) =>
      boton.addEventListener("click", () => accionPanel(boton.dataset.accionPanel)));
    document.querySelectorAll("[data-anadir-propia]").forEach((boton) =>
      boton.addEventListener("click", () => {
        anadirPropia(boton.dataset.anadirPropia);
        $("dialogo-catalogo-dashboard").close();
      }));
    $("modificar-pieza-guardar").addEventListener("click", guardarModificar);
    document.addEventListener("keydown", (evento) => {
      if (evento.key === "Escape") { cerrarMenus(); return; }
      if (estado.etapa !== "informes" || !PD.panel) return;
      const activo = document.activeElement;
      const enCampo = activo && (/INPUT|TEXTAREA|SELECT/.test(activo.tagName) ||
        activo.isContentEditable);
      // Dentro de un campo, Ctrl+Z es el deshacer del texto y Supr
      // borra caracteres: los atajos del panel no se meten en medio.
      if (enCampo) return;
      if ((evento.ctrlKey || evento.metaKey) && evento.key.toLowerCase() === "z") {
        evento.preventDefault(); deshacer(); return;
      }
      if (document.querySelector("dialog[open]")) return;
      if (evento.key.toLowerCase() === "e" && !evento.ctrlKey &&
          !evento.altKey && !evento.metaKey) { editar.click(); }
      else if (evento.key === "+" && PD.editando) { abrirCatalogo(); }
      else if (evento.key === "Delete" && PD.editando && PD.seleccionada) {
        const elegida = piezaPorId(PD.seleccionada);
        if (elegida && elegida.bloqueada) {
          mensaje("mensaje-informes",
            "«" + elegida.titulo + "» está bloqueada: desbloquéala " +
            "primero para quitarla.", "fallo");
          return;
        }
        quitarPieza(PD.seleccionada);
      } else if ((evento.ctrlKey || evento.metaKey) &&
          evento.key.toLowerCase() === "d" && PD.editando && PD.seleccionada) {
        evento.preventDefault();
        const boton = document.querySelector(
          '[data-duplicar-pieza="' + CSS.escape(PD.seleccionada) + '"]');
        if (boton) boton.click();
      }
    });
    window.addEventListener("resize", () => {
      for (const grafico of PD.graficos) { try { grafico.resize(); } catch (e) { /* fuera */ } }
    });
    // El gráfico sigue el tema de la app al cambiarlo, sin esperar a
    // repintar el panel: ECharts nace con tema y no lo cambia solo.
    let temaPintado = document.documentElement.dataset.temaEfectivo;
    new MutationObserver(() => {
      const tema = document.documentElement.dataset.temaEfectivo;
      if (tema === temaPintado) return;
      temaPintado = tema;
      if (PD.graficos.length) pintarGraficos();
    }).observe(document.documentElement, {
      attributes: true, attributeFilter: ["data-tema", "data-tema-efectivo"],
    });
  }
  document.addEventListener("DOMContentLoaded", enlazar);
  if (document.readyState !== "loading") enlazar();
  return { pintar, cargarCalidad, MODOS };
})();
window.PanelDashboard = PanelDashboard;
