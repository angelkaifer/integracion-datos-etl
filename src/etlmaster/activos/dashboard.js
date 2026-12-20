/* Dashboard F1 · Panel guiado (propuesta A) con los puntos fuertes de
   B/C/D como modos de vista del mismo panel: taller (inspector al
   editar), historia (lectura en capítulos) y mando (alertas primero,
   densidad alta). Lienzo libre en rejilla de 12 columnas con imán
   suave (GridStack vendorizado), gráficos con ECharts vendorizado,
   sin CDN. Ver no es editar: la composición vive detrás de «Editar
   panel». Sesión de edición (testeo Angel 0.11.56): sin guardado
   automático mientras se edita; deshacer solo vale dentro de la
   sesión actual y al guardar se cierra —para volver atrás después
   se restaura una versión pasada—. Salir de editar guarda y la
   vista normal no deja la sesión abierta. */
"use strict";
const PanelDashboard = (() => {
  const PD = {
    panel: null,          // panel activo {id,nombre,definicion,guardado}
    proyectoId: null,     // proyecto al que pertenece el panel activo
    editando: false,
    seleccionada: null,   // id de pieza elegida
    rejilla: null,        // instancia GridStack
    graficos: [],         // instancias ECharts vivas
    historial: [],        // definiciones anteriores (deshacer, solo sesión)
    historialVista: [],   // vistas anteriores periodo/filtro (G5 T9)
    deshaciendoVista: false, // deshacer vista no apila otra vista
    sucioSesion: false,   // cambios de la sesión aún sin guardar
    fotoInicialSesion: null, // definición+nombre al entrar/guardar
    blancoSinGuardar: false, // panel en blanco solo local (D1 grupo 5)
    panelAnteriorBlanco: null, // al que volver si se sale sin guardar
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
    guiaMinimizada: false, // pastilla sobre el contexto, mismo paso
    guiaHechaProyectos: new Set(), // F8 G5 P4: minimizar/terminar se recuerda por proyecto
    detalleEstado: new Map(), // filas pintadas + buscador/orden por pieza
    geoEstado: new Map(), // nivel y territorio elegido por pieza mapa
    geoFilas: new Map(), // agregación visible del mapa por pieza
    geoJsonCache: new Map(),
    filtrosAbiertos: new Set(), // desplegables de categoría abiertos
    rangoSinAplicar: new Map(), // texto tecleado en rango sin aplicar
    rangoDestinoFoco: null, // control pulsado al salir del rango
    detalleSeq: new Map(), // secuencia anti-respuestas viejas del detalle
    recalculoSeq: 0, // secuencia anti-respuestas viejas al filtrar (F3 G1)
    actualizando: new Map(), // pieza -> secuencia que la marcó (F3 G1 p.6)
    umbralEsqueletoHasta: 0, // D3: antes de esto no se enseña esqueleto (F8 G2)
    umbralEsqueletoSeq: 0, // token anti-temporizador viejo del umbral
    cargaPiezasEnCurso: null, // {panelId, promesa} primera pintura en curso (F8 G3 corrección 5)
    controlRecalculo: null, // AbortController del recálculo en curso
    compararModoPendiente: null, // modo elegido sin aplicar (no se guarda)
    compararAbierta: false, // ventana flotante de comparar (opción C)
    moviendoTeclado: false, // asa con flechas: la sincronización del gesto no duplica foto
    objetivoSinAplicar: undefined,
    columnaSinAplicar: undefined, // columna de otra categoría sin aplicar
    categoriaSinAplicar: undefined, // valor frente a, sin aplicar
    elegidaSinAplicar: undefined, // cifra de: "" resto, valor elegida
    compararErrorObjetivo: "", // texto en llano dentro de la ventana
    avisoFiltrosVisto: null, // clave ya anunciada (persistencia T4)
    avisoFiltrosSuprimir: false,
    menuAbiertoPor: null, // botón que abrió el menú visible (D1/D2)
    menuAbiertoId: null,
  };
  /* F4 G4: «Actualizar ahora» en curso (sondeo) y acción pendiente
     del diálogo de contraseña/elección. Declarado arriba porque
     pintarBotonEjecutar lo lee antes de su bloque. */
  let actualizacionEnCurso = null;
  let confirmarActualizacionPendiente = null;
  /* F4 G4 corrección 4 (P15/P20): paneles abiertos que deben
     repintar la verdad al terminar «Actualizar ahora», no quedarse
     con la de antes junto a las cifras nuevas. Detalle «Filas
     detrás» abierto: su vía de repintado (clausura de
     bajarAlDetalle). Flotante de procedencia: en qué modo está
     (historial de una salida o «De dónde sale» de una pieza), para
     repintar solo el historial y solo de la misma salida. */
  let detalleCifraAbierto = null;
  let flotanteProcedenciaModo = null;
  /* F5 G2: ventana de exportar (preparación, trabajando y
     cancelación de la generación del PDF). */
  const exportacionPanel = {
    preparacion: null, trabajando: false, control: null,
    secuencia: 0, cierreAnunciado: false,
    nombrePrevisto: "", nombrePrevistoClave: "",
    nombrePrevistoSecuencia: 0, nombrePrevistoTemporizador: null,
    // Retorno tras ir a «Qué promete ETLMaster» desde la ventana
    // (corrección 6 G3 p.1): formato y título que se tenían, solo
    // para reabrir en el mismo panel; nada se guarda fuera.
    retornoCasa: null,
  };
  const MODOS = {
    panel: "Panel guiado",
    historia: "Historia (leer y compartir)",
    mando: "Centro de mando",
    taller: "Taller (inspector)",
  };
  /* Se pintan 8 y se cuentan las que de verdad se ven enteras
     (ajustarTotalesVisibles mide el DOM): con 3 fijas el detalle
     dejaba medio hueco en blanco a 1440 y «3 filas» parecía el
     detalle entero (última vuelta F2, F2-1/F2-17). */
  const FILAS_DETALLE_VISIBLES = 8;

  /* Foco visible de verdad (corrección 2 G4 p.2/17): enfocar
     con preventScroll dejaba el foco fuera de viewport al
     terminar la guía (y=-520) y tras cruzar (y=938). Se enfoca
     y se trae a la vista con el desplazamiento justo (nearest:
     si ya se ve, la página no se mueve), respetando el
     scroll-padding de cabecera fija. */
  function mantenerFocoEnViewport(elemento) {
    /* Corrección 8 F8 G4 p.2: el repintado posterior al enfoque
       (gráfico del mapa, celda del lienzo al buscar en detalle)
       movía la pieza y el foco enfocado quedaba fuera de
       viewport (miga y=1813, buscador y=2353). Asentado el
       layout, si ese mismo elemento sigue enfocado y fuera, se
       trae al centro; si el foco ya se movió, no se roba. */
    if (!elemento || document.activeElement !== elemento ||
        typeof elemento.scrollIntoView !== "function") return;
    const caja = elemento.getBoundingClientRect();
    if (!caja.width && !caja.height) return;
    if (caja.bottom < 0 || caja.top > window.innerHeight ||
        caja.right < 0 || caja.left > window.innerWidth) {
      elemento.scrollIntoView({ block: "center",
        inline: "nearest", behavior: "instant" });
    }
  }
  function enfocarVisible(elemento) {
    if (!elemento || typeof elemento.focus !== "function") return;
    elemento.focus({ preventScroll: true });
    if (document.activeElement === elemento &&
        typeof elemento.scrollIntoView === "function") {
      /* Instantáneo y comprobado (corrección 3 F8 G4 p.2): en
         diálogos con scroll propio el ciclo Tab dejaba el foco
         fuera de viewport (radio de Exportar y=-392, campo tras
         crear aviso y=-186). Si tras el desplazamiento justo
         sigue fuera, se centra en su zona desplazable. */
      elemento.scrollIntoView({ block: "nearest",
        inline: "nearest", behavior: "instant" });
      const caja = elemento.getBoundingClientRect();
      if (caja.bottom < 0 || caja.top > window.innerHeight ||
          caja.right < 0 || caja.left > window.innerWidth ||
          caja.left < 0 || caja.right > window.innerWidth) {
        elemento.scrollIntoView({ block: "center",
          inline: "nearest", behavior: "instant" });
      }
      /* Y otra vez asentado el repintado que sigue al enfoque
         (corrección 8 p.2): bajar el mapa o reajustar la celda
         mueve la pieza después de enfocar. */
      requestAnimationFrame(() =>
        mantenerFocoEnViewport(elemento));
      setTimeout(() => mantenerFocoEnViewport(elemento), 400);
    }
  }

  /* Foco que no se pierde a BODY al repintar (QA 0.11.66,
     F2-20): se captura qué control tenía el foco dentro de la
     zona que se va a reconstruir y se devuelve al equivalente. */
  function capturarFoco(zona) {
    const activo = document.activeElement;
    if (!zona || !activo || activo === document.body ||
        !zona.contains(activo)) return null;
    const datos = { ...activo.dataset };
    return { datos, id: activo.id || "", etiqueta: activo.tagName,
      ariaLabel: activo.getAttribute
        ? activo.getAttribute("aria-label") : null,
      valor: activo.value, texto: (activo.textContent || "").trim().slice(0, 80),
      /* Selección/cursor del campo de texto: al repintar se repone
         tal cual (grupo 2, F2-3: Enter en el rango no mueve el
         cursor ni pierde lo seleccionado). */
      seleccion: typeof activo.selectionStart === "number"
        ? { inicio: activo.selectionStart, fin: activo.selectionEnd,
            direccion: activo.selectionDirection }
        : null };
  }
  function restaurarFoco(zona, capturado) {
    if (!zona || !capturado) return;
    if (document.activeElement && document.activeElement !== document.body &&
        zona.contains(document.activeElement)) return;
    let destino = null;
    /* La tarjeta misma tenía el foco y la zona es su sustituta
       (repintarPieza al recalcular la recién añadida): los
       candidatos son descendientes y nunca la encuentran, así
       que el foco caía a BODY (defecto 16 QA Grupo 5 F3). */
    if (capturado.datos.pieza && zona.dataset &&
        zona.dataset.pieza === capturado.datos.pieza &&
        zona.tabIndex >= 0) {
      destino = zona;
    }
    if (!destino && capturado.id) {
      destino = zona.querySelector("#" + CSS.escape(capturado.id));
    }
    if (!destino) {
      const claves = Object.keys(capturado.datos);
      const candidatos = zona.querySelectorAll(
        "button,input,select,summary,[tabindex]");
      /* El rango se repinta formateado («1000» -> «1.000»): casar
         por valor perdía el foco a BODY al aplicar con Enter
         (F3 G1). Su dataset ya lo identifica sin ambigüedad. */
      const esRango = claves.includes("filtroRangoDesde") ||
        claves.includes("filtroRangoHasta");
      /* Corrección 8 F8 G4 p.2: el «Ver» del mapa no casa por
         dataset genérico (casaba el «Ver» de la primera
         provincia del nivel nuevo); al bajar, el foco va a la
         miga del nivel al que se bajó, en la rama geoVer. */
      destino = capturado.datos.geoVer === undefined
        ? [...candidatos].find((nodo) =>
        nodo.tagName === capturado.etiqueta &&
        claves.every((clave) => nodo.dataset[clave] === capturado.datos[clave]) &&
        (esRango || capturado.etiqueta !== "INPUT" ||
          capturado.valor === undefined ||
          nodo.value === capturado.valor) &&
        (claves.length || (nodo.textContent || "").trim().slice(0, 80) === capturado.texto))
        : null;
      if (destino && esRango) capturado.valor = undefined;
    }
    if (!destino && capturado.datos.geoVer !== undefined) {
      /* «Ver» del mapa al bajar de nivel (parciales 1/5/16 QA
         Grupo 6 F3): en el nivel de datos los botones «Ver»
         desaparecen y no hay equivalente exacto; el foco va a
         la miga del nivel al que se bajó, dentro de la misma
         pieza, para seguir tabulando desde ahí y no desde BODY. */
      const tarjetaGeo = zona.dataset &&
          zona.dataset.pieza === capturado.datos.geoPieza
        ? zona
        : zona.querySelector('[data-pieza="' +
            CSS.escape(capturado.datos.geoPieza || "") + '"]');
      if (tarjetaGeo) {
        /* Corrección 9 F8 G4 p.3: a municipios, la miga actual
           (la provincia); a provincias, la miga de la comunidad,
           que es su nivel. Visible en viewport por enfocarVisible
           de quien restaura. */
        destino = tarjetaGeo.querySelector("[data-geo-actual]") ||
          tarjetaGeo.querySelector(
            '[data-geo-nivel="provincia"]') ||
          tarjetaGeo.querySelector('[data-geo-nivel="comunidad"]');
      }
    }
    if (!destino && capturado.ariaLabel) {
      /* Equivalente por nombre dentro de la misma pieza: el
         índice de «Filtrar» en el mapa cambia al recortarse y
         el dataset ya no casa, pero «Filtrar por Sevilla» sigue
         ahí; sin esto el respaldo dejaba el foco en la tarjeta
         y se perdía el botón exacto que G2 ya devolvía. */
      for (const valor of Object.values(capturado.datos)) {
        if (!valor) continue;
        const tarjeta = zona.dataset && zona.dataset.pieza === valor
          ? zona
          : zona.querySelector('[data-pieza="' +
              CSS.escape(valor) + '"]');
        if (!tarjeta) continue;
        destino = [...tarjeta.querySelectorAll(
          "button,input,select,summary,[tabindex]")].find((nodo) =>
          nodo.getAttribute("aria-label") === capturado.ariaLabel);
        if (destino) break;
      }
    }
    if (!destino) {
      /* La tarjeta misma tenía el foco, o un control que nombra
         su pieza y ya no existe tras repintar (parciales 5/16):
         Ctrl+S guardando y Ctrl+Z deshaciendo repintan el
         lienzo y los candidatos son descendientes, así que la
         tarjeta sustituta nunca casaba y el foco caía a BODY.
         Respaldo último: la tarjeta de esa pieza, si sigue en
         la zona. Solo actúa cuando hoy se perdería el foco. */
      for (const valor of Object.values(capturado.datos)) {
        if (!valor) continue;
        const tarjeta = zona.dataset && zona.dataset.pieza === valor
          ? zona
          : zona.querySelector('[data-pieza="' +
              CSS.escape(valor) + '"]');
        if (tarjeta && tarjeta.tabIndex >= 0) {
          destino = tarjeta;
          break;
        }
      }
    }
    if (destino) {
      if (capturado.valor !== undefined && destino.value !== undefined &&
          destino.tagName === "INPUT" && destino.type !== "checkbox") {
        destino.value = capturado.valor;
      }
      /* Corrección 4 F8 G4 p.2/3: devolver el foco sin traerlo
         a la vista dejaba el foco fuera de viewport tras cruzar
         con Enter (y=1440 con la vista arriba). Nearest: si ya
         se ve entero, la página no se mueve. */
      enfocarVisible(destino);
      if (capturado.seleccion && destino.setSelectionRange) {
        try {
          destino.setSelectionRange(capturado.seleccion.inicio,
            capturado.seleccion.fin, capturado.seleccion.direccion);
        } catch (e) { /* campo sin selección posible: foco basta */ }
      }
    }
  }
  function enlazarActivacion(boton, accion) {
    /* Ratón, Enter y Espacio activan una sola vez: keydown actúa
       y marca el gesto para que el clic sintético de teclado no
       lo repita (en un cruce, repetir lo quitaría). El clic
       programático sin tecla previa sí actúa: detail 0 no
       distingue teclado de programa (QA F3 G1). */
    boton.addEventListener("click", (evento) => {
      if (boton.dataset.activadoPorTeclado) {
        delete boton.dataset.activadoPorTeclado;
        return;
      }
      accion(evento);
    });
    boton.addEventListener("keydown", (evento) => {
      if (evento.key === "Enter" || evento.key === " ") {
        evento.preventDefault();
        boton.dataset.activadoPorTeclado = "1";
        setTimeout(() => {
          delete boton.dataset.activadoPorTeclado;
        }, 400);
        accion(evento);
      }
    });
  }
  function nombreLegible(nombre) {
    /* Nombre de columna en lenguaje de negocio (D9 re-QA
       0.11.106): la cabecera del detalle decía «importe_eur» y
       «categoria_con_nombre_muy_largo». El crudo sigue en
       procedencia y en el title de la cabecera. */
    let partes = String(nombre || "").toLowerCase()
      .normalize("NFD").replace(/[\u0300-\u036f]/g, "")
      .split("_").filter(Boolean);
    if (partes.length > 1 && ["id", "cod", "codigo"].includes(partes[0])) {
      partes = partes.slice(1);
    }
    if (partes.length > 1 &&
        ["id", "cod", "codigo", "eur", "euro", "euros"]
          .includes(partes[partes.length - 1])) {
      partes = partes.slice(0, -1);
    }
    const acentos = { anio: "año", ano: "año", categoria: "categoría",
      region: "región", telefono: "teléfono", direccion: "dirección",
      poblacion: "población", numero: "número", codigo: "código" };
    if (partes.length && partes[partes.length - 1] === "pct") {
      const resto = partes.slice(0, -1)
        .map((parte) => acentos[parte] || parte).join(" ");
      return resto ? resto + " (%)" : "%";
    }
    if (partes.length && partes[0] === "pct") {
      const resto = partes.slice(1)
        .map((parte) => acentos[parte] || parte).join(" ");
      return resto ? "% de " + resto : "%";
    }
    const llano = partes.map((parte) => acentos[parte] || parte).join(" ");
    return llano ? llano[0].toUpperCase() + llano.slice(1)
      : String(nombre || "");
  }
  function nombreOrdenLlano(nombre) {
    /* «ordenado por importe», nunca «importe_eur» (D4 re-QA
       0.11.107): el crudo sigue en title y procedencia. */
    const llano = nombreLegible(nombre);
    return llano ? llano[0].toLowerCase() + llano.slice(1) : llano;
  }
  function nombreDistinguible(texto, maximo) {
    /* Nombre largo acortado por el medio (D2 re-QA 0.11.107):
       truncar por la derecha dejaba dos categorías idénticas
       («Categoría extraordinariamente…») sin el número final que
       las distingue. Se conserva la cola de palabras finales y
       el nombre entero sigue en title/aria/tabla exacta. */
    const limpio = String(texto ?? "");
    const tope = maximo || 36;
    if (limpio.length <= tope) return limpio;
    const palabras = limpio.split(/\s+/).filter(Boolean);
    let cola = "";
    for (let i = palabras.length - 1; i >= 0; i -= 1) {
      const candidata = palabras[i] + (cola ? " " + cola : "");
      if (candidata.length > 16) break;
      cola = candidata;
    }
    if (!cola || cola.length >= tope - 8) {
      return limpio.slice(0, tope - 1).trimEnd() + "…";
    }
    const cabeza = limpio.slice(0, tope - cola.length - 2).trimEnd();
    return cabeza + "… " + cola;
  }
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

  /* ---------- Sesión de edición, guardado y deshacer ---------- */
  function marcarGuardado(texto) {
    const zona = $("dashboard-guardado");
    if (zona) zona.textContent = texto;
  }
  function cerrarDialogosDashboard() {
    /* Ningún modal del dashboard sobrevive a salir de edición ni
       tapa la vista ampliada: el de versiones quedaba abierto
       tras «Salir sin guardar» (re-QA final2, T5/T6). */
    document.querySelectorAll(
      "#dialogo-historial-panel, #dialogo-catalogo-dashboard, " +
      "#dialogo-plantillas-panel, #dialogo-modificar-pieza, " +
      "#dialogo-detalle-cifra, #dialogo-salir-sin-guardar, " +
      "#dialogo-exportar-panel, " +
      "#dialogo-aviso-editor, " +
      "#dialogo-centro-avisos")
      .forEach((dialogo) => { if (dialogo.open) dialogo.close(); });
    if (exportacionPanel.control) exportacionPanel.control.abort();
    const procedencia = $("dashboard-procedencia-flotante");
    if (procedencia) procedencia.hidden = true;
    flotanteProcedenciaModo = null;
  }
  function abrirDialogoDashboard(dialogo, abridorExacto) {
    /* Un solo modal del dashboard a la vez (re-QA final3, T5):
       Modificar y Versiones se apilaban y al cerrar uno el otro
       seguía debajo. Abrir uno cierra los demás. */
    if (!dialogo) return;
    /* Corrección 6 F8 G4 p.3: el retorno exacto también a la
       vista. Al cerrar, si el foco quedó en quien abrió o cayó
       a BODY y quien abrió sigue visible, se trae a viewport
       sin necesitar el siguiente Tab; si otra pieza ya puso el
       foco en su sitio (añadir, «Editar ▾» al salir, restaurar
       repintando) no se roba, y con otro modal abierto tampoco
       se enfoca detrás de él. */
    /* Corrección 7 F8 G4 p.3: quien abre tras un await
       (historial) captura su botón antes de esperar; si no,
       el retorno caía en «Añadir una pieza». */
    const abridor = abridorExacto &&
        abridorExacto !== document.body
      ? abridorExacto
      : document.activeElement &&
        document.activeElement !== document.body
        ? document.activeElement : null;
    /* Quien abrió desde un menú (historial desde «Editar ▾»)
       queda oculto al cerrarse el menú: el retorno exacto
       posible es el botón del menú, nunca BODY. */
    if (abridor) dialogo._focoAbridor = abridor;
    if (!dialogo.dataset.retornoVisibleEnlazado) {
      dialogo.dataset.retornoVisibleEnlazado = "1";
      dialogo.addEventListener("close", () => {
        const destino = dialogo._focoAbridor;
        dialogo._focoAbridor = null;
        if (!destino) return;
        /* Corrección 9 F8 G4 p.3: el retorno no espera a un
           frame de pintado (en Chromium headless el rAF puede
           no llegar y el foco quedaba en BODY tras Escape en
           historial); asentado el cierre, si nadie puso el foco
           en su sitio, vuelve a quien abrió. */
        setTimeout(() => {
          if (document.querySelector("dialog:modal")) return;
          const activo = document.activeElement;
          /* Corrección 11 F8 G4 p.3: solo se respeta un foco
             visible fuera del diálogo cerrado. Un foco que
             quedó dentro del diálogo ya cerrado o sobre el
             abridor oculto del menú no está «puesto»: leerlo
             como puesto dejaba BODY tras Escape en «Restaurar
             una versión pasada». */
          if (activo && activo !== document.body &&
              activo !== destino && !dialogo.contains(activo) &&
              esVisibleParaFoco(activo)) return;
          const retorno = destinoRetornoDialogo(destino);
          if (retorno) enfocarVisible(retorno);
          else {
            /* Corrección 8 F8 G4 p.3: abridor ya inexistente
               (repintado) no deja el foco en BODY: respaldo
               visible de la barra del panel. */
            devolverFocoSinCaerEnBody(destino, null);
          }
        });
      });
    }
    cerrarDialogosDashboard();
    /* Ningún menú queda abierto detrás del modal (Extra). */
    if (typeof cerrarMenus === "function") cerrarMenus();
    if (!dialogo.open) dialogo.showModal();
  }
  function limpiarAvisoCopia() {
    /* El aviso «Copia creada…» muere cuando la copia ya no está
       (deshacer, salir sin guardar): obsoleto no se queda. */
    const caja = $("mensaje-informes");
    if (caja && /Copia creada/i.test(caja.textContent)) {
      caja.textContent = "";
      caja.className = "mensaje";
    }
  }
  function fotoSesion() {
    return JSON.stringify({ nombre: PD.panel.nombre,
      definicion: definicion() });
  }
  function pintarEstadoSesion() {
    const zona = $("dashboard-estado-sesion");
    if (zona) {
      zona.textContent = PD.sucioSesion
        ? "● Cambios sin guardar en esta sesión"
        : "✓ Sin cambios sin guardar";
      zona.classList.toggle("sin-guardar", PD.sucioSesion);
    }
    if (PD.editando) {
      marcarGuardado(PD.sucioSesion
        ? "Sin guardar: pulsa «Guardar» o «Guardar y salir»"
        : "Guardado");
    }
    actualizarDeshacer();
  }
  function marcarSucioSesion() {
    if (!PD.editando) return;
    /* El blanco local aún no existe en la API: sucio hasta guardar,
       aunque su foto no cambie (D1 grupo 5). */
    PD.sucioSesion = PD.blancoSinGuardar ||
      fotoSesion() !== PD.fotoInicialSesion;
    pintarEstadoSesion();
  }
  function cerrarDeshacerSesion() {
    /* Al guardar, deshacer ya no vuelve atrás: la foto inicial pasa
       a ser lo guardado y el historial de la sesión se vacía. Para
       volver a un estado anterior, restaurar una versión pasada. */
    PD.historial = [];
    PD.sucioSesion = false;
    if (PD.panel) PD.fotoInicialSesion = fotoSesion();
    // El aviso verde de «sin guardar» muere al guardar: seguir
    // enseñándolo tras Guardar y salir era un aviso obsoleto.
    const caja = $("mensaje-informes");
    if (caja && /sin guardar/i.test(caja.textContent)) {
      caja.textContent = "";
      caja.className = "mensaje";
    }
    pintarEstadoSesion();
  }
  function fotoParaDeshacer() {
    // Deshacer solo dentro de la sesión de edición actual.
    if (!PD.editando) return;
    PD.historial.push(JSON.stringify(definicion()));
    if (PD.historial.length > 50) PD.historial.shift();
    actualizarDeshacer();
  }
  function descripcionVista(filtros, interaccion) {
    /* En llano, qué vista es: periodo, filtros, cruce y
       comparación puestos; sin nada, todo el periodo. */
    const puestos = [];
    for (const filtro of filtros || []) {
      const datos = filtro.datos || {};
      if (datos.tipo_filtro === "periodo") {
        if (!datos.seleccion || datos.seleccion === "todo") continue;
        const opcion = (datos.opciones || []).find((o) =>
          String(o.valor) === String(datos.seleccion));
        puestos.push("periodo " + (datos.seleccion === "ultimo"
          ? "último" : opcion ? opcion.etiqueta : datos.seleccion));
      } else if (datos.tipo_filtro === "categoria" &&
          Array.isArray(datos.seleccion) && datos.seleccion.length) {
        puestos.push(String(filtro.titulo || "filtro").toLowerCase() +
          " = " + datos.seleccion.join(", "));
      } else if (datos.tipo_filtro === "rango" && datos.seleccion &&
          (datos.seleccion.desde !== null &&
            datos.seleccion.desde !== undefined ||
           datos.seleccion.hasta !== null &&
            datos.seleccion.hasta !== undefined)) {
        puestos.push(String(filtro.titulo || "filtro").toLowerCase() +
          (datos.seleccion.desde !== null &&
            datos.seleccion.desde !== undefined
            ? " desde " + formatoNumeroEspanol(datos.seleccion.desde)
            : "") +
          (datos.seleccion.hasta !== null &&
            datos.seleccion.hasta !== undefined
            ? " hasta " + formatoNumeroEspanol(datos.seleccion.hasta)
            : ""));
      }
    }
    const cruce = interaccion && interaccion.cruce;
    if (cruce) {
      puestos.push(String(cruce.columna).replaceAll("_", " ") +
        " = " + (cruce.etiqueta || cruce.valor) +
        (cruce.excluir ? " (el resto)" : ""));
    }
    const comparacion = interaccion && interaccion.comparacion;
    if (comparacion && comparacion.modo === "categoria" &&
        comparacion.valor) {
      puestos.push("comparar frente a " + comparacion.valor);
    } else if (comparacion && comparacion.modo === "objetivo" &&
        comparacion.objetivo !== null &&
        comparacion.objetivo !== undefined) {
      puestos.push("comparar contra el objetivo " +
        formatoNumeroEspanol(comparacion.objetivo));
    }
    return puestos.length ? puestos.join("; ")
      : "todo el periodo, sin filtros";
  }
  function vistaDeshacible() {
    if (!PD.panel) return null;
    for (let i = PD.historialVista.length - 1; i >= 0; i -= 1) {
      const entrada = PD.historialVista[i];
      if (entrada.proyectoId === estado.proyectoId &&
          entrada.panelId === PD.panel.id) return entrada;
    }
    return null;
  }
  function actualizarDeshacer() {
    const boton = $("dashboard-deshacer");
    if (!boton) return;
    if (PD.editando) {
      boton.disabled = !PD.historial.length;
      boton.textContent = "Deshacer";
      boton.title = "Deshacer el último cambio de esta sesión " +
        "de edición (Ctrl+Z)";
      boton.setAttribute("aria-label", boton.title);
      return;
    }
    const entrada = vistaDeshacible();
    if (entrada) {
      boton.disabled = false;
      boton.textContent = "Deshacer: volver a " + entrada.etiqueta;
      boton.title = "Deshacer el último cambio de periodo, un " +
        "filtro o un cruce y volver a " + entrada.etiqueta +
        " (Ctrl+Z)";
      boton.setAttribute("aria-label", boton.title);
    } else {
      boton.disabled = true;
      boton.textContent = "Deshacer";
      boton.title = "Deshace el último cambio de periodo, un " +
        "filtro o un cruce; la composición guardada no la " +
        "deshace: para eso, restaura una versión pasada " +
        "desde «Editar panel» (Ctrl+Z)";
      boton.setAttribute("aria-label", boton.title);
    }
  }
  function deshacer() {
    if (!PD.editando) {
      const entrada = vistaDeshacible();
      if (!entrada) {
        anunciar("No hay cambio de periodo, filtro o cruce que " +
          "deshacer. La composición guardada no se deshace así: " +
          "para volver a un estado guardado, restaura una " +
          "versión pasada desde «Editar panel».");
        return;
      }
      PD.historialVista.splice(
        PD.historialVista.indexOf(entrada), 1);
      PD.deshaciendoVista = true;
      actualizarDeshacer();
      const promesa = aplicarInteraccion((def) => {
        def.filtros = JSON.parse(JSON.stringify(entrada.filtros));
        def.arranque = def.arranque || {};
        if (entrada.interaccion) {
          def.arranque.interaccion = JSON.parse(
            JSON.stringify(entrada.interaccion));
        } else {
          delete def.arranque.interaccion;
        }
      }, afectadasArranque(null),
      "Deshecho: vuelves a " + entrada.etiqueta);
      return Promise.resolve(promesa).then((resultado) => {
        PD.deshaciendoVista = false;
        if (resultado === false) {
          // No se pudo volver: la vista sigue deshacible.
          PD.historialVista.push(entrada);
        }
        actualizarDeshacer();
        return resultado;
      });
    }
    const anterior = PD.historial.pop();
    if (!anterior) return;
    limpiarAvisoCopia();
    PD.panel.definicion = JSON.parse(anterior);
    pintarContexto();
    pintarPropuestas();
    quizaPrimeraVisita();
    pintarLienzo();
    /* Deshacer puede retirar la pieza enfocada (la copia recién
       creada): su tarjeta ya no existe y el foco caía a BODY
       (parcial 5 QA Grupo 6 F3). Queda en la primera pieza. */
    if (!document.activeElement ||
        document.activeElement === document.body ||
        !esVisibleParaFoco(document.activeElement)) {
      const destino = document.querySelector(
        "#dashboard-lienzo [data-pieza]") || $("dashboard-anadir");
      if (destino) destino.focus({ preventScroll: true });
    }
    marcarSucioSesion();
    anunciar("Cambio deshecho dentro de esta sesión de edición.");
  }
  function claveGuardado(proyectoId, panelId) {
    return String(proyectoId) + "|" + String(panelId);
  }
  function programarGuardado(motivo, silencioso) {
    if (!PD.panel) return;
    if (PD.editando) {
      // Sin guardado automático en la sesión: se guarda al pulsar
      // «Guardar» / «Guardar y salir» (o una acción del servidor).
      marcarSucioSesion();
      return;
    }
    /* Silencioso: memoria de la guía al abrir/saltar, sin
       «Guardando…/Guardado» encubierto sin acción (Extra QA). */
    if (!silencioso) marcarGuardado("Guardando…");
    /* Foto del panel Y del proyecto al programar, con temporizador
       propio por proyecto+panel: cambiar de panel o de proyecto y
       editar allí no cancela ni desvía este guardado. */
    const clave = claveGuardado(estado.proyectoId, PD.panel.id);
    const revision = (PD.revisiones.get(clave) || 0) + 1;
    PD.revisiones.set(clave, revision);
    const entrada = {
      panel: JSON.parse(JSON.stringify(PD.panel)),
      proyectoId: estado.proyectoId,
      motivo: motivo || "Guardado",
      silencioso: Boolean(silencioso),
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
    /* Filtros/comparación cambiados mientras guardaba no se pierden
       al adoptar la respuesta (T4: guardar conserva el periodo). */
    if (JSON.stringify((defLocal.arranque || {}).interaccion || null) !==
        JSON.stringify((defBase.arranque || {}).interaccion || null)) {
      defFusion.arranque = defFusion.arranque || {};
      defFusion.arranque.interaccion = JSON.parse(JSON.stringify(
        (defLocal.arranque || {}).interaccion || {}));
    }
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
    // En edición no hay autosave: queda como cambio sin guardar de
    // la sesión; fuera de edición se guarda como antes.
    programarGuardado("Conservar ediciones hechas mientras guardaba");
  }
  function detalleErrorLlano(error) {
    /* Sin texto técnico crudo (parcial 15 QA Grupo 5 F3):
       «Failed to fetch» no le dice nada a nadie, igual que ya
       se cerró en recalcular (G2) y detalle (G3). Solo se
       enseña el detalle llano de un rechazo del servidor
       (4xx, redactado para la persona); sin respuesta o con
       fallo del servidor se dice en llano qué comprobar. */
    return error && error.estadoHttp && error.estadoHttp < 500
      ? error.message
      : "la aplicación no ha respondido. Comprueba que sigue " +
        "en marcha en este equipo y vuelve a intentarlo.";
  }
  async function guardarSesion(motivo) {
    /* Guardar de verdad la sesión: persiste y cierra el deshacer. */
    if (!PD.panel) return false;
    let ok = await vaciarGuardados();
    if (ok && (PD.sucioSesion || !PD.panel.guardado)) {
      const clave = claveGuardado(estado.proyectoId, PD.panel.id);
      ok = await encolarGuardado({
        panel: JSON.parse(JSON.stringify(PD.panel)),
        proyectoId: estado.proyectoId,
        motivo: motivo || "Guardar sesión de edición",
        temporizador: null,
        clave,
        revision: PD.revisiones.get(clave) || 0,
      });
    }
    if (ok) cerrarDeshacerSesion();
    return ok;
  }
  async function asegurarPanelGuardado() {
    // Una acción del servidor (duplicar panel, copiar, componer,
    // aceptar propuesta) parte de lo que se ve: si la sesión tiene
    // cambios, se guardan antes y el deshacer de la sesión se cierra.
    if (PD.editando && PD.sucioSesion) return guardarSesion();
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
  function actualizarCachePaneles(guardado, proyectoId, idAnterior) {
    if (proyectoId !== estado.proyectoId || !estado.dashboard) return;
    const paneles = estado.dashboard.paneles || (estado.dashboard.paneles = []);
    let indice = paneles.findIndex((p) => p.id === guardado.id);
    if (indice < 0 && idAnterior && idAnterior !== guardado.id) {
      // El «Resumen» virtual (por-defecto) nace con id real al
      // guardarse tras la guía: su pestaña se sustituye, no se
      // duplica en dos «Resumen».
      indice = paneles.findIndex((p) => p.id === idAnterior);
    }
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
      actualizarCachePaneles(guardado, proyectoId, panel.id);
      if (PD.blancoSinGuardar && proyectoId === estado.proyectoId) {
        /* El blanco ya existe en la API: deja de ser solo local. */
        PD.blancoSinGuardar = false;
        PD.panelAnteriorBlanco = null;
      }
      const esActivo = PD.panel && PD.panel.id === guardado.id &&
        PD.proyectoId === proyectoId && proyectoId === estado.proyectoId;
      if (esActivo) {
        const localIgualAFoto =
          PD.panel.nombre === panel.nombre &&
          JSON.stringify(definicion()) === JSON.stringify(panel.definicion);
        const soloFiltrosDifieren = !localIgualAFoto && (() => {
          const sinFiltros = (def) => {
            const copia = JSON.parse(JSON.stringify(def || {}));
            copia.filtros = (copia.filtros || []).map((f) => {
              const limpio = { ...f };
              limpio.datos = { ...(f.datos || {}) };
              delete limpio.datos.seleccion;
              return limpio;
            });
            if (copia.arranque) delete copia.arranque.interaccion;
            return JSON.stringify(copia);
          };
          return PD.panel.nombre === panel.nombre &&
            sinFiltros(definicion()) === sinFiltros(panel.definicion);
        })();
        if (localIgualAFoto || soloFiltrosDifieren) {
          if (soloFiltrosDifieren) {
            const filtrosLocales = JSON.parse(JSON.stringify(
              definicion().filtros || []));
            const interaccionLocal = JSON.parse(JSON.stringify(
              (definicion().arranque || {}).interaccion || {}));
            guardado.definicion.filtros = filtrosLocales;
            guardado.definicion.arranque = guardado.definicion.arranque || {};
            guardado.definicion.arranque.interaccion = interaccionLocal;
            if (PD.editando) marcarSucioSesion();
          }
          // Sin ediciones nuevas: se adopta lo normalizado por el
          // servidor y se repinta si la normalización cambió algo
          // (p. ej. el formato de una cifra): lo que se lee es lo
          // guardado, no el formateado local provisional. Las
          // cifras de arranque que la respuesta trae recalculadas
          // no cuentan: al filtrar, el autosave llegaba antes que
          // el recálculo y repintaba el lienzo entero —la pieza
          // manual incluida— contra el «resto sin parpadeo» del
          // Bloque 5 (F3 G1). Esas cifras las repinta el recálculo
          // solo en las afectadas.
          const sinCifrasArranque = (def) => {
            const copia = JSON.parse(JSON.stringify(def || {}));
            for (const pieza of copia.piezas || []) {
              const receta = (pieza.opciones &&
                pieza.opciones.arranque) || {};
              if (receta.rol) delete pieza.datos;
            }
            return JSON.stringify(copia);
          };
          const normalizadoDifiere =
            sinCifrasArranque(guardado.definicion) !==
            sinCifrasArranque(panel.definicion);
          PD.panel = guardado;
          if (normalizadoDifiere) pintarLienzo();
        }
        // Si se siguió editando mientras guardaba, lo local manda y su
        // propio guardado pendiente lo persiste; nunca se re-guarda una
        // foto vieja encima de una edición posterior.
        pintarPestanas();
      }
      /* Al guardar por fin, el aviso de error anterior se va:
         quedarse decía «no se ha podido» con el panel ya
         guardado (parcial 15, reintento). */
      if (PD.errorGuardado) {
        PD.errorGuardado = false;
        mensaje("mensaje-informes", "", "exito");
      }
      if (!entrada.silencioso) {
        /* El guardado de filtros es automático y se dice: nada de
           un «Guardado» a secas que parezca pedido (T4). */
        const esFiltros = String(entrada.motivo || "")
          .startsWith("Recordar periodo");
        marcarGuardado((esFiltros
          ? "Guardado automático de filtros · " : "Guardado · ") +
          new Date().toLocaleTimeString("es-ES",
            { timeZone: "Europe/Madrid", hour: "2-digit",
              minute: "2-digit" }));
      }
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
      const detalleLlano = detalleErrorLlano(error);
      PD.errorGuardado = true;
      marcarGuardado("No se ha podido guardar: " + detalleLlano);
      mensajeFalloLimite(
        "No se ha podido guardar: " + detalleLlano +
        " Tu composición sigue en pantalla, sin perder nada: " +
        (PD.editando
          ? "pulsa «Guardar» para volver a intentarlo."
          : "se volverá a intentar al guardar el panel."));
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
    programarGuardado(motivo || "Guardado");
  }


  /* ---------- Mapa geográfico España por niveles ---------- */
  function geoAgregacion(pieza) {
    const geo = (pieza.datos && pieza.datos.extras &&
      pieza.datos.extras.geo) || {};
    const territorios = geo.territorios || [];
    const nivelDatos = geo.nivel_datos || "provincia";
    let estadoGeo = PD.geoEstado.get(pieza.id);
    if (!estadoGeo) {
      estadoGeo = { nivel: "comunidad", comunidad: null,
        comunidadNombre: null, provincia: null, provinciaNombre: null };
      PD.geoEstado.set(pieza.id, estadoGeo);
    }
    const orden = { pais: 0, comunidad: 1, provincia: 2, municipio: 3 };
    if (orden[estadoGeo.nivel] > orden[nivelDatos]) {
      estadoGeo.nivel = nivelDatos;
    }
    const grupos = new Map();
    for (const territorio of territorios) {
      if (estadoGeo.nivel === "provincia" && estadoGeo.comunidad &&
          String(territorio.comunidad_codigo) !== String(estadoGeo.comunidad)) continue;
      if (estadoGeo.nivel === "municipio" && estadoGeo.provincia &&
          String(territorio.provincia_codigo) !== String(estadoGeo.provincia)) continue;
      let codigo, nombre;
      if (estadoGeo.nivel === "comunidad") {
        codigo = territorio.comunidad_codigo || territorio.codigo;
        nombre = territorio.comunidad_nombre || territorio.nombre;
      } else if (estadoGeo.nivel === "provincia") {
        codigo = territorio.provincia_codigo || territorio.codigo;
        nombre = territorio.provincia_nombre || territorio.nombre;
      } else {
        codigo = territorio.codigo;
        nombre = territorio.nombre;
      }
      if (!codigo) continue;
      const grupo = grupos.get(String(codigo)) || {
        codigo: String(codigo), nombre, valor: null,
        comunidad: territorio.comunidad_codigo,
        comunidadNombre: territorio.comunidad_nombre,
        provincia: territorio.provincia_codigo,
        provinciaNombre: territorio.provincia_nombre,
        valoresOriginales: [],
      };
      if (territorio.valor !== null && territorio.valor !== undefined) {
        /* Grupo 5: al subir de nivel se agrega como manda la receta,
           no sumando siempre (una media de comunidades no es la
           suma de medias de provincias). */
        const agregacionGeo = geo.agregacion || "suma";
        const valorGeo = Number(territorio.valor);
        const cuantosGeo = Number(territorio.cuantos || 0);
        if (grupo.valor === null || grupo.valor === undefined) {
          grupo.valor = valorGeo;
        } else if (agregacionGeo === "media" || agregacionGeo === "porcentaje") {
          const pesoPrevio = grupo.cuantos || 0;
          grupo.valor = pesoPrevio + cuantosGeo
            ? (grupo.valor * pesoPrevio + valorGeo * cuantosGeo) /
              (pesoPrevio + cuantosGeo)
            : valorGeo;
        } else if (agregacionGeo === "maximo") {
          grupo.valor = Math.max(grupo.valor, valorGeo);
        } else if (agregacionGeo === "minimo") {
          grupo.valor = Math.min(grupo.valor, valorGeo);
        } else {
          grupo.valor += valorGeo;
        }
        grupo.cuantos = (grupo.cuantos || 0) + cuantosGeo;
      }
      grupo.valoresOriginales.push(...(territorio.valores_originales || []));
      grupos.set(String(codigo), grupo);
    }
    const filasGeo = [...grupos.values()]
      .sort((a, b) => (b.valor || 0) - (a.valor || 0));
    PD.geoFilas.set(pieza.id, filasGeo);
    return { geo, nivelDatos, estadoGeo, filasGeo, orden };
  }
  function profundizarGeo(pieza, fila) {
    const estadoGeo = PD.geoEstado.get(pieza.id) || { nivel: "comunidad" };
    let anuncioNivel = "";
    if (estadoGeo.nivel === "comunidad") {
      PD.geoEstado.set(pieza.id, { nivel: "provincia",
        comunidad: fila.codigo, comunidadNombre: fila.nombre,
        provincia: null, provinciaNombre: null });
      anuncioNivel = "Mapa de «" + pieza.titulo +
        "»: provincias de " + fila.nombre + ".";
    } else if (estadoGeo.nivel === "provincia") {
      PD.geoEstado.set(pieza.id, { ...estadoGeo, nivel: "municipio",
        provincia: fila.codigo, provinciaNombre: fila.nombre });
      anuncioNivel = "Mapa de «" + pieza.titulo +
        "»: municipios de " + fila.nombre + ".";
    }
    repintarPieza(pieza);
    /* Bajar de nivel también se anuncia (parcial 8): con «Ver»
       no había anuncio y el lector no sabía dónde estaba. Si el
       gesto además filtra (clic en el mapa), el anuncio del
       cruce llega después y es el que queda. */
    if (anuncioNivel) anunciar(anuncioNivel);
  }
  function nombreCortoGeo(nombre) {
    const corto = {
      "Cataluña/Catalunya": "Cataluña", "País Vasco/Euskadi": "Euskadi",
      "Comunidad de Madrid": "Madrid",
      "Castilla-La Mancha": "C-La Mancha", "Castilla y León": "C. y León",
      "Illes Balears": "Balears", "Principado de Asturias": "Asturias",
      "Región de Murcia": "Murcia", "Comunidad Foral de Navarra": "Navarra",
      "Santa Cruz de Tenerife": "S. C. Tenerife",
    };
    return corto[nombre] || nombre;
  }
  function tituloVisiblePieza(pieza) {
    /* Título que se enseña: en el mapa dice el nivel mirado
       (corrección 5 F8 G4 p.6, vecino: aria, resumen y tabla
       exacta decían «comunidades» mirando municipios). El
       guardado no se reescribe y el manual se respeta. */
    let titulo = (pieza.datos && pieza.datos.extras &&
      pieza.datos.extras.titulo_visible) || pieza.titulo;
    const receta = (pieza.opciones && pieza.opciones.arranque) || {};
    if (pieza.datos && pieza.datos.extras && pieza.datos.extras.geo &&
        !receta.titulo_manual) {
      const nivel = (PD.geoEstado.get(pieza.id) || {}).nivel ||
        "comunidad";
      const enMuestra = /en la muestra/.test(titulo || "");
      titulo = "¿Dónde pasa? Mapa por " +
        (nivel === "provincia" ? "provincias"
          : nivel === "municipio" ? "municipios" : "comunidades") +
        (enMuestra ? " (en la muestra)" : "");
    }
    return titulo;
  }
  function conclusionGrafico(pieza, datos, cifra, corta) {
    /* Resumen visible con nombres muy largos acortados (D3 QA
       ciega 0.11.105): el nombre entero sigue en el aria-label,
       la leyenda/lista, la procedencia y la tabla exacta.
       Corrección 1 G4 p.6: los empates se dicen enteros
       («Málaga mayor» escondía a Granada empatada) y la
       dispersión concluye en llano, nunca como categorías. */
    const acorta = (texto) => corta
      ? nombreDistinguible(texto, 30) : String(texto);
    const lista = (nombres) => nombres.length <= 1
      ? (nombres[0] || "")
      : nombres.slice(0, -1).join(", ") + " y " +
        nombres[nombres.length - 1];
    /* Corrección 6 F8 G4 p.6: apiladas y calor enseñan 20×12 en
       el gráfico, pero mayor/menor y empates miran todas las
       combinaciones reales (extras.combinaciones del productor);
       si se enseñan menos de las que hay, se declara cuántas de
       cuántas. Sin extras (foto vieja) se concluye sobre los
       puntos enseñados, sin inventar totales. */
    const combinaciones = datos.extras &&
      datos.extras.combinaciones;
    const cuenta = (n) => String(n)
      .replace(/\B(?=(\d{3})+(?!\d))/g, ".");
    const notaEnsenadas = combinaciones &&
        combinaciones.ensenadas < combinaciones.total
      ? "; el gráfico enseña " + cuenta(combinaciones.ensenadas) +
        " de " + cuenta(combinaciones.total) + " combinaciones"
      : "";
    if (datos.tipo_grafico === "mapa_calor" ||
        datos.tipo_grafico === "barras_apiladas") {
      const esCalor = datos.tipo_grafico === "mapa_calor";
      const ensenados = (datos.puntos || []).map((punto) => ({
        nombre: String(punto.x) + " · " +
          (esCalor ? punto.y : punto.serie),
        valor: esCalor
          ? (punto.extras ? punto.extras.valor : null) : punto.y,
      })).filter((punto) => punto.valor !== null &&
        punto.valor !== undefined &&
        Number.isFinite(Number(punto.valor)));
      const mayor = combinaciones && combinaciones.mayor
        ? { valor: Number(combinaciones.mayor.valor),
            nombres: combinaciones.mayor.nombres.map(
              (par) => par[0] + " · " + par[1]) }
        : null;
      const menor = combinaciones && combinaciones.menor
        ? { valor: Number(combinaciones.menor.valor),
            nombres: combinaciones.menor.nombres.map(
              (par) => par[0] + " · " + par[1]) }
        : null;
      if (!mayor && !ensenados.length) {
        return "Sin valores que resumir en el periodo que miras.";
      }
      const extremoReal = (extremo, etiqueta, etiquetaEmpate) =>
        extremo.nombres.length === 1
          ? extremo.nombres[0] + " " + etiqueta +
            " (" + cifra(extremo.valor) + ")"
          : lista(extremo.nombres) + " empatan como " +
            (etiquetaEmpate || etiqueta) +
            " (" + cifra(extremo.valor) + " cada una)";
      if (mayor && menor) {
        const total = combinaciones.total;
        if (mayor.valor === menor.valor) {
          return "Todas las combinaciones empatan a " +
            cifra(mayor.valor) + " en " + cuenta(total) +
            (total === 1 ? " combinación" : " combinaciones") +
            notaEnsenadas + ".";
        }
        return extremoReal(mayor, esCalor
            ? "es la celda mayor" : "mayor",
            esCalor ? "la celda mayor" : "mayor") + ", " +
          extremoReal(menor, esCalor
            ? "la celda menor" : "menor") +
          " en " + cuenta(total) +
          (total === 1 ? " combinación" : " combinaciones") +
          notaEnsenadas + ".";
      }
      const valores = ensenados.map((p) => Number(p.valor));
      const mayorV = Math.max(...valores);
      const menorV = Math.min(...valores);
      if (mayorV === menorV) {
        return "Todas las combinaciones empatan a " +
          cifra(mayorV) + " en " + ensenados.length +
          (ensenados.length === 1
            ? " combinación." : " combinaciones.");
      }
      return extremoReal({ valor: mayorV, nombres: ensenados
            .filter((p) => Number(p.valor) === mayorV)
            .map((p) => p.nombre) },
          esCalor ? "es la celda mayor" : "mayor",
          esCalor ? "la celda mayor" : "mayor") + ", " +
        extremoReal({ valor: menorV, nombres: ensenados
            .filter((p) => Number(p.valor) === menorV)
            .map((p) => p.nombre) },
          esCalor ? "la celda menor" : "menor") +
        " en " + ensenados.length +
        (ensenados.length === 1
          ? " combinación." : " combinaciones.");
    }
    if (datos.tipo_grafico === "mapa_puntos") {
      const pts = (datos.puntos || []).filter((punto) =>
        Number.isFinite(Number(punto.x)) && Number.isFinite(Number(punto.y)));
      if (!pts.length) return "Sin puntos que resumir en el periodo que miras.";
      const num = (v) => Number(v).toLocaleString("es-ES",
        { minimumFractionDigits: 4, maximumFractionDigits: 4 });
      return pts.length + (pts.length === 1 ? " punto" : " puntos") +
        " en su sitio: latitud entre " +
        num(Math.min(...pts.map((q) => Number(q.y)))) + " y " +
        num(Math.max(...pts.map((q) => Number(q.y)))) +
        ", longitud entre " +
        num(Math.min(...pts.map((q) => Number(q.x)))) + " y " +
        num(Math.max(...pts.map((q) => Number(q.x)))) + ".";
    }
    const puntos = (datos.puntos || []).filter((punto) =>
      punto.y !== null && punto.y !== undefined &&
      Number.isFinite(Number(punto.y)));
    if (!puntos.length) return "Sin valores que resumir en el periodo que miras.";
    const mayorY = Math.max(...puntos.map((p) => Number(p.y)));
    const menorY = Math.min(...puntos.map((p) => Number(p.y)));
    const nombre = (punto) => acorta(String(punto.x) +
      (punto.serie && punto.serie !== pieza.titulo ? " · " + punto.serie : ""));
    const extremo = (listaPuntos, valor, etiqueta, cada) => {
      const empatadas = listaPuntos
        .filter((p) => Number(p.y) === valor).map(nombre);
      return empatadas.length === 1
        ? empatadas[0] + " " + etiqueta + " (" + cifra(valor) + ")"
        : lista(empatadas) + " empatan como " + etiqueta +
          " (" + cifra(valor) + " " + (cada || "cada una") + ")";
    };
    /* Nivel real del mapa mirado (corrección 5 F8 G4 p.6): el
       resumen nombra comunidad/provincia/municipio según el
       nivel, con género y singular/plural; sin nivel declarado
       (otros gráficos) no se inventa ninguno. */
    const nivelMapa = datos.tipo_grafico === "mapa"
      ? ({ comunidad: { singular: "comunidad",
            plural: "comunidades", articulo: "la única",
            todas: "Todas las comunidades", cada: "cada una" },
          provincia: { singular: "provincia",
            plural: "provincias", articulo: "la única",
            todas: "Todas las provincias", cada: "cada una" },
          municipio: { singular: "municipio",
            plural: "municipios", articulo: "el único",
            todas: "Todos los municipios", cada: "cada uno" } }
        [datos.nivel_geo] || { singular: "comunidad",
          plural: "comunidades", articulo: "la única",
          todas: "Todas las comunidades", cada: "cada una" })
      : null;
    if (datos.tipo_grafico === "dispersion") {
      const pares = puntos
        .filter((p) => Number.isFinite(Number(p.x)))
        .map((p) => [Number(p.x), Number(p.y)]);
      if (!pares.length) return "Sin puntos que resumir en el periodo que miras.";
      const columnaX = datos.columna_x || "la primera cifra";
      const columnaY = datos.columna_y || "la segunda cifra";
      const xs = pares.map((par) => par[0]);
      const ys = pares.map((par) => par[1]);
      const numeroX = (valor) => Number(valor).toLocaleString("es-ES",
        { maximumFractionDigits: 2 });
      /* Corrección 7 F8 G4 p.5/6/18: rangos y medias miran las
         filas reales del recorte (extras.dispersion del
         productor), no la muestra enseñada; la muestra se
         declara. Sin extras (foto vieja) se concluye sobre los
         puntos enseñados, sin inventar totales. Espejo del HTML. */
      const real = datos.extras && datos.extras.dispersion;
      const cuenta = (n) => String(n)
        .replace(/\B(?=(\d{3})+(?!\d))/g, ".");
      const ensenados = real ? Number(real.ensenados) : pares.length;
      const xMin = real ? Number(real.x_min) : Math.min(...xs);
      const xMax = real ? Number(real.x_max) : Math.max(...xs);
      const yMin = real ? Number(real.y_min) : Math.min(...ys);
      const yMax = real ? Number(real.y_max) : Math.max(...ys);
      let texto = cuenta(ensenados) +
        (ensenados === 1 ? " punto" : " puntos") +
        (real && real.muestra
          ? " de muestra repartida de " + cuenta(real.filas) +
            " filas con las dos cifras"
          : ", uno por fila") +
        ": " + columnaX + " entre " +
        numeroX(xMin) + " y " + numeroX(xMax) +
        ", y " + columnaY + " entre " + cifra(yMin) +
        " y " + cifra(yMax) + ".";
      let mediaBaja = null;
      let mediaAlta = null;
      let relacion = null;
      if (real) {
        mediaBaja = real.media_baja;
        mediaAlta = real.media_alta;
        relacion = real.relacion;
      } else if (pares.length >= 4 && xMax > xMin) {
        const ordenados = [...pares].sort((a, b) => a[0] - b[0]);
        const mitad = Math.floor(ordenados.length / 2);
        const baja = ordenados.slice(0, mitad);
        const alta = ordenados.slice(mitad);
        const media = (grupo) =>
          grupo.reduce((suma, par) => suma + par[1], 0) / grupo.length;
        mediaBaja = media(baja);
        mediaAlta = media(alta);
        const rango = yMax - yMin;
        if (rango && Math.abs(mediaAlta - mediaBaja) > 0.1 * rango) {
          relacion = mediaAlta > mediaBaja ? "mayor" : "menor";
        }
      }
      const totalPares = real ? Number(real.filas) : pares.length;
      if (mediaBaja !== null && mediaBaja !== undefined &&
          mediaAlta !== null && mediaAlta !== undefined &&
          totalPares >= 4 && xMax > xMin) {
        if (relacion) {
          texto += " Cuando " + columnaX + " es mayor, " + columnaY +
            " tiende a ser " + relacion +
            " (media " + cifra(mediaAlta) + " frente a " +
            cifra(mediaBaja) + " en la mitad baja).";
        } else {
          texto += " No se ve una relación clara entre " + columnaX +
            " y " + columnaY + " en estos puntos.";
        }
      }
      return texto;
    }
    if (datos.tipo_grafico === "linea") {
      const primero = puntos[0]; const ultimo = puntos[puntos.length - 1];
      const direccion = Number(ultimo.y) > Number(primero.y) ? "Sube"
        : Number(ultimo.y) < Number(primero.y) ? "Baja" : "Se mantiene";
      return direccion + " de " + cifra(primero.y) + " (" + nombre(primero) +
        ") a " + cifra(ultimo.y) + " (" + nombre(ultimo) + "); máximo " +
        cifra(mayorY) + " en " +
        lista(puntos.filter((p) => Number(p.y) === mayorY).map(nombre)) +
        " y mínimo " + cifra(menorY) + " en " +
        lista(puntos.filter((p) => Number(p.y) === menorY).map(nombre)) + ".";
    }
    if (datos.tipo_grafico === "anillo") {
      const total = puntos.reduce((suma, punto) => suma + Number(punto.y), 0);
      const lideres = puntos.filter((p) => Number(p.y) === mayorY);
      const pct = total ? " (" + (100 * mayorY / total)
        .toLocaleString("es-ES", { maximumFractionDigits: 1 }) +
        " % del total" + (lideres.length > 1 ? " cada una)" : ")") : "";
      if (lideres.length > 1) {
        return lista(lideres.map(nombre)) + " empatan en cabeza: " +
          cifra(mayorY) + " cada una" + pct + ".";
      }
      return nombre(lideres[0]) + " lidera: " + cifra(mayorY) + pct + ".";
    }
    const nombradas = puntos.filter((punto) => String(punto.x) !== "Otros");
    const otros = puntos.find((punto) => String(punto.x) === "Otros");
    if (otros && nombradas.length) {
      if (nombradas.length === 1) {
        return nombre(nombradas[0]) + " (" + cifra(nombradas[0].y) +
          ") es la única categoría nombrada; «Otros» " +
          cifra(otros.y) + ".";
      }
      const mayorN = Math.max(...nombradas.map((p) => Number(p.y)));
      const menorN = Math.min(...nombradas.map((p) => Number(p.y)));
      if (mayorN === menorN) {
        return "Todas las categorías nombradas empatan a " +
          cifra(mayorN) + " entre " + nombradas.length +
          "; «Otros» " + cifra(otros.y) + ".";
      }
      return extremo(nombradas, mayorN, "mayor") + ", " +
        extremo(nombradas, menorN, "menor") +
        " entre " + nombradas.length + "; «Otros» " + cifra(otros.y) + ".";
    }
    const todasCategorias = new Set(
      (datos.puntos || []).map((punto) => String(punto.x)));
    const sinDatos = [...todasCategorias].filter((categoria) =>
      !puntos.some((punto) => String(punto.x) === categoria)).length;
    if (puntos.length === 1) {
      const queEs = nivelMapa
        ? nivelMapa.articulo + " " + nivelMapa.singular + " con datos"
        : "la única categoría con datos";
      return nombre(puntos[0]) + " (" + cifra(mayorY) + ") es " + queEs +
        (sinDatos
          ? ", de " + todasCategorias.size + " en la lista (" +
            sinDatos + " sin datos)."
          : ".");
    }
    if (mayorY === menorY) {
      return (nivelMapa ? nivelMapa.todas + " empatan: "
          : "Todas empatan: ") + lista(puntos.map(nombre)) +
        " (" + cifra(mayorY) + " " +
        (nivelMapa ? nivelMapa.cada : "cada una") + ")" +
        (datos.tipo_grafico !== "mapa" && todasCategorias.size > 1
          ? " en " + todasCategorias.size + " categorías" +
            (sinDatos ? " (" + sinDatos + " sin datos)." : ".")
          : ".");
    }
    if (datos.tipo_grafico === "mapa") {
      return extremo(puntos, mayorY, "mayor", nivelMapa.cada) + ", " +
        extremo(puntos, menorY, "menor", nivelMapa.cada) +
        ", entre " + puntos.length + " " +
        (puntos.length === 1 ? nivelMapa.singular
          : nivelMapa.plural) +
        (sinDatos ? ", con " + sinDatos + " sin datos." : ".");
    }
    return extremo(puntos, mayorY, "mayor") + ", " +
      extremo(puntos, menorY, "menor") +
      (todasCategorias.size > 1
        ? " en " + todasCategorias.size + " categorías" +
          (sinDatos ? " (" + sinDatos + " sin datos)." : ".")
        : ".");
  }
  function resumenGraficoHtml(pieza, datos, cifra, pista) {
    /* datos puede traer puntos del nivel que se está mirando
       (mapa por comunidad/provincia): la conclusión sale de ahí. */
    /* Resumen textual visible (G6A): conclusión + nota veraz del
       productor entera, sin truncar, y cifras exactas a un clic
       en la tabla de «De dónde sale». */
    const partes = [conclusionGrafico(pieza, datos, cifra, true)];
    const corto = datos.extras && datos.extras.resumen_corto;
    const visible = typeof corto === "string" ? corto : datos.resumen;
    if (visible) partes.push(visible);
    /* Durante un cruce el resumen declara qué reparto describe
       (vecino re-QA 0.11.214 p.6): la pieza origen enseña el
       reparto completo sin su propio cruce, que filtra el
       resto; las demás ya van filtradas por él. El mapa se
       recalcula también en origen, así que va filtrado. */
    const cruceResumen = interaccionActual().cruce;
    const recetaResumen = (pieza.opciones &&
      pieza.opciones.arranque) || {};
    if (cruceResumen && recetaResumen.rol) {
      const queCruce = "«" +
        String(cruceResumen.columna).replaceAll("_", " ") + " = " +
        (cruceResumen.etiqueta || cruceResumen.valor) + "»";
      const esOrigenCompleto = cruceResumen.pieza_id === pieza.id &&
        recetaResumen.rol !== "geo" &&
        recetaResumen.subtipo !== "mapa" &&
        datos.tipo_grafico !== "mapa";
      partes.push(esOrigenCompleto
        ? "Este reparto es el completo, sin aplicar el cruce " +
          "puesto (" + queCruce + "), que filtra el resto del panel."
        : "Este reparto ya va filtrado por el cruce puesto (" +
          queCruce + ").");
    }
    if (pista) partes.push(pista.trim());
    return '<p class="resumen-grafico" id="resumen-grafico-' +
      escapar(pieza.id) + '"' +
      (datos.resumen ? ' title="' + escapar(datos.resumen) + '"' : "") +
      '><strong>Resumen del gráfico:</strong> ' +
      escapar(partes.join(" ")) +
      ' <button type="button" class="boton-cifras-exactas" ' +
      'data-cifras-exactas="' + escapar(pieza.id) +
      '" aria-haspopup="dialog" aria-label="Ver cifras exactas en tabla de «' +
      escapar(tituloVisiblePieza(pieza)) +
      '»">Ver cifras exactas en tabla</button></p>';
  }
  function etiquetaGrafico(pieza, datos, cifra) {
    const clase = datos.tipo_grafico === "mapa_puntos" ? "Mapa de puntos"
      : datos.tipo_grafico === "mapa_calor" ? "Mapa de calor" : "Gráfico";
    return clase + " «" + tituloVisiblePieza(pieza) + "». " +
      conclusionGrafico(pieza, datos, cifra) +
      (datos.resumen ? " " + datos.resumen : "") +
      " Las cifras exactas están en la tabla de «Ver cifras exactas en tabla» y de «De dónde sale».";
  }
  function geoHtml(pieza, nota, cifra) {
    const { geo, nivelDatos, estadoGeo, filasGeo, orden } =
      geoAgregacion(pieza);
    const puedeProfundizar = orden[estadoGeo.nivel] < orden[nivelDatos];
    const migas = ['<button type="button" class="boton secundario" ' +
      'data-geo-nivel="comunidad" data-geo-pieza="' + escapar(pieza.id) +
      '">España</button>'];
    if (estadoGeo.comunidadNombre) {
      migas.push('<button type="button" class="boton secundario" ' +
        'data-geo-nivel="provincia" data-geo-pieza="' + escapar(pieza.id) +
        '">' + escapar(nombreCortoGeo(estadoGeo.comunidadNombre)) + "</button>");
    }
    if (estadoGeo.provinciaNombre && nivelDatos === "municipio") {
      /* Corrección 9 F8 G4 p.3: la miga del nivel actual
         (municipios de esta provincia) es enfocable con
         tabindex -1 para recibir el foco al bajar; sin esto el
         foco caía a la miga anterior (la comunidad). No es una
         parada Tab nueva: solo destino del retorno. */
      migas.push('<span aria-current="page" tabindex="-1" ' +
        'data-geo-actual="1">' +
        escapar(estadoGeo.provinciaNombre) + "</span>");
    }
    const recetaGeo = (pieza.opciones && pieza.opciones.arranque) || {};
    const grupoGeo = pieza.id + "-mapa";
    const hayBotonesGeo = filasGeo.length &&
      (puedeProfundizar || !PD.editando);
    const filas = filasGeo.map((fila, indice) => {
      const elegidaGeo = esCruceElegido(recetaGeo.columna,
        fila.valoresOriginales[0], fila.nombre, fila.valoresOriginales);
      return '<div class="desglose-fila mapa-fila' +
      claseCruce(recetaGeo.columna, fila.valoresOriginales[0],
        fila.nombre, fila.valoresOriginales) +
      '"><span class="desglose-nombre" title="' +
      escapar(fila.nombre) + '">' +
      escapar(nombreCortoGeo(fila.nombre)) + '</span><span class="desglose-valor">' +
      escapar(cifra(fila.valor)) + '</span>' +
      (puedeProfundizar
        ? '<button type="button" class="boton secundario" data-geo-ver="' +
          indice + '" data-geo-pieza="' + escapar(pieza.id) +
          '" aria-label="Ver dentro de ' + escapar(fila.nombre) +
          '"' + attrsRoving(grupoGeo, indice === 0) +
          '>Ver</button>' : "") +
      /* Editando no se filtra (parcial 13 QA Grupo 5 F3):
         «Filtrar» fuera en edición, como «Filas»; «Ver» baja
         de nivel sin filtrar y se queda. */
      (PD.editando ? "" :
      '<button type="button" class="boton secundario" data-geo-filtrar="' +
      indice + '" data-geo-pieza="' + escapar(pieza.id) +
      '" aria-pressed="' + String(elegidaGeo) +
      '" aria-label="Filtrar por ' + escapar(fila.nombre) +
      '"' + attrsRoving(grupoGeo,
        indice === 0 && !puedeProfundizar) +
      '>Filtrar</button>') +
      (recetaGeo.columna && !PD.editando
        ? htmlBotonFilas(pieza.id,
            { columna: recetaGeo.columna,
              valores: fila.valoresOriginales },
            fila.nombre, cifra(fila.valor),
            { grupo: grupoGeo, parada: false })
        : "") + "</div>";
    }).join("");
    const noRec = (estadoGeo.nivel === "comunidad"
      ? (geo.no_reconocidos || []) : []).map((n) =>
      '<div class="desglose-fila mapa-fila"><span class="desglose-nombre">' +
      escapar(n.nombre) + " (sin sitio en el mapa: " +
      escapar(n.motivo || "no reconocido") +
      ')</span><span class="desglose-valor">' + escapar(cifra(n.valor)) +
      "</span></div>").join("");
    const datosNivel = { ...(pieza.datos || {}), tipo_grafico: "mapa",
      nivel_geo: estadoGeo.nivel,
      puntos: filasGeo.map((fila) => ({
        x: nombreCortoGeo(fila.nombre), y: fila.valor })) };
    return '<nav class="mapa-migas" aria-label="Nivel del mapa">' +
      migas.join(" › ") + "</nav>" +
      '<div class="mapa-envoltura"><div class="pieza-grafico mapa-geo" data-grafico-pieza="' +
      escapar(pieza.id) + '" role="img" aria-label="' +
      escapar(etiquetaGrafico(pieza, datosNivel, cifra)
        .replace(/^Gráfico/, "Mapa")) +
      ' Las cifras exactas también están en la tabla siguiente."></div>' +
      '<div class="desglose-lista mapa-tabla"' +
      (hayBotonesGeo ? "" : ' tabindex="0"') + ' role="region" ' +
      'aria-label="Tabla del mapa «' +
      escapar(tituloVisiblePieza(pieza)) + '»' +
      (hayBotonesGeo
        ? ": " + filasGeo.length + " territorios, una parada Tab " +
          "y flechas para moverte entre ellos" : "") + '">' +
      (hayBotonesGeo ? htmlAyudaRoving(grupoGeo, filasGeo.length)
        : "") +
      filas + noRec + "</div></div>" +
      resumenGraficoHtml(pieza, datosNivel, cifra, nota) +
      '<p class="suave mapa-fuente">' + escapar(geo.fuente || "") + "</p>";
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
  function tablaHtmlDetalle(columnas, filas, semantica, ordenable) {
    /* Detalle con el mismo formato que los indicadores (QA
       0.11.66, F2-12): nota 7,5, porcentaje 25,0 %, año 2026 sin
       punto de miles e importe en euros; nunca crudo «7.5». */
    const sem = semantica || {};
    const formatear = (columna, valor) => {
      if (valor === null || valor === undefined || valor === "") return "—";
      const s = sem[columna.nombre] || {};
      const numero = typeof valor === "number" ? valor
        : Number(String(valor).replace(",", "."));
      const esCifra = Number.isFinite(numero) &&
        (s.agregacion || ["entero", "numero", "porcentaje"].includes(columna.tipo));
      if (!esCifra) return valorCelda(valor);
      if (s.agregacion === "anio" || /(^|_)(anio|ano)(_|$)/.test(columna.nombre.toLowerCase())) {
        return String(Math.trunc(numero));
      }
      if (s.agregacion === "porcentaje" || columna.tipo === "porcentaje") {
        const escala = s.escala_porcentaje || 1;
        return (numero * escala).toLocaleString("es-ES", {
          minimumFractionDigits: 1, maximumFractionDigits: 1 }) + " %";
      }
      return numero.toLocaleString("es-ES", {
        minimumFractionDigits: s.es_dinero ? 2 : 0,
        maximumFractionDigits: 2, useGrouping: "always" }) +
        (s.es_dinero ? " €" : "");
    };
    /* Compacta en el lienzo (D7′ re-QA 0.11.104): anchos fijos
       repartidos por rol, con sitio reservado al texto libre,
       para que la nota se lea envuelta sin scroll horizontal.
       La tabla completa y la ampliada siguen a ancho natural. */
    const compacta = Boolean(ordenable && ordenable.compacta);
    let html = '<table class="datos' +
      (compacta ? " detalle-compacta" : "") + '">' +
      (ordenable && ordenable.caption
        ? "<caption>" + escapar(ordenable.caption) + "</caption>"
        : "");
    if (compacta && (columnas || []).length) {
      const peso = (columna) => {
        const s = sem[columna.nombre] || {};
        if (s.vacia_en_detalle) return 1;
        return { texto: 2.6, temporal: 1.3, numerica: 1.2,
          categorica: 1.3, geografica: 1.3, identificador: 1.1,
          booleana: 0.9 }[s.rol] || 1.1;
      };
      const totalPeso = columnas.reduce(
        (suma, columna) => suma + peso(columna), 0) || 1;
      html += "<colgroup>" + columnas.map((columna) =>
        '<col style="width:' +
        (100 * peso(columna) / totalPeso).toFixed(1) + '%">').join("") +
        "</colgroup>";
    }
    html += "<thead><tr>";
    for (const columna of columnas || []) {
      const orden = ordenable && ordenable.orden;
      const esOrdenada = orden && orden.columna === columna.nombre;
      const vacia = sem[columna.nombre] &&
        sem[columna.nombre].vacia_en_detalle;
      const nombreCol = (sem[columna.nombre] &&
          sem[columna.nombre].nombre_llano)
        ? sem[columna.nombre].nombre_llano[0].toUpperCase() +
          sem[columna.nombre].nombre_llano.slice(1)
        : nombreLegible(columna.nombre);
      const etiquetaCol = '<span title="' + escapar(columna.nombre) +
        '">' + escapar(nombreCol) + "</span>" +
        /* Vacía declarada en la propia cabecera (D15′), no solo
           en un title: «vacio · vacía». */
        (vacia ? " · vacía" : "") +
        (columna.tipo ? ' <span class="suave">(' +
          escapar(nombreTipo(columna.tipo)) + ")</span>" : "");
      if (ordenable && ordenable.piezaId) {
        /* Ordenable de verdad (bloque 4; QA 0.11.67, F2-7): botón
           en la cabecera (ratón, Enter y Espacio), aria-sort en el
           th y flecha visible del sentido puesto. */
        const siguiente = esOrdenada && orden.direccion === "asc"
          ? "descendente" : "ascendente";
        html += '<th scope="col"' +
          (esOrdenada
            ? ' aria-sort="' + (orden.direccion === "desc"
              ? "descending" : "ascending") + '"'
            : "") + '><button type="button" class="orden-detalle" ' +
          'data-orden-detalle="' + escapar(ordenable.piezaId) +
          '" data-orden-columna="' + escapar(columna.nombre) +
          '" aria-label="Ordenar por ' + escapar(nombreCol) +
          " " + siguiente +
          (ordenable.contexto ? " " + escapar(ordenable.contexto)
            : ordenable.titulo ? " en «" + escapar(ordenable.titulo) + "»" : "") +
          '">' + etiquetaCol +
          (esOrdenada
            ? ' <span aria-hidden="true">' +
              (orden.direccion === "desc" ? "▼" : "▲") + "</span>"
            : "") + "</button></th>";
      } else {
        html += '<th scope="col"' +
          (esOrdenada
            ? ' aria-sort="' + (orden.direccion === "desc"
              ? "descending" : "ascending") + '"'
            : "") + ">" + etiquetaCol +
          (esOrdenada
            ? ' <span aria-hidden="true">' +
              (orden.direccion === "desc" ? "▼" : "▲") + "</span>"
            : "") + "</th>";
      }
    }
    html += "</tr></thead><tbody>";
    for (const fila of filas || []) {
      html += "<tr>" + (columnas || []).map((columna) => {
        const textoCelda = formatear(columna, fila[columna.nombre]);
        /* D9: nota larga truncada en la fila con acceso al texto
           completo (title), sin esconderlo. */
        /* D7: en compacto la celda larga se lee en 2 líneas con
           «…» (entera en title y en «Ver todas»): una categoría
           de 6 líneas dejaba 1 sola fila visible. */
        const interiorCelda = compacta
          ? '<span class="celda-detalle">' +
            escapar(nombreDistinguible(textoCelda, 26)) + "</span>"
          : escapar(textoCelda);
        return "<td" + (String(textoCelda).length > 40
          ? ' title="' + escapar(textoCelda) + '"' : "") + ">" +
          interiorCelda + "</td>";
      }).join("") + "</tr>";
    }
    return html + "</tbody></table>";
  }
  function totalVisibleDetalle(pieza, filasVisibles) {
    /* Total de lo filtrado (bloque 4; QA 0.11.66, F2-6): sobre
       todas las filas que pasan periodo y filtros, calculado por
       el productor, no sobre las que caben en pantalla. Solo
       medidas sumables: nota, % o año no se suman. */
    const datos = pieza.datos || {};
    const semantica = (datos.extras && datos.extras.columnas_semantica) || {};
    const totales = datos.extras && datos.extras.totales_filtrado;
    const estado = PD.detalleEstado.get(pieza.id);
    const buscando = estado && estado.buscado;
    let numFilas;
    let sumas;
    if (estado && estado.totalesBusqueda) {
      numFilas = estado.totalesBusqueda.filas;
      sumas = estado.totalesBusqueda.sumas || {};
    } else if (buscando && estado.filasCoincidentes) {
      numFilas = estado.filasCoincidentes.length;
      sumas = {};
      for (const columna of datos.columnas || []) {
        const s = semantica[columna.nombre] || {};
        if (s.agregacion !== "suma" || s.es_medida === false) continue;
        const valores = estado.filasCoincidentes
          .map((f) => Number(f[columna.nombre]))
          .filter((v) => Number.isFinite(v));
        if (valores.length) sumas[columna.nombre] = valores.reduce((a, b) => a + b, 0);
      }
    } else if (totales && totales.completo) {
      numFilas = totales.filas;
      sumas = totales.sumas || {};
    } else if (datos.extras && datos.extras.muestra_limite) {
      /* Corrección 3 G3 p.6/p.14: la página (100) no es la muestra
         declarada (1.000); se dicen las dos, como en la banda. */
      const muestra = datos.extras.muestra_limite;
      const fmt = (n) => String(Number(n)).replace(/\B(?=(\d{3})+(?!\d))/g, ".");
      return "En la muestra declarada de " + fmt(muestra.filas_muestra) +
        " filas de " + fmt(muestra.filas_reales) + " reales se " +
        "enseñan " + fmt(muestra.filas_pagina) +
        "; el total real no se presenta desde la muestra";
    } else if (totales && !totales.completo) {
      return "Total de lo visible: muestra guardada de " +
        (datos.filas || []).length + " filas; el total real no se " +
        "presenta desde la muestra";
    } else {
      numFilas = (filasVisibles || datos.filas || []).length;
      sumas = {};
    }
    const partes = [Number(numFilas).toLocaleString("es-ES") +
      (numFilas === 1 ? " fila filtrada" : " filas filtradas")];
    for (const nombre of Object.keys(sumas).slice(0, 3)) {
      const s = semantica[nombre] || {};
      partes.push((s.nombre_llano || nombre) + ": " +
        Number(sumas[nombre]).toLocaleString("es-ES", {
          minimumFractionDigits: s.es_dinero ? 2 : 0,
          maximumFractionDigits: 2, useGrouping: "always" }) +
          (s.es_dinero ? " €" : ""));
    }
    return "Total de lo visible: " + partes.join(" · ");
  }
  function ajustarTotalesVisibles() {
    /* El total es de lo filtrado entero; el sufijo del buscador
       dice cuántas coincidencias hay y cuántas se enseñan. */
    document.querySelectorAll("[data-total-visible]").forEach((total) => {
      const pieza = piezaPorId(total.dataset.totalVisible);
      if (!pieza) return;
      const estado = PD.detalleEstado.get(pieza.id) || {};
      const sufijo = (estado.buscado
        ? " (buscando «" + estado.buscado + "»" +
          (estado.coincidencias > (estado.filas || []).length
            ? ", se enseñan " + (estado.filas || []).length +
              " de " + Number(estado.coincidencias).toLocaleString("es-ES")
            : "") + ")"
        : "") + (estado.orden
          ? " · ordenado por " + nombreOrdenLlano(estado.orden.columna) + " " +
            (estado.orden.direccion === "desc" ? "de mayor a menor" : "de menor a mayor")
          : (pieza.datos.extras && pieza.datos.extras.orden_defecto
            /* Orden de nacimiento declarado en corto (D7′). */
            ? " · por " + nombreOrdenLlano(
              pieza.datos.extras.orden_defecto.columna) + " ↑"
            : ""));
      const texto = totalVisibleDetalle(pieza) + sufijo;
      if (total.textContent !== texto) total.textContent = texto;
    });
  }
  function avisosRPropiaHtml(datos) {
    /* Sin contraste / en espera de R dentro de la pieza propia:
       ámbar visible con enlace oficial y «Comprobar R», nunca
       solo en datos.avisos sin pintar (parcial QA grupo 6). */
    return (datos.avisos || [])
      .filter((aviso) => typeof esAvisoFaltaR === "function" && esAvisoFaltaR(aviso))
      .map((aviso) => avisoConAccionesRHtml(aviso)).join("");
  }
  function miniTendenciaHtml(datos) {
    /* E3A: mini-tendencia del indicador (últimos periodos con
       los mismos filtros). Hueco = corte de línea, nunca cero
       ni puente; las cifras exactas van en el aria-label. */
    const mini = datos.extras && datos.extras.mini_tendencia;
    if (!Array.isArray(mini) || mini.length < 2) return "";
    const valores = mini.map((punto) => punto.valor)
      .filter((valor) => valor !== null && valor !== undefined &&
        Number.isFinite(Number(valor)));
    if (valores.length < 2) return "";
    const min = Math.min(...valores.map(Number));
    const max = Math.max(...valores.map(Number));
    const rango = max - min || 1;
    const ancho = 72, alto = 20, margen = 2;
    const x = (i) => margen + i * (ancho - 2 * margen) / (mini.length - 1);
    const y = (v) => alto - margen -
      (Number(v) - min) / rango * (alto - 2 * margen);
    let trazos = "", tramo = [];
    const cerrar = () => {
      if (tramo.length > 1) {
        trazos += '<polyline points="' + tramo.join(" ") + '"/>';
      } else if (tramo.length === 1) {
        const [cx, cy] = tramo[0].split(",");
        trazos += '<circle cx="' + cx + '" cy="' + cy + '" r="1.8"/>';
      }
      tramo = [];
    };
    mini.forEach((punto, i) => {
      if (punto.valor === null || punto.valor === undefined) cerrar();
      else tramo.push(x(i).toFixed(1) + "," + y(punto.valor).toFixed(1));
    });
    cerrar();
    const cifraMini = (valor) => valor === null || valor === undefined
      ? "sin datos"
      : Number(valor).toLocaleString("es-ES",
          { maximumFractionDigits: 2 }) +
        (datos.formato === "moneda" ? " €"
          : datos.formato === "porcentaje" ? " %" : "");
    const etiqueta = "Mini-tendencia: " + mini.map((punto) =>
      punto.etiqueta + " " + cifraMini(punto.valor)).join(", ") + ".";
    return '<span class="mini-tendencia" role="img" aria-label="' +
      escapar(etiqueta) + '" title="' + escapar(etiqueta) + '">' +
      '<svg viewBox="0 0 ' + ancho + " " + alto + '" width="' + ancho +
      '" height="' + alto + '" aria-hidden="true" focusable="false">' +
      trazos + "</svg></span>";
  }
  function contenidoPropia(pieza) {
    const datos = pieza.datos || {};
    if (datos.calculando) {
      /* Umbral anti-parpadeo D3 también dentro de la tarjeta
         (corrección 2 G2 p.3): antes de 400 ms desde el inicio
         de la carga se reserva el hueco sin forma ni texto; si
         la cifra llega antes, el esqueleto no se enseña nunca. */
      if (Date.now() < PD.umbralEsqueletoHasta) {
        return '<div class="pieza-calculando ' +
          'pieza-calculando-espera" aria-hidden="true"></div>';
      }
      /* Primera pintura por pieza (corrección G2 p.4/p.13): el
         esqueleto vive dentro de la tarjeta real, en su hueco, y
         la cifra lo sustituye sin mover vecinos. Sin marca
         «Actualizando…» encima: tapaba el título (p.1). */
      const receta = (pieza.opciones && pieza.opciones.arranque) || {};
      const filas = filasConocidasPanel();
      return '<div class="pieza-calculando" role="status">' +
        formaEsqueletoHtml(pieza.tipo, receta.subtipo, receta.rol) +
        '<p class="esqueleto-texto">' +
        escapar(textoCalculandoFilas(filas)) + " " +
        escapar(textoRestoPanel(pieza.id)) + "</p></div>";
    }
    if (datos.error_calculo) {
      /* Error en su hueco (corrección G2 p.10): aviso llano con
         salida, sin tumbar el panel ni enseñar detalle crudo. */
      return '<div class="aviso-caja pieza-aviso" role="alert">' +
        "<p><strong>Esta pieza no se ha podido calcular.</strong> " +
        escapar(datos.texto || "La aplicación no ha respondido.") +
        " El resto del panel sigue igual y no se ha perdido nada.</p>" +
        '<span class="fila-botones"><button type="button" ' +
        'class="boton" data-reintentar-pieza="' + escapar(pieza.id) +
        '">Reintentar esta pieza</button></span></div>';
    }
    if (datos.aviso) {
      const esperaR = datos.motivo === "espera_r" ||
        (typeof esAvisoFaltaR === "function" && esAvisoFaltaR(datos.texto));
      if (esperaR) {
        const texto = /^en espera: falta R/i.test(datos.texto || "")
          ? datos.texto : "En espera: falta R. " + (datos.texto || "");
        return '<div class="aviso-caja pieza-aviso pieza-espera-r" role="status">' +
          "⏳ " + escapar(texto) +
          '<span class="fila-botones">' + accionesRHtml() + "</span></div>";
      }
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
          : etiquetaComp.startsWith("solo hay un")
            /* En llano según el grano (D21′): «solo hay un día
               de datos, sin día anterior». */
            ? etiquetaComp.replace(": aún no hay", ", sin")
                .replace(" con el que comparar", "")
            : etiquetaComp.startsWith("es el primer periodo")
              ? "primer periodo, sin anterior"
              : etiquetaComp.includes("muestra")
                ? "muestra guardada, sin comparación"
                : etiquetaComp.includes("rota")
                  ? "temporal rota, sin comparación"
                  : etiquetaComp.includes("no tiene filas")
                    ? etiquetaComp.replace("el periodo anterior ", "anterior ")
                        .replace(": sin comparación, no se salta al anterior con datos",
                          ", sin comparación")
                  : etiquetaComp.includes("no tiene valores")
                    ? "anterior sin valores, sin comparación"
                    : etiquetaComp.startsWith("sin columna temporal")
                      ? "sin columna temporal"
                      : /sin comparación|ya es «/.test(etiquetaComp)
                        ? etiquetaComp
                        : "sin periodo anterior";
        comparacion = '<span class="indicador-comparacion neutra" title="' +
          escapar(comp.etiqueta || "sin periodo anterior con el que comparar") +
          '">— ' + corta + "</span>";
      } else if (!ocultar) {
        const variacion = comp.variacion_absoluta || 0;
        const neutra = variacion === 0;
        const sube = variacion > 0;
        /* E3A: palabra además de flecha y color («mejor» cuando
           subir es bueno, «peor» cuando subir es malo) y el
           «Antes …» entero visible, sin truncar. */
        const direccionComp = (datos.extras &&
          datos.extras.direccion_comparacion) ||
          (datos.semaforo && datos.semaforo.direccion) || "mayor_mejor";
        const palabraComp = neutra ? "igual"
          : (sube === (direccionComp !== "menor_mejor")
              ? "mejor" : "peor");
        const antesTexto = comp.valor_anterior === null ||
            comp.valor_anterior === undefined ? ""
          : Number(comp.valor_anterior).toLocaleString("es-ES",
              { maximumFractionDigits: 2 }) +
            (datos.formato === "moneda" ? " €"
              : datos.formato === "porcentaje" ? " %" : "");
        comparacion = '<span class="indicador-comparacion' +
          (neutra ? " neutra" : "") + '" title="' +
          escapar((comp.variacion_formateada || "") + " " +
            (comp.etiqueta || "frente al periodo anterior")) + '">' +
          (neutra ? "● " : sube ? "▲ " : "▼ ") +
          (neutra ? "" : escapar(comp.variacion_formateada || "")) +
          (!neutra && comp.variacion_porcentual !== null && comp.variacion_porcentual !== undefined
            ? " (" + escapar(comp.variacion_porcentual.toLocaleString("es-ES",
                { minimumFractionDigits: 1, maximumFractionDigits: 1,
                  useGrouping: "always" })) + " %)"
            : "") + (neutra
            ? " igual " + escapar((comp.etiqueta || "frente al periodo anterior")
                .replace("frente al periodo anterior", "que el anterior")
                .replace(/^.* frente a /, "que ")
                .replace(/^que [^=]+ = /, "que ")
                .replace("frente al objetivo", "que el objetivo")
                .replace(/ \(mismo periodo\)$/, ""))
            /* Otra categoría sin repetir «categoria = Hogar frente
               a categoria = …»: de quién es la cifra lo dice la
               nota («Cifra de categoria = Hogar.») y la frase
               entera sigue en title/procedencia. Repetirlo
               envolvía la comparación a 2 líneas y, con la banda
               de persistencia, la nota se cortaba (F2-4/Extra
               re-QA entera 0.11.99). */
            : " " + escapar((comp.etiqueta || "frente al periodo anterior")
                .replace("frente al tramo equivalente del periodo anterior",
                  "frente al tramo equivalente anterior")
                .replace("frente al periodo anterior", "frente al anterior")
                .replace(/^.* frente a (?:[^=]+ = )?/, "frente a ")
                .replace(/ \(mismo periodo\)$/, ""))) +
          (antesTexto
            ? ' <span class="comparacion-antes">Antes ' +
              escapar(antesTexto) + "</span>"
            : "") +
          (neutra ? ""
            : ' <span class="comparacion-palabra">' + palabraComp +
              "</span>") +
          "</span>";
      }
      const semaforo = datos.semaforo
        ? '<span class="chip-semaforo nivel-' + escapar(datos.semaforo.nivel) +
          '" title="Semáforo: ' +
          (datos.semaforo.direccion === "menor_mejor"
            ? "verde hasta el " + datos.semaforo.umbral_ambar +
              " %, ámbar hasta el " + datos.semaforo.umbral_rojo + " %"
            : "verde desde el " + datos.semaforo.umbral_ambar +
              " %, ámbar desde el " + datos.semaforo.umbral_rojo + " %") +
          '">' +
          (datos.semaforo.nivel === "rojo" ? "⛔ Rojo"
            : datos.semaforo.nivel === "ambar" ? "⚠ Ámbar" : "✓ Verde") +
          "</span>" : "";
      return '<div class="pieza-indicador"><span class="indicador-valor">' +
        escapar(datos.valor_formateado || String(datos.valor)) + "</span>" +
        /* «Ver filas detrás» flota en flujo junto a la cifra y la
           nota envuelve a su alrededor: absoluto tapaba la nota
           «Incompleto hasta…» (QA entera 0.11.101, F2-20/Extra). */
        (pieza.opciones && pieza.opciones.arranque &&
            pieza.opciones.arranque.rol
          ? '<button type="button" class="boton secundario" ' +
            'data-detalle-cifra="' + escapar(pieza.id) +
            '" aria-label="Ver filas detrás de «' +
            escapar(pieza.titulo) + '»">Ver filas detrás</button>'
          : "") +
        semaforo +
        (datos.etiqueta ? '<span class="suave">' + escapar(datos.etiqueta) + "</span>" : "") +
        /* Comparación y nota en un solo párrafo (indicador-nota):
           en compacto fluyen juntas y la nota no queda como
           tercera línea cortada cuando la banda de persistencia
           baja la celda (F2-4/Extra re-QA entera 0.11.99). */
        miniTendenciaHtml(datos) +
        (comparacion || datos.resumen
          ? '<span class="indicador-nota">' + comparacion +
            (datos.resumen
              ? (comparacion ? " " : "") +
                '<span class="indicador-resumen" title="' +
                escapar(datos.resumen) + '">' +
                escapar((datos.extras && datos.extras.resumen_corto) ||
                  datos.resumen) + "</span>"
              : "") + "</span>"
          : "") + "</div>";
    }
    if (pieza.tipo === "alerta") {
      const icono = datos.nivel === "rojo" ? "⛔" : datos.nivel === "ambar" ? "⚠" : "✓";
      const palabra = datos.nivel === "rojo" ? "Rojo" : datos.nivel === "ambar" ? "Ámbar" : "Verde";
      return '<div class="pieza-alerta nivel-' + escapar(datos.nivel || "ambar") +
        '"><strong>' + icono + " " + palabra + " · " + escapar(datos.mensaje || "") +
        "</strong>" + (datos.detalle
          ? '<p title="' + escapar(datos.detalle) + '">' +
            escapar((datos.extras && datos.extras.detalle_corto) ||
              datos.detalle) + "</p>" : "") +
        (pieza.opciones && pieza.opciones.arranque &&
            pieza.opciones.arranque.rol
          ? '<button type="button" class="boton secundario" ' +
            'data-detalle-cifra="' + escapar(pieza.id) +
            '" aria-label="Ver filas detrás de «' +
            escapar(pieza.titulo) + '»">' +
            "Ver filas detrás</button>"
          : "") + "</div>";
    }
    if (pieza.tipo === "grafico") {
      /* Corrección 7 F8 G4 p.6: la pista del mapa solo nombra
         «Ver» si ese botón existe en el nivel mirado (con
         columna provincia, o ya en el nivel de datos, no hay
         «Ver» que pulsar). */
      const puedeVerMapa = datos.tipo_grafico === "mapa" &&
        datos.extras && datos.extras.geo
        ? (() => {
            const { nivelDatos, estadoGeo, orden } =
              geoAgregacion(pieza);
            return orden[estadoGeo.nivel] < orden[nivelDatos];
          })()
        : false;
      const pistaPulsar = pieza.opciones && pieza.opciones.arranque &&
          !PD.editando &&
          ["barras", "anillo", "mapa", "linea", "dispersion",
           "barras_apiladas", "mapa_calor"].includes(datos.tipo_grafico)
        ? (datos.tipo_grafico === "mapa"
            ? (puedeVerMapa
              ? "Pulsa un territorio para filtrar y ver dentro; «Ver» baja sin filtrar, «Filtrar» filtra sin bajar y «Filas» baja a sus registros. "
              : "Pulsa un territorio para filtrar; «Filtrar» filtra y «Filas» baja a sus registros. ")
            : datos.tipo_grafico === "linea"
              ? "Pulsa un punto para ver ese periodo; otro clic vuelve a todo. Mayús+clic: sus filas. "
              : "Pulsa para filtrar el resto; otro clic lo quita. Mayús+clic: sus filas. ") +
          "Con teclado, Tab llega a la primera opción de la pieza " +
          "y las flechas se mueven entre ellas; Tab otra vez sigue " +
          "a la siguiente pieza. "
        : "";
      const nota = pistaPulsar;
      const puntos = datos.puntos || [];
      const formatoY = (datos.extras && datos.extras.formato_y) || "numero";
      /* Miles con punto también en 1.500/5.500 (corrección 5
         F8 G4 p.6): es-ES a secas solo agrupa desde 10.000 y el
         mapa/resumen decía 5500 frente al 5.500 del resto. */
      const cifra = (valor) => valor === null || valor === undefined
        ? "sin datos"
        : Number(valor).toLocaleString("es-ES",
            { maximumFractionDigits: 2, useGrouping: "always" }) +
          (formatoY === "moneda" ? " €" : formatoY === "porcentaje" ? " %" : "");
      const receta = (pieza.opciones && pieza.opciones.arranque) || {};
      const pulsable = receta.columna && !PD.editando;
      /* Desglose legible (D1): con 5+ categorías o nombres largos
         las barras son una lista con nombre entero, barra y cifra,
         desplazable dentro de la pieza. En ECharts a 1366×768 las
         etiquetas se solapaban y no se leía qué barra era qué. */
      const nombreLargo = puntos.some((punto) => String(punto.x).length > 24);
      if (datos.tipo_grafico === "mapa" && datos.extras && datos.extras.geo) {
        return avisosRPropiaHtml(datos) + geoHtml(pieza, pistaPulsar, cifra);
      }
      if ((datos.tipo_grafico === "barras" &&
          (puntos.length >= 5 || nombreLargo)) ||
          (datos.tipo_grafico === "anillo" && nombreLargo)) {
        /* Anillo forzado con nombres largos: lista legible con
           nombre entero, barra, cifra y %; la leyenda del anillo
           se pisaba con el resumen (D3 QA ciega 0.11.105). */
        const totalAnillo = datos.tipo_grafico === "anillo"
          ? puntos.reduce((suma, punto) => suma + (Number(punto.y) || 0), 0)
          : 0;
        /* «Otros» no manda en la escala ni se esconde bajo el
           scroll (D2 re-QA 0.11.106): con 6.750 € las barras de
           600-825 € se leían como un punto. Las nombradas escalan
           entre ellas y «Otros» va en fila fija visible debajo,
           declarada como suma de las restantes. */
        const otrosPunto = puntos.find((punto) =>
          String(punto.x) === "Otros");
        const nombrados = otrosPunto
          ? puntos.filter((punto) => punto !== otrosPunto) : puntos;
        const mayor = Math.max(0, ...nombrados.map((punto) =>
          Math.abs(Number(punto.y) || 0)));
        const grupoDesglose = pieza.id + "-desglose";
        const paradaDesglose = Math.max(0, nombrados.findIndex(
          (punto) => esCruceElegido(receta.columna, punto.x)));
        const filas = nombrados.map((punto, indiceDesglose) => {
          const valor = Number(punto.y);
          const ancho = mayor && Number.isFinite(valor)
            ? Math.max(1, Math.round(100 * Math.abs(valor) / mayor)) : 0;
          const interior = '<span class="desglose-nombre" title="' +
            escapar(String(punto.x)) + '">' +
            escapar(nombreDistinguible(punto.x, 30)) + '</span>' +
            '<span class="desglose-pista"><span class="desglose-barra' +
            (valor < 0 ? " negativa" : "") + '" style="width:' + ancho +
            '%"></span></span>' +
            '<span class="desglose-valor">' + escapar(cifra(punto.y)) +
            (totalAnillo ? " (" + (100 * (Number(punto.y) || 0) /
              totalAnillo).toLocaleString("es-ES",
              { maximumFractionDigits: 1 }) + " %)" : "") + "</span>";
          const elegida = esCruceElegido(receta.columna, punto.x);
          return pulsable
            ? '<div class="fila-con-filas' +
              claseCruce(receta.columna, punto.x) + '">' +
              '<button type="button" class="desglose-fila" data-cruce-valor="' +
              escapar(String(punto.x)) + '" data-cruce-pieza="' +
              escapar(pieza.id) + '" aria-pressed="' + String(elegida) +
              '" aria-label="Filtrar por ' +
              escapar(String(punto.x)) + ": " + escapar(cifra(punto.y)) +
              '"' + attrsRoving(grupoDesglose,
                indiceDesglose === paradaDesglose) +
              '>' + interior + "</button>" +
              htmlBotonFilas(pieza.id,
                { columna: receta.columna, valores: [punto.x] },
                String(punto.x), cifra(punto.y),
                { grupo: grupoDesglose, parada: false }) + "</div>"
            : '<div class="desglose-fila">' + interior + "</div>";
        }).join("");
        /* «Otros» filtra el resto agrupado y se atenúa/resalta
           como una fila más (QA Grupo 2 F3 puntos 6 y 7): antes
           era un div mudo, sin efecto ni anuncio al pulsarlo, y
           quedaba a plena opacidad con otra fila elegida. */
        const interiorOtros = '<span class="desglose-nombre">Otros ' +
          '(suma de las restantes)</span>' +
          '<span class="desglose-pista"><span class="desglose-barra' +
          ' otros" style="width:100%"></span></span>' +
          '<span class="desglose-valor">' +
          escapar(cifra(otrosPunto ? otrosPunto.y : null)) + "</span>";
        const filaOtros = !otrosPunto ? ""
          : pulsable && esOtrosAgrupado(pieza)
            ? '<div class="fila-con-filas desglose-otros-envoltura' +
              claseCruce(receta.columna, "Otros", ETIQUETA_OTROS) + '">' +
              '<button type="button" class="desglose-otros" ' +
              'data-cruce-valor="Otros" data-cruce-pieza="' +
              escapar(pieza.id) + '" aria-pressed="' +
              String(esCruceElegido(receta.columna, "Otros",
                ETIQUETA_OTROS)) +
              '" aria-label="Filtrar por Otros, suma de las ' +
              'categorías que no entran en el top 10: ' +
              escapar(cifra(otrosPunto.y)) + '"' +
              attrsRoving(grupoDesglose, !nombrados.length) +
              '>' + interiorOtros +
              "</button>" +
              htmlBotonFilas(pieza.id,
                { columna: receta.columna,
                  valores: nombrados.map((punto) => String(punto.x)),
                  excluir: true },
                ETIQUETA_OTROS, cifra(otrosPunto.y),
                { grupo: grupoDesglose, parada: false }) + "</div>"
            : '<div class="desglose-otros' +
              claseCruce(receta.columna, "Otros", ETIQUETA_OTROS) +
              '" title="Suma de las categorías que no entran en ' +
              'el top 10">' + interiorOtros + "</div>";
        return '<div class="desglose-lista' +
          (nombrados.length > 6 ? " dos-columnas" : "") + '"' +
          (pulsable ? "" : ' tabindex="0"') + ' role="region" ' +
          'aria-label="Reparto «' + escapar(pieza.titulo) + "»: " +
          puntos.length + ' categorías' +
          (pulsable
            ? ", una parada Tab y flechas para moverte entre ellas"
            : "") + '">' +
          (pulsable ? htmlAyudaRoving(grupoDesglose, puntos.length)
            : "") +
          filas + "</div>" + filaOtros +
          resumenGraficoHtml(pieza, datos, cifra, nota) +
          (puntos.length > 11
            ? '<p class="suave desglose-ayuda">Desplaza la lista para ver ' +
              "las " + puntos.length + " categorías.</p>" : "");
      }
      if (datos.tipo_grafico === "anillo") {
        /* Anillo con leyenda en lista: nombre entero, cifra y %,
           sin solapar la leyenda sobre el anillo (F2-7). */
        const total = puntos.reduce((suma, punto) =>
          suma + (Number(punto.y) || 0), 0);
        const grupoAnillo = pieza.id + "-anillo";
        const paradaAnillo = Math.max(0, puntos.findIndex(
          (punto) => esCruceElegido(receta.columna, punto.x)));
        const leyenda = puntos.map((punto, indice) => {
          const pct = total
            ? (100 * (Number(punto.y) || 0) / total)
                .toLocaleString("es-ES", { maximumFractionDigits: 1 })
            : "0";
          const interior = '<span class="anillo-punto serie-' + (indice % 6) +
            '" aria-hidden="true"></span><span class="desglose-nombre" title="' +
            escapar(String(punto.x)) + '">' +
            escapar(nombreDistinguible(punto.x, 30)) +
            '</span><span class="desglose-valor">' +
            escapar(cifra(punto.y)) + " (" + pct + " %)</span>";
          const elegidaAnillo = esCruceElegido(receta.columna, punto.x);
          return pulsable
            ? '<div class="fila-con-filas' +
              claseCruce(receta.columna, punto.x) + '">' +
              '<button type="button" class="anillo-fila" data-cruce-valor="' +
              escapar(String(punto.x)) + '" data-cruce-pieza="' +
              escapar(pieza.id) + '" aria-pressed="' +
              String(elegidaAnillo) + '" aria-label="Filtrar por ' +
              escapar(String(punto.x)) + ": " + escapar(cifra(punto.y)) +
              " (" + pct + ' %)"' +
              attrsRoving(grupoAnillo, indice === paradaAnillo) +
              '>' + interior + "</button>" +
              htmlBotonFilas(pieza.id,
                { columna: receta.columna, valores: [punto.x] },
                String(punto.x), cifra(punto.y),
                { grupo: grupoAnillo, parada: false }) + "</div>"
            : '<div class="anillo-fila">' + interior + "</div>";
        }).join("");
        return '<div class="anillo-envoltura">' +
          '<div class="pieza-grafico anillo-grafico" data-grafico-pieza="' +
          escapar(pieza.id) + '" role="img" aria-label="' +
          escapar(etiquetaGrafico(pieza, datos, cifra)) +
          ' Los valores exactos también están en su leyenda."></div>' +
          '<div class="anillo-leyenda"' +
          (pulsable ? "" : ' tabindex="0"') + ' role="region" ' +
          'aria-label="Leyenda de «' + escapar(pieza.titulo) + '»' +
          (pulsable
            ? ": " + puntos.length + " categorías, una parada Tab " +
              "y flechas para moverte entre ellas" : "") + '">' +
          (pulsable ? htmlAyudaRoving(grupoAnillo, puntos.length)
            : "") +
          leyenda + "</div></div>" +
          resumenGraficoHtml(pieza, datos, cifra, nota);
      }
      const opcionesTeclado = (() => {
        if (PD.editando || !receta.rol) return [];
        if (datos.tipo_grafico === "linea" || receta.rol === "tendencia") {
          const filtroPeriodo = (definicion().filtros || []).find((f) =>
            f.opciones && f.opciones.arranque &&
            f.opciones.arranque.rol === "filtro_periodo");
          if (!filtroPeriodo) return [];
          return puntos.map((punto) => {
            const opcion = (filtroPeriodo.datos.opciones || []).find(
              (o) => o.etiqueta === punto.x);
            return opcion ? {
              periodo: opcion.valor, etiqueta: String(punto.x),
              cifra: cifra(punto.y),
              elegida: String(filtroPeriodo.datos.seleccion) ===
                String(opcion.valor),
              contexto: { periodo: opcion.valor },
            } : null;
          }).filter(Boolean);
        }
        if (!receta.columna) return [];
        /* Dispersión: varios puntos comparten x; la cifra del
           botón es la suma real de ese x en el recorte (extras
           del productor), que es lo que cruzar da; sumar los
           puntos de la muestra enseñada decía 681 € cuando el
           cruce daba 1.400 € (corrección 7 F8 G4 p.5). */
        const porX = new Map();
        for (const punto of puntos) {
          const clave = String(punto.x);
          if (clave === "Otros") continue;
          /* Mapa de calor (corrección 1 G4 p.5): la cifra vive en
             extras.valor e y es la segunda categoría; sumar y
             anunciaba «0 €» falso habiendo dato. */
          const valorPunto = datos.tipo_grafico === "mapa_calor"
            ? Number(punto.extras && punto.extras.valor) || 0
            : Number(punto.y) || 0;
          const previo = porX.get(clave);
          if (previo) previo.y += valorPunto;
          else porX.set(clave, { x: punto.x, y: valorPunto });
        }
        if (datos.tipo_grafico === "dispersion" &&
            datos.extras && datos.extras.dispersion &&
            Array.isArray(datos.extras.dispersion.por_x)) {
          for (const realX of datos.extras.dispersion.por_x) {
            const opcionX = porX.get(String(realX.x));
            if (opcionX) opcionX.y = Number(realX.suma);
          }
        }
        const opciones = [...porX.values()].map((punto) => ({
          valor: punto.x,
          etiqueta: datos.tipo_grafico === "dispersion"
            ? String(receta.columna).replaceAll("_", " ") + " = " +
              Number(punto.x).toLocaleString("es-ES",
                { maximumFractionDigits: 2 })
            : String(punto.x),
          cifra: cifra(punto.y),
          elegida: esCruceElegido(receta.columna, punto.x),
          contexto: { columna: receta.columna, valores: [punto.x] },
        }));
        /* «Otros» también por teclado (QA Grupo 2 F3 puntos
           6 y 11): misma exclusión que el clic. */
        const puntoOtros = puntos.find(
          (punto) => String(punto.x) === "Otros");
        if (puntoOtros && esOtrosAgrupado(pieza)) {
          opciones.push({
            valor: "Otros", etiqueta: ETIQUETA_OTROS,
            cifra: cifra(puntoOtros.y),
            elegida: esCruceElegido(receta.columna, "Otros",
              ETIQUETA_OTROS),
            contexto: { columna: receta.columna,
              valores: excluidosOtros(pieza), excluir: true },
          });
        }
        return opciones;
      })();
      /* Corrección 8 F8 G4 p.7/11: leyenda de series de
         apiladas en HTML en flujo (punto de color + nombre
         entero, envuelve en su hueco), como la del anillo; la
         leyenda ECharts sin sitio reservado se pisaba con las
         etiquetas de tramo, también en grises. */
      const seriesLeyenda = datos.tipo_grafico === "barras_apiladas"
        ? [...new Set(puntos.map((p) => p.serie).filter(Boolean))]
        : [];
      const leyendaSeries = seriesLeyenda.length > 1
        ? '<div class="leyenda-series" role="region" ' +
          'aria-label="Leyenda de series de «' +
          escapar(pieza.titulo) + '»">' +
          seriesLeyenda.map((nombre, indice) =>
            '<span class="leyenda-serie">' +
            '<span class="anillo-punto serie-' + (indice % 6) +
            '" aria-hidden="true"></span>' +
            escapar(nombre) + "</span>").join("") + "</div>"
        : "";
      return avisosRPropiaHtml(datos) +
        '<div class="pieza-grafico" data-grafico-pieza="' + escapar(pieza.id) +
        '" role="img" aria-label="' +
        escapar(etiquetaGrafico(pieza, datos, cifra)) + '"></div>' +
        leyendaSeries +
        htmlCruceTeclado(pieza, opcionesTeclado) +
        resumenGraficoHtml(pieza, datos, cifra, nota);
    }
    if (pieza.tipo === "tabla" && datos.columnas) {
      const filas = datos.filas || [];
      const cuentas = datos.cuentas || {};
      const total = cuentas.filas_entrada;
      const esMuestra = typeof total === "number" && total > filas.length;
      const resumenVisible = (datos.resumen || "")
        .replace(/^Se enseñan ([\d.]+) filas de la muestra declarada de ([\d.]+) de ([\d.]+) reales: no es el total\./,
          "Muestra declarada de $2 de $3 reales: se enseñan $1, no es el total.")
        .replace(/^Muestra de (\d+) de ([\d.]+) filas.*$/,
          "Muestra de $1 de $2: no es el total.")
        .replace(
        /^El periodo elegido \(«[^»]*»\) ya no existe en los datos: se enseña todo el periodo, sin comparación\. /,
        "Periodo caducado: todo. ")
        .replace(/ de todo el periodo \(\d+ en la salida\)/, "");
      const pintadas = filas.slice(0, FILAS_DETALLE_VISIBLES);
      /* Buscador y orden sobreviven al recálculo por filtros: se
         conservan y repintarPieza vuelve a pedirlos al productor
         con el universo nuevo (F2-7). */
      const previo = PD.detalleEstado.get(pieza.id) || {};
      const estadoDetalle = {
        filas: pintadas, sufijo: "",
        buscado: previo.buscado || "", orden: previo.orden || null,
        // Sin buscador ni orden, los totales de la búsqueda
        // anterior no se heredan: el total es el de las filas.
        coincidencias: (previo.buscado || previo.orden)
          ? previo.coincidencias : undefined,
        totalesBusqueda: (previo.buscado || previo.orden)
          ? previo.totalesBusqueda : undefined,
      };
      PD.detalleEstado.set(pieza.id, estadoDetalle);
      /* Sin orden pedido, el de nacimiento por fecha se declara
         con su flecha (D7′): no es orden de llegada disfrazado. */
      const ordenVisible = estadoDetalle.orden ||
        (datos.extras && datos.extras.orden_defecto) || null;
      const ordenable = { piezaId: pieza.id, orden: ordenVisible, titulo: pieza.titulo };
      const semantica = datos.extras && datos.extras.columnas_semantica;
      const columnasVacias = (datos.extras &&
        datos.extras.columnas_vacias) || [];
      const chipVacias = columnasVacias.length
        ? '<span class="chip-columna-vacia" title="' +
          escapar(columnasVacias.map((vacia) =>
            "«" + vacia.nombre + "» viene vacía en las " +
            Number(vacia.filas).toLocaleString("es-ES") +
            " filas que miras: se enseña declarada, no se esconde."
          ).join(" ")) + '">' +
          escapar(columnasVacias.map((vacia) =>
            "«" + vacia.nombre + "»: vacía en las " +
            Number(vacia.filas).toLocaleString("es-ES") +
            " filas que miras").join(" · ")) + "</span>"
        : "";
      const verTodas = (filas.length > FILAS_DETALLE_VISIBLES || esMuestra)
        ? '<details class="pieza-detalle"><summary data-ver-todas="' +
          escapar(pieza.id) + '">' +
          (datos.extras && datos.extras.muestra_limite
            ? "Ver " + filas.length + " filas de la muestra " +
              "declarada de " +
              String(Number(datos.extras.muestra_limite.filas_muestra))
                .replace(/\B(?=(\d{3})+(?!\d))/g, ".") + " (de " +
              String(Number(datos.extras.muestra_limite.filas_reales))
                .replace(/\B(?=(\d{3})+(?!\d))/g, ".") + " reales)"
            : esMuestra
            ? "Ver la muestra guardada (" + filas.length + " de " +
              Number(total).toLocaleString("es-ES") + " filas)"
            : "Ver todas las filas (" + filas.length + ")") +
          '</summary><div class="tabla-envoltura" data-tabla-completa="' +
          escapar(pieza.id) + '" tabindex="0" ' +
          'role="region" aria-label="Tabla completa «' + escapar(pieza.titulo) +
          '">' + tablaHtmlDetalle(datos.columnas, filas, semantica,
            { ...ordenable,
              contexto: "en todas las filas de «" + pieza.titulo + "»" }) +
          "</div></details>"
        : "";
      const recorte = datos.extras && datos.extras.recorte;
      const ensenarResumen = datos.resumen &&
        (/muestra|caducado|pocas filas/i.test(datos.resumen) ||
          (recorte && recorte.deja_fuera > 0 && recorte.filas_salida <= 50));
      /* «Ver todas» vive en la fila de herramientas, en el flujo:
         absoluto abajo tapaba el final de la columna de notas. */
      return '<div class="detalle-herramientas">' +
        '<label class="buscador-detalle"><span class="solo-lector">' +
        "Buscar en el detalle</span>" +
        '<input type="search" data-buscador-detalle="' + escapar(pieza.id) +
        '" placeholder="Buscar…" aria-label="Buscar en el detalle de «' +
        escapar(pieza.titulo) + '»" value="' +
        escapar(estadoDetalle.buscado) + '"></label>' +
        '<span class="total-visible" data-total-visible="' + escapar(pieza.id) +
        '">' + escapar(totalVisibleDetalle(pieza, pintadas)) +
        "</span>" + verTodas + chipVacias +
        (ensenarResumen
          ? '<span class="suave resumen-detalle' +
            /* Nota larga (alcance de otra categoría, ~230
               caracteres): en la fila de herramientas se quedaba
               en una columna de ~153 px y aplastaba la tabla de
               la pieza a ~3 px (parcial vecino re-QA 0.11.124,
               punto 17). Marcada larga, el CSS la baja a su
               propia fila a ancho completo y se lee entera sin
               robar la tabla; la corta queda como cerró G3. */
            (resumenVisible.length > 90
              ? " resumen-detalle-largo" : "") +
            '" title="' + escapar(datos.resumen) +
            '">' + escapar(resumenVisible) + "</span>" : "") + "</div>" +
        '<div class="tabla-envoltura" tabindex="0" role="region" aria-label="Tabla «' +
        escapar(pieza.titulo) +
        '». Si no cabe, solo esta zona se desplaza en horizontal">' +
        tablaHtmlDetalle(datos.columnas, pintadas, semantica,
          { ...ordenable, compacta: true,
            contexto: "en la vista corta de «" + pieza.titulo + "»" }) +
        "</div>";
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
        escapar(pieza.titulo) + '»" title="Pantalla completa (Esc para salir)">⛶</button>' +
        '<button type="button" class="boton secundario boton-salir-completa" ' +
        'data-salir-completa="' + escapar(pieza.id) + '">' +
        "Salir de pantalla completa (Esc)</button>";
    }
    return '<div class="pieza-barra-edicion">' +
      '<button type="button" class="pieza-asa" data-asa-pieza="' +
      escapar(pieza.id) + '" aria-label="Mover o redimensionar «' +
      escapar(pieza.titulo) + '» con el teclado: flechas para mover, ' +
      'Mayúsculas y flechas para cambiar el tamaño">⠿ mover</button>' +
      '<label class="solo-lector" for="titulo-pieza-' + escapar(pieza.id) +
      '">Título de la pieza</label>' +
      '<input type="text" id="titulo-pieza-' + escapar(pieza.id) +
      '" maxlength="200" value="' + escapar(pieza.titulo) +
      '" title="' + escapar(pieza.titulo) +
      '" data-titulo-pieza="' + escapar(pieza.id) + '">' +
      '<button type="button" class="boton secundario" data-modificar="' +
      escapar(pieza.id) + '" aria-label="Modificar «' +
      escapar(pieza.titulo) + '»">Modificar</button>' +
      '<button type="button" class="boton secundario" data-duplicar-pieza="' +
      escapar(pieza.id) + '" aria-label="Duplicar «' +
      escapar(pieza.titulo) + '»">Duplicar</button>' +
      '<button type="button" class="boton secundario" data-bloquear="' +
      escapar(pieza.id) + '" aria-pressed="' + String(Boolean(pieza.bloqueada)) +
      '" aria-label="' + (pieza.bloqueada ? "Desbloquear" : "Bloquear") +
      " «" + escapar(pieza.titulo) + '»">' +
      (pieza.bloqueada ? "Desbloquear" : "Bloquear") + "</button>" +
      '<button type="button" class="boton peligro" data-quitar-pieza="' +
      escapar(pieza.id) + '" aria-label="Quitar «' +
      escapar(pieza.titulo) + '» del panel"' +
      (pieza.bloqueada
        ? ' disabled title="Bloqueada: desbloquéala primero para quitarla"'
        : "") + ">Quitar</button></div>";
  }
  function textoProcedencia(pieza) {
    /* Grupo 5 (F2-20): la procedencia regenerada al recalcular
       manda sobre la foto guardada al componer; una pieza manual o
       del banco dice quién la produce, nunca se queda sin origen. */
    const extras = (pieza.datos && pieza.datos.extras) || {};
    if (extras.procedencia) return extras.procedencia;
    if (pieza.opciones && pieza.opciones.procedencia) {
      return pieza.opciones.procedencia;
    }
    if (pieza.informe_id) {
      const informe = informeDe(pieza);
      if (informe && informe.procedencia_texto) return informe.procedencia_texto;
      return "Resultado enviado al dashboard desde su productor: " +
        "la cifra la calcula esa pieza, no este panel.";
    }
    return "Pieza manual de este panel: sus cifras se teclean en " +
      "«Modificar» editando el panel y quedan como cambio de la " +
      "sesión hasta guardar.";
  }
  function procedenciaHtml(pieza) {
    return '<button type="button" class="boton secundario boton-procedencia" ' +
      'data-procedencia="' + escapar(pieza.id) + '" aria-haspopup="dialog" ' +
      'aria-label="De dónde sale «' + escapar(pieza.titulo) + '»">' +
      "De dónde sale</button>";
  }
  function posicionarFlotante(elemento, tarjeta) {
    /* Inspector/procedencia al lado contrario de la pieza para no
       taparla, acotado a la pantalla (G5A adaptativo). */
    elemento.style.left = ""; elemento.style.right = "";
    /* Con la barra de edición visible el flotante nace DEBAJO de
       ella (D8 QA ciega 0.11.105): antes el inspector tapaba
       «Guardar y salir». Su alto se acota al hueco que queda y
       desplaza por dentro. */
    const barraEdicion = document.querySelector(
      ".dashboard-barra-edicion");
    /* F8 G4 (2.4.11): el flotante nace bajo la cabecera fija
       (barra + franja), no bajo ella: «Cerrar» de procedencia
       quedaba tapado por la cabecera al ciclar con Tab. */
    const sueloCabecera = Math.max(8,
      ...["header.barra", ".franja"].map((selector) => {
        const nodo = document.querySelector(selector);
        if (!nodo) return 8;
        const caja = nodo.getBoundingClientRect();
        return caja.bottom > 0 && caja.top < window.innerHeight
          ? caja.bottom + 8 : 8;
      }));
    const sueloEdicion = Math.max(sueloCabecera,
      barraEdicion && !barraEdicion.hidden
        ? barraEdicion.getBoundingClientRect().bottom + 8 : 8);
    elemento.style.maxHeight =
      Math.max(160, window.innerHeight - sueloEdicion - 8) + "px";
    elemento.style.top = sueloEdicion + "px";
    /* Ancho real ya visible: procedencia mide 400 e inspector 380;
       suponer 380 sacaba la procedencia 8 px por la derecha a
       1366 (QA grupo 5, D2). Se mide y se acota a la pantalla. */
    const ancho = elemento.getBoundingClientRect().width ||
      Math.min(400, window.innerWidth - 16);
    let izquierda = window.innerWidth - ancho - 12;
    if (tarjeta) {
      const caja = tarjeta.getBoundingClientRect();
      if (caja.left + caja.width / 2 > window.innerWidth / 2) {
        izquierda = 12;
      }
      const alto = Math.min(elemento.scrollHeight || 480,
        window.innerHeight - sueloEdicion - 8);
      elemento.style.top = Math.max(sueloEdicion,
        Math.min(caja.top, window.innerHeight - alto - 8)) + "px";
    }
    izquierda = Math.max(8,
      Math.min(izquierda, window.innerWidth - ancho - 8));
    elemento.style.left = izquierda + "px";
  }
  let focoAntesProcedencia = null;
  let selectorFocoProcedencia = null;
  function esVisibleParaFoco(elemento) {
    if (!elemento || !elemento.isConnected) return false;
    if (elemento.hidden || elemento.disabled) return false;
    const caja = elemento.getBoundingClientRect();
    if (!caja.width || !caja.height) return false;
    const estilo = getComputedStyle(elemento);
    return estilo.display !== "none" && estilo.visibility !== "hidden";
  }
  function destinoRetornoDialogo(abridor) {
    /* Corrección 7 F8 G4 p.3: retorno a quien abrió; si abrió
       desde un menú ya cerrado (historial desde «Editar ▾»),
       al botón de ese menú, nunca a BODY. */
    if (!abridor) return null;
    if (esVisibleParaFoco(abridor)) return abridor;
    /* Corrección 11 F8 G4 p.1/3: el abridor puede haberse
       repintado mientras el diálogo estaba abierto —al
       confirmar «Solo recalcular», pintarContexto sustituye
       «Actualizar ahora»— y el nodo capturado queda
       desconectado: el retorno es su equivalente vigente que
       lo pidió, no el respaldo genérico «Propuestas». */
    const equivalentes = [];
    if (abridor.hasAttribute &&
        abridor.hasAttribute("data-actualizar-ahora")) {
      equivalentes.push("[data-actualizar-ahora]");
    }
    if (abridor.id) equivalentes.push("#" + CSS.escape(abridor.id));
    if (abridor.dataset && abridor.dataset.accionPanel) {
      equivalentes.push('[data-accion-panel="' +
        CSS.escape(abridor.dataset.accionPanel) + '"]');
    }
    for (const selector of equivalentes) {
      const equivalente = document.querySelector(selector);
      if (equivalente && esVisibleParaFoco(equivalente)) {
        return equivalente;
      }
    }
    const menu = abridor.closest &&
      abridor.closest("[id^='menu-dashboard-']");
    if (menu) {
      const nombre = menu.id.replace("menu-dashboard-", "");
      const boton = document.querySelector(
        '[data-menu-dashboard="' + nombre + '"]');
      if (boton && esVisibleParaFoco(boton)) return boton;
    }
    return null;
  }
  function devolverFocoSinCaerEnBody(previo, selectorEquivalente) {
    /* Nunca BODY (D2 QA ciega 0.11.105): Esc dejaba el foco en
       body/«Saltar al contenido» porque el respaldo era un
       botón dentro del menú Editar cerrado. Se enfoca el botón
       que abrió, o su equivalente repintado por selector, o un
       control VISIBLE de la barra del dashboard. */
    /* Corrección 8 F8 G4 p.3: el destino exacto posible manda
       sobre cualquier respaldo: abridor visible, o botón del
       menú si el abridor quedó dentro de un menú ya cerrado
       (historial volvía a «Propuestas…», Borrar todo a BODY),
       o el equivalente por selector resuelto igual. */
    const equivalente = selectorEquivalente
      ? document.querySelector(selectorEquivalente) : null;
    const candidatos = [destinoRetornoDialogo(previo), previo,
      destinoRetornoDialogo(equivalente), equivalente,
      $("dashboard-propuestas-boton"),
      document.querySelector('[data-menu-dashboard="editar"]'),
      document.querySelector(
        ".dashboard-barra button:not([disabled])"),
      document.querySelector("#etapa-informes button:not([disabled])")];
    for (const destino of candidatos) {
      if (!esVisibleParaFoco(destino)) continue;
      /* Corrección 5 F8 G4 p.2/3: el retorno exacto también a
         la vista (nearest: si ya se ve, la página no se mueve);
         con preventScroll podía quedar fuera de viewport. */
      enfocarVisible(destino);
      if (document.activeElement === destino) return;
    }
  }
  function cerrarProcedencia() {
    const zona = $("dashboard-procedencia-flotante");
    if (zona) zona.hidden = true;
    flotanteProcedenciaModo = null;
    devolverFocoSinCaerEnBody(focoAntesProcedencia,
      selectorFocoProcedencia);
    focoAntesProcedencia = null;
    selectorFocoProcedencia = null;
  }
  function atraparTabEn(zona, evento) {
    /* Corrección 1 G4 p.3: el flotante atrapa el foco y cicla
       solo entre controles reales (sin BODY, sin el diálogo,
       sin títulos/errores con tabindex=-1; el grupo de radios
       es una parada, como manda el navegador). */
    if (evento.key !== "Tab" || !zona || zona.hidden) return;
    let enfocables = [...zona.querySelectorAll(
      'button:not([disabled]), a[href], input:not([disabled]), ' +
      'select:not([disabled]), textarea:not([disabled]), ' +
      'summary, [tabindex]:not([tabindex="-1"])')]
      .filter((el) => !el.closest("[hidden]") &&
        (el.offsetParent !== null || el === document.activeElement));
    const radios = enfocables.filter((el) =>
      el.tagName === "INPUT" && el.type === "radio");
    if (radios.length) {
      const elegida = radios.find((el) => el.checked) || radios[0];
      enfocables = enfocables.filter((el) =>
        !(el.tagName === "INPUT" && el.type === "radio") ||
        el === elegida);
    }
    if (!enfocables.length) { evento.preventDefault(); return; }
    const primero = enfocables[0];
    const ultimo = enfocables[enfocables.length - 1];
    /* Corrección 7 F8 G4 p.3: envolver también a viewport;
       con preventScroll «Cerrar» de fuentes quedaba en
       y=-1163 tras el ciclo. */
    if (evento.shiftKey && document.activeElement === primero) {
      evento.preventDefault(); enfocarVisible(ultimo);
    } else if (!evento.shiftKey && document.activeElement === ultimo) {
      evento.preventDefault(); enfocarVisible(primero);
    } else if (!zona.contains(document.activeElement)) {
      evento.preventDefault();
      enfocarVisible(evento.shiftKey ? ultimo : primero);
    }
  }
  function tabularSinSaltoEn(zona, evento) {
    /* Centro de avisos (corrección 2 G4 p.1): Tab sigue la
       pantalla sin salto. El Tab nativo centra el control
       lejano («Marcar resumen como visto» y≈503 → «Ver en el
       panel» y≈410, hacia arriba); aquí el siguiente control
       entra con el desplazamiento justo (nearest, con el
       scroll-padding que libra el pie pegajoso) y el ciclo no
       pasa por BODY. */
    /* Corrección 7 F8 G4 p.3: la misma trampa sirve para
       diálogos y para flotantes sin <dialog> (vista ampliada,
       guía expandida, menús, filtro de categoría): zona
       cerrada u oculta no atrapa. */
    if (evento.key !== "Tab" || !zona || zona.open === false ||
        zona.hidden) return;
    let enfocables = [...zona.querySelectorAll(
      'button:not([disabled]), a[href], input:not([disabled]), ' +
      'select:not([disabled]), textarea:not([disabled]), ' +
      'summary, [tabindex]:not([tabindex="-1"])')]
      .filter((el) => !el.closest("[hidden]") &&
        el.getClientRects().length);
    const radios = enfocables.filter((el) =>
      el.tagName === "INPUT" && el.type === "radio");
    if (radios.length) {
      const grupos = new Map();
      for (const radio of radios) {
        if (!grupos.has(radio.name)) grupos.set(radio.name, radio);
        if (radio.checked) grupos.set(radio.name, radio);
      }
      const elegidas = new Set(grupos.values());
      enfocables = enfocables.filter((el) =>
        !(el.tagName === "INPUT" && el.type === "radio") ||
        elegidas.has(el));
    }
    if (!enfocables.length) { evento.preventDefault(); return; }
    const indice = enfocables.indexOf(document.activeElement);
    const destino = indice === -1
      ? (evento.shiftKey
          ? enfocables[enfocables.length - 1] : enfocables[0])
      : enfocables[(indice + (evento.shiftKey ? -1 : 1) +
          enfocables.length) % enfocables.length];
    evento.preventDefault();
    enfocarVisible(destino);
  }
  function atraparTabProcedencia(evento) {
    /* Diálogo flotante no modal: Tab circula dentro (Cerrar ⇄
       tabla exacta y cualquier enlace/botón) y nunca sale por el
       final del documento cayendo en BODY antes de «Saltar al
       contenido» (parcial QA grupo 6). Esc cierra y devuelve. */
    if (evento.key !== "Tab") return;
    const zona = $("dashboard-procedencia-flotante");
    if (!zona || zona.hidden) return;
    const enfocables = [...zona.querySelectorAll(
      'button:not([disabled]), a[href], input:not([disabled]), ' +
      'select:not([disabled]), textarea:not([disabled]), ' +
      '[tabindex]:not([tabindex="-1"])')]
      .filter((el) => el.offsetParent !== null || el === document.activeElement);
    if (!enfocables.length) { evento.preventDefault(); return; }
    const primero = enfocables[0];
    const ultimo = enfocables[enfocables.length - 1];
    /* Corrección 7 F8 G4 p.3: envolver también a viewport;
       con preventScroll «Cerrar» de fuentes quedaba en
       y=-1163 tras el ciclo. */
    if (evento.shiftKey && document.activeElement === primero) {
      evento.preventDefault(); enfocarVisible(ultimo);
    } else if (!evento.shiftKey && document.activeElement === ultimo) {
      evento.preventDefault(); enfocarVisible(primero);
    } else if (!zona.contains(document.activeElement)) {
      evento.preventDefault();
      enfocarVisible(evento.shiftKey ? ultimo : primero);
    }
  }
  function tablaExactaPieza(pieza) {
    /* Tabla exacta al mismo nivel que la pieza y su resumen
       (corrección 3 F8 G4 p.18): en el mapa, comunidades si se
       miran comunidades, sin mezclar municipios de la tabla
       cruda; provincias/municipios solo si se bajó a ese nivel.
       Los no reconocidos van declarados, sin perder su cifra. */
    const datos = pieza.datos || {};
    if (datos.tipo_grafico === "mapa" && datos.extras &&
        datos.extras.geo) {
      const { geo, estadoGeo, filasGeo } = geoAgregacion(pieza);
      const nivel = estadoGeo.nivel === "provincia" ? "Provincia"
        : estadoGeo.nivel === "municipio" ? "Municipio"
        : "Comunidad";
      const medida = datos.columna_y || "Valor";
      const filas = filasGeo.map((fila) => ({
        [nivel]: fila.nombre, [medida]: fila.valor }));
      if (estadoGeo.nivel === "comunidad") {
        for (const n of geo.no_reconocidos || []) {
          filas.push({
            [nivel]: n.nombre + " (sin sitio en el mapa: " +
              (n.motivo || "no reconocido") + ")",
            [medida]: n.valor });
        }
      }
      return { columnas: [{ nombre: nivel, tipo: "texto" },
          { nombre: medida, tipo: "numero" }],
        filas, nivel: nivel.toLowerCase() };
    }
    return datos.tabla_exacta || null;
  }
  function notaTablaExacta(pieza) {
    /* Corrección 6 F8 G4 p.6: la tabla exacta de apiladas/calor
       trae todas las combinaciones; si el gráfico enseña menos
       se declara, y si la tabla corta en 5.000 se dice el total
       verdadero y cómo ver el resto. Corrección 7 p.6: la de
       dispersión trae los puntos enseñados y declara la muestra
       con las filas reales del recorte. */
    const dispersion = pieza.datos && pieza.datos.extras &&
      pieza.datos.extras.dispersion;
    if (dispersion && dispersion.muestra) {
      const cuentaD = (n) => String(n)
        .replace(/\B(?=(\d{3})+(?!\d))/g, ".");
      return " — muestra repartida de " +
        cuentaD(dispersion.ensenados) + " de " +
        cuentaD(dispersion.filas) +
        " filas con las dos cifras; rangos, medias y sumas " +
        "por valor miran las " + cuentaD(dispersion.filas) +
        " filas enteras del recorte";
    }
    const combinaciones = pieza.datos && pieza.datos.extras &&
      pieza.datos.extras.combinaciones;
    if (!combinaciones) return "";
    const cuenta = (n) => String(n)
      .replace(/\B(?=(\d{3})+(?!\d))/g, ".");
    if (combinaciones.tabla_corte) {
      return " — se enseñan las primeras " +
        cuenta(combinaciones.tabla_filas) + " de " +
        cuenta(combinaciones.total) +
        " combinaciones; el resto se ve exportando los datos " +
        "del detalle filtrado desde «Exportar»";
    }
    if (combinaciones.ensenadas < combinaciones.total) {
      return " — todas las " + cuenta(combinaciones.total) +
        " combinaciones; el gráfico enseña " +
        cuenta(combinaciones.ensenadas) + " de " +
        cuenta(combinaciones.total);
    }
    return "";
  }
  function abrirProcedencia(piezaId, boton) {
    const pieza = piezaPorId(piezaId);
    const zona = $("dashboard-procedencia-flotante");
    if (!pieza || !zona) return;
    cerrarMenus();
    flotanteProcedenciaModo = { tipo: "procedencia" };
    focoAntesProcedencia = boton || document.activeElement;
    /* Corrección 8 F8 G4 p.3: el equivalente es el abridor real;
       abierto desde «Ver cifras exactas en tabla», el retorno
       es a ese enlace aunque la tarjeta se repinte con el
       flotante abierto, no a «De dónde sale». */
    selectorFocoProcedencia = boton &&
        boton.dataset.cifrasExactas
      ? '[data-cifras-exactas="' + CSS.escape(piezaId) + '"]'
      : '[data-procedencia="' + CSS.escape(piezaId) + '"]';
    $("procedencia-flotante-titulo").textContent =
      "De dónde sale «" + tituloVisiblePieza(pieza) + "»";
    const exacta = tablaExactaPieza(pieza);
    $("procedencia-flotante-cuerpo").innerHTML =
      "<p>" + escapar(textoProcedencia(pieza)) + "</p>" +
      (exacta && (exacta.filas || []).length
        ? '<p><strong>Tabla exacta (' + exacta.filas.length +
          ' filas)' + escapar(notaTablaExacta(pieza)) +
          '</strong></p><div class="tabla-envoltura" tabindex="0" ' +
          'role="region" aria-label="Tabla exacta de «' +
          escapar(tituloVisiblePieza(pieza)) + '»">' +
          tablaHtmlDetalle(exacta.columnas, exacta.filas,
            (pieza.datos.extras || {}).columnas_semantica,
            { caption: "Cifras exactas de «" +
              tituloVisiblePieza(pieza) +
              "»" + (exacta.nivel
                ? " por " + ({ comunidad: "comunidades",
                    provincia: "provincias",
                    municipio: "municipios" }[exacta.nivel] ||
                    exacta.nivel) + ", al nivel que miras"
                : "") +
              " (" + exacta.filas.length + " filas)" }) + "</div>"
        : "");
    zona.hidden = false;
    zona.scrollTop = 0;
    const tarjeta = document.querySelector(
      '[data-pieza="' + CSS.escape(pieza.id) + '"]');
    posicionarFlotante(zona, tarjeta);
    enfocarVisible($("procedencia-flotante-cerrar"));
    anunciar("Procedencia de «" + tituloVisiblePieza(pieza) +
      "» abierta. " +
      "Ciérrala con Esc o con «Cerrar».");
  }
  function detalleAmpliadoHtml(pieza) {
    /* Vista ampliada detallada con texto: qué dice la pieza, de
       dónde sale y sus cifras en palabras, no solo el gráfico
       grande. Solo se ve en pantalla completa / vista ampliada. */
    const datos = pieza.datos || {};
    const partes = [];
    if (pieza.informe_id) {
      const informe = informeDe(pieza);
      if (informe) {
        if (informe.resumen_texto) partes.push(informe.resumen_texto);
        if (informe.procedencia_texto) partes.push(informe.procedencia_texto);
      }
    } else {
      if (datos.resumen) partes.push(datos.resumen);
      if (pieza.tipo === "indicador" && datos.valor !== undefined &&
          datos.valor !== null) {
        partes.push("Valor: " + (datos.valor_formateado || datos.valor) +
          ((datos.comparacion || {}).etiqueta
            ? ". Comparación: " + datos.comparacion.etiqueta + "."
            : "."));
      }
      if (pieza.tipo === "grafico" && (datos.puntos || []).length) {
        /* Corrección 8 F8 G4 p.6: cada cifra nombra categoría y
           serie (provincia · municipio en apiladas); solo la
           provincia repetida era ambigua en pantalla completa.
           Corrección 11 p.6: en el mapa de calor y es la
           segunda categoría (el canal) y la cifra vive en
           extras.valor; tratarlo como el resto decía
           «Málaga: NaN» y perdía el canal. Misma cifra que
           resumen, tabla exacta y HTML (agrupación siempre y
           €/% según formato_y), y nunca NaN: lo no numérico
           es «sin datos». */
        const formatoY = (datos.extras && datos.extras.formato_y) ||
          "numero";
        const cifraDetalle = (valor) =>
          valor === null || valor === undefined ||
              !Number.isFinite(Number(valor))
            ? "sin datos"
            : Number(valor).toLocaleString("es-ES",
                { maximumFractionDigits: 2,
                  useGrouping: "always" }) +
              (formatoY === "moneda" ? " €"
                : formatoY === "porcentaje" ? " %" : "");
        const esCalor = datos.tipo_grafico === "mapa_calor";
        partes.push("Cifras: " + datos.puntos.slice(0, 24).map((punto) =>
          esCalor
            ? String(punto.x) + " · " + String(punto.y) + ": " +
              cifraDetalle(punto.extras ? punto.extras.valor : null)
            : String(punto.x) +
              (punto.serie && punto.serie !== pieza.titulo
                ? " · " + punto.serie : "") + ": " +
              cifraDetalle(punto.y)).join(" · ") + ".");
      }
      if (pieza.tipo === "tabla" && (datos.filas || []).length) {
        partes.push("Tabla de detalle con " + datos.filas.length +
          " filas visibles; la tabla exacta completa está en " +
          "«Ver el detalle y exportar».");
      }
      if (pieza.tipo === "alerta" && datos.detalle) {
        partes.push(datos.detalle);
      }
    }
    partes.push("De dónde sale: " + textoProcedencia(pieza));
    if (!partes.length) return "";
    return '<div class="pieza-ampliada-detalle"><h4>En detalle</h4>' +
      partes.map((parte) => "<p>" + escapar(parte) + "</p>").join("") +
      "</div>";
  }
  function htmlPieza(pieza) {
    /* Título veraz del periodo (D3): un top 10 con solo 5
       valores en el periodo se titula como lo que enseña; el
       título guardado de la pieza no se reescribe. */
    const tituloVisible = tituloVisiblePieza(pieza);
    /* Cabecera en flujo: título, «De dónde sale» y ⛶ con su
       sitio reservado. Flotando absolutos tapaban la leyenda,
       la primera barra del top 10 y la alerta (QA entera
       F2-6/F2-13/Extra). */
    /* «Actualizando…» vive en el estado, no solo en el DOM: si el
       guardado automático (u otro repintado) reconstruye la tarjeta
       con la petición aún en curso, la marca y el aria-busy vuelven
       con ella hasta que responde su secuencia (QA G1 F3 punto 6:
       desaparecían a los <350 ms con la red pausada). */
    const actualizando = PD.actualizando.has(pieza.id) ||
      Boolean(pieza.datos && pieza.datos.calculando);
    return '<article class="tarjeta pieza-dashboard' +
      (pieza.opciones && pieza.opciones.arranque ? " pieza-arranque" : "") +
      (pieza.bloqueada ? " bloqueada" : "") +
      (PD.seleccionada === pieza.id ? " seleccionada" : "") +
      (actualizando ? " actualizando" : "") +
      '" data-pieza="' + escapar(pieza.id) + '" tabindex="0" aria-label="Pieza «' +
      escapar(tituloVisible) + '»"' +
      (actualizando ? ' aria-busy="true"' : "") + ">" +
      (actualizando && !(pieza.datos && pieza.datos.calculando)
        ? '<span class="marca-actualizando">Actualizando…</span>' : "") +
      '<div class="pieza-cabecera"><h3>' + escapar(tituloVisible) +
      (pieza.informe_id ? ' <span class="chip-anadido">Añadido por ti</span>' : "") +
      (pieza.bloqueada ? ' <span class="etiqueta">bloqueada</span>' : "") + "</h3>" +
      procedenciaHtml(pieza) +
      botonAvisoHtml(pieza) +
      barraEdicion(pieza) +
      "</div>" +
      '<div class="pieza-cuerpo">' +
      avisoTardePiezaHtml(pieza) +
      (pieza.informe_id ? contenidoInforme(pieza) : contenidoPropia(pieza)) +
      detalleAmpliadoHtml(pieza) +
      "</div></article>";
  }

  /* ---------- Gráficos ECharts ---------- */
  function patronSerie(indice, oscuro) {
    /* Corrección 11 F8 G4 p.7 (1.4.1): patrón distinto por
       serie/segmento (dirección y forma), visible en escala
       de grises; la serie no se distingue solo por color. El
       trazo va claro sobre series oscuras (tema claro) y
       oscuro sobre series claras (tema oscuro). */
    const patrones = [
      { symbol: "rect", dashArrayX: [1, 0], dashArrayY: [2, 5],
        rotation: -Math.PI / 4 },
      { symbol: "rect", dashArrayX: [1, 0], dashArrayY: [2, 5],
        rotation: Math.PI / 4 },
      { symbol: "circle", symbolSize: 1,
        dashArrayX: [[8, 8], [0, 8, 8, 0]], dashArrayY: [6, 0] },
      { symbol: "rect",
        dashArrayX: [[6, 6], [0, 6, 6, 0]], dashArrayY: [6, 0] },
      { symbol: "triangle",
        dashArrayX: [[9, 9], [0, 9, 9, 0]], dashArrayY: [7, 0],
        rotation: Math.PI / 4 },
      { symbol: "diamond",
        dashArrayX: [[10, 10], [0, 10, 10, 0]], dashArrayY: [8, 0] },
    ];
    return { ...patrones[Math.abs(indice || 0) % patrones.length],
      color: oscuro ? "rgba(0,0,0,0.55)" : "rgba(255,255,255,0.85)" };
  }
  function pintarGraficos(soloIds) {
    /* Con soloIds se repintan solo esos gráficos (F3: el resto no
       parpadea); sin él, todos, como al pintar el lienzo entero. */
    const solo = soloIds ? new Set(soloIds) : null;
    PD.graficos = PD.graficos.filter((grafico) => {
      if (solo && !solo.has(grafico.__piezaId)) return true;
      try { grafico.__observador?.disconnect(); } catch (e) { /* ya fuera */ }
      try { grafico.dispose(); } catch (e) { /* ya fuera */ }
      return false;
    });
    if (!window.echarts) return;
    document.querySelectorAll("[data-grafico-pieza]").forEach((nodo) => {
      if (solo && !solo.has(nodo.dataset.graficoPieza)) return;
      const pieza = piezaPorId(nodo.dataset.graficoPieza);
      if (!pieza) return;
      const datos = pieza.datos || {};
      const puntos = datos.puntos || [];
      /* E1A en el canvas: elegido con borde ámbar, resto
         atenuado sin desaparecer (nunca solo color: el chip y
         aria-pressed de la lista lo dicen en texto). */
      const recetaGrafico = (pieza.opciones &&
        pieza.opciones.arranque) || {};
      const estiloCruce = (valor) => {
        if (!cruceDeColumna(recetaGrafico.columna)) return undefined;
        return esCruceElegido(recetaGrafico.columna, valor)
          ? { opacity: 1, borderColor: "#d97706", borderWidth: 3 }
          : { opacity: 0.22 };
      };
      /* Tendencia: la selección es el periodo elegido, no un
         cruce de columna (QA entera F3 0.11.111, G2). El punto
         de ese periodo va grande con borde ámbar E1A y el resto
         atenuado; con «todo» ningún punto se marca. */
      const filtroPeriodoGrafico = (definicion().filtros || []).find(
        (f) => f.opciones && f.opciones.arranque &&
          f.opciones.arranque.rol === "filtro_periodo");
      const periodoElegido = filtroPeriodoGrafico &&
        filtroPeriodoGrafico.datos &&
        filtroPeriodoGrafico.datos.seleccion &&
        String(filtroPeriodoGrafico.datos.seleccion) !== "todo"
        ? String(filtroPeriodoGrafico.datos.seleccion) : null;
      const esPeriodoElegido = (categoria) => {
        if (!periodoElegido || !filtroPeriodoGrafico) return false;
        const opcion = (filtroPeriodoGrafico.datos.opciones || [])
          .find((o) => o.etiqueta === categoria);
        return Boolean(opcion &&
          String(opcion.valor) === periodoElegido);
      };
      // El gráfico sigue el tema de la app en todos los modos,
      // también en mando: nada de forzar oscuro sobre tema claro.
      const oscuro = document.documentElement.dataset.temaEfectivo === "oscuro";
      const grafico = window.echarts.init(nodo, oscuro ? "dark" : null);
      /* F2-22/G6A: el rol y la etiqueta viven en el canvas real
         que crea ECharts, con título, resumen y dónde están las
         cifras exactas; el contenedor deja de anunciar lo mismo
         dos veces. Sin ECharts, el contenedor conserva su rol. */
      const etiquetaContenedor = nodo.getAttribute("aria-label") ||
        ("Gráfico «" + pieza.titulo + "»");
      const accesibleCanvas = () => {
        /* El canvas nace en setOption, no en init: se llama tras
           pintar (y tras cargar el mapa) y es idempotente. */
        const lienzo = nodo.querySelector("canvas");
        if (!lienzo) return;
        lienzo.setAttribute("role", "img");
        lienzo.setAttribute("aria-label", etiquetaContenedor);
        lienzo.setAttribute("aria-describedby", "resumen-grafico-" + pieza.id);
        nodo.removeAttribute("role");
        nodo.removeAttribute("aria-label");
      };
      accesibleCanvas();
      const categorias = [...new Set(puntos.map((p) => String(p.x)))];
      const seriesNombres = [...new Set(puntos.map((p) => p.serie || pieza.titulo))];
      let opcion;
      if (datos.tipo_grafico === "mapa" && datos.extras && datos.extras.geo) {
        const { estadoGeo, filasGeo } = geoAgregacion(pieza);
        const rutaGeo = estadoGeo.nivel === "comunidad"
          ? "/activos/geo-espana/espana.geojson"
          : estadoGeo.nivel === "provincia"
            ? "/activos/geo-espana/provincias.geojson"
            : "/activos/geo-espana/municipios/" +
              encodeURIComponent(estadoGeo.provincia) + ".geojson";
        const nombreMapa = "es-" + estadoGeo.nivel + "-" +
          (estadoGeo.provincia || estadoGeo.comunidad || "todo");
        const pintarMapa = (geojson) => {
          if (!document.body.contains(nodo)) return;
          window.echarts.registerMap(nombreMapa, geojson);
          /* Encuadre a los territorios con datos: España entera
             con Canarias deja la península diminuta en tarjeta. */
          const codigosDatos = new Set(filasGeo.map((f) => f.codigo));
          let minLon = 180, maxLon = -180, minLat = 90, maxLat = -90;
          const recorrer = (coords) => {
            if (typeof coords[0] === "number") {
              minLon = Math.min(minLon, coords[0]);
              maxLon = Math.max(maxLon, coords[0]);
              minLat = Math.min(minLat, coords[1]);
              maxLat = Math.max(maxLat, coords[1]);
            } else coords.forEach(recorrer);
          };
          (geojson.features || []).forEach((feature) => {
            if (codigosDatos.has(feature.properties.codigo)) {
              recorrer(feature.geometry.coordinates);
            }
          });
          const encuadre = minLon < maxLon
            ? [[minLon - 0.6, maxLat + 0.4], [maxLon + 0.6, minLat - 0.4]]
            : undefined;
          const valores = filasGeo.map((f) => f.valor)
            .filter((v) => v !== null && v !== undefined);
          const formatoY = (datos.extras && datos.extras.formato_y) || "numero";
          grafico.setOption({
            tooltip: { formatter: (param) => param.name + ": " +
              (param.value === null || param.value === undefined ||
                Number.isNaN(param.value)
                ? "sin datos"
                : Number(param.value).toLocaleString("es-ES",
                    { maximumFractionDigits: 2 }) +
                  (formatoY === "moneda" ? " €" : "")) },
            visualMap: { show: nodo.clientWidth >= 420,
              min: Math.min(0, ...valores),
              max: Math.max(1, ...valores), calculable: true,
              orient: "horizontal", itemWidth: 10, itemHeight: 60,
              text: ["Más", "Menos"], left: 0, bottom: 0,
              inRange: { color: [
                getComputedStyle(document.documentElement)
                  .getPropertyValue("--pista").trim() || "#e2e8f0",
                getComputedStyle(document.documentElement)
                  .getPropertyValue("--serie-0").trim() || "#155e75"] } },
            series: [{ type: "map", map: nombreMapa, roam: true,
              nameProperty: "codigo",
              boundingCoords: encuadre,
              layoutCenter: ["50%", "48%"], layoutSize: "96%",
              label: { show: estadoGeo.nivel !== "municipio", fontSize: 8,
                formatter: (param) => {
                  if (!param.data || param.data.value === null ||
                      param.data.value === undefined) return "";
                  return nombreCortoGeo(param.data.nombreVisible || "");
                } },
              labelLayout: { hideOverlap: true },
              emphasis: { label: { show: true } },
              data: filasGeo.map((f) => ({
                name: f.codigo, value: f.valor,
                nombreVisible: f.nombre })) }],
          });
          accesibleCanvas();
          grafico.off("click");
          grafico.on("click", (param) => {
            const fila = filasGeo.find((f) =>
              String(f.codigo) === String(param.name));
            if (!fila) return;
            /* Editando, el mapa no cruza (parcial 13 QA Grupo
               5 F3): el resto de gráficos ya no cruzan en
               edición y el mapa ponía «provincia =
               Andalucía» en plena composición. «Ver» baja de
               nivel sin filtrar. */
            if (PD.editando) {
              anunciar("Editando no se filtra por «" + fila.nombre +
                "»: guarda y sal de la edición para filtrar; " +
                "«Ver» baja de nivel sin filtrar.");
              return;
            }
            const { nivelDatos, orden } = geoAgregacion(pieza);
            const receta = (pieza.opciones &&
              pieza.opciones.arranque) || {};
            if (orden[estadoGeo.nivel] < orden[nivelDatos]) {
              /* Primer clic filtra Y profundiza (QA Grupo 2 F3
                 punto 5): el resumen promete «Pulsa un
                 territorio para filtrar» y antes solo bajaba de
                 nivel sin filtrar. Profundizar sin filtrar sigue
                 en el botón «Ver»; «Filtrar» filtra sin bajar. */
              profundizarGeo(pieza, fila);
              if (receta.columna) {
                ponerCruce(receta.columna, fila.valoresOriginales[0],
                  pieza.id, fila.valoresOriginales, fila.nombre);
              }
            } else {
              if (receta.columna) {
                ponerCruce(receta.columna, fila.valoresOriginales[0],
                  pieza.id, fila.valoresOriginales, fila.nombre);
              }
            }
          });
        };
        if (PD.geoJsonCache.has(rutaGeo)) {
          pintarMapa(PD.geoJsonCache.get(rutaGeo));
        } else {
          fetch(rutaGeo).then((r) => {
            if (!r.ok) throw new Error("mapa no disponible");
            return r.json();
          }).then((geojson) => {
            PD.geoJsonCache.set(rutaGeo, geojson);
            pintarMapa(geojson);
          }).catch(() => {
            nodo.textContent = "No se ha podido cargar el mapa; " +
              "las cifras están en la tabla siguiente.";
          });
        }
        PD.graficos.push(Object.assign(grafico, { __piezaId: pieza.id }));
        return;
      }
      if (datos.tipo_grafico === "anillo") {
        /* Sin leyenda ECharts: la lista HTML lleva nombre entero,
           cifra y % sin solapar el anillo (F2-7). */
        const totalAnillo = puntos.reduce((suma, p) => suma + (Number(p.y) || 0), 0);
        const formatoY = (datos.extras && datos.extras.formato_y) || "numero";
        opcion = { tooltip: { formatter: (param) =>
            param.name + ": " + Number(param.value).toLocaleString("es-ES") +
            (formatoY === "moneda" ? " €" : "") +
            (totalAnillo ? " (" + (100 * param.value / totalAnillo)
              .toLocaleString("es-ES", { maximumFractionDigits: 1 }) + " %)" : "") },
          series: [{ type: "pie", radius: ["42%", "74%"],
            center: ["50%", "50%"],
            /* Corrección 11 F8 G4 p.7: etiqueta directa en el
               segmento (nombre y %) además de la leyenda, y
               patrón distinto por segmento: en grises cada
               parte se sabe cuál es sin ir a la tabla. */
            labelLayout: { hideOverlap: true },
            label: { show: true, position: "inside",
              fontSize: 10.5, fontWeight: 600, lineHeight: 12,
              color: oscuro ? "#111827" : "#ffffff",
              formatter: (param) => totalAnillo
                ? nombreDistinguible(param.name, 18) + "\n" +
                  (100 * param.value / totalAnillo)
                    .toLocaleString("es-ES",
                      { maximumFractionDigits: 0 }) + " %"
                : nombreDistinguible(param.name, 18) },
            data: puntos.map((p, indice) => ({
              name: String(p.x), value: p.y,
              itemStyle: { ...(estiloCruce(p.x) || {}),
                decal: patronSerie(indice, oscuro) } })) }] };
      } else if (datos.tipo_grafico === "dispersion" ||
                 datos.tipo_grafico === "mapa_puntos") {
        const esMapaPuntos = datos.tipo_grafico === "mapa_puntos";
        opcion = {
          xAxis: esMapaPuntos ? { name: "Longitud", scale: true } : {},
          yAxis: esMapaPuntos ? { name: "Latitud", scale: true, splitNumber: 2,
              axisLabel: { hideOverlap: true } } : {},
          tooltip: esMapaPuntos ? { formatter: (param) =>
            "Latitud " + Number(param.value[1]).toLocaleString("es-ES",
              { minimumFractionDigits: 4, maximumFractionDigits: 4 }) +
            ", longitud " + Number(param.value[0]).toLocaleString("es-ES",
              { minimumFractionDigits: 4, maximumFractionDigits: 4 }) } : {},
          series: [{ type: "scatter",
            data: puntos.map((p) => {
              const estilo = estiloCruce(p.x);
              /* Elegido más grande y resto pequeño y atenuado:
                 solo la opacidad no se leía en la captura. */
              return estilo
                ? { value: [p.x, p.y], itemStyle: estilo,
                    symbolSize: estilo.opacity === 1 ? 15 : 8 }
                : { value: [p.x, p.y] };
            }) }] };
      } else if (datos.tipo_grafico === "mapa_calor") {
        const ys = [...new Set(puntos.map((p) => String(p.y)))];
        const valoresCalor = puntos.map((p) =>
          Number(p.extras && p.extras.valor) || 0)
          .filter((valor) => Number.isFinite(valor));
        /* Escala con min/max reales y sitio reservado: sin ellos
           todo salía rojo y la escala tapaba las etiquetas.
           Sin celdas (filtro que lo deja vacío) o con todas
           iguales, min=max/Infinity hacía que ECharts
           interpolara un color «undefined» y el recálculo entero
           se presentaba como fallido (CanvasGradient, QA
           0.11.95 en edición): tramo real siempre. La escala va
           abajo del todo y el grid reserva etiquetas + escala,
           para que Menos/Más no tape las columnas. */
        const anchoCeldaCalor = (nodo.clientWidth || 320) /
          Math.max(1, categorias.length);
        const altoCeldaCalor = Math.max(0,
          (nodo.clientHeight || 160) - 80) /
          Math.max(1, ys.length);
        const minCalor = valoresCalor.length ? Math.min(...valoresCalor) : 0;
        const maxCalor = valoresCalor.length
          ? Math.max(...valoresCalor) : 1;
        opcion = {
          grid: { top: 8, bottom: 72, left: 8, right: 8, containLabel: true },
          xAxis: { type: "category", data: categorias,
            axisLabel: { fontSize: 11, interval: 0, hideOverlap: true,
              margin: 6 },
            splitArea: { show: true } },
          yAxis: { type: "category", data: ys,
            axisLabel: { fontSize: 11, interval: 0,
              hideOverlap: true }, splitArea: { show: true } },
          visualMap: { min: minCalor,
            max: maxCalor > minCalor ? maxCalor : minCalor + 1,
            calculable: false,
            orient: "horizontal", left: "center", bottom: 0,
            itemWidth: 60, itemHeight: 8, text: ["Más", "Menos"],
            textGap: 6,
            inRange: { color: ["#fef3c7", "#f59e0b", "#92400e"] } },
          tooltip: { formatter: (param) => categorias[param.value[0]] +
            " · " + ys[param.value[1]] + ": " +
            Number(param.value[2]).toLocaleString("es-ES") },
          series: [{ type: "heatmap",
            /* Corrección 8 F8 G4 p.7/11: la cifra de celda se
               dimensiona a su celda para no pisarse con la
               vecina; si ni a 8 px cabe, no se enseña pisada
               (resumen, tabla y tooltip la dicen entera). */
            labelLayout: { hideOverlap: true },
            label: { show: categorias.length * ys.length <= 36 &&
                anchoCeldaCalor >= 26 && altoCeldaCalor >= 14,
              fontSize: Math.max(8, Math.min(10,
                Math.floor(anchoCeldaCalor / 3.4))),
              formatter: (param) =>
                Number(param.value[2]).toLocaleString("es-ES") },
            itemStyle: { borderColor: "#fff", borderWidth: 1 },
            data: puntos.map((p) =>
              [categorias.indexOf(String(p.x)), ys.indexOf(String(p.y)),
               (p.extras && p.extras.valor) || 0]) }] };
      } else {
        // Pieza baja (una pantalla a 768): pocas marcas en los ejes
        // y letra pequeña, o las etiquetas se apilan solapadas. La
        // tendencia enseña unas seis fechas en horizontal, no todas
        // en diagonal pisándose.
        const altoGrafico = nodo.clientHeight || 120;
        const esLinea = datos.tipo_grafico === "linea";
        /* Top 10 y etiquetas largas en barras horizontales con el
           nombre entero (re-QA final4, D2): en vertical salían
           diagonales truncadas a «Producto 00 edi…» en lectura,
           mientras a 780 px el mismo top 10 pintaba horizontal
           con etiquetas enteras. Horizontal siempre que haya
           7+ categorías o nombres largos, con la etiqueta
           completa a la izquierda (salto de línea si hace falta,
           nunca «…») y alto útil de pieza (D9) para que quepan. */
        const etiquetaMasLarga = Math.max(0, ...categorias.map((c) => c.length));
        const esHorizontal = !esLinea &&
          datos.tipo_grafico !== "barras_apiladas" &&
          seriesNombres.length === 1 &&
          (categorias.length >= 7 || etiquetaMasLarga > 24);
        const anchoEtiqueta = esHorizontal
          ? Math.max(150, Math.min(340,
              Math.floor((nodo.clientWidth || 640) * 0.44)))
          : Math.max(56, Math.floor(
              (nodo.clientWidth || 420) / Math.max(1, categorias.length)) - 8);
        /* Tendencia (punto 6): unas seis etiquetas repartidas
           incluyendo siempre la primera y la última; con interval
           fijo el último punto (sem. 14/12) quedaba sin etiqueta. */
        const indicesTendencia = new Set();
        if (esLinea && categorias.length) {
          /* Pocos periodos: todas las etiquetas, también la del
             hueco (abr 2026 faltaba con 7 cubetas, F2-3). */
          const cuantas = categorias.length <= 12
            ? categorias.length : 6;
          for (let i = 0; i < cuantas; i += 1) {
            indicesTendencia.add(cuantas === 1 ? 0
              : Math.round(i * (categorias.length - 1) / (cuantas - 1)));
          }
        }
        const ejeCategoria = { type: "category", data: categorias,
          boundaryGap: !esLinea, inverse: esHorizontal,
          axisLabel: { fontSize: 11,
            /* Corrección 8 p.7/11: categorías de apiladas sin
               pisarse en pieza estrecha. */
            hideOverlap: datos.tipo_grafico === "barras_apiladas",
            width: esLinea ? undefined : anchoEtiqueta,
            overflow: esLinea ? undefined : "break",
            lineHeight: 13,
            interval: esLinea
              ? (indice) => indicesTendencia.has(indice) : 0,
            rotate: 0,
            formatter: esLinea
              ? (valor) => String(valor).replace(/^semana del /, "")
              : (valor) => String(valor) } };
        const ejeValor = { splitNumber: altoGrafico < 90 ? 1 : altoGrafico < 140 ? 2 : 3,
            // Aire sobre la barra mayor para su cifra: sin él la
            // etiqueta se corta contra el borde de la pieza.
            max: (() => {
              /* Corrección 11 F8 G4 p.7: en apiladas el techo
                 es la suma de la pila por categoría; con el
                 mayor tramo suelto la última serie quedaba
                 recortada fuera del gráfico y ni patrón ni
                 etiqueta podían distinguirla. */
              const mayor = datos.tipo_grafico === "barras_apiladas"
                ? Math.max(0, ...categorias.map((categoria) =>
                    puntos.filter((p) => p.x === categoria)
                      .reduce((suma, p) =>
                        suma + Math.max(0, Number(p.y) || 0), 0)))
                : Math.max(...puntos.map((p) => Number(p.y) || 0), 0);
              if (!mayor) return undefined;
              const bruto = mayor * (esLinea ? 1.15 : 1.18);
              const paso = 10 ** Math.max(0, Math.floor(Math.log10(bruto)) - 1);
              return Math.ceil(bruto / paso) * paso;
            })(),
            axisLabel: { fontSize: 10.5, hideOverlap: true,
              formatter: (valor) => Number(valor).toLocaleString("es-ES",
                { maximumFractionDigits: 2 }) +
                (((datos.extras || {}).formato_y) === "moneda" ? " €"
                  : ((datos.extras || {}).formato_y) === "porcentaje" ? " %" : "") } };
        opcion = {
          // containLabel ya reserva sitio para las etiquetas:
          // márgenes grandes además dejaban el plot en 10 px y las
          // barras como una raya contra el eje.
          grid: { top: esLinea ? 6 : esHorizontal ? 2 : 14, bottom: 2,
            left: 2, right: esHorizontal ? 44 : esLinea ? 30 : 10,
            containLabel: true },
          tooltip: { formatter: (param) => {
            const valor = Array.isArray(param.value) ? param.value[1] : param.value;
            /* Corrección 8 F8 G4 p.6: en apiladas el tooltip
               nombra categoría y serie (provincia · municipio). */
            const nombreTooltip = datos.tipo_grafico ===
                "barras_apiladas" && param.seriesName
              ? param.name + " · " + param.seriesName : param.name;
            return nombreTooltip + ": " + (valor === null || valor === undefined
              ? "sin datos"
              : Number(valor).toLocaleString("es-ES",
                  { maximumFractionDigits: 2 }) +
                (((datos.extras || {}).formato_y) === "moneda" ? " €"
                  : ((datos.extras || {}).formato_y) === "porcentaje" ? " %" : ""));
          } },
          /* Corrección 8 F8 G4 p.7/11: apiladas lleva su
             leyenda HTML en flujo; la de ECharts se pisaba con
             las etiquetas. El resto de multiserie la conserva. */
          legend: seriesNombres.length > 1 &&
              datos.tipo_grafico !== "barras_apiladas"
            ? {} : undefined,
          xAxis: esHorizontal ? ejeValor : ejeCategoria,
          yAxis: esHorizontal ? ejeCategoria : ejeValor,
          series: seriesNombres.map((nombre, indiceSerie) => ({
            name: nombre,
            type: datos.tipo_grafico === "linea" ? "line" : "bar",
            /* Corrección 11 F8 G4 p.7: en apiladas cada serie
               lleva su patrón (visible en grises) además de la
               leyenda; el estilo de cruce se fusiona encima. */
            itemStyle: datos.tipo_grafico === "barras_apiladas"
              ? { decal: patronSerie(indiceSerie, oscuro) }
              : undefined,
            /* Hueco nulo = corte visible (D4): la línea nunca
               puentea un periodo sin filas. */
            connectNulls: false,
            showSymbol: datos.tipo_grafico === "linea",
            symbolSize: 5,
            lineStyle: datos.tipo_grafico === "linea" && periodoElegido
              ? { opacity: 0.45 } : undefined,
            // La cifra dentro de la barra, arriba: encima se
            // cortaba contra la nota en la pieza baja del mapa.
            // La cifra encima de la barra, fuera: dentro de una
            // barra corta (top 10 contra «Otros») no se leía.
            /* Corrección 8 F8 G4 p.7/11: en apiladas la cifra va
               dentro de su tramo y sin pisarse (hideOverlap; la
               exacta sigue en resumen, tabla y tooltip).
               Corrección 11 p.7: la etiqueta directa nombra
               también la serie en el tramo, además de la
               leyenda, para casar tramo y serie sin color. */
            labelLayout: { hideOverlap: true },
            label: datos.tipo_grafico === "linea" ? undefined
              : { show: true,
                  position: datos.tipo_grafico === "barras_apiladas"
                    ? "inside"
                    : esHorizontal ? "right" : "top",
                  fontSize: 10.5,
                  lineHeight: 12,
                  fontWeight: datos.tipo_grafico ===
                      "barras_apiladas" ? 600 : undefined,
                  color: datos.tipo_grafico === "barras_apiladas"
                    ? (oscuro ? "#111827" : "#ffffff") : undefined,
                  formatter: (param) =>
                  param.value === null || param.value === undefined
                    ? "sin datos"
                    : (datos.tipo_grafico === "barras_apiladas" &&
                        param.seriesName
                        ? nombreDistinguible(param.seriesName, 18) +
                          "\n" : "") +
                      Number(param.value).toLocaleString("es-ES",
                        { maximumFractionDigits: 2 }) +
                      (((datos.extras || {}).formato_y) === "moneda" ? " €"
                        : ((datos.extras || {}).formato_y) === "porcentaje"
                          ? " %" : "") },
            stack: datos.tipo_grafico === "barras_apiladas" ? "total" : undefined,
            data: categorias.map((categoria) => {
              const punto = puntos.find((p) => String(p.x) === categoria &&
                (p.serie || pieza.titulo) === nombre);
              const valorPunto = punto ? punto.y : null;
              if (datos.tipo_grafico === "linea") {
                if (!periodoElegido) return valorPunto;
                return esPeriodoElegido(categoria)
                  ? { value: valorPunto, symbolSize: 13,
                      itemStyle: { opacity: 1, color: "#d97706",
                        borderColor: "#92400e", borderWidth: 3 } }
                  : { value: valorPunto, symbolSize: 5,
                      itemStyle: { opacity: 0.25 } };
              }
              const estilo = estiloCruce(categoria);
              return estilo
                ? { value: valorPunto, itemStyle: estilo }
                : valorPunto;
            }),
          })),
        };
      }
      // Sin animación: la cifra se lee al instante y ninguna
      // captura pilla las barras a medio crecer.
      /* Paleta del tema (--serie-*): la de fábrica de ECharts
         bajaba a 1,56:1 sobre blanco en el anillo (F2-22). La
         leyenda HTML usa las mismas variables. */
      const estiloTema = getComputedStyle(document.documentElement);
      opcion.color = [0, 1, 2, 3, 4, 5].map((i) =>
        estiloTema.getPropertyValue("--serie-" + i).trim()).filter(Boolean);
      opcion.animation = false;
      opcion.textStyle = {
        fontSize: Math.round(12 * (definicion().zoom || 1)) };
      try {
        grafico.setOption(opcion);
      } catch (error) {
        /* Un gráfico que no pinta no tumba el recálculo entero
           ni se disfraza de «no se ha podido recalcular»: su
           hueco lo dice y las cifras siguen en la tabla. */
        nodo.textContent = "Este gráfico no se ha podido pintar (" +
          error.message + "); las cifras están en «Ver cifras " +
          "exactas en tabla».";
        grafico.__piezaId = pieza.id;
        PD.graficos.push(grafico);
        return;
      }
      accesibleCanvas();
      grafico.__piezaId = pieza.id;
      /* Pulsar para preguntar (Bloque 5): una barra, un tramo del
         anillo o un punto de la tendencia filtra el resto. */
      const receta = (pieza.opciones && pieza.opciones.arranque) || {};
      if (receta.rol && !PD.editando) {
        grafico.on("click", (params) => {
          const conMayus = Boolean(params.event && params.event.event &&
            params.event.event.shiftKey);
          if (receta.rol === "tendencia" ||
              datos.tipo_grafico === "linea") {
            const filtroPeriodo = (definicion().filtros || []).find((f) =>
              f.opciones && f.opciones.arranque &&
              f.opciones.arranque.rol === "filtro_periodo");
            const opcion = filtroPeriodo &&
              (filtroPeriodo.datos.opciones || []).find((o) =>
                o.etiqueta === params.name);
            if (filtroPeriodo && opcion && conMayus) {
              bajarAlDetalle(pieza.id, { periodo: opcion.valor },
                opcion.etiqueta);
            } else if (filtroPeriodo && opcion) {
              /* Segundo clic en el mismo punto deshace (G2):
                 vuelve a «Todo», no reaplica el mismo periodo. */
              const yaPuesto = String(filtroPeriodo.datos.seleccion) ===
                String(opcion.valor);
              aplicarInteraccion((def) => {
                const filtro = def.filtros.find(
                  (f) => f.id === filtroPeriodo.id);
                if (filtro) {
                  filtro.datos.seleccion = yaPuesto ? "todo" : opcion.valor;
                }
              }, afectadasArranque(null),
              yaPuesto ? "Filtro quitado: todo el periodo"
                : "Periodo " + opcion.etiqueta);
            } else {
              anunciar("Ese punto es " + params.name +
                ": elige ese periodo en el filtro de arriba.");
            }
          } else if ((receta.rol === "dispersion" ||
              datos.tipo_grafico === "dispersion") && receta.columna &&
              Array.isArray(params.value)) {
            /* Antes la rama de columna capturaba el nombre de
               serie y el punto de dispersión nunca filtraba. La
               dispersión del catálogo nace grafico_manual con
               subtipo dispersion (QA entera F3 0.11.131, G2.4):
               sin el espejo por tipo_grafico —el mismo que ya
               tiene tendencia con linea— su clic caía en la rama
               de columna por params.name y no cruzaba, aunque el
               teclado sí filtraba. mapa_puntos comparte scatter
               pero no es dispersion y no entra aquí. */
            if (conMayus) {
              bajarAlDetalle(pieza.id,
                { columna: receta.columna, valores: [params.value[0]] },
                String(receta.columna).replaceAll("_", " ") + " = " +
                  params.value[0]);
            } else {
              ponerCruce(receta.columna, params.value[0], pieza.id);
            }
          } else if (receta.columna && params.name !== undefined &&
              params.name !== "" && params.name !== "Otros") {
            if (conMayus) {
              bajarAlDetalle(pieza.id,
                { columna: receta.columna, valores: [params.name] },
                params.name);
            } else {
              ponerCruce(receta.columna, params.name, pieza.id);
            }
          } else if (params.name === "Otros" &&
              esOtrosAgrupado(pieza) && receta.columna) {
            if (conMayus) {
              bajarAlDetalle(pieza.id,
                { columna: receta.columna,
                  valores: excluidosOtros(pieza), excluir: true },
                ETIQUETA_OTROS);
            } else {
              cruzarPorOtros(pieza, receta);
            }
          } else if (params.name === "Otros") {
            anunciar("«Otros» es la suma de las categorías que no " +
              "entran en el top 10.");
          }
        });
      }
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
  function reordenarRejillaPorPantalla() {
    /* Tras mover/redimensionar con el asa, el DOM sigue el orden
       visual fila a fila sin repintar (GridStack coloca por
       posición, no por orden DOM). */
    const rejilla = $("dashboard-rejilla");
    if (!rejilla) return;
    const items = [...rejilla.querySelectorAll(
      ":scope > .grid-stack-item")];
    const ordenados = items.slice().sort((a, b) => {
      const pa = piezaPorId(a.getAttribute("gs-id"));
      const pb = piezaPorId(b.getAttribute("gs-id"));
      if (!pa || !pb) return 0;
      return pa.posicion.y - pb.posicion.y ||
        pa.posicion.x - pb.posicion.x;
    });
    ordenados.forEach((item) => rejilla.appendChild(item));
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
  /* Compacto siempre que la pantalla no da la celda completa:
     el contenido no compacto solo cabe con celda 76 (indicador
     necesita ~135 px de pieza); con celda 57 —1366×768 sin banda
     «falta R», el caso normal— cortaba nota, mapa, detalle y
     top 10 (re-QA entera F2 0.11.98). La reserva de pie (20)
     cubre el relleno bajo el lienzo: sin ella scrollH medía
     777-778 a 768 de alto (Extra). */
  const RESERVA_PIE_LIENZO = 20;
  function techoCeldaLienzo() {
    return definicion().modo_vista === "mando" ? 52
      : Math.round(76 * (definicion().zoom || 1));
  }
  function celdaEsCompacta(celda) {
    return celda < techoCeldaLienzo() || celda <= 56;
  }
  /* Filas de la primera pantalla (DT7′ re-QA 0.11.104): el
     armazón cierra en detalle/alertas (10 filas); las piezas
     añadidas debajo hacen el panel largo declarado, pero no
     encogen la celda ni empujan el detalle bajo el pliegue
     cuando la banda «Falta R» está puesta. */
  function filasPrimeraPantalla(lista) {
    const total = (lista || []).reduce((max, pieza) =>
      Math.max(max, pieza.posicion.y + pieza.posicion.alto), 0);
    if (!total) return 0;
    const cierre = (lista || [])
      .filter((pieza) => pieza.opciones && pieza.opciones.arranque &&
        ["detalle", "alertas"].includes(pieza.opciones.arranque.rol))
      .reduce((max, pieza) =>
        Math.max(max, pieza.posicion.y + pieza.posicion.alto), 0);
    if (cierre) return Math.min(total, Math.min(cierre, 12));
    return Math.min(total, 10);
  }
  /* Cuánto hay que subir la celda para que ninguna tarjeta
     compacta recorte su contenido (scrollHeight > clientHeight
     con overflow hidden). Las piezas con scroll interno propio
     (tabla, desglose) miden sh == ch: su contenido se alcanza
     dentro y no fuerzan la subida. */
  function subidaPorRecorte(zona, filasPrimera) {
    let subida = 0;
    zona.querySelectorAll(".pieza-dashboard").forEach((pieza) => {
      if (pieza.classList.contains("vista-ampliada")) return;
      /* Solo la primera pantalla fuerza la celda (DT7′): una
         pieza añadida bajo el pliegue se lee bajando y su
         recorte no empuja el detalle fuera de pantalla. */
      const itemPrevio = pieza.closest(".grid-stack-item");
      const nodoPrevio = itemPrevio && itemPrevio.gridstackNode;
      const yPrevia = nodoPrevio
        ? nodoPrevio.y
        : parseInt((itemPrevio &&
            itemPrevio.getAttribute("gs-y")) || "0", 10) || 0;
      if (filasPrimera && yPrevia >= filasPrimera) return;
      /* D9 re-QA 0.11.102: alerta e indicador desbordan con
         overflow visible y scrollHeight de la tarjeta no lo
         veía: se mide el fondo real del contenido. */
      let fondoContenido = pieza.getBoundingClientRect().top;
      pieza.querySelectorAll(
        ".pieza-alerta,.indicador-nota,.pieza-cuerpo,.resumen-grafico," +
        ".pieza-cuerpo>.tabla-envoltura")
        .forEach((nodo) => {
          fondoContenido = Math.max(
            fondoContenido, nodo.getBoundingClientRect().bottom);
        });
      const desborde = Math.ceil(
        fondoContenido - pieza.getBoundingClientRect().bottom);
      const deficit = Math.max(
        pieza.scrollHeight - pieza.clientHeight, desborde);
      if (deficit <= 1) return;
      const item = pieza.closest(".grid-stack-item");
      const nodo = item && item.gridstackNode;
      const alto = Math.max(1,
        (nodo && nodo.h) ||
        parseInt((item && item.getAttribute("gs-h")) || "2", 10) || 2);
      subida = Math.max(subida, Math.ceil((deficit + 2) / alto));
    });
    return subida;
  }
  function ajustarCeldaLienzo(zona) {
    if (!PD.rejilla || PD.editando || !PD.filasRejilla || !zona) return;
    /* Top absoluto: con la página desplazada (salir de edición
       tras duplicar) el top relativo era negativo y la celda
       nacía a techo 76, panel largo y aviso heredado (Extra). */
    const disponible = window.innerHeight -
      (zona.getBoundingClientRect().top + window.scrollY) -
      RESERVA_PIE_LIENZO;
    const techo = techoCeldaLienzo();
    const filasPrimera = PD.filasPrimeraPantalla || PD.filasRejilla;
    let celda = Math.max(38,
      Math.min(techo, Math.floor(disponible / filasPrimera)));
    const compacto = celdaEsCompacta(celda);
    /* Una pantalla manda hasta donde el contenido cabe: con
       banda de persistencia larga (2 líneas) o muchos filtros
       la celda de una pantalla recortaba la nota del % pagado
       (70 < 76, F2-4/Extra QA entera 0.11.100). Sea cual sea la
       banda o los filtros, si una tarjeta compacta recorta, la
       celda sube lo justo y el panel crece declarado largo en
       vez de esconder texto. Compacto se mantiene al subir:
       el contenido no compacto es más alto y nunca ayuda. */
    const celdaMaxima = Math.max(techo,
      Math.round(160 * (definicion().zoom || 1)));
    const claseCambia =
      zona.classList.contains("compacto") !== compacto;
    let aplicada = claseCambia ? null : PD.celdaActual;
    /* Sin transición durante el ajuste: GridStack anima el
       alto y medir el recorte a mitad de animación sumaba el
       mismo déficit en cada vuelta (celda 44 → 114). */
    zona.classList.add("ajustando-celda");
    void zona.offsetHeight;
    for (let intento = 0; intento < 8; intento++) {
      if (aplicada !== celda ||
          zona.classList.contains("compacto") !== compacto) {
        zona.classList.toggle("compacto", compacto);
        try { PD.rejilla.cellHeight(celda); } catch (e) { /* sin rejilla */ }
        aplicada = celda;
      }
      if (!compacto || celda >= celdaMaxima) break;
      const subida = subidaPorRecorte(zona, filasPrimera);
      if (!subida) break;
      celda = Math.min(celdaMaxima, celda + subida);
    }
    zona.classList.remove("ajustando-celda");
    if (aplicada !== null &&
        (aplicada !== PD.celdaActual || claseCambia)) {
      PD.celdaActual = aplicada;
      for (const grafico of PD.graficos) {
        try { grafico.resize(); } catch (e) { /* ya fuera */ }
      }
      ajustarTotalesVisibles();
    }
    declararUnaPantalla(zona);
    /* Y otra vez asentado el alto: el aviso «Panel largo» no
       queda heredado de un ajuste intermedio. */
    requestAnimationFrame(() => declararUnaPantalla(zona));
  }
  function pintarLienzo() {
    const zona = $("dashboard-lienzo");
    if (!zona) return;
    if (!PD.panel) { zona.innerHTML = ""; return; }
    const focoCapturado = capturarFoco(zona);
    const modo = definicion().modo_vista;
    zona.className = "dashboard-lienzo modo-" + modo +
      (PD.editando ? " editando" : "");
    zona.style.setProperty("--zoom-panel", String(definicion().zoom || 1));
    pintarBandaR();
    pintarFiltros();
    if (PD.rejilla) { try { PD.rejilla.destroy(false); } catch (e) { /* sin rejilla */ } PD.rejilla = null; }
    /* H1 etapa → H2 panel → H3 pieza → H4 detalle (F2-22/G6A):
       el nombre del panel ya se ve en pestaña y contexto, así
       que el H2 es solo para lector y no roba alto al panel. */
    const tituloPanelHtml = '<h2 class="solo-lector">Panel «' +
      escapar(PD.panel.nombre || "Resumen") + '»</h2>';
    if (!piezas().length) {
      const arranque = estado.dashboard && estado.dashboard.arranque;
      const primerPaso = arranque && !arranque.hay_datos && arranque.motivo
        ? arranque.motivo
        : "Compone la pantalla desde tus salidas finales en «Calcular», " +
          "envía un resultado desde el banco en «4 · Salida e informes» o " +
          "añade tu primera pieza: en minutos tienes un resumen para enseñar.";
      /* Vacío ya ejecutado (D5 QA ciega 0.11.105): el título no
         dice «Panel en blanco» ni manda a ejecutar lo ejecutado. */
      const perfilVacio = arranque && arranque.perfil;
      const vacioEjecutado = Boolean(perfilVacio &&
        Number(perfilVacio.num_filas) === 0 &&
        (perfilVacio.columnas || []).length &&
        ["actual", "cambios_sin_ejecutar", "parcial"].includes(
          (perfilVacio.estado_datos || {}).codigo));
      zona.innerHTML = tituloPanelHtml +
        '<div class="tarjeta dashboard-vacio"><h3>' +
        (vacioEjecutado ? "Salida ejecutada, 0 filas" : "Panel en blanco") +
        "</h3>" +
        "<p>" + escapar(primerPaso) + "</p>" +
        '<span class="fila-botones">' +
        '<button type="button" class="boton" data-ejecutar-dashboard="1">' +
        (vacioEjecutado ? "▶ Ejecutar de nuevo"
          : "▶ Ejecutar transformación") + "</button>" +
        '<button type="button" class="boton secundario" id="dashboard-vacio-anadir">' +
        (PD.editando ? "Añadir una pieza" : "Editar panel") +
        "</button></span></div>";
      const ejecutar = zona.querySelector("[data-ejecutar-dashboard]");
      if (ejecutar) ejecutar.addEventListener("click", () => {
        if (typeof ejecutarTransformacion === "function") {
          ejecutarTransformacion();
        }
      });
      const boton = $("dashboard-vacio-anadir");
      if (boton) boton.addEventListener("click", () => {
        if (PD.editando) abrirCatalogo();
        else $("dashboard-editar").click();
      });
      pintarInspector();
      // El aviso de panel largo es de este panel, no del anterior:
      // un lienzo en blanco (o corto) nunca lo hereda.
      declararUnaPantalla(zona);
      restaurarFoco(zona, focoCapturado);
      return;
    }
    if (modo === "historia" && !PD.editando) {
      zona.innerHTML = tituloPanelHtml + '<div class="dashboard-historia">' +
        capitulosHistoria().map((capitulo) =>
          '<section class="capitulo-historia"><h2>' +
          escapar(capitulo.titulo) + "</h2>" +
          (capitulo.intro ? '<p class="suave">' + escapar(capitulo.intro) + "</p>" : "") +
          capitulo.piezas.map(htmlPieza).join("") + "</section>").join("") +
        "</div>";
    } else {
      /* Orden de Tab = orden visual fila a fila (corrección 2
         G4 p.1): el DOM en orden de creación recorría las
         piezas por columnas con saltos entre filas. */
      let lista = ordenLectura(piezas());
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
      zona.innerHTML = tituloPanelHtml +
        '<div class="grid-stack" id="dashboard-rejilla">' +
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
          /* F8 G4 reflujo (1.4.10): a 720/320 px la rejilla de
             12 columnas aplastaba las piezas en columnas de
             ~90 px con el texto en vertical y botones fuera.
             Bajo 760 px las piezas van en una columna en su
             orden, sin scroll horizontal de página; el ancho
             normal no cambia. */
          columnOpts: {
            breakpoints: [{ w: 760, c: 1 }],
            layout: "list",
          },
          // En lectura la celda usa el alto disponible de la
          // pantalla (re-QA final4, D1/D9): con el tope de 52 los
          // gráficos quedaban a 93 px y el detalle aplastado con
          // medio lienzo en blanco debajo. Ahora la celda crece
          // hasta 76 si la pantalla lo da, y compacta solo lo
          // justo para seguir en una pantalla también a 1366×768.
          // Editando, la celda crece: la barra de edición de cada
          // pieza necesita sitio sin tapar su contenido.
          cellHeight: (() => {
            const base = Math.round((modo === "mando" ? 42 : 52) *
              (definicion().zoom || 1) * (PD.editando ? 2 : 1));
            if (PD.editando || modo === "historia") return base;
            const filas = lista.reduce((max, pieza) =>
              Math.max(max, pieza.posicion.y + pieza.posicion.alto), 0);
            if (!filas) return base;
            const disponible = window.innerHeight -
              (zona.getBoundingClientRect().top + window.scrollY) -
              RESERVA_PIE_LIENZO;
            const techo = techoCeldaLienzo();
            /* La celda manda sobre la primera pantalla del
               armazón (DT7′), no sobre el total con añadidas. */
            const filasPrimera = filasPrimeraPantalla(lista) || filas;
            /* Sin suelo de 52: a 1366×768 impedía caber en una
               pantalla y el modo compacto era inalcanzable
               (QA entera Extra). Suelo 38 legible en compacto. */
            const celda = Math.max(38,
              Math.min(techo, Math.floor(disponible / filasPrimera)));
            zona.classList.toggle("compacto", celdaEsCompacta(celda));
            PD.celdaActual = celda;
            PD.filasRejilla = filas;
            PD.filasPrimeraPantalla = filasPrimera;
            return celda;
          })(),
          margin: 8,
          float: true,
          animate: !window.matchMedia("(prefers-reduced-motion: reduce)").matches,
          /* Sin auto-scroll al arrastrar (parcial 3 QA Grupo
             5 F3): el scroll automático de GridStack se
             realimentaba al crecer la rejilla y soltar
             +180 px aterrizaba 16 filas más abajo, con un
             hueco enorme. Sin él, la pieza queda donde se
             suelta; para llevarla lejos se desplaza primero
             la página o se mueve con el asa de teclado. */
          draggable: { handle: ".pieza-asa", scroll: false },
          // autoHide fuera: el asa se ve siempre editando (con
          // autoHide medía 0×0 y redimensionar no funcionaba).
          resizable: { handles: "se,e,s", autoHide: false },
          staticGrid: !PD.editando,
        }, "#dashboard-rejilla");
        /* Mover/redimensionar marca sin guardar (re-QA final3,
           T5): tras redimensionar ancho 6→9 el estado seguía
           diciendo «Sin cambios sin guardar». Las posiciones se
           leen del DOM de la rejilla (gs-x/y/w/h y gridstackNode),
           no solo de los nodos del evento, y si algo cambió de
           verdad la sesión queda sucia sí o sí. */
        const rejillaDesde = Date.now();
        /* Un gesto, una foto para deshacer (re-QA final4, D6):
           «change» salta en cada paso intermedio del arrastre y
           apilaba fotos 4→5→6; Deshacer deshacía solo el último
           paso y la pieza seguía en 6×2. La foto buena es la de
           antes de empezar el gesto (dragstart/resizestart) y se
           apila una sola vez al soltar. */
        let fotoAntesGesto = null;
        const sincronizarPosiciones = (nodos, finGesto) => {
          if (!PD.editando) return;
          /* El asa de teclado mueve en la rejilla viva y
             sincroniza ella misma con su foto de deshacer:
             el «change» de ese movimiento no apila otra. */
          if (PD.moviendoTeclado) return;
          // La compactación inicial de GridStack al pintar no es
          // un cambio de la persona: no ensucia la sesión.
          if (Date.now() - rejillaDesde < 250) return;
          const antes = JSON.stringify(piezas().map((pieza) => pieza.posicion));
          for (const nodo of nodos || []) {
            const pieza = piezaPorId(nodo.id);
            if (pieza && !pieza.bloqueada) {
              pieza.posicion = { x: nodo.x, y: nodo.y, ancho: nodo.w, alto: nodo.h };
            }
          }
          document.querySelectorAll("#dashboard-rejilla .grid-stack-item")
            .forEach((elemento) => {
              const pieza = piezaPorId(elemento.getAttribute("gs-id"));
              if (!pieza || pieza.bloqueada) return;
              const nodo = elemento.gridstackNode || {};
              const numero = (valor, respaldo) => {
                const n = Number(valor);
                return Number.isFinite(n) ? n : respaldo;
              };
              pieza.posicion = {
                x: numero(nodo.x ?? elemento.getAttribute("gs-x"), pieza.posicion.x),
                y: numero(nodo.y ?? elemento.getAttribute("gs-y"), pieza.posicion.y),
                ancho: numero(nodo.w ?? elemento.getAttribute("gs-w"), pieza.posicion.ancho),
                alto: numero(nodo.h ?? elemento.getAttribute("gs-h"), pieza.posicion.alto),
              };
            });
          const despues = JSON.stringify(piezas().map((pieza) => pieza.posicion));
          const fotoPrevia = fotoAntesGesto
            ? JSON.stringify(JSON.parse(fotoAntesGesto).piezas
                .map((pieza) => pieza.posicion))
            : antes;
          if (despues === fotoPrevia) {
            if (finGesto) {
              fotoAntesGesto = null;
              marcarSucioSesion();
            }
            return;
          }
          if (!fotoAntesGesto || finGesto) {
            PD.historial.push(fotoAntesGesto || JSON.stringify({
              ...definicion(),
              piezas: piezas().map((pieza, indice) => ({
                ...pieza, posicion: JSON.parse(antes)[indice] })),
            }));
            if (PD.historial.length > 50) PD.historial.shift();
            actualizarDeshacer();
          }
          if (finGesto) fotoAntesGesto = null;
          programarGuardado("Mover o redimensionar piezas");
          if (!PD.sucioSesion) {
            PD.sucioSesion = true;
            pintarEstadoSesion();
          }
          if (finGesto && !PD.silenciarAnuncioGesto) {
            anunciar("Pieza movida o redimensionada. Cambios sin " +
              "guardar en esta sesión: pulsa «Guardar» cuando termines.");
          }
          requestAnimationFrame(ajustarTotalesVisibles);
        };
        let arrastreInicio = null;
        PD.rejilla.on("dragstart resizestart", (evento, elemento) => {
          if (PD.editando && !fotoAntesGesto) {
            fotoAntesGesto = JSON.stringify(definicion());
          }
          /* Dónde se agarró la pieza, para saber dónde se
             suelta (parcial 3 QA Grupo 5 F3). */
          if (evento && elemento &&
              Number.isFinite(evento.clientX)) {
            const caja = elemento.getBoundingClientRect();
            const nodo = elemento.gridstackNode || {};
            const cajaRejilla = zona.getBoundingClientRect();
            arrastreInicio = {
              id: elemento.getAttribute("gs-id"),
              agarreX: evento.clientX - caja.left,
              agarreY: evento.clientY - caja.top,
              rejillaX: cajaRejilla.left + window.scrollX,
              rejillaY: cajaRejilla.top + window.scrollY,
              celdaAncho: cajaRejilla.width / 12,
              celdaAlto: nodo.h ? caja.height / nodo.h : 0,
            };
          }
        });
        PD.rejilla.on("change", (_evento, nodos) => sincronizarPosiciones(nodos));
        PD.rejilla.on("resizestop",
          () => sincronizarPosiciones(null, true));
        PD.rejilla.on("dragstop", (evento, elemento) => {
          /* Soltar sobre otra pieza (parcial 3): el motor de
             arrastre revierte si el solape no pasa su umbral
             y la pieza volvía a su sitio en silencio, aunque
             se soltó a tres columnas. Al soltar manda el
             destino del puntero, como con las flechas: la
             pieza aterriza ahí y las que estorban se corren
             declarándolo. La foto de deshacer sigue siendo
             la de antes del gesto, una sola. */
          const inicio = arrastreInicio;
          arrastreInicio = null;
          let corridas = 0;
          if (PD.editando && inicio && elemento && evento &&
              Number.isFinite(evento.clientX) &&
              inicio.celdaAncho && inicio.celdaAlto) {
            const nodo = elemento.gridstackNode || {};
            const destino = {
              x: Math.min(12 - (nodo.w || 1), Math.max(0,
                Math.round((evento.clientX + window.scrollX -
                  inicio.agarreX - inicio.rejillaX) /
                  inicio.celdaAncho))),
              y: Math.max(0,
                Math.round((evento.clientY + window.scrollY -
                  inicio.agarreY - inicio.rejillaY) /
                  inicio.celdaAlto)),
            };
            if (nodo.x !== destino.x || nodo.y !== destino.y) {
              const antes = fotoAntesGesto
                ? JSON.parse(fotoAntesGesto).piezas
                : piezas();
              PD.moviendoTeclado = true;
              try {
                PD.rejilla.update(elemento, destino);
              } finally {
                PD.moviendoTeclado = false;
              }
              corridas = piezas().filter((pieza) => {
                if (pieza.id === inicio.id) return false;
                const previa = antes.find(
                  (p) => p.id === pieza.id);
                const item = document.querySelector(
                  '.grid-stack-item[gs-id="' +
                  CSS.escape(pieza.id) + '"]');
                const nodoOtra = item && item.gridstackNode;
                return previa && nodoOtra &&
                  (nodoOtra.x !== previa.posicion.x ||
                   nodoOtra.y !== previa.posicion.y);
              }).length;
            }
          }
          PD.silenciarAnuncioGesto = corridas > 0;
          sincronizarPosiciones(null, true);
          PD.silenciarAnuncioGesto = false;
          if (corridas) {
            anunciar("Pieza movida donde la soltaste. " +
              corridas + (corridas === 1
                ? " pieza que estorbaba se ha corrido"
                : " piezas que estorbaban se han corrido") +
              "; deshacer lo devuelve. Cambios sin guardar " +
              "en esta sesión.");
          }
          /* El arrastre desenfoca al agarrar: el foco queda
             en el asa, nunca en BODY. */
          if (elemento &&
              (!document.activeElement ||
               document.activeElement === document.body)) {
            const asa = elemento.querySelector("[data-asa-pieza]");
            if (asa) asa.focus({ preventScroll: true });
          }
        });
      }
    }
    /* La celda nace con el contexto aún sin asentar (banda R,
       aviso de filtros, guía): al siguiente frame se recalcula
       con el alto real y el lienzo usa la pantalla entera en
       vez de dejar 80 px libres y recortar tarjetas (Extra). */
    if (PD.rejilla && !PD.editando && PD.filasRejilla) {
      requestAnimationFrame(() => ajustarCeldaLienzo(zona));
    }
    enlazarPiezas(zona);
    const guiaZona = $("dashboard-guia");
    if (guiaZona && !guiaZona.hidden) {
      const paso = pasosGuia()[PD.guiaPaso];
      if (paso) posicionarGuia(destacarGuia(paso[2], false));
    }
    pintarGraficos();
    // ECharts nace antes de que la rejilla asiente su altura: al
    // siguiente frame cada gráfico se ajusta a su hueco real.
    requestAnimationFrame(() => {
      for (const grafico of PD.graficos) {
        try { grafico.resize(); } catch (e) { /* ya fuera */ }
      }
      ajustarTotalesVisibles();
    });
    pintarInspector();
    actualizarDeshacer();
    declararUnaPantalla(zona);
    /* Tras asentar rejilla y gráficos: el aviso «Panel largo» no
       queda heredado de un duplicado ya deshecho (Extra). */
    requestAnimationFrame(() => declararUnaPantalla(zona));
    /* Orden/buscador del detalle sobreviven al repintado entero
       (re-QA F2-7): aplicar filtros o volver pintaba las filas
       en orden original bajo un total que anunciaba el orden
       elegido. Se refresca contra el productor, como al
       repintar solo la pieza. */
    for (const pieza of piezas()) {
      const estadoDetalle = PD.detalleEstado.get(pieza.id);
      if (pieza.tipo === "tabla" && estadoDetalle &&
          (estadoDetalle.buscado || estadoDetalle.orden)) {
        refrescarDetalle(pieza);
      }
    }
    restaurarFoco(zona, focoCapturado);
  }
  /* ---------- Interacción (F3, Bloque 5) ---------- */
  function interaccionActual() {
    return (definicion().arranque && definicion().arranque.interaccion) || {};
  }
  function cruceDeColumna(columna) {
    /* E1A: lo elegido se resalta y el resto se atenúa en la
       propia pieza, no solo en el chip de la barra. */
    const cruce = interaccionActual().cruce;
    return cruce && columna && cruce.columna === columna ? cruce : null;
  }
  function esCruceElegido(columna, valor, etiqueta, valores) {
    const cruce = cruceDeColumna(columna);
    if (!cruce) return false;
    /* «Otros» por exclusión (QA Grupo 2 F3 punto 6): valores
       son las nombradas excluidas, no las elegidas; solo la
       fila «Otros» (su etiqueta) está elegida y las nombradas
       quedan atenuadas. */
    if (cruce.excluir) {
      return String(cruce.etiqueta || cruce.valor) ===
          String(etiqueta ?? valor) ||
        String(cruce.valor) === String(valor);
    }
    if (etiqueta !== undefined && etiqueta !== null &&
        String(cruce.etiqueta || cruce.valor) === String(etiqueta)) {
      return true;
    }
    const elegidos = (cruce.valores || [cruce.valor]).map(String);
    if (valores && valores.length) {
      return valores.every((v) => elegidos.includes(String(v)));
    }
    return valor !== undefined && valor !== null &&
      elegidos.includes(String(valor));
  }
  function claseCruce(columna, valor, etiqueta, valores) {
    if (!cruceDeColumna(columna)) return "";
    return esCruceElegido(columna, valor, etiqueta, valores)
      ? " cruce-elegida" : " cruce-atenuada";
  }
  const ETIQUETA_OTROS = "Otros (suma de las restantes)";
  function esOtrosAgrupado(pieza) {
    /* «Otros» agrupado solo cuando el productor lo declara
       top 10; una categoría real llamada Otros no se disfraza. */
    return Boolean(pieza && pieza.datos && pieza.datos.extras &&
      pieza.datos.extras.top10_otros &&
      (pieza.datos.puntos || []).some(
        (punto) => String(punto.x) === "Otros"));
  }
  function excluidosOtros(pieza) {
    return (pieza.datos.puntos || [])
      .map((punto) => String(punto.x))
      .filter((nombre) => nombre !== "Otros");
  }
  function cruzarPorOtros(pieza, receta) {
    /* Filtra el resto agrupado excluyendo las nombradas del
       top 10: lista acotada (10) en la definición, sin guardar
       las restantes una a una (QA Grupo 2 F3 punto 6). */
    return ponerCruce(receta.columna, "Otros", pieza.id,
      excluidosOtros(pieza), ETIQUETA_OTROS, true);
  }
  /* Una parada Tab por pieza (corrección 3 F8 G4 p.1): los
     grupos de opciones de un gráfico (dispersión con 1.000
     puntos, desglose, anillo y mapa con muchas categorías)
     llevaban cientos de paradas Tab. Roving tabindex: la
     elegida o la primera es la parada y las flechas exploran
     el grupo sin salir de la pieza, anunciado en la ayuda del
     grupo y en la pista visible del resumen. Enter/Espacio
     sigue cruzando y «Filas» bajando al detalle. */
  function attrsRoving(grupo, parada) {
    return ' data-roving-grupo="' + escapar(grupo) +
      '" tabindex="' + (parada ? "0" : "-1") +
      '" aria-describedby="ayuda-roving-' + escapar(grupo) + '"';
  }
  function htmlAyudaRoving(grupo, cuantas) {
    return '<span class="solo-lector" id="ayuda-roving-' +
      escapar(grupo) + '">Hay ' + cuantas +
      ' opciones en esta pieza: con las flechas te mueves ' +
      'entre ellas sin salir de la pieza y Tab sigue a la ' +
      'siguiente pieza. Enter o Espacio activa la opción ' +
      'enfocada.</span>';
  }
  function htmlBotonFilas(piezaId, contexto, etiqueta, cifraTexto,
                          roving) {
    const piezaFilas = piezaPorId(piezaId);
    /* Bajar al detalle desde esta cifra concreta (F3 G3, E2A):
       el contexto viaja en el botón y se valida en el servidor. */
    return '<button type="button" class="boton secundario boton-filas" ' +
      'data-detalle-contexto="' + escapar(piezaId) + '" ' +
      (contexto && contexto.columna
        ? 'data-detalle-columna="' + escapar(contexto.columna) + '" ' +
          'data-detalle-valores="' +
          escapar(JSON.stringify(contexto.valores || [])) + '" ' +
          (contexto.excluir ? 'data-detalle-excluir="1" ' : "")
        : "") +
      (contexto && contexto.periodo
        ? 'data-detalle-periodo="' + escapar(contexto.periodo) + '" '
        : "") +
      'data-detalle-etiqueta="' + escapar(etiqueta || "") + '" ' +
      'data-detalle-cifra-texto="' + escapar(cifraTexto || "") + '" ' +
      'aria-label="Ver las filas detrás de ' + escapar(etiqueta || "esta cifra") +
      (cifraTexto ? ": " + escapar(cifraTexto) : "") +
      (piezaFilas ? " en «" + escapar(piezaFilas.titulo) + "»" : "") +
      '"' + (roving ? attrsRoving(roving.grupo, roving.parada) : "") +
      '>Filas</button>';
  }
  function htmlCruceTeclado(pieza, opciones) {
    /* Equivalente de teclado/lector del clic en el gráfico
       (F3 G2/G6): botones reales, visibles al recibir el foco,
       sin robar alto al lienzo en reposo. */
    if (!opciones || !opciones.length || PD.editando) return "";
    /* E1A también en el equivalente de teclado (QA entera F3
       0.11.111, G2): la elegida lleva la clase ámbar y el resto
       la atenuada, igual que anillo/top10/geo; sin esto, en
       barras, dispersión y tendencia solo lo decía aria-pressed
       y el foco, y en la captura no se veía selección. */
    const hayElegida = opciones.some((opcion) => opcion.elegida);
    const grupo = pieza.id + "-cruce";
    const parada = Math.max(0,
      opciones.findIndex((opcion) => opcion.elegida));
    return '<div class="cruce-teclado" role="group" aria-label="' +
      'Filtrar o ver filas sin ratón en «' + escapar(pieza.titulo) +
      '»: ' + opciones.length + ' opciones, una parada Tab y ' +
      'flechas para moverte entre ellas">' +
      htmlAyudaRoving(grupo, opciones.length) +
      '<span class="cruce-teclado-ayuda">Flechas para moverte ' +
      'entre las ' + opciones.length + ' opciones; Tab sigue ' +
      'a la siguiente pieza.</span>' +
      opciones.map((opcion, indice) =>
        '<span class="cruce-teclado-opcion' +
        (opcion.elegida ? " cruce-elegida"
          : hayElegida ? " cruce-atenuada" : "") + '">' +
        (opcion.periodo
          ? '<button type="button" class="boton secundario" ' +
            'data-cruce-periodo="' + escapar(opcion.periodo) + '" ' +
            'data-cruce-pieza="' + escapar(pieza.id) + '" ' +
            'aria-pressed="' + String(Boolean(opcion.elegida)) + '" ' +
            'aria-label="Ver solo el periodo ' + escapar(opcion.etiqueta) +
            (opcion.cifra ? ": " + escapar(opcion.cifra) : "") + '"' +
            attrsRoving(grupo, indice === parada) + '>' +
            escapar(opcion.etiqueta) + "</button>"
          : '<button type="button" class="boton secundario" ' +
            'data-cruce-valor="' + escapar(String(opcion.valor)) + '" ' +
            'data-cruce-pieza="' + escapar(pieza.id) + '" ' +
            'aria-pressed="' + String(Boolean(opcion.elegida)) + '" ' +
            'aria-label="Filtrar por ' + escapar(opcion.etiqueta) +
            (opcion.cifra ? ": " + escapar(opcion.cifra) : "") + '"' +
            attrsRoving(grupo, indice === parada) + '>' +
            escapar(opcion.etiqueta) + "</button>") +
        htmlBotonFilas(pieza.id, opcion.contexto, opcion.etiqueta,
          opcion.cifra, { grupo, parada: false }) +
        "</span>").join("") + "</div>";
  }
  function afectadasArranque(excluirId) {
    return piezas()
      .filter((pieza) => pieza.opciones && pieza.opciones.arranque &&
        pieza.opciones.arranque.rol && pieza.id !== excluirId)
      .map((pieza) => pieza.id);
  }
  function afectadasFiltro(filtro) {
    /* Toda pieza de arranque presente sigue el filtro, también
       propuestas aceptadas y catálogo creadas después de componer:
       la lista guardada al nacer no las conocía (QA grupo 3). */
    if (!filtro) return afectadasArranque(null);
    return piezas().filter((pieza) => {
      const receta = (pieza.opciones && pieza.opciones.arranque) || {};
      if (!receta.rol) return false;
      /* Todas miran el mismo subconjunto (QA entera F2-6) y la
         tendencia se recalcula al cambiar periodo para que su
         procedencia y resumen no queden con el estado viejo
         (F2-20), aunque su línea enseñe todo el rango. */
      return true;
    }).map((pieza) => pieza.id);
  }
  function repintarPieza(pieza) {
    /* Solo esta tarjeta se sustituye: el resto del lienzo ni se
       toca ni parpadea (Bloque 5). */
    const vieja = document.querySelector(
      '[data-pieza="' + CSS.escape(pieza.id) + '"]');
    if (!vieja) return;
    const focoCapturado = capturarFoco(vieja);
    const plantilla = document.createElement("template");
    plantilla.innerHTML = htmlPieza(pieza).trim();
    const nueva = plantilla.content.firstElementChild;
    vieja.replaceWith(nueva);
    nueva.addEventListener("click", () => {
      PD.seleccionada = pieza.id;
      document.querySelectorAll("[data-pieza]").forEach((otra) =>
        otra.classList.toggle("seleccionada", otra === nueva));
      pintarInspector();
    });
    enlazarPiezas(nueva);
    /* El arrastre se engancha al asa que existía al nacer la
       rejilla (parcial 3 QA Grupo 5 F3): al sustituir la
       tarjeta, la asa nueva no estaba en dragEls y la pieza
       recién añadida/recalculada no se dejaba arrastrar
       (seleccionaba texto). Se re-engancha la asa nueva
       conservando los callbacks del gesto. */
    if (PD.editando && !pieza.bloqueada) {
      const item = nueva.closest(".grid-stack-item");
      const arrastre = item && item.ddElement &&
        item.ddElement.ddDraggable;
      const asaNueva = nueva.querySelector("[data-asa-pieza]");
      if (arrastre && asaNueva &&
          !arrastre.dragEls.includes(asaNueva)) {
        arrastre.disable(true);
        arrastre.dragEls = [asaNueva];
        arrastre.enable();
      }
    }
    restaurarFoco(nueva, focoCapturado);
    const estadoDetalle = PD.detalleEstado.get(pieza.id);
    if (pieza.tipo === "tabla" && estadoDetalle &&
        (estadoDetalle.buscado || estadoDetalle.orden)) {
      refrescarDetalle(pieza);
    }
    pintarGraficos([pieza.id]);
    requestAnimationFrame(ajustarTotalesVisibles);
  }
  async function recalcularAfectadas(ids, motivo, opciones) {
    /* Cada interacción responde en el momento o dice que está
       trabajando: las afectadas se marcan «Actualizando…» con
       aria-busy hasta que el productor devuelve sus cifras. */
    const unicas = [...new Set(ids || [])].filter((id) => piezaPorId(id));
    if (!unicas.length) {
      anunciar("Ninguna pieza se recalcula con este filtro: no está " +
        "conectado a una salida final.");
      return false;
    }
    /* Filtrar dos veces seguidas: solo la última respuesta manda.
       Sin secuencia, la primera (lenta) llegaba después y pisaba
       las cifras del filtro ya puesto (F3 G1: 2 provincias
       elegidas enseñando las cifras de 1). */
    const secuencia = ++PD.recalculoSeq;
    /* Corrección 5 G3 p.9: abrir un panel aborta la carga de
       primera pintura del anterior, ya superada, para que sus
       peticiones no ocupen las conexiones del panel que se
       mira. Solo quien carga un panel lo pide: el reintento de
       una pieza no aborta a las demás. */
    if (opciones && opciones.abortarAnterior &&
        PD.controlRecalculo) {
      PD.controlRecalculo.abort();
    }
    const control = new AbortController();
    PD.controlRecalculo = control;
    const desmarcar = (id) => {
      /* Solo desmarca quien marcó: una respuesta superada no quita
         la marca que puso el recálculo que la superó. */
      if (PD.actualizando.get(id) !== secuencia &&
          PD.actualizando.get(id) > secuencia) return;
      PD.actualizando.delete(id);
      const tarjeta = document.querySelector(
        '[data-pieza="' + CSS.escape(id) + '"]');
      if (!tarjeta) return;
      tarjeta.classList.remove("actualizando");
      tarjeta.removeAttribute("aria-busy");
      tarjeta.querySelectorAll(".marca-actualizando")
        .forEach((marca) => marca.remove());
    };
    /* Marcas de secuencias anteriores ya superadas: su respuesta se
       ignorará, así que no quedan «Actualizando…» para siempre. */
    for (const [id, seq] of [...PD.actualizando]) {
      if (seq < secuencia && !unicas.includes(id)) desmarcar(id);
    }
    for (const id of unicas) {
      PD.actualizando.set(id, secuencia);
      const tarjeta = document.querySelector(
        '[data-pieza="' + CSS.escape(id) + '"]');
      if (tarjeta) {
        tarjeta.classList.add("actualizando");
        tarjeta.setAttribute("aria-busy", "true");
        /* Primera pintura (corrección 2 G2 p.1): la pieza
           calculando ya dice que trabaja con su esqueleto en su
           hueco; la marca flotante tapaba el título y «De dónde
           sale». La marca es del recálculo, sobre la cifra
           anterior que sigue visible (p.5). */
        const piezaMarca = piezaPorId(id);
        if (piezaMarca && piezaMarca.datos &&
            piezaMarca.datos.calculando) {
          tarjeta.querySelectorAll(".marca-actualizando")
            .forEach((marca) => marca.remove());
        } else if (!tarjeta.querySelector(".marca-actualizando")) {
          const marca = document.createElement("span");
          marca.className = "marca-actualizando";
          marca.textContent = "Actualizando…";
          const filasMarca = filasConocidasPanel();
          if (filasMarca) {
            marca.title = textoCalculandoFilas(filasMarca) + " " +
              textoRestoPanel(id);
          }
          tarjeta.appendChild(marca);
        }
      }
    }
    /* Política de anuncios (corrección 1 G4 p.14): un cambio
       anuncia una vez lo útil, el resultado. El «Actualizando…»
       vive visible en cada pieza con aria-busy; si la espera se
       hace larga, el aviso en su hueco (G2) sí anuncia. */
    /* Corrección G2 p.4/p.13: una petición por pieza. Cada una
       llega en su hueco en cualquier orden, el resto sigue vivo,
       y el error o la espera larga de una pieza se dicen en su
       hueco sin tumbar ni congelar a las demás. Sin botón de
       cancelar: abortar aquí no para el cálculo del servidor
       (p.7, cancelar solo donde aborta de verdad).
       Corrección 5 G3 p.9: con más de 12 piezas (panel de 60)
       una petición por pieza encola 60 tras las del panel
       anterior con ~6 conexiones y cada una recalcula sobre
       100.000 filas sin compartir piezas idénticas entre
       peticiones: primera cifra a ~3,4 s. En tandas de 10 el
       servidor comparte el cálculo idéntico dentro de la tanda
       y el aterrizaje sigue siendo progresivo, tanda a tanda,
       con error y aviso de espera por pieza. */
    const definicionFoto = definicion();
    let recalculadas = 0;
    let noRecalculables = [];
    let sinDatos = false;
    let fallidas = 0;
    const tandas = [];
    if (unicas.length > 12) {
      for (let i = 0; i < unicas.length; i += 10) {
        tandas.push(unicas.slice(i, i + 10));
      }
    } else {
      unicas.forEach((id) => tandas.push([id]));
    }
    const pedirTanda = async (tanda) => {
      const eraCalculando = new Map(tanda.map((id) => {
        const pieza = piezaPorId(id);
        return [id, Boolean(pieza && pieza.datos &&
          pieza.datos.calculando)];
      }));
      const temporizadores = tanda.map((id) => setTimeout(() => {
        if (secuencia !== PD.recalculoSeq) return;
        if (PD.actualizando.get(id) !== secuencia) return;
        avisoEsperaPieza(id, eraCalculando.get(id), () =>
          recalcularAfectadas([id], "Reintento"));
      }, ESPERA_LARGA_MS));
      try {
        const respuesta = await api(
          "/api/proyectos/" + encodeURIComponent(estado.proyectoId) +
            "/dashboard/recalcular",
          { method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(
              { definicion: definicionFoto, afectadas: tanda }),
            signal: control.signal });
        temporizadores.forEach(clearTimeout);
        if (secuencia !== PD.recalculoSeq) return "superada";
        noRecalculables = noRecalculables.concat(
          respuesta.no_recalculables || []);
        const recibidas = new Set();
        for (const recalculada of respuesta.piezas || []) {
          recibidas.add(recalculada.id);
          const destino = piezaPorId(recalculada.id);
          if (!destino) continue;
          destino.datos = recalculada.datos;
          if (recalculada.titulo) destino.titulo = recalculada.titulo;
          if (PD.actualizando.get(destino.id) === secuencia) {
            PD.actualizando.delete(destino.id);
          }
          repintarPieza(destino);
          recalculadas += 1;
          const receta = (destino.opciones &&
            destino.opciones.arranque) || {};
          if (receta.rol === "indicador_registros" &&
              recalculada.datos && recalculada.datos.valor === 0) {
            sinDatos = true;
          }
        }
        tanda.filter((id) => !recibidas.has(id))
          .forEach((id) => desmarcar(id));
      } catch (error) {
        temporizadores.forEach(clearTimeout);
        if (secuencia !== PD.recalculoSeq) return "superada";
        /* Error en su hueco (p.10), en llano y sin detalle crudo:
           en primera pintura la pieza se pinta como aviso con
           reintentar; en recálculo la cifra anterior se conserva
           y el aviso vive dentro de su tarjeta. */
        const detalleLlano = error && error.estadoHttp &&
            error.estadoHttp < 500
          ? error.message
          : "la aplicación no ha respondido. Comprueba que sigue " +
            "en marcha en este equipo y vuelve a intentarlo.";
        for (const id of tanda) {
          fallidas += 1;
          desmarcar(id);
          const destino = piezaPorId(id);
          if (destino && eraCalculando.get(id)) {
            destino.datos = { error_calculo: true,
              texto: detalleLlano };
            repintarPieza(destino);
          } else if (destino) {
            avisoErrorPieza(id, detalleLlano, () =>
              recalcularAfectadas([id], "Reintento"));
          }
        }
      }
    };
    const resultados = await Promise.all(tandas.map(pedirTanda));
    if (secuencia !== PD.recalculoSeq ||
        resultados.includes("superada")) return "superada";
    pintarContexto();
    const cajaMensaje = $("mensaje-informes");
    if (cajaMensaje && /^No se ha podido recalcular/.test(
        cajaMensaje.textContent || "")) {
      mensaje("mensaje-informes", "", "exito");
    }
    if (fallidas && !recalculadas) {
      anunciar("No se ha podido recalcular: el aviso está en el " +
        "hueco de la pieza y el resto del panel sigue igual.");
      return false;
    }
    anunciar(String(motivo || "Filtro aplicado")
      .replace(/\.+\s*$/, "") + ": " +
      recalculadas +
      (recalculadas === 1
        ? " pieza recalculada" : " piezas recalculadas") +
      (fallidas
        ? "; " + fallidas + (fallidas === 1
          ? " pieza no se ha podido calcular y lo dice en su hueco"
          : " piezas no se han podido calcular y lo dicen en su hueco")
        : "") +
      (noRecalculables.length
        ? "; " + noRecalculables.length +
          (noRecalculables.length === 1
            ? " no se recorta porque su cifra la calcula su productor"
            : " no se recortan porque su cifra la calcula su productor")
        : "") + (sinDatos
        ? ". Sin datos con los filtros puestos: 0 filas."
        : ". El resto no se ha movido."));
    /* Corrección 8 F8 G4 p.14: la fuente tarde se anuncia en
       su región propia, una vez; este anuncio ya no la pisa
       ni la lleva pegada. */
    anunciarFuenteTardePendiente();
    return true;
  }
  function avisoEnHuecoPieza(id, html) {
    const tarjeta = document.querySelector(
      '[data-pieza="' + CSS.escape(id) + '"]');
    if (!tarjeta || tarjeta.querySelector("[data-aviso-hueco]")) {
      return null;
    }
    const aviso = document.createElement("div");
    aviso.className = "aviso-caja aviso-hueco";
    aviso.setAttribute("data-aviso-hueco", "1");
    aviso.setAttribute("role", "alert");
    aviso.innerHTML = html;
    const cuerpo = tarjeta.querySelector(".pieza-cuerpo") || tarjeta;
    cuerpo.appendChild(aviso);
    return aviso;
  }
  function avisoErrorPieza(id, detalle, alReintentar) {
    const aviso = avisoEnHuecoPieza(id,
      "<p><strong>No se ha podido recalcular esta pieza.</strong> " +
      escapar(detalle) + " El filtro no se ha aplicado a esta " +
      "pieza: la cifra que ves es la anterior.</p>" +
      '<span class="fila-botones"><button type="button" ' +
      'class="boton" data-aviso-reintentar="1">Reintentar esta ' +
      "pieza</button></span>");
    if (!aviso) return;
    aviso.querySelector("[data-aviso-reintentar]")
      .addEventListener("click", (evento) => {
        evento.stopPropagation();
        aviso.remove();
        alReintentar();
      });
    anunciar("Una pieza no se ha podido recalcular: su cifra " +
      "anterior sigue visible y el aviso está en su hueco.");
  }
  function avisoEsperaPieza(id, eraCalculando, alReintentar) {
    /* Tiempo límite con salida en su hueco (G2 p.9, cerrada en
       G3): qué ha pasado, última cifra buena si la hay, seguir
       esperando, reintentar, trabajar con muestra declarada
       (cálculo real sobre la muestra, no fingida) o quitar. */
    const aviso = avisoEnHuecoPieza(id,
      "<p><strong>Está tardando más de lo normal.</strong> " +
      (eraCalculando
        ? "Sigue calculando y aún no hay cifra anterior suya. "
        : "La última cifra buena de esta pieza sigue visible " +
          "marcada «Actualizando…». ") +
      (eraCalculando
        ? "No se ha perdido nada.</p>"
        : "No se ha perdido nada y el resto del panel sigue " +
          "vivo.</p>") +
      '<span class="fila-botones">' +
      '<button type="button" class="boton" ' +
      'data-aviso-seguir="1">Seguir esperando</button>' +
      '<button type="button" class="boton secundario" ' +
      'data-aviso-reintentar="1">Reintentar</button>' +
      '<button type="button" class="boton secundario" ' +
      'data-aviso-muestra="1">Trabajar con muestra declarada' +
      "</button>" +
      '<button type="button" class="boton secundario" ' +
      'data-aviso-quitar="1">Quitar la pieza</button></span>');
    if (!aviso) return;
    aviso.querySelector("[data-aviso-seguir]")
      .addEventListener("click", (evento) => {
        evento.stopPropagation();
        aviso.remove();
        anunciar("Sigues esperando: la pieza aparecerá en su " +
          "hueco en cuanto esté calculada.");
      });
    aviso.querySelector("[data-aviso-reintentar]")
      .addEventListener("click", (evento) => {
        evento.stopPropagation();
        aviso.remove();
        alReintentar();
      });
    aviso.querySelector("[data-aviso-muestra]")
      .addEventListener("click", (evento) => {
        evento.stopPropagation();
        aviso.remove();
        elegirSalidaLimite("muestra", "espera");
      });
    aviso.querySelector("[data-aviso-quitar]")
      .addEventListener("click", (evento) => {
        evento.stopPropagation();
        quitarPieza(id);
      });
    anunciar("Una pieza está tardando más de lo normal: el aviso " +
      "con las salidas está en su hueco y el resto sigue vivo.");
  }
  function aplicarInteraccion(mutacion, afectadas, motivo) {
    /* Memoria (bloque 3; QA 0.11.66, F2-22): periodo, filtros y
       objetivo se recuerdan al ir a Proyectos y volver. Fuera de
       edición se guarda tras la acción de la persona; editando,
       queda como cambio de la sesión hasta «Guardar». */
    fotoParaDeshacer();
    PD.avisoFiltrosSuprimir = true;
    /* Estado anterior de filtros/cruce/comparación: si el
       recálculo falla, el estado vuelve a él. Antes el filtro
       quedaba puesto (y guardado) con las cifras viejas y al
       recargar aparecían otras sin haber tocado nada (F3 G1). */
    const antes = JSON.parse(JSON.stringify({
      filtros: definicion().filtros || [],
      interaccion: (definicion().arranque || {}).interaccion || null,
    }));
    /* Foco (F3 G6): si la pieza pulsada se repinta (tendencia al
       cambiar periodo), el foco caía a BODY y el teclado perdía
       su sitio. Se guarda qué botón era y se devuelve al nuevo. */
    const focoAntes = (() => {
      const el = document.activeElement;
      if (!el || el === document.body || !el.dataset) return null;
      const pieza = el.closest ? el.closest("[data-pieza]") : null;
      return {
        pieza: pieza ? pieza.dataset.pieza : null,
        crucePeriodo: el.dataset.crucePeriodo || null,
        cruceValor: el.dataset.cruceValor || null,
        detallePeriodo: el.dataset.detallePeriodo || null,
        detalleEtiqueta: el.dataset.detalleEtiqueta || null,
      };
    })();
    mutacion(definicion());
    if (PD.editando) marcarSucioSesion();
    else programarGuardado("Recordar periodo, filtros y objetivo");
    pintarFiltros();
    /* Deshacer vista (G5 T9): fuera de edición, la vista
       anterior queda deshacible con su etiqueta en llano. Solo
       si de verdad cambió y no estamos deshaciendo. */
    let entradaVista = null;
    if (!PD.editando && !PD.deshaciendoVista && PD.panel) {
      const despues = JSON.stringify({
        filtros: definicion().filtros || [],
        interaccion: (definicion().arranque || {}).interaccion || null,
      });
      if (despues !== JSON.stringify(antes)) {
        entradaVista = {
          proyectoId: estado.proyectoId,
          panelId: PD.panel.id,
          filtros: antes.filtros,
          interaccion: antes.interaccion,
          etiqueta: descripcionVista(antes.filtros, antes.interaccion),
        };
        PD.historialVista.push(entradaVista);
        if (PD.historialVista.length > 50) {
          PD.historialVista.shift();
        }
        actualizarDeshacer();
      }
    }
    return recalcularAfectadas(afectadas, motivo).then((resultado) => {
      if (resultado === false) {
        if (entradaVista) {
          PD.historialVista = PD.historialVista.filter(
            (entrada) => entrada !== entradaVista);
          actualizarDeshacer();
        }
        definicion().filtros = antes.filtros;
        definicion().arranque = definicion().arranque || {};
        if (antes.interaccion) {
          definicion().arranque.interaccion = antes.interaccion;
        } else {
          delete definicion().arranque.interaccion;
        }
        if (!PD.editando) {
          programarGuardado("Recordar periodo, filtros y objetivo");
        }
        /* Revertir no es «volver de la vez anterior»: sin suprimir,
           la banda de persistencia reaparecía, empujaba el lienzo
           62 px y su anuncio pisaba el del error (re-QA F3 G1
           0.11.110, punto 16). El error se re-anuncia tras pintar
           la barra, para que el lector lo oiga el último. */
        PD.avisoFiltrosSuprimir = true;
        pintarFiltros();
        /* La selección E1A marcada localmente también revierte:
           sin esto la pieza pulsada quedaba resaltada con el
           filtro ya deshecho. */
        if (PD.ultimaPiezaCruce) {
          const piezaCruce = piezaPorId(PD.ultimaPiezaCruce);
          if (piezaCruce) repintarPieza(piezaCruce);
        }
        anunciar("No se ha podido recalcular. El filtro no se ha " +
          "aplicado: cifras y filtros son los de antes.");
      }
      if (focoAntes && focoAntes.pieza &&
          (!document.activeElement ||
           document.activeElement === document.body)) {
        const zona = document.querySelector(
          '[data-pieza="' + CSS.escape(focoAntes.pieza) + '"]');
        if (zona) {
          const candidatos = [...zona.querySelectorAll(
            "[data-cruce-periodo],[data-cruce-valor]," +
            "[data-detalle-contexto]")];
          const destino = candidatos.find((b) =>
            (focoAntes.crucePeriodo &&
             b.dataset.crucePeriodo === focoAntes.crucePeriodo) ||
            (focoAntes.cruceValor &&
             b.dataset.cruceValor === focoAntes.cruceValor &&
             !b.dataset.detalleContexto) ||
            (focoAntes.detallePeriodo &&
             b.dataset.detallePeriodo === focoAntes.detallePeriodo) ||
            (focoAntes.detalleEtiqueta &&
             b.dataset.detalleEtiqueta === focoAntes.detalleEtiqueta));
          if (destino) enfocarVisible(destino);
        }
      }
      return resultado;
    });
  }
  function motivoQuitarCruce() {
    /* Anuncio veraz al quitar el cruce (parcial 8 QA Grupo 6
       F3): con el periodo de febrero puesto se anunciaba «todo
       el dashboard» cuando quedaban 430 € de febrero. Solo es
       «todo» si no queda nada puesto en la barra ni comparación;
       si queda algo, se dice qué sigue puesto. */
    const puestos = [];
    for (const filtro of definicion().filtros || []) {
      const datos = filtro.datos || {};
      if (datos.tipo_filtro === "periodo") {
        if (!datos.seleccion || datos.seleccion === "todo") continue;
        const opcion = (datos.opciones || []).find((o) =>
          String(o.valor) === String(datos.seleccion));
        puestos.push("periodo " + (datos.seleccion === "ultimo"
          ? "último" : opcion ? opcion.etiqueta : datos.seleccion));
      } else if (datos.tipo_filtro === "categoria" &&
          Array.isArray(datos.seleccion) && datos.seleccion.length) {
        puestos.push(filtro.titulo.toLowerCase() + " = " +
          datos.seleccion.join(", "));
      } else if (datos.tipo_filtro === "rango" && datos.seleccion &&
          (datos.seleccion.desde !== null &&
            datos.seleccion.desde !== undefined ||
           datos.seleccion.hasta !== null &&
            datos.seleccion.hasta !== undefined)) {
        puestos.push(filtro.titulo.toLowerCase() + " " +
          (datos.seleccion.desde !== null &&
            datos.seleccion.desde !== undefined
            ? "desde " + formatoNumeroEspanol(datos.seleccion.desde)
            : "") +
          (datos.seleccion.hasta !== null &&
            datos.seleccion.hasta !== undefined
            ? " hasta " + formatoNumeroEspanol(datos.seleccion.hasta)
            : ""));
      }
    }
    const comparacion = interaccionActual().comparacion || {};
    if (comparacion.modo === "objetivo" &&
        comparacion.objetivo !== null &&
        comparacion.objetivo !== undefined) {
      puestos.push("comparar contra el objetivo " +
        formatoNumeroEspanol(comparacion.objetivo));
    } else if (comparacion.modo === "categoria" && comparacion.valor) {
      puestos.push("comparar " +
        ladoComparacionAplicada(
          comparacion, definicion().filtros || []) +
        " frente a " + comparacion.valor);
    }
    return puestos.length
      ? "Filtro quitado. Sigue puesto: " + puestos.join("; ")
      : "Filtro quitado: todo el dashboard";
  }
  function destinoChipCruce(cruce) {
    /* Corrección 9 F8 G4 p.3: el control que puso el cruce, o
       su equivalente tras repintar, dentro de su pieza y
       visible. Sin origen guardado (cruce de otra sesión) se
       busca por el valor cruzado; si no existe, null y quien
       llama respalda visible, nunca BODY. */
    if (!cruce) return null;
    const origen = PD.cruceOrigen || {};
    const piezaId = cruce.pieza_id || origen.piezaId;
    if (!piezaId) return null;
    const tarjeta = document.querySelector(
      '[data-pieza="' + CSS.escape(piezaId) + '"]');
    if (!tarjeta) return null;
    const candidatos = [...tarjeta.querySelectorAll(
      "button:not([disabled]), [tabindex]")]
      .filter((nodo) => nodo.getClientRects().length &&
        !nodo.closest("[hidden]"));
    const valor = String(cruce.etiqueta || cruce.valor || "");
    return candidatos.find((nodo) =>
        origen.etiqueta &&
        nodo.getAttribute("aria-label") === origen.etiqueta) ||
      candidatos.find((nodo) =>
        nodo.dataset.cruceValor === valor ||
        nodo.dataset.cruceValor === String(cruce.valor)) ||
      candidatos.find((nodo) => {
        const nombre = nodo.getAttribute("aria-label") || "";
        return valor && (nombre.includes("= " + valor) ||
          nombre.startsWith("Filtrar por " + valor));
      }) || null;
  }
  function ponerCruce(columna, valor, piezaId, valores, etiqueta,
                      excluir) {
    /* Pulsar una barra, un tramo o un punto filtra el resto.
       Pulsar lo mismo otra vez lo quita. Editando, ningún
       gesto de gráfico pone ni quita el cruce (parcial 13 QA
       Grupo 5 F3): componer no cambia el estado que se ve;
       el chip y los filtros de la barra siguen a mano. */
    if (PD.editando) {
      anunciar("Editando, pulsar un gráfico no cambia el filtro " +
        "puesto: guarda y sal de la edición para filtrar " +
        "desde el gráfico.");
      return Promise.resolve(false);
    }
    const actual = interaccionActual().cruce;
    const quitar = actual && actual.columna === columna &&
      String(actual.etiqueta || actual.valor) === String(etiqueta || valor);
    const piezaCruce = piezaPorId(piezaId);
    const recetaCruce = (piezaCruce && piezaCruce.opciones &&
      piezaCruce.opciones.arranque) || {};
    /* Cambio de cruce desde otra pieza (re-QA Grupo 2 F3
       0.11.120, punto 1): la pieza pulsada nueva traía sus
       cifras recortadas por el cruce anterior, así que excluirla
       la dejaba enseñando el reparto viejo (barras dentro de
       Online con el chip ya en zona, y simétrico en el anillo).
       Al cambiar, también se recalcula: el servidor no le aplica
       su propio cruce (pieza_origen) y devuelve su reparto
       completo con los demás filtros, como al pulsar sola.
       Sin cruce previo, o cambiando dentro de la misma pieza,
       la pulsada ya enseña su reparto y no se recalcula. */
    const cambioDeCruce = !quitar && actual && actual.pieza_id &&
      actual.pieza_id !== piezaId;
    const afectadas = quitar || cambioDeCruce ||
        recetaCruce.rol === "geo" || recetaCruce.subtipo === "mapa"
      ? afectadasArranque(null) : afectadasArranque(piezaId);
    PD.ultimaPiezaCruce = piezaId;
    /* Corrección 9 F8 G4 p.3: quién puso el cruce, para que
       quitarlo desde el chip devuelva el foco a ese control y
       no al primer filtro de la barra. Solo en memoria, nunca
       en la definición guardada; con ratón en el canvas no hay
       control enfocado y el destino se busca por valor. */
    if (quitar) {
      PD.cruceOrigen = null;
    } else {
      const activo = document.activeElement;
      const tarjetaActiva = activo && activo.closest
        ? activo.closest("[data-pieza]") : null;
      PD.cruceOrigen = {
        piezaId,
        valor: String(etiqueta ?? valor),
        etiqueta: activo && activo !== document.body &&
            tarjetaActiva &&
            tarjetaActiva.dataset.pieza === piezaId
          ? activo.getAttribute("aria-label") : null,
      };
    }
    const promesa = aplicarInteraccion((def) => {
      def.arranque = def.arranque || {};
      def.arranque.interaccion = def.arranque.interaccion || {};
      if (quitar) delete def.arranque.interaccion.cruce;
      else def.arranque.interaccion.cruce = {
        columna, valor, valores: valores || [valor],
        /* La etiqueta es texto siempre (QA Grupo 2 F3 punto 4):
           en dispersión el valor es número (unidades = 3) y
           viajar numérica hacía que el servidor rechazara el
           recálculo con 400; por teclado ya viajaba texto. */
        etiqueta: String(etiqueta ?? valor), pieza_id: piezaId,
        ...(excluir ? { excluir: true } : {}) };
    }, afectadas, quitar
      ? motivoQuitarCruce()
      /* Geo: se anuncia lo pulsado (Andalucía), no el primer
         valor original que lo compone (Sevilla) (QA F3 G1). */
      : "Solo " + String(columna).replaceAll("_", " ") + " = " +
        (etiqueta || valor));
    /* La pulsada no se recalcula (G1), pero se repinta con sus
       mismos datos para marcar E1A elegido/atenuado al momento.
       Geo sí recalcula y su repintado llega con la respuesta. */
    if (piezaCruce && recetaCruce.rol !== "geo" &&
        recetaCruce.subtipo !== "mapa") {
      repintarPieza(piezaCruce);
    }
    return promesa;
  }
  function filtrosQueRecortanDetalle(pieza, contexto) {
    /* Los filtros vigentes que de verdad recortan estas filas
       (QA Grupo 3 F3 punto 9), espejo del servidor: periodo,
       categoría y rango de la barra más el cruce, salvo el cruce
       nacido en esta misma pieza (el servidor no se lo aplica a
       su pieza origen, geo/mapa aparte) y salvo el periodo de
       la barra cuando la cifra pulsada trae el suyo (punto de
       tendencia: manda el periodo del punto, no el del filtro).
       Declarar un filtro que no recorta sería mentir igual que
       callar uno que sí recorta. */
    const puestos = [];
    for (const filtro of definicion().filtros || []) {
      const datos = filtro.datos || {};
      if (datos.tipo_filtro === "periodo") {
        if (contexto && contexto.periodo) continue;
        const seleccion = datos.seleccion;
        if (!seleccion || seleccion === "todo") continue;
        const opcion = (datos.opciones || []).find((o) =>
          String(o.valor) === String(seleccion));
        puestos.push("periodo: " + (seleccion === "ultimo"
          ? "último"
          : opcion ? opcion.etiqueta : seleccion));
      } else if (datos.tipo_filtro === "categoria" &&
          Array.isArray(datos.seleccion) && datos.seleccion.length) {
        puestos.push(filtro.titulo.toLowerCase() + " = " +
          datos.seleccion.join(", "));
      } else if (datos.tipo_filtro === "rango" && datos.seleccion &&
          (datos.seleccion.desde !== null &&
            datos.seleccion.desde !== undefined ||
           datos.seleccion.hasta !== null &&
            datos.seleccion.hasta !== undefined)) {
        const partes = [];
        if (datos.seleccion.desde !== null &&
            datos.seleccion.desde !== undefined) {
          partes.push("desde " +
            formatoNumeroEspanol(datos.seleccion.desde));
        }
        if (datos.seleccion.hasta !== null &&
            datos.seleccion.hasta !== undefined) {
          partes.push("hasta " +
            formatoNumeroEspanol(datos.seleccion.hasta));
        }
        puestos.push(filtro.titulo.toLowerCase() + " " +
          partes.join(" "));
      }
    }
    const cruce = interaccionActual().cruce;
    const receta = (pieza.opciones && pieza.opciones.arranque) || {};
    /* Solo se excluye si la pieza sigue desglosando por la
       columna del cruce (parcial 6 QA Grupo 5 F3): si la
       origen cambió de columna, el cruce le aplica como a
       las demás y el detalle lo declara, espejo del
       servidor (filtros_para_pieza). */
    const cruceExcluido = cruce && cruce.pieza_id === pieza.id &&
      (!receta.columna || receta.columna === cruce.columna) &&
      receta.rol !== "geo" && receta.subtipo !== "mapa";
    if (cruce && !cruceExcluido) {
      puestos.push(String(cruce.columna).replaceAll("_", " ") +
        " = " + (cruce.etiqueta || cruce.valor));
    }
    /* Comparación con otra categoría (G4 F3): sin contexto de
       cifra concreta, el detalle de indicador/detalle mira el
       resto o la elegida y el diálogo lo declara, espejo del
       servidor. */
    const comparacionDetalle = interaccionActual().comparacion || {};
    if (comparacionDetalle.modo === "categoria" &&
        !(contexto && contexto.columna) &&
        receta.rol &&
        (receta.rol.startsWith("indicador") ||
          receta.rol === "detalle")) {
      puestos.push("comparación: " +
        textoComparacionCategoria(
          definicion().filtros || [], comparacionDetalle.columna,
          comparacionDetalle.valor,
          comparacionDetalle.elegida !== undefined &&
            comparacionDetalle.elegida !== null
            ? String(comparacionDetalle.elegida) : undefined)
          .replace(/\.$/, "").toLowerCase());
    }
    return puestos;
  }
  async function bajarAlDetalle(piezaId, contexto, etiqueta, cifraTexto) {
    /* E2A (Angel 2026-12-17): ventana flotante opaca grande con
       título de cifra y alcance, buscador/orden sobre todas las
       filas filtradas y vuelta sin perder filtros ni scroll: el
       foco regresa al botón que la abrió. Desde cualquier cifra
       (indicador, barra, tramo, punto, alerta, territorio) con
       su contexto, para que el total cuadre con esa cifra. */
    const pieza = piezaPorId(piezaId);
    const dialogo = $("dialogo-detalle-cifra");
    if (!pieza || !dialogo) return;
    const origenFoco = document.activeElement &&
      document.activeElement !== document.body
      ? document.activeElement : null;
    const alcanceSinCifra = "«" + (etiqueta || pieza.titulo) + "»";
    /* Alcance vigente: al abrir lleva la cifra pulsada; si
       «Actualizar ahora» termina con el diálogo abierto y se
       repinta (P15), la cifra vieja sale del título y manda la
       suma nueva del cuerpo, sin dos verdades en la ventana. */
    let alcance = etiqueta
      ? alcanceSinCifra + (cifraTexto ? " · " + cifraTexto : "")
      : alcanceSinCifra;
    $("detalle-cifra-titulo").textContent =
      "Filas detrás de " + alcance;
    /* El diálogo declara los filtros vigentes que recortan
       estas filas (punto 9), también mientras busca o si
       falla: la declaración no depende de la respuesta. */
    const declararFiltros = () => {
      const piezaActual = piezaPorId(piezaId) || pieza;
      const filtrosDetalle =
        filtrosQueRecortanDetalle(piezaActual, contexto);
      const texto = filtrosDetalle.length
        ? "Con los filtros puestos: " + filtrosDetalle.join(" · ") + "."
        : "Sin filtros puestos en la barra.";
      const zonaFiltros = $("detalle-cifra-filtros");
      if (zonaFiltros) zonaFiltros.textContent = texto;
      return texto;
    };
    let textoFiltrosDetalle = declararFiltros();
    const estadoDetalle = { buscar: "", ordenColumna: null,
      ordenDireccion: null, secuencia: 0 };
    const pintar = async (opciones) => {
      const trasActualizar = Boolean(opciones &&
        opciones.trasActualizar);
      const secuencia = ++estadoDetalle.secuencia;
      const cuerpo = $("detalle-cifra-cuerpo");
      const buscadorPrevio = cuerpo.querySelector(
        "[data-buscador-dialogo]");
      const focoEnBuscador = buscadorPrevio &&
        document.activeElement === buscadorPrevio;
      const cursor = focoEnBuscador
        ? buscadorPrevio.selectionStart : null;
      /* Repintar tras actualizar (P15) no roba el sitio: foco en
         un botón de orden o en la tabla y scroll de la tabla se
         reponen a su equivalente; el buscador ya se conservaba. */
      const activoPrevio = document.activeElement;
      const focoOrdenPrevio = trasActualizar && activoPrevio &&
          cuerpo.contains(activoPrevio) && activoPrevio.dataset
        ? activoPrevio.dataset.ordenColumna || null : null;
      const envolturaPrevia = cuerpo.querySelector(".tabla-envoltura");
      const focoTablaPrevio = trasActualizar && envolturaPrevia &&
        activoPrevio === envolturaPrevia;
      const scrollTablaPrevio = trasActualizar && envolturaPrevia
        ? { arriba: envolturaPrevia.scrollTop,
            izquierda: envolturaPrevia.scrollLeft } : null;
      try {
        const detalle = await apiJson(
          "/api/proyectos/" + encodeURIComponent(estado.proyectoId) +
            "/dashboard/detalle",
          "POST", { definicion: definicion(), pieza_id: piezaId,
            contexto: contexto || null,
            buscar: estadoDetalle.buscar || null,
            orden_columna: estadoDetalle.ordenColumna,
            orden_direccion: estadoDetalle.ordenDireccion });
        if (secuencia !== estadoDetalle.secuencia || !dialogo.open) {
          return null;
        }
        if (trasActualizar) {
          /* La cifra del título era la de antes de actualizar:
             fuera, y filtros declarados con los vigentes. */
          alcance = alcanceSinCifra;
          PD.detalleAlcance = alcance;
          $("detalle-cifra-titulo").textContent =
            "Filas detrás de " + alcance;
          textoFiltrosDetalle = declararFiltros();
        }
        const suma = detalle.suma_medida === null ||
            detalle.suma_medida === undefined
          ? "sin valores de la medida"
          : Number(detalle.suma_medida).toLocaleString("es-ES",
              { maximumFractionDigits: 2 }) +
            (detalle.formato === "moneda" ? " €"
              : detalle.formato === "porcentaje" ? " %" : "");
        const buscando = Boolean(estadoDetalle.buscar);
        cuerpo.innerHTML =
          '<div class="detalle-herramientas">' +
          '<label class="buscador-detalle"><span class="solo-lector">' +
          "Buscar en estas filas</span>" +
          '<input type="search" data-buscador-dialogo ' +
          'placeholder="Buscar…" aria-label="Buscar en estas filas" ' +
          'value="' + escapar(estadoDetalle.buscar) + '"></label>' +
          '<span class="total-visible">' +
          (buscando
            ? detalle.total_filas + " de " + detalle.total_sin_buscar +
              " filas coinciden"
            : detalle.total_filas + " filas") +
          "</span></div>" +
          '<p><strong>' + detalle.total_filas + " filas</strong>" +
          (buscando
            ? " que coinciden (de " + detalle.total_sin_buscar +
              " detrás de la cifra)"
            : "") +
          (detalle.medida
            ? " · " + (detalle.agregacion === "media" ||
                detalle.agregacion === "porcentaje"
                ? "media de " : "suma de ") +
              escapar(detalle.medida_llana || detalle.medida) +
              ": <strong>" + suma + "</strong> (" +
              detalle.filas_con_valor + " filas con valor)"
            : "") +
          (detalle.mostradas < detalle.total_filas
            ? " · se enseñan las primeras " + detalle.mostradas +
              " de " + detalle.total_filas +
              " (muestra declarada, el total es el real)"
            : "") +
          (detalle.completo ? "" :
            " · solo se guarda una muestra de la salida") +
          ((detalle.columnas_vacias || []).length
            ? " · " + detalle.columnas_vacias.map((vacia) =>
                "«" + escapar(vacia.nombre) + "»: vacía en las " +
                Number(vacia.filas).toLocaleString("es-ES") +
                " filas que miras").join(" · ")
            : "") + "</p>" +
          '<div class="tabla-envoltura" tabindex="0" role="region" ' +
          'aria-label="Filas detrás de la cifra">' +
          tablaHtmlDetalle(detalle.columnas, detalle.filas,
            detalle.columnas_semantica,
            { piezaId: "__dialogo__",
              orden: detalle.orden || null }) + "</div>";
        const buscador = cuerpo.querySelector("[data-buscador-dialogo]");
        let temporizador = null;
        buscador.addEventListener("input", () => {
          clearTimeout(temporizador);
          temporizador = setTimeout(() => {
            estadoDetalle.buscar = buscador.value.trim();
            pintar();
          }, 250);
        });
        buscador.addEventListener("search", () => {
          if (buscador.value === "") {
            estadoDetalle.buscar = "";
            pintar();
          }
        });
        cuerpo.querySelectorAll("[data-orden-detalle]").forEach(
          (boton) => boton.addEventListener("click", () => {
            const columna = boton.dataset.ordenColumna;
            estadoDetalle.ordenDireccion =
              estadoDetalle.ordenColumna === columna &&
              estadoDetalle.ordenDireccion === "asc" ? "desc" : "asc";
            estadoDetalle.ordenColumna = columna;
            pintar().then(() => {
              const nuevo = cuerpo.querySelector(
                '[data-orden-columna="' + CSS.escape(columna) + '"]');
              if (nuevo && document.activeElement === document.body) {
                nuevo.focus({ preventScroll: true });
              }
            });
          }));
        if (focoEnBuscador) {
          buscador.focus({ preventScroll: true });
          if (cursor !== null && buscador.setSelectionRange) {
            try { buscador.setSelectionRange(cursor, cursor); }
            catch (e) { /* foco basta */ }
          }
        } else if (focoOrdenPrevio) {
          const nuevoOrden = cuerpo.querySelector(
            '[data-orden-columna="' +
            CSS.escape(focoOrdenPrevio) + '"]');
          if (nuevoOrden) nuevoOrden.focus({ preventScroll: true });
        } else if (focoTablaPrevio) {
          const envoltura = cuerpo.querySelector(".tabla-envoltura");
          if (envoltura) envoltura.focus({ preventScroll: true });
        }
        if (scrollTablaPrevio) {
          const envoltura = cuerpo.querySelector(".tabla-envoltura");
          if (envoltura) {
            envoltura.scrollTop = scrollTablaPrevio.arriba;
            envoltura.scrollLeft = scrollTablaPrevio.izquierda;
          }
        }
        const textoAnuncio = detalle.total_filas +
          " filas detrás de " + alcance +
          (detalle.medida ? "; " + suma + " de " +
            (detalle.medida_llana || detalle.medida) : "") + ". " +
          textoFiltrosDetalle;
        /* Tras actualizar el anuncio lo compone
           terminarActualizacion con el resumen (un solo anuncio,
           ninguno tapa al otro); en el resto se anuncia aquí. */
        if (!trasActualizar) anunciar(textoAnuncio);
        return { texto: textoAnuncio };
      } catch (error) {
        if (secuencia !== estadoDetalle.secuencia) return null;
        /* Error en llano, sin texto técnico crudo (QA Grupo 3
           F3 punto 12): «Failed to fetch» sin red y el detail
           de un 500 no le dicen nada a nadie. Solo se enseña
           el detalle llano de un rechazo del servidor (4xx,
           redactado para la persona); sin respuesta o con
           fallo del servidor se dice en llano qué comprobar.
           Y reintento dentro del diálogo, sin cerrar y reabrir:
           conserva buscador y orden pedidos. */
        const detalleLlano = error && error.estadoHttp &&
            error.estadoHttp < 500
          ? error.message
          : "la aplicación no ha respondido. Comprueba que sigue " +
            "en marcha en este equipo y vuelve a intentarlo.";
        if (trasActualizar) {
          /* Ni en el error queda la cifra vieja en el título:
             las filas de antes ya no se enseñan como nuevas. */
          alcance = alcanceSinCifra;
          PD.detalleAlcance = alcance;
          $("detalle-cifra-titulo").textContent =
            "Filas detrás de " + alcance;
          textoFiltrosDetalle = declararFiltros();
        }
        cuerpo.innerHTML =
          '<p role="alert">No se ha podido bajar al detalle: ' +
          escapar(detalleLlano) + "</p>" +
          '<p><button type="button" class="boton secundario" ' +
          'data-reintentar-detalle>Volver a intentarlo</button></p>';
        if (!trasActualizar) {
          anunciar("No se ha podido bajar al detalle: " +
            detalleLlano);
        }
        const botonReintento = cuerpo.querySelector(
          "[data-reintentar-detalle]");
        if (botonReintento) {
          botonReintento.addEventListener("click", async () => {
            cuerpo.innerHTML =
              '<p class="suave" role="status">Buscando las filas…</p>';
            await pintar();
            const buscador = cuerpo.querySelector(
              "[data-buscador-dialogo]");
            if (buscador && dialogo.open) {
              buscador.focus({ preventScroll: true });
            }
          });
          botonReintento.focus({ preventScroll: true });
        }
        return { error: detalleLlano };
      }
    };
    $("detalle-cifra-cuerpo").innerHTML =
      '<p class="suave" role="status">Buscando las filas…</p>';
    abrirDialogoDashboard(dialogo);
    if (!dialogo.dataset.focoVueltaEnlazado) {
      dialogo.dataset.focoVueltaEnlazado = "1";
      dialogo.addEventListener("close", () => {
        detalleCifraAbierto = null;
        const destino = PD.detalleOrigenFoco;
        PD.detalleOrigenFoco = null;
        if (destino && document.body.contains(destino)) {
          /* Corrección 6 F8 G4 p.3: retorno exacto y a la vista
             (quedaba en y=933 con viewport 443 hasta el
             siguiente Tab). */
          enfocarVisible(destino);
        }
        /* Cerrar también se anuncia (parcial 8 QA Grupo 6 F3):
           el anuncio se quedaba en el de apertura y el lector
           no sabía que el detalle se había cerrado. Escape,
           «Cerrar» y clic fuera pasan por este mismo cierre. */
        anunciar("Detalle cerrado" +
          (PD.detalleAlcance
            ? ": filas detrás de " + PD.detalleAlcance : "") +
          ". Vuelves a la cifra que lo abrió, con los filtros " +
          "como estaban.");
        PD.detalleAlcance = null;
      });
      /* Clic fuera cierra (QA Grupo 3 F3 punto 5), igual que
         Escape y con la misma vuelta de foco. Solo si la
         pulsación empieza y termina fuera: seleccionar texto
         dentro y soltar fuera no cierra la ventana. */
      const fueraDeDialogo = (evento) => {
        const rect = dialogo.getBoundingClientRect();
        return evento.clientX < rect.left ||
          evento.clientX > rect.right ||
          evento.clientY < rect.top ||
          evento.clientY > rect.bottom;
      };
      let pulsacionFuera = false;
      dialogo.addEventListener("pointerdown", (evento) => {
        pulsacionFuera = fueraDeDialogo(evento);
      });
      dialogo.addEventListener("click", (evento) => {
        if (pulsacionFuera && fueraDeDialogo(evento) && dialogo.open) {
          dialogo.close();
        }
        pulsacionFuera = false;
      });
      /* Foco atrapado con Tab (punto 5): el modal nativo dejaba
         escapar el foco a «Saltar al contenido» en cada ciclo.
         La trampa vive en el documento, no en el diálogo: si
         el foco ya está fuera, el keydown no llega al diálogo.
         Shift+Tab desde el primero va al último y Tab desde
         el último (o desde fuera) vuelve al primero. */
      const enfocablesDialogo = () =>
        [...dialogo.querySelectorAll(
          'a[href], button:not([disabled]), ' +
          'input:not([disabled]), select:not([disabled]), ' +
          'textarea:not([disabled]), ' +
          '[tabindex]:not([tabindex="-1"])')]
          .filter((el) => el.offsetParent !== null);
      dialogo.ownerDocument.addEventListener("keydown", (evento) => {
        if (evento.key !== "Tab" || !dialogo.open) return;
        const enfocables = enfocablesDialogo();
        if (!enfocables.length) return;
        const primero = enfocables[0];
        const ultimo = enfocables[enfocables.length - 1];
        const dentro = enfocables.includes(document.activeElement);
        if (evento.shiftKey &&
            (!dentro || document.activeElement === primero)) {
          evento.preventDefault();
          enfocarVisible(ultimo);
        } else if (!evento.shiftKey &&
            (!dentro || document.activeElement === ultimo)) {
          evento.preventDefault();
          enfocarVisible(primero);
        }
      }, true);
      dialogo.ownerDocument.addEventListener("focusin", (evento) => {
        /* Ningún foco fuera mientras la ventana está abierta:
           si algo lo mueve fuera, vuelve al buscador (o al
           primer enfocable). Al cerrar, dialogo.open ya es
           falso y la vuelta al botón origen no se toca. */
        if (!dialogo.open || dialogo.contains(evento.target)) return;
        const destino = dialogo.querySelector(
          "[data-buscador-dialogo]") || enfocablesDialogo()[0];
        if (destino) destino.focus({ preventScroll: true });
      }, true);
    }
    PD.detalleOrigenFoco = origenFoco;
    PD.detalleAlcance = alcance;
    /* Vía de repintado si «Actualizar ahora» termina con el
       diálogo abierto (P15): mismo contexto, buscador y orden. */
    detalleCifraAbierto = { piezaId,
      repintar: () => pintar({ trasActualizar: true }) };
    await pintar();
    const buscador = $("detalle-cifra-cuerpo").querySelector(
      "[data-buscador-dialogo]");
    if (buscador && dialogo.open &&
        document.activeElement !== buscador) {
      buscador.focus({ preventScroll: true });
    }
  }
  async function repintarDetalleCifraAbierto() {
    /* Solo si sigue abierto y su pieza sigue en el panel que se
       mira: repintar el detalle de otro panel sería cambiar el
       sujeto en silencio. Devuelve {texto} o {error} para el
       anuncio compuesto de terminarActualizacion, o null. */
    const dialogo = $("dialogo-detalle-cifra");
    if (!dialogo || !dialogo.open || !detalleCifraAbierto) {
      return null;
    }
    if (!piezaPorId(detalleCifraAbierto.piezaId)) return null;
    return detalleCifraAbierto.repintar();
  }

  function columnasComparables(filtros) {
    /* Columnas que la ventana Comparar puede ofrecer (G4 F3):
       toda categórica/geográfica/booleana utilizable con
       2-20 valores, no solo la principal compuesta (con
       cliente principal, Sevilla frente a Cádiz no era
       alcanzable). Las trae el perfil del servidor; sin perfil
       (panel viejo) se cae al filtro de categoría de siempre.
       La columna ya aplicada sigue presente aunque los datos
       de hoy ya no la traigan: la ventana no finge otra. */
    const perfil = (arranqueActual() || {}).perfil || {};
    let comparables = Array.isArray(perfil.categorias_comparables)
      ? perfil.categorias_comparables.filter((c) =>
          c && c.columna && Array.isArray(c.valores) &&
          c.valores.length >= 2)
      : [];
    if (!comparables.length) {
      const filtroCategoria = (filtros || []).find((f) =>
        f.opciones && f.opciones.arranque &&
        f.opciones.arranque.rol === "filtro_categoria");
      if (filtroCategoria) {
        comparables = [{
          columna: filtroCategoria.opciones.arranque.columna,
          titulo: filtroCategoria.titulo,
          valores: (filtroCategoria.datos.opciones || [])
            .map((opcion) => String(opcion.valor)),
        }];
      }
    }
    const aplicada = interaccionActual().comparacion || {};
    if (aplicada.modo === "categoria" && aplicada.columna &&
        !comparables.some((c) => c.columna === aplicada.columna)) {
      comparables = [...comparables, {
        columna: aplicada.columna,
        titulo: String(aplicada.columna).replaceAll("_", " "),
        valores: [...new Set(
          [aplicada.elegida, aplicada.valor]
            .filter((v) => v !== undefined && v !== null)
            .map(String))],
      }];
    }
    return comparables;
  }
  function elegidasDeColumna(filtros, columna) {
    /* Lado de la cifra que ya viene elegido por filtro o cruce
       de esa columna, espejo del servidor: un cruce «Otros»
       que excluye no elige lado. */
    const filtroCategoria = (filtros || []).find((f) =>
      f.opciones && f.opciones.arranque &&
      f.opciones.arranque.rol === "filtro_categoria" &&
      f.opciones.arranque.columna === columna);
    if (filtroCategoria &&
        Array.isArray(filtroCategoria.datos.seleccion) &&
        filtroCategoria.datos.seleccion.length) {
      return filtroCategoria.datos.seleccion.map(String);
    }
    const cruce = interaccionActual().cruce;
    if (cruce && cruce.columna === columna && !cruce.excluir) {
      return (cruce.valores || [cruce.valor]).map(String);
    }
    return [];
  }
  function ladoComparacionAplicada(comparacion, filtros) {
    /* De quién es la cifra con la comparación ya aplicada:
       elegida guardada en la ventana, resto elegido a propósito
       ("") o, sin guardar, las propias de filtro/cruce de esa
       columna (chip Sevilla: la cifra es de Sevilla aunque la
       elegida no se guarde). Una sola derivación para el
       resumen de barra y el aviso de reentrada: decir «resto»
       en el aviso mientras resumen y cifra dicen Sevilla era
       el parcial de vecino de la re-QA 0.11.124 (punto 14). */
    if (comparacion.elegida) return String(comparacion.elegida);
    if (comparacion.elegida === "") return "resto";
    const propias = elegidasDeColumna(filtros, comparacion.columna)
      .filter((v) => v !== String(comparacion.valor));
    return propias.length ? propias.join(", ") : "resto";
  }
  function textoComparacionCategoria(filtros, columna, valorComp,
      elegidaPendiente) {
    /* Semántica en llano, la misma que calcula el productor:
       elegida de la ventana (Sevilla) frente a otra (Cádiz);
       sin elegida en la ventana, elegidas de filtro/cruce; sin
       ninguna, resto frente a esa categoría. Nunca el total
       que la incluye frente a ella. elegidaPendiente: undefined
       = lo que venga de filtro/cruce, "" = resto elegido,
       texto = elegida elegida. */
    if (!columna || valorComp === undefined || valorComp === null) {
      return "";
    }
    if (elegidaPendiente !== undefined && elegidaPendiente !== "") {
      return String(elegidaPendiente) === String(valorComp)
        ? "La categoría elegida ya es «" + valorComp +
          "»: elige otra para comparar."
        : elegidaPendiente + " frente a " + valorComp + ".";
    }
    if (elegidaPendiente === "") {
      return "Resto frente a " + valorComp + ".";
    }
    const elegidas = elegidasDeColumna(filtros, columna);
    const propias = elegidas.filter((v) => v !== String(valorComp));
    if (elegidas.length && !propias.length) {
      return "La categoría elegida ya es «" + valorComp +
        "»: elige otra para comparar.";
    }
    if (propias.length) {
      return propias.join(", ") + " frente a " + valorComp + ".";
    }
    return "Resto frente a " + valorComp + ".";
  }
  function textoComparacionObjetivo() {
    /* Alcance declarado (QA entera F2-3): el objetivo compara
       el indicador de la medida principal; el resto sigue
       frente al periodo anterior, no se queda sin decir. */
    const principal = piezas().find((pieza) =>
      pieza.tipo === "indicador" && pieza.opciones &&
      pieza.opciones.arranque &&
      pieza.opciones.arranque.rol === "indicador_medida");
    return principal
      ? "Solo «" + principal.titulo + "»."
      : "Sin indicador de medida principal al que aplicar el objetivo.";
  }
  function htmlCruceYComparar(filtros) {
    /* Cruce puesto al pulsar y comparación en un gesto (Bloque 5):
       periodo contra periodo, tienda contra tienda o real contra
       objetivo, sin informe nuevo. */
    const interaccion = interaccionActual();
    let html = "";
    if (interaccion.cruce) {
      /* E1A (decisión de Angel 2026-12-17): chip ámbar en la
         barra de filtros, «Filtro activo: … ×», quitar en un
         gesto. No solo color: el texto lo dice (WCAG 1.4.1). */
      const columnaLlana = String(interaccion.cruce.columna)
        .replaceAll("_", " ");
      const valorCruce = String(interaccion.cruce.etiqueta ||
        interaccion.cruce.valor);
      html += '<span class="chip-cruce">Filtro activo: ' +
        escapar(columnaLlana) + " = <strong>" +
        escapar(valorCruce) + "</strong> " +
        '<button type="button" class="chip-cruce-quitar" ' +
        'data-quitar-cruce aria-label="Quitar filtro activo: ' +
        escapar(columnaLlana) + " = " + escapar(valorCruce) +
        '" title="Quitar este filtro">×</button></span>';
    }
    const hayArranque = piezas().some((pieza) =>
      pieza.opciones && pieza.opciones.arranque &&
      pieza.opciones.arranque.rol);
    if (!hayArranque) return html;
    /* Modo elegido sin aplicar vive solo en pantalla: guardarlo
       en la definición sin cifra/columna envenenaba el autosave
       y cada guardado fallaba (QA entera T4). */
    const comparacion = PD.compararModoPendiente
      ? { modo: PD.compararModoPendiente,
          objetivo: PD.compararErrorObjetivo
            ? PD.objetivoSinAplicar
            : PD.objetivoSinAplicar !== undefined &&
              PD.objetivoSinAplicar !== ""
              ? PD.objetivoSinAplicar
              : (interaccion.comparacion || {}).objetivo,
          columna: PD.columnaSinAplicar ??
            (interaccion.comparacion || {}).columna,
          valor: PD.categoriaSinAplicar ??
            (interaccion.comparacion || {}).valor,
          elegida: PD.elegidaSinAplicar !== undefined
            ? PD.elegidaSinAplicar
            : (interaccion.comparacion || {}).elegida }
      : interaccion.comparacion || { modo: "periodo" };
    const filtroCategoria = filtros.find((f) =>
      f.opciones && f.opciones.arranque &&
      f.opciones.arranque.rol === "filtro_categoria");
    /* Otra categoría elige columna y valor, no solo la
       principal compuesta (G4 F3): provincia/canal/cliente… */
    const comparables = columnasComparables(filtros);
    const columnaComparable = comparables.find((c) =>
      c.columna === comparacion.columna) ||
      comparables.find((c) => filtroCategoria &&
        c.columna === filtroCategoria.opciones.arranque.columna) ||
      comparables[0] || null;
    const valoresComparables = columnaComparable
      ? columnaComparable.valores.map(String) : [];
    const valorComparable = valoresComparables.includes(
        String(comparacion.valor))
      ? String(comparacion.valor)
      : valoresComparables[0];
    /* Cifra de: elegida pendiente o aplicada; si nadie la ha
       tocado y filtro/cruce ya elige una sola, esa; si no, el
       resto. Con varias elegidas de filtro, el select enseña
       resto pero la nota dice las elegidas y aplicar sin
       tocar cifra conserva la regla del filtro. */
    const elegidasVentana = columnaComparable
      ? elegidasDeColumna(filtros, columnaComparable.columna)
        .filter((v) => v !== valorComparable)
      : [];
    const elegidaAplicada = (interaccion.comparacion || {}).elegida;
    const elegidaNota = PD.elegidaSinAplicar !== undefined
      ? PD.elegidaSinAplicar
      : elegidaAplicada !== undefined && elegidaAplicada !== null &&
          (interaccion.comparacion || {}).columna ===
            (columnaComparable || {}).columna
        ? String(elegidaAplicada)
        : undefined;
    const elegidaVentana = elegidaNota !== undefined &&
        valoresComparables.includes(String(elegidaNota))
      ? String(elegidaNota)
      : elegidaNota === "" ? ""
        : elegidasVentana.length === 1 ? elegidasVentana[0] : "";
    /* Sin columna temporal no hay periodo anterior que ofrecer
       (D4 re-QA 0.11.106): comparar sigue siendo objetivo u
       otra categoría, y un modo guardado «periodo» se lee como
       la primera comparación posible sin aplicar nada solo. */
    const perfilComparar = (arranqueActual() || {}).perfil || {};
    const hayTemporalComparar = Boolean(perfilComparar.temporal) ||
      filtros.some((f) => f.opciones && f.opciones.arranque &&
        f.opciones.arranque.rol === "filtro_periodo");
    if (!hayTemporalComparar && comparacion.modo === "periodo") {
      comparacion.modo = comparables.length ? "categoria" : "objetivo";
    }
    const modosComparar = hayTemporalComparar
      ? [["periodo", "periodo anterior"],
         ["objetivo", "un objetivo"],
         ["categoria", "otra categoría"]]
      : [["objetivo", "un objetivo"],
         ["categoria", "otra categoría"]];
    /* Opción C (Angel 2026-12-17): la barra guarda el resumen
       veraz en una fila y el detalle editable vive en ventana
       flotante opaca. Con chip + objetivo/categoría la barra ya
       no envuelve a dos filas ni baja el lienzo (puntos 7 y 15).
       El resumen dice lo aplicado; lo pendiente de la ventana no
       lo cambia hasta Aplicar. */
    const aplicada = interaccion.comparacion || { modo: "periodo" };
    const principalComparar = piezas().find((pieza) =>
      pieza.tipo === "indicador" && pieza.opciones &&
      pieza.opciones.arranque &&
      pieza.opciones.arranque.rol === "indicador_medida");
    const esMoneda = principalComparar && principalComparar.datos &&
      principalComparar.datos.formato === "moneda";
    /* Resumen veraz de otra categoría: de quién es la cifra
       (elegida o resto) frente a quién, no solo el frente a. */
    const ladoAplicado = aplicada.modo === "categoria"
      ? ladoComparacionAplicada(aplicada, filtros)
      : "";
    const resumenComparar = aplicada.modo === "objetivo"
      ? "Comparar: objetivo " +
        formatoNumeroEspanol(aplicada.objetivo) + (esMoneda ? " €" : "")
      : aplicada.modo === "categoria"
        ? "Comparar: " + ladoAplicado + " frente a " +
          String(aplicada.valor ?? "")
        : "Comparar: periodo anterior";
    const notaComparar = comparacion.modo === "categoria"
      ? columnaComparable
        ? textoComparacionCategoria(
            filtros, columnaComparable.columna, valorComparable,
            elegidaNota)
        : "No hay una categoría con la que comparar en este panel."
      : comparacion.modo === "objetivo"
        ? textoComparacionObjetivo() +
          " Se compara con el objetivo; el resto sigue frente " +
          "al periodo anterior."
        : "Frente al periodo anterior.";
    html += '<span class="comparar-dashboard">' +
      '<button type="button" class="boton secundario comparar-resumen" ' +
      'data-comparar-resumen aria-haspopup="dialog" aria-expanded="' +
      (PD.compararAbierta ? "true" : "false") + '">' +
      escapar(resumenComparar) +
      ' <span aria-hidden="true">▾</span></button>' +
      '<span class="comparar-ventana" role="dialog" ' +
      'aria-label="Comparar" data-comparar-ventana' +
      (PD.compararAbierta ? "" : " hidden") + ">" +
      '<strong class="comparar-ventana-titulo">Comparar</strong>' +
      '<span class="suave">La barra guarda el resumen; aquí se ' +
      "edita el detalle.</span>" +
      '<label>Comparar contra ' +
      '<select data-comparar-modo aria-label="Comparar contra">' +
      modosComparar.map(([valor, etiqueta]) =>
        '<option value="' + valor + '"' +
        (comparacion.modo === valor ? " selected" : "") + ">" +
        etiqueta + "</option>").join("") + "</select></label>" +
      (comparacion.modo === "objetivo"
        ? '<label>Objetivo' + (esMoneda ? " (€)" : "") +
          ' <input type="text" inputmode="decimal" ' +
          'data-comparar-objetivo aria-label="Objetivo de comparación" value="' +
          escapar(String(comparacion.objetivo ?? "")) + '"' +
          (PD.compararErrorObjetivo
            ? ' aria-invalid="true" ' +
              'aria-describedby="error-comparar-objetivo"'
            : "") + '></label>' +
          /* Objetivo inválido en llano dentro de la ventana
             (corrección 3 G1 F3, parcial 15): antes solo borde
             marcado y anuncio para lector de pantalla. */
          (PD.compararErrorObjetivo
            ? '<span class="comparar-error" role="alert" ' +
              'id="error-comparar-objetivo">' +
              escapar(PD.compararErrorObjetivo) + "</span>"
            : "")
        : "") +
      (comparacion.modo === "categoria" && columnaComparable
        ? '<label>Columna ' +
          '<select data-comparar-columna aria-label="Columna de la categoría con la que comparar">' +
          comparables.map((comparable) =>
            '<option value="' + escapar(comparable.columna) + '"' +
            (comparable.columna === columnaComparable.columna
              ? " selected" : "") + ">" +
            escapar(comparable.titulo) + "</option>").join("") +
          "</select></label>" +
          '<label>Cifra de ' +
          '<select data-comparar-elegida aria-label="Cifra de qué categoría">' +
          '<option value=""' +
          (elegidaVentana === "" ? " selected" : "") +
          ">El resto</option>" +
          valoresComparables.map((valor) =>
            '<option value="' + escapar(valor) + '"' +
            (elegidaVentana === valor ? " selected" : "") + ">" +
            escapar(valor) + "</option>").join("") +
          "</select></label>" +
          '<label>Frente a ' +
          '<select data-comparar-categoria aria-label="Categoría con la que comparar">' +
          valoresComparables.map((valor) =>
            '<option value="' + escapar(valor) + '"' +
            (valorComparable === valor ? " selected" : "") + ">" +
            escapar(valor) + "</option>").join("") +
          "</select></label>"
        : "") +
      '<span class="suave comparar-ayuda">' +
      escapar(notaComparar) + "</span>" +
      '<span class="comparar-ventana-botones">' +
      '<button type="button" class="boton secundario" ' +
      'data-comparar-cancelar>Cancelar</button>' +
      '<button type="button" class="boton" ' +
      'data-comparar-aplicar aria-label="Aplicar comparación">' +
      "Aplicar</button></span></span></span>";
    return html;
  }

  function parseNumeroEspanol(texto) {
    /* «1.234,56», «100,5», «100.5» y «1.234» (miles) valen; el
       input type=number perdía la coma española en silencio
       (QA 0.11.67, F2-3). Vacío = sin lado; basura = NaN. */
    const limpio = String(texto ?? "").trim().replace(/\s/g, "")
      .replace(/€$/, "");
    if (!limpio) return null;
    let normalizado;
    if (/^-?\d{1,3}(\.\d{3})+(,\d+)?$/.test(limpio)) {
      normalizado = limpio.replaceAll(".", "").replace(",", ".");
    } else if (/^-?\d+,\d+$/.test(limpio)) {
      normalizado = limpio.replace(",", ".");
    } else if (/^-?\d+(\.\d+)?$/.test(limpio)) {
      normalizado = limpio;
    } else {
      return NaN;
    }
    const numero = Number(normalizado);
    return Number.isFinite(numero) ? numero : NaN;
  }
  function formatoNumeroEspanol(valor) {
    if (valor === null || valor === undefined || valor === "") return "";
    return Number(valor).toLocaleString("es-ES", {
      minimumFractionDigits: 0, maximumFractionDigits: 2,
      useGrouping: "always" });
  }
  function filtrosPuestos() {
    /* Lo que sigue puesto al volver (T4): categoría, rango, cruce,
       comparación y periodo concreto. «Último»/«Todo» son el
       arranque, no un filtro heredado. */
    const puestos = [];
    for (const filtro of definicion().filtros || []) {
      const datos = filtro.datos || {};
      if (datos.tipo_filtro === "categoria" &&
          Array.isArray(datos.seleccion) && datos.seleccion.length) {
        puestos.push(filtro.titulo.toLowerCase() + " = " +
          datos.seleccion.join(", "));
      } else if (datos.tipo_filtro === "rango" && datos.seleccion &&
          (datos.seleccion.desde !== null && datos.seleccion.desde !== undefined ||
           datos.seleccion.hasta !== null && datos.seleccion.hasta !== undefined)) {
        puestos.push(filtro.titulo.toLowerCase() + " " +
          (datos.seleccion.desde !== null && datos.seleccion.desde !== undefined
            ? "desde " + formatoNumeroEspanol(datos.seleccion.desde) : "") +
          (datos.seleccion.hasta !== null && datos.seleccion.hasta !== undefined
            ? " hasta " + formatoNumeroEspanol(datos.seleccion.hasta) : ""));
      } else if (datos.tipo_filtro === "periodo" && datos.seleccion &&
          String(datos.seleccion) !==
            String(datos.seleccion_inicial || "ultimo")) {
        const opcion = (datos.opciones || []).find((o) =>
          String(o.valor) === String(datos.seleccion));
        puestos.push("periodo " + (opcion ? opcion.etiqueta : datos.seleccion));
      }
    }
    const interaccion = interaccionActual();
    if (interaccion.cruce) {
      puestos.push(String(interaccion.cruce.columna).replaceAll("_", " ") +
        " = " + (interaccion.cruce.etiqueta || interaccion.cruce.valor));
    }
    for (const estadoDetalle of PD.detalleEstado.values()) {
      if (estadoDetalle.buscado) {
        puestos.push("buscador del detalle «" + estadoDetalle.buscado + "»");
      }
      if (estadoDetalle.orden) {
        puestos.push("detalle ordenado por " +
          nombreOrdenLlano(estadoDetalle.orden.columna));
      }
    }
    const comparacion = interaccion.comparacion || {};
    if (comparacion.modo === "objetivo" &&
        comparacion.objetivo !== null && comparacion.objetivo !== undefined) {
      puestos.push("objetivo " + formatoNumeroEspanol(comparacion.objetivo));
    } else if (comparacion.modo === "categoria" && comparacion.valor) {
      puestos.push("comparar " +
        ladoComparacionAplicada(
          comparacion, definicion().filtros || []) +
        " frente a " + comparacion.valor +
        (comparacion.columna
          ? " (" + String(comparacion.columna)
              .replaceAll("_", " ") + ")"
          : ""));
    }
    return puestos;
  }
  function pintarFiltros() {
    const barra = $("dashboard-filtros");
    if (!barra) return;
    const focoCapturado = capturarFoco(barra);
    const focoPrevio = barra.contains(document.activeElement)
      ? document.activeElement : null;
    const claveFoco = focoPrevio
      ? (focoPrevio.dataset.compararObjetivo !== undefined ? "objetivo"
        : focoPrevio.dataset.filtroPanel ? "periodo"
        : focoPrevio.dataset.compararModo !== undefined ? "modo" : null)
      : null;
    const valorFoco = focoPrevio ? focoPrevio.value : null;
    const filtros = definicion().filtros || [];
    /* Nombres duplicados con contexto (corrección 1 G4 p.5): dos
       «Periodo» se distinguen por su columna/rol en el nombre
       accesible, sin cambiar el texto visible. */
    const titulosFiltro = filtros.map((f) => f.titulo);
    const nombreFiltro = (filtro) => {
      if (titulosFiltro.filter((t) => t === filtro.titulo).length < 2) {
        return filtro.titulo;
      }
      const recetaF = (filtro.opciones && filtro.opciones.arranque) || {};
      const contexto = recetaF.columna
        ? nombreLegible(recetaF.columna)
        : recetaF.rol === "filtro_periodo" ? "del panel"
        : "añadido por ti";
      return filtro.titulo + " (" + contexto + ")";
    };
    barra.hidden = !filtros.length && !interaccionActual().cruce;
    barra.classList.toggle("con-chip",
      Boolean(interaccionActual().cruce));
    const quitar = (filtro) => PD.editando
      ? '<button type="button" class="boton secundario" data-quitar-filtro="' +
        escapar(filtro.id) + '" aria-label="Quitar el filtro «' +
        escapar(nombreFiltro(filtro)) + '»">Quitar filtro</button>' : "";
    const puestos = filtrosPuestos();
    const clavePuestos = (PD.panel ? PD.panel.id : "") + "|" + puestos.join("|");
    if (PD.avisoFiltrosSuprimir) {
      PD.avisoFiltrosVisto = clavePuestos;
      PD.avisoFiltrosSuprimir = false;
    }
    const mostrarAvisoPuestos = puestos.length &&
      PD.avisoFiltrosVisto !== clavePuestos;
    /* Barra de altura estable (QA entera F3 0.11.111, G1/G4):
       con chip, aviso o comparar con campo extra la barra se
       compacta para seguir en una fila; el aviso flota fuera
       del flujo (CSS) y no empuja el lienzo al recargar. */
    const modoCompararEfectivo = PD.compararModoPendiente ||
      (interaccionActual().comparacion || {}).modo || "periodo";
    barra.classList.toggle("con-aviso", Boolean(mostrarAvisoPuestos));
    barra.classList.toggle("con-comparar-extra",
      modoCompararEfectivo === "objetivo" ||
      modoCompararEfectivo === "categoria");
    if (mostrarAvisoPuestos && PD.avisoFiltrosAnunciado !== clavePuestos) {
      PD.avisoFiltrosAnunciado = clavePuestos;
      anunciar("Sigues con los filtros de la vez anterior: " +
        puestos.join("; ") + ". Puedes quitarlos en la barra de filtros.");
    }
    const avisoPuestosHtml = mostrarAvisoPuestos
      ? '<span class="aviso-filtros-persistidos">' +
        /* Texto en su propio span flexible: como texto suelto
           en el flex, una banda larga envolvía «Entendido» a
           una segunda fila de botones y robaba ~28 px al
           lienzo hasta recortar el % pagado (F2-4/Extra QA
           entera 0.11.100). Ahora el texto envuelve dentro de
           su hueco y los botones no bajan de fila. */
        '<span class="aviso-filtros-texto">' +
        "De la vez anterior (guardado automático): " +
        escapar(puestos.join("; ")) + "</span>" +
        ' <button type="button" class="boton secundario" ' +
        'data-quitar-filtros>Quitar filtros</button>' +
        ' <button type="button" class="boton secundario" ' +
        'data-entendido-filtros>Entendido</button></span>'
      : "";
    /* La banda de persistencia va tras los filtros, en su propia
       fila a todo ancho: delante envolvía a dos filas con sus
       botones y robaba alto al lienzo hasta cortar la nota del
       indicador (F2-4/Extra re-QA entera 0.11.99). Sigue visible
       con Quitar/Entendido y se anuncia igual (role=status). */
    barra.innerHTML = "<strong>Filtros</strong>" +
      filtros.map((filtro) => {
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
        if (datos.constante || limites.minimo === limites.maximo) {
          /* Constante presente y explicado (F2-15), no desaparece. */
          return '<span class="filtro-rango filtro-constante"><strong>' +
            escapar(filtro.titulo) + "</strong> siempre " +
            escapar(Number(limites.minimo).toLocaleString("es-ES")) +
            ": sin rango que filtrar</span>" + quitar(filtro);
        }
        const sel = datos.seleccion || {};
        const sinAplicar = PD.rangoSinAplicar.get(filtro.id) || {};
        const valorDesde = sinAplicar.desde !== undefined
          ? sinAplicar.desde : formatoNumeroEspanol(sel.desde);
        const valorHasta = sinAplicar.hasta !== undefined
          ? sinAplicar.hasta : formatoNumeroEspanol(sel.hasta);
        const errorRango = sinAplicar.error || "";
        const idError = "error-rango-" + filtro.id;
        return '<span class="filtro-rango" role="group" aria-label="Filtro por ' +
          escapar(filtro.titulo) + '" title="En los datos, ' +
          escapar(filtro.titulo.toLowerCase()) + " va de " +
          escapar(formatoNumeroEspanol(limites.minimo)) + " a " +
          escapar(formatoNumeroEspanol(limites.maximo)) +
          '. Puedes poner un solo lado."><strong>' +
          escapar(filtro.titulo) + "</strong>" +
          ' <label><span class="solo-lector">' + escapar(filtro.titulo) +
          ' </span>desde <input type="text" inputmode="decimal" ' +
          'data-filtro-rango-desde="' + escapar(filtro.id) +
          '" aria-label="' + escapar(nombreFiltro(filtro)) + ' desde" value="' +
          escapar(valorDesde) + '"' +
          (errorRango ? ' aria-invalid="true" aria-describedby="' +
            escapar(idError) + '"' : "") + '></label>' +
          ' <label><span class="solo-lector">' + escapar(filtro.titulo) +
          ' </span>hasta <input type="text" inputmode="decimal" ' +
          'data-filtro-rango-hasta="' + escapar(filtro.id) +
          '" aria-label="' + escapar(nombreFiltro(filtro)) + ' hasta" value="' +
          escapar(valorHasta) + '"' +
          (errorRango ? ' aria-invalid="true" aria-describedby="' +
            escapar(idError) + '"' : "") + '></label>' +
          (datos.seleccion || valorDesde || valorHasta
            ? ' <button type="button" class="boton secundario" ' +
              'data-filtro-limpiar="' + escapar(filtro.id) +
              '">Sin filtrar</button>' : "") +
          (errorRango
            ? ' <span class="filtro-rango-error" role="alert" tabindex="-1" id="' +
              escapar(idError) + '">' + escapar(errorRango) + "</span>"
            : "") + "</span>" + quitar(filtro);
      }
      if (datos.tipo_filtro === "categoria") {
        const elegidas = Array.isArray(datos.seleccion)
          ? datos.seleccion.map(String) : [];
        /* Categorías en desplegable flotante: 20 nombres largos no
           empujan Comparar fuera ni crean scroll horizontal (D1). */
        const resumenCategoria = elegidas.length
          ? elegidas.length + (elegidas.length === 1 ? " elegida" : " elegidas")
          : "todas";
        const abierto = PD.filtrosAbiertos.has(filtro.id);
        const idPanel = "panel-categoria-" + filtro.id;
        /* Botón con aria-expanded, no <details>: abre con ratón,
           Enter y Espacio de verdad y no se cierra al recalcular
           tras marcar una categoría (QA 0.11.67, F2-3). */
        return '<span class="filtro-categoria">' +
          '<button type="button" class="filtro-categoria-boton" ' +
          'data-filtro-categoria-boton="' + escapar(filtro.id) +
          '" aria-label="' + escapar(nombreFiltro(filtro)) + ": " +
          escapar(resumenCategoria) +
          '" aria-expanded="' + (abierto ? "true" : "false") +
          '" aria-haspopup="true" aria-controls="' + escapar(idPanel) + '">' +
          escapar(filtro.titulo) + ": " + resumenCategoria +
          ' <span aria-hidden="true">▾</span></button>' +
          '<span class="filtro-categoria-panel" id="' + escapar(idPanel) +
          '" role="group" aria-label="' + escapar(filtro.titulo) + '"' +
          (abierto ? "" : " hidden") + ">" +
          (datos.opciones || []).map((opcion) =>
            '<label><input type="checkbox" data-filtro-categoria="' +
            escapar(filtro.id) + '" value="' + escapar(String(opcion.valor)) +
            '"' + (elegidas.includes(String(opcion.valor)) ? " checked" : "") +
            "> <span>" + escapar(opcion.etiqueta) + "</span></label>").join("") +
          "</span></span>" + quitar(filtro);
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
        ' <select data-filtro-panel="' + escapar(filtro.id) +
        '" aria-label="' + escapar(nombreFiltro(filtro)) + '"' +
        (esCaducada ? ' class="filtro-caducado"' : "") +
        (avisoFiltro ? ' title="' + escapar(avisoFiltro) + '"' : "") + ">" +
        (hayTodo ? "" : '<option value="">Sin filtrar</option>') +
        opciones + "</select></label>" +
        quitar(filtro);
    }).join("") + htmlCruceYComparar(filtros) + avisoPuestosHtml;
    barra.querySelectorAll("[data-filtro-panel]").forEach((selector) =>
      selector.addEventListener("change", () => {
        const filtroActual = definicion().filtros.find(
          (f) => f.id === selector.dataset.filtroPanel);
        const afectadas = afectadasFiltro(filtroActual);
        aplicarInteraccion((def) => {
          const filtro = def.filtros.find((f) => f.id === selector.dataset.filtroPanel);
          if (filtro) filtro.datos.seleccion = selector.value || null;
        }, afectadas, "Cambiar periodo");
      }));
    barra.querySelectorAll("[data-filtro-categoria-boton]").forEach((boton) => {
      const alternar = () => {
        const id = boton.dataset.filtroCategoriaBoton;
        if (PD.filtrosAbiertos.has(id)) PD.filtrosAbiertos.delete(id);
        else {
          /* Una sola capa desplegable (D1 QA ciega 0.11.105). */
          cerrarMenus();
          PD.filtrosAbiertos.add(id);
        }
        pintarFiltros();
        /* Panel acotado a la ventana también a 1024 (D10). */
        const panelAbierto = barra.querySelector(
          ".filtro-categoria-panel:not([hidden])");
        if (panelAbierto) {
          const caja = panelAbierto.getBoundingClientRect();
          const desborde = caja.right - (window.innerWidth - 8);
          if (desborde > 0) {
            panelAbierto.style.left =
              Math.max(8 - caja.left, -desborde) + "px";
          }
        }
        const nuevo = barra.querySelector(
          '[data-filtro-categoria-boton="' + CSS.escape(id) + '"]');
        if (nuevo) nuevo.focus({ preventScroll: true });
      };
      boton.addEventListener("click", (evento) => {
        /* El clic de teclado (detail 0) ya lo alterna keydown:
           sin esto Enter abría y cerraba en el mismo gesto. */
        if (evento.detail === 0) return;
        alternar();
      });
      boton.addEventListener("keydown", (evento) => {
        if (evento.key === "Enter" || evento.key === " ") {
          evento.preventDefault();
          alternar();
        } else if (evento.key === "Escape" &&
            PD.filtrosAbiertos.has(boton.dataset.filtroCategoriaBoton)) {
          evento.preventDefault();
          alternar();
        }
      });
    });
    if (!barra.dataset.cierreCategoriaEnlazado) {
      barra.dataset.cierreCategoriaEnlazado = "1";
      document.addEventListener("click", (evento) => {
        if (!PD.filtrosAbiertos.size) return;
        if (evento.target.closest(".filtro-categoria")) return;
        PD.filtrosAbiertos.clear();
        if (barra.isConnected) pintarFiltros();
      });
      barra.addEventListener("keydown", (evento) => {
        if (evento.key !== "Escape" || !PD.filtrosAbiertos.size) return;
        if (!evento.target.closest || !evento.target.closest(".filtro-categoria")) return;
        const id = [...PD.filtrosAbiertos][0];
        PD.filtrosAbiertos.clear();
        if (barra.isConnected) {
          pintarFiltros();
          const boton = barra.querySelector(
            '[data-filtro-categoria-boton="' + CSS.escape(id) + '"]');
          if (boton) boton.focus({ preventScroll: true });
        }
      });
    }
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
        const filtroCat = definicion().filtros.find(
          (f) => f.id === casilla.dataset.filtroCategoria);
        aplicarInteraccion((def) => {
          const filtro = def.filtros.find(
            (f) => f.id === casilla.dataset.filtroCategoria);
          if (filtro) filtro.datos.seleccion = marcadas.length ? marcadas : null;
        }, afectadasFiltro(filtroCat),
        marcadas.length
          ? "Solo " + (filtroCat ? filtroCat.titulo : "") + ": " +
            marcadas.join(", ")
          : "Todas las categorías");
      }));
    /* Destino del clic al salir del rango (QA 0.11.95): el
       pointerdown llega antes que el «change» que repinta la
       barra y destruye el control pulsado («hasta»); sin
       recordar el destino, el primer clic se perdía y el foco
       caía en BODY. Se guarda su selector y guardarRango enfoca
       el equivalente ya repintado, también si el rango es
       inválido: el error se anuncia y se marca, pero no atrapa
       a la persona en «desde» cuando va a «hasta» a corregirlo. */
    const selectorDestinoBarra = (nodo) => {
      if (!nodo || !nodo.dataset) return null;
      const datos = nodo.dataset;
      const pares = [
        ["filtroRangoDesde", "data-filtro-rango-desde"],
        ["filtroRangoHasta", "data-filtro-rango-hasta"],
        ["filtroPanel", "data-filtro-panel"],
        ["filtroCategoriaBoton", "data-filtro-categoria-boton"],
        ["filtroLimpiar", "data-filtro-limpiar"],
        ["quitarFiltro", "data-quitar-filtro"],
      ];
      for (const [clave, atributo] of pares) {
        if (datos[clave]) {
          return "[" + atributo + "=\"" + CSS.escape(datos[clave]) + "\"]";
        }
      }
      if (datos.filtroCategoria) {
        /* Casillas del panel: el id del filtro no basta, comparten
           dataset; el value distingue cada categoría. */
        return '[data-filtro-categoria="' +
          CSS.escape(datos.filtroCategoria) + '"][value="' +
          CSS.escape(nodo.value) + '"]';
      }
      /* Inventario entero de la barra (corrección 5 G1 F3, punto
         8): faltaban el resumen de comparar —siguiente tras
         «hasta» con el rango vacío, sin «Sin filtrar» en el DOM—,
         su cancelar y los botones del aviso. Sin selector, el
         Tab con preventDefault no enfocaba a nadie y el foco
         quedaba atrapado en «hasta» para siempre; con valor
         tecleado aplicaba y se quedaba, y solo el segundo Tab
         (ya con «Sin filtrar» repintado) avanzaba. */
      if (datos.compararResumen !== undefined) {
        return "[data-comparar-resumen]";
      }
      if (datos.compararModo !== undefined) return "[data-comparar-modo]";
      if (datos.compararObjetivo !== undefined) {
        return "[data-comparar-objetivo]";
      }
      if (datos.compararColumna !== undefined) {
        return "[data-comparar-columna]";
      }
      if (datos.compararElegida !== undefined) {
        return "[data-comparar-elegida]";
      }
      if (datos.compararCategoria !== undefined) {
        return "[data-comparar-categoria]";
      }
      if (datos.compararCancelar !== undefined) {
        return "[data-comparar-cancelar]";
      }
      if (datos.compararAplicar !== undefined) {
        return "[data-comparar-aplicar]";
      }
      if (datos.quitarFiltros !== undefined) {
        return "[data-quitar-filtros]";
      }
      if (datos.entendidoFiltros !== undefined) {
        return "[data-entendido-filtros]";
      }
      if (datos.quitarCruce !== undefined) return "[data-quitar-cruce]";
      return nodo.id ? "#" + CSS.escape(nodo.id) : null;
    };
    if (!barra.dataset.destinoRangoEnlazado) {
      barra.dataset.destinoRangoEnlazado = "1";
      barra.addEventListener("pointerdown", (evento) => {
        let nodo = evento.target.closest(
          "button,input,select,[tabindex]");
        if (!nodo) {
          const etiqueta = evento.target.closest("label");
          nodo = etiqueta
            ? etiqueta.querySelector("input,select,button") : null;
        }
        const selector = selectorDestinoBarra(nodo);
        PD.rangoDestinoFoco = selector
          ? { selector, cuando: Date.now() } : null;
      }, true);
    }
    const enfocarDestinoRango = (selector) => {
      if (!selector) return false;
      const destino = barra.querySelector(selector);
      if (!destino) return false;
      destino.focus({ preventScroll: true });
      return document.activeElement === destino;
    };
    const guardarRango = (idFiltro, destinoFoco, origen, enfocarOrigen) => {
      const desde = barra.querySelector(
        '[data-filtro-rango-desde="' + CSS.escape(idFiltro) + '"]');
      const hasta = barra.querySelector(
        '[data-filtro-rango-hasta="' + CSS.escape(idFiltro) + '"]');
      if (!desde || !hasta) return false;
      const filtroRango = definicion().filtros.find((f) => f.id === idFiltro);
      const titulo = filtroRango ? filtroRango.titulo : "El rango";
      const valorDesde = parseNumeroEspanol(desde.value);
      const valorHasta = parseNumeroEspanol(hasta.value);
      const campoOrigen = () => barra.querySelector(
        origen === "hasta"
          ? '[data-filtro-rango-hasta="' + CSS.escape(idFiltro) + '"]'
          : '[data-filtro-rango-desde="' + CSS.escape(idFiltro) + '"]');
      const enfocar = () => {
        /* Destino elegido manda; sin destino, el campo desde el que
           se confirmó (Enter/Tab). Nunca salta al otro campo ni a
           BODY (QA G1 F3 punto 8: de «hasta» saltaba a «desde»). */
        if (enfocarDestinoRango(destinoFoco)) return;
        if (enfocarOrigen) {
          const destino = campoOrigen();
          if (destino) destino.focus({ preventScroll: true });
        }
      };
      const textoSiguePuesto = () => {
        const sel = filtroRango && filtroRango.datos
          ? filtroRango.datos.seleccion : null;
        if (!sel || (sel.desde === null || sel.desde === undefined) &&
            (sel.hasta === null || sel.hasta === undefined)) {
          return "Sigue sin filtrar por " + titulo.toLowerCase() +
            ": las cifras que ves son las de antes de este intento.";
        }
        return "Sigue puesto el filtro anterior: " +
          titulo.toLowerCase() +
          (sel.desde !== null && sel.desde !== undefined
            ? " desde " + formatoNumeroEspanol(sel.desde) : "") +
          (sel.hasta !== null && sel.hasta !== undefined
            ? " hasta " + formatoNumeroEspanol(sel.hasta) : "") +
          "; las cifras que ves son con ese filtro.";
      };
      /* Corrección 1 G4 p.13/14: el error se compone una vez y
         vive en una sola región (role=alert asociado a ambos
         campos); «abc» ya se ve al pasar al otro campo, sin
         esperar a salir del grupo ni cambiar cifras en silencio. */
      const mensajeErrorRango = () => {
        if (Number.isNaN(valorDesde)) {
          return titulo + " desde: «" + desde.value +
            "» no es una cifra. Escribe por ejemplo 100 o 100,50. " +
            textoSiguePuesto();
        }
        if (Number.isNaN(valorHasta)) {
          return titulo + " hasta: «" + hasta.value +
            "» no es una cifra. Escribe por ejemplo 200 o 200,50. " +
            textoSiguePuesto();
        }
        if (valorDesde !== null && valorHasta !== null &&
            valorDesde > valorHasta) {
          return titulo + ": «desde» (" +
            formatoNumeroEspanol(valorDesde) +
            ") es mayor que «hasta» (" +
            formatoNumeroEspanol(valorHasta) +
            "). Corrige uno de los dos; no se ha filtrado. " +
            textoSiguePuesto();
        }
        return "";
      };
      /* Moverse entre «desde» y «hasta» es el mismo gesto: no se
         aplica a medias con el otro lado anterior (QA G1 F3 punto
         4). Lo tecleado se conserva y se aplica al salir del
         grupo o con Enter; el error ya se enseña asociado. */
      const destinoMismoGrupo = destinoFoco &&
        (destinoFoco.includes("data-filtro-rango-desde") ||
         destinoFoco.includes("data-filtro-rango-hasta")) &&
        destinoFoco.includes('"' + idFiltro + '"');
      if (destinoMismoGrupo && !enfocarOrigen) {
        const previo = PD.rangoSinAplicar.get(idFiltro) || {};
        const errorAhora = mensajeErrorRango();
        PD.rangoSinAplicar.set(idFiltro, {
          desde: desde.value, hasta: hasta.value,
          error: errorAhora });
        PD.rangoCambioConsumir = { id: idFiltro, campo: origen,
          cuando: Date.now() };
        if ((previo.error || "") !== errorAhora) pintarFiltros();
        /* Error nuevo al pasar al otro campo («abc» en desde y
           Tab a hasta): el foco va al resumen de error en flujo
           (corrección 3 F8 G4 p.13), no se queda en «hasta» sin
           decir nada. Si el error ya estaba, tabular entre
           campos para corregirlo no roba el foco. */
        if (errorAhora && (previo.error || "") !== errorAhora) {
          const cajaError = barra.querySelector(
            "#error-rango-" + CSS.escape(idFiltro));
          if (cajaError) {
            enfocarVisible(cajaError);
            return true;
          }
        }
        enfocarDestinoRango(destinoFoco);
        return true;
      }
      const fallar = () => {
        /* Inválido explicado y valor conservado; el foco va al
           resumen de error (p.13) y el anuncio es solo el
           role=alert del propio error, sin duplicarlo en la
           región viva general (p.14). */
        PD.rangoSinAplicar.set(idFiltro, {
          desde: desde.value, hasta: hasta.value,
          error: mensajeErrorRango() });
        pintarFiltros();
        const cajaError = barra.querySelector(
          "#error-rango-" + CSS.escape(idFiltro));
        if (cajaError) {
          enfocarVisible(cajaError);
        } else {
          enfocar();
        }
      };
      if (mensajeErrorRango()) {
        fallar();
        return false;
      }
      /* Lo tecleado ya es lo puesto (salir del campo tras Enter, o
         change + focusout del mismo gesto): no se recalcula otra
         vez ni se re-anuncia lo mismo. */
      const selVigente = filtroRango && filtroRango.datos
        ? filtroRango.datos.seleccion : null;
      const vigenteDesde = selVigente ? (selVigente.desde ?? null) : null;
      const vigenteHasta = selVigente ? (selVigente.hasta ?? null) : null;
      const habiaError = Boolean(
        (PD.rangoSinAplicar.get(idFiltro) || {}).error);
      PD.rangoSinAplicar.delete(idFiltro);
      if (valorDesde === vigenteDesde && valorHasta === vigenteHasta) {
        if (habiaError) pintarFiltros();
        enfocar();
        return true;
      }
      if (valorDesde === null && valorHasta === null) {
        aplicarInteraccion((def) => {
          const filtro = def.filtros.find((f) => f.id === idFiltro);
          if (filtro) filtro.datos.seleccion = null;
        }, afectadasFiltro(filtroRango),
        "Sin filtrar por " + titulo.toLowerCase());
        enfocar();
        return true;
      }
      aplicarInteraccion((def) => {
        const filtro = def.filtros.find((f) => f.id === idFiltro);
        if (filtro) filtro.datos.seleccion = {
          desde: valorDesde, hasta: valorHasta };
      }, afectadasFiltro(filtroRango),
      titulo + " " +
        (valorDesde !== null ? "desde " + formatoNumeroEspanol(valorDesde) : "") +
        (valorDesde !== null && valorHasta !== null ? " " : "") +
        (valorHasta !== null ? "hasta " + formatoNumeroEspanol(valorHasta) : ""));
      enfocar();
      return true;
    };
    barra.querySelectorAll("[data-filtro-rango-desde],[data-filtro-rango-hasta]")
      .forEach((entrada) => {
        entrada.addEventListener("input", () => {
          /* Lo tecleado sin aplicar sobrevive a cualquier repintado. */
          const id = entrada.dataset.filtroRangoDesde ||
            entrada.dataset.filtroRangoHasta;
          const previo = PD.rangoSinAplicar.get(id) || {};
          if (entrada.dataset.filtroRangoDesde) previo.desde = entrada.value;
          else previo.hasta = entrada.value;
          const otro = barra.querySelector(
            entrada.dataset.filtroRangoDesde
              ? '[data-filtro-rango-hasta="' + CSS.escape(id) + '"]'
              : '[data-filtro-rango-desde="' + CSS.escape(id) + '"]');
          if (otro) {
            if (entrada.dataset.filtroRangoDesde) previo.hasta = otro.value;
            else previo.desde = otro.value;
          }
          PD.rangoSinAplicar.set(id, previo);
        });
        entrada.addEventListener("change", () => {
          const consumir = PD.rangoCambioConsumir;
          if (consumir && consumir.id ===
                (entrada.dataset.filtroRangoDesde ||
                 entrada.dataset.filtroRangoHasta) &&
              consumir.campo ===
                (entrada.dataset.filtroRangoDesde ? "desde" : "hasta") &&
              Date.now() - consumir.cuando < 1000) {
            PD.rangoCambioConsumir = null;
            return;
          }
          const destino = PD.rangoDestinoFoco;
          PD.rangoDestinoFoco = null;
          guardarRango(entrada.dataset.filtroRangoDesde ||
            entrada.dataset.filtroRangoHasta,
          destino && Date.now() - destino.cuando < 1000
            ? destino.selector : null,
          entrada.dataset.filtroRangoDesde ? "desde" : "hasta", false);
        });
        entrada.addEventListener("focusout", () => {
          /* Salir del grupo aplica el gesto entero aunque el segundo
             campo no haya cambiado (sin change que lo dispare); ir
             al otro campo o a «Sin filtrar» no aplica a medias. Se
             decide un tick después con el foco real: al enfocar el
             destino desde el change, el navegador dispara un
             focusout sin relatedTarget que aplicaba a medias. */
          const id = entrada.dataset.filtroRangoDesde ||
            entrada.dataset.filtroRangoHasta;
          const origen = entrada.dataset.filtroRangoDesde
            ? "desde" : "hasta";
          setTimeout(() => {
            const activo = document.activeElement;
            const campo = barra.querySelector(
              '[data-filtro-rango-desde="' + CSS.escape(id) + '"]');
            const grupo = campo ? campo.closest(".filtro-rango") : null;
            if (activo && grupo && grupo.contains(activo)) return;
            if (activo && activo.dataset &&
                activo.dataset.filtroLimpiar) return;
            if (!PD.rangoSinAplicar.has(id)) return;
            guardarRango(id, selectorDestinoBarra(activo), origen, false);
          }, 0);
        });
        entrada.addEventListener("keydown", (evento) => {
          const id = entrada.dataset.filtroRangoDesde ||
            entrada.dataset.filtroRangoHasta;
          if (evento.key === "Enter") {
            evento.preventDefault();
            guardarRango(id, null,
              entrada.dataset.filtroRangoDesde ? "desde" : "hasta", true);
          } else if (evento.key === "Tab") {
            /* Salir con Tab: el «change» repintaría la barra
               antes de que el navegador mueva el foco y el
               destino desaparecería (foco en BODY). Se calcula
               el destino antes de guardar y guardarRango enfoca
               su equivalente ya repintado; con rango invertido
               Tab desde «desde» llega a «hasta» para corregirlo
               en vez de quedar atrapado en el error (QA 0.11.95). */
            evento.preventDefault();
            const selectorEnfocables =
              "button:not([disabled]), input:not([disabled]), " +
              "select:not([disabled]), [tabindex]:not([tabindex='-1'])";
            const enfocables = [...barra.querySelectorAll(
              selectorEnfocables)]
              .filter((nodo) => !nodo.hidden &&
                !nodo.closest("[hidden]") && nodo.offsetParent !== null);
            let destino = enfocables[
              enfocables.indexOf(entrada) + (evento.shiftKey ? -1 : 1)];
            if (!destino) {
              /* Rango último/primer control de la barra (sin
                 comparar tras él): el Tab sigue fuera de la barra
                 —guía, piezas— como haría el navegador; sin esto
                 el preventDefault lo atrapaba igual (corrección 5
                 G1 F3, punto 8). Sin tabindex positivos en la app,
                 el orden del documento es el orden Tab; la guía
                 flotante es fija (offsetParent nulo), así que la
                 visibilidad se mide con checkVisibility. */
              const delDocumento = [...document.querySelectorAll(
                selectorEnfocables + ", a[href]")]
                .filter((nodo) => !nodo.hidden &&
                  !nodo.closest("[hidden]") &&
                  (nodo.checkVisibility
                    ? nodo.checkVisibility({ checkOpacity: true,
                        checkVisibilityCSS: true })
                    : nodo.offsetParent !== null));
              destino = delDocumento[
                delDocumento.indexOf(entrada) +
                (evento.shiftKey ? -1 : 1)];
            }
            /* Tab al otro campo del grupo tampoco aplica a medias:
               destinoMismoGrupo lo difiere; Tab fuera aplica el
               gesto entero y el foco va al destino calculado. */
            guardarRango(id, selectorDestinoBarra(destino || entrada),
              entrada.dataset.filtroRangoDesde ? "desde" : "hasta",
              !destino);
            /* Red de seguridad: si guardarRango no movió el foco
               (destino fuera de la barra, sin selector, o control
               nuevo sin inventariar) y el destino sigue en el DOM,
               se enfoca tal cual. Tab avanza siempre; si el
               repintado ya enfocó su equivalente, el destino
               original no está conectado y esto no toca nada. */
            const activo = document.activeElement;
            const claveOrigen = entrada.dataset.filtroRangoDesde
              ? "filtroRangoDesde" : "filtroRangoHasta";
            /* Sigue en el campo si es el nodo original o su
               equivalente repintado (aplicar/inválido repintan la
               barra y restaurarFoco devuelve el foco al campo). */
            const sigueEnCampo = !activo || activo === document.body ||
              activo === entrada ||
              (activo.dataset && activo.dataset[claveOrigen] === id);
            if (destino && destino.isConnected &&
                activo !== destino && sigueEnCampo) {
              destino.focus({ preventScroll: true });
            }
          }
        });
      });
    barra.querySelectorAll("[data-filtro-limpiar]").forEach((boton) =>
      /* Enter, Espacio y ratón activan igual, una sola vez, como
         quitar chip/Entendido/Aplicar: con solo «click», Enter no
         hacía nada (re-QA acotada 0.11.113, punto 8). */
      enlazarActivacion(boton, () => {
        PD.rangoSinAplicar.delete(boton.dataset.filtroLimpiar);
        const filtroLimpiar = definicion().filtros.find(
          (f) => f.id === boton.dataset.filtroLimpiar);
        aplicarInteraccion((def) => {
          const filtro = def.filtros.find(
            (f) => f.id === boton.dataset.filtroLimpiar);
          if (filtro) filtro.datos.seleccion = null;
        }, afectadasFiltro(filtroLimpiar),
        "Sin filtrar por " +
          (filtroLimpiar ? filtroLimpiar.titulo.toLowerCase() : "rango"));
        /* El botón desaparece al repintar: el foco va al «desde»
           del mismo grupo, nunca a BODY (QA G1 F3 punto 8). */
        const desde = barra.querySelector(
          '[data-filtro-rango-desde="' +
          CSS.escape(boton.dataset.filtroLimpiar) + '"]');
        if (desde) desde.focus({ preventScroll: true });
      }));
    const quitarCruce = barra.querySelector("[data-quitar-cruce]");
    if (quitarCruce) {
      const quitarCruceAccion = () => {
      const cruceAntes = interaccionActual().cruce;
      const promesa = aplicarInteraccion((def) => {
        if (def.arranque && def.arranque.interaccion) {
          delete def.arranque.interaccion.cruce;
        }
      }, afectadasArranque(null), motivoQuitarCruce());
      /* El chip desaparece con su botón: el foco vuelve al
         control que cruzó (corrección 9 F8 G4 p.3; antes caía
         al primer filtro, Periodo), visible y nunca a BODY.
         El recálculo repinta la pieza después: asentado, si el
         foco quedó en BODY o en el nodo sustituido, va al
         equivalente nuevo sin robarlo si ya se movió. */
      const respaldo = barra.querySelector("[data-filtro-panel]") ||
        barra.querySelector("[data-filtro-categoria-boton]") ||
        barra.querySelector("button,input,select");
      const destino = destinoChipCruce(cruceAntes) || respaldo;
      if (destino) enfocarVisible(destino);
      if (promesa && promesa.then) promesa.then(() => {
        if (document.activeElement !== document.body &&
            document.activeElement !== destino) return;
        const asentado = destinoChipCruce(cruceAntes);
        if (asentado && asentado !== document.activeElement) {
          enfocarVisible(asentado);
        } else if (!asentado &&
            document.activeElement === document.body && respaldo &&
            respaldo.isConnected) {
          enfocarVisible(respaldo);
        }
        PD.cruceOrigen = null;
      });
      };
      /* Enter/Espacio de verdad, sin depender del clic sintético
         (QA F3 G1: Enter sobre la × no quitaba el chip). */
      enlazarActivacion(quitarCruce, quitarCruceAccion);
    }
    /* Ventana flotante de comparar (opción C): abrir pone el foco
       dentro; Escape, Cancelar y clic fuera cierran sin aplicar a
       medias y devuelven el foco al botón-resumen. */
    const cerrarVentanaComparar = () => {
      if (!PD.compararAbierta) return;
      PD.compararAbierta = false;
      PD.compararModoPendiente = null;
      PD.objetivoSinAplicar = undefined;
      PD.categoriaSinAplicar = undefined;
      PD.columnaSinAplicar = undefined;
      PD.elegidaSinAplicar = undefined;
      PD.compararErrorObjetivo = "";
      pintarFiltros();
      const resumen = barra.querySelector("[data-comparar-resumen]");
      if (resumen) resumen.focus({ preventScroll: true });
    };
    PD.cerrarComparar = cerrarVentanaComparar;
    if (!barra.dataset.compararVentanaEnlazada) {
      barra.dataset.compararVentanaEnlazada = "1";
      document.addEventListener("click", (evento) => {
        if (!PD.compararAbierta) return;
        if (evento.target.closest &&
            evento.target.closest(".comparar-dashboard")) return;
        if (PD.cerrarComparar) PD.cerrarComparar();
      });
    }
    const botonResumenComparar =
      barra.querySelector("[data-comparar-resumen]");
    if (botonResumenComparar) {
      enlazarActivacion(botonResumenComparar, () => {
        if (PD.compararAbierta) {
          cerrarVentanaComparar();
          return;
        }
        PD.compararAbierta = true;
        pintarFiltros();
        const primero = barra.querySelector("[data-comparar-modo]");
        if (primero) primero.focus({ preventScroll: true });
      });
    }
    const ventanaComparar = barra.querySelector("[data-comparar-ventana]");
    if (ventanaComparar && PD.compararAbierta) {
      ventanaComparar.addEventListener("keydown", (evento) => {
        if (evento.key === "Escape") {
          evento.preventDefault();
          evento.stopPropagation();
          cerrarVentanaComparar();
          return;
        }
        if (evento.key !== "Tab") return;
        /* Foco atrapado en la ventana mientras se edita. */
        const enfocables = [...ventanaComparar.querySelectorAll(
          "button:not([disabled]), input:not([disabled]), " +
          "select:not([disabled])")]
          .filter((nodo) => nodo.offsetParent !== null);
        if (!enfocables.length) return;
        const indice = enfocables.indexOf(document.activeElement);
        const destino = enfocables[
          (indice + (evento.shiftKey ? -1 : 1) + enfocables.length) %
          enfocables.length];
        evento.preventDefault();
        destino.focus({ preventScroll: true });
      });
      const cancelarComparar =
        ventanaComparar.querySelector("[data-comparar-cancelar]");
      if (cancelarComparar) {
        enlazarActivacion(cancelarComparar, cerrarVentanaComparar);
      }
    }
    const modoComparar = barra.querySelector("[data-comparar-modo]");
    if (modoComparar) modoComparar.addEventListener("change", () => {
      /* Cambiar el modo enseña su campo (objetivo o categoría) sin
         recalcular ni guardar todavía: se aplica con su botón. */
      PD.compararModoPendiente = modoComparar.value;
      PD.compararErrorObjetivo = "";
      pintarFiltros();
      const entradaObjetivo = barra.querySelector("[data-comparar-objetivo]");
      const selectorColumna =
        barra.querySelector("[data-comparar-columna]");
      if (entradaObjetivo) entradaObjetivo.focus();
      else if (selectorColumna) selectorColumna.focus();
    });
    const entradaObjetivo = barra.querySelector("[data-comparar-objetivo]");
    if (entradaObjetivo) entradaObjetivo.addEventListener("input", () => {
      /* Lo tecleado sin aplicar no se pierde al repintar (D2). */
      PD.objetivoSinAplicar = entradaObjetivo.value;
      if (PD.compararErrorObjetivo) {
        PD.compararErrorObjetivo = "";
        entradaObjetivo.removeAttribute("aria-invalid");
        entradaObjetivo.removeAttribute("aria-describedby");
        const error = barra.querySelector("#error-comparar-objetivo");
        if (error) error.remove();
      }
    });
    const selectorCategoriaComparar =
      barra.querySelector("[data-comparar-categoria]");
    if (selectorCategoriaComparar) {
      selectorCategoriaComparar.addEventListener("change", () => {
        PD.compararModoPendiente = "categoria";
        PD.categoriaSinAplicar = selectorCategoriaComparar.value;
        pintarFiltros();
        const nuevo = barra.querySelector("[data-comparar-categoria]");
        if (nuevo) nuevo.focus({ preventScroll: true });
      });
    }
    /* Columna y cifra de otra categoría (G4 F3): cambiar de
       columna reinicia valor y cifra a los de esa columna, sin
       aplicar ni guardar hasta Aplicar; Cancelar/Escape lo
       descarta todo como el resto de la ventana. */
    const selectorColumnaComparar =
      barra.querySelector("[data-comparar-columna]");
    if (selectorColumnaComparar) {
      selectorColumnaComparar.addEventListener("change", () => {
        PD.compararModoPendiente = "categoria";
        PD.columnaSinAplicar = selectorColumnaComparar.value;
        PD.categoriaSinAplicar = undefined;
        PD.elegidaSinAplicar = undefined;
        pintarFiltros();
        const nuevo = barra.querySelector("[data-comparar-columna]");
        if (nuevo) nuevo.focus({ preventScroll: true });
      });
    }
    const selectorElegidaComparar =
      barra.querySelector("[data-comparar-elegida]");
    if (selectorElegidaComparar) {
      selectorElegidaComparar.addEventListener("change", () => {
        PD.compararModoPendiente = "categoria";
        PD.elegidaSinAplicar = selectorElegidaComparar.value;
        pintarFiltros();
        const nuevo = barra.querySelector("[data-comparar-elegida]");
        if (nuevo) nuevo.focus({ preventScroll: true });
      });
    }
    const aplicarComparar = barra.querySelector("[data-comparar-aplicar]");
    if (aplicarComparar) enlazarActivacion(aplicarComparar, () => {
      const modo = modoComparar ? modoComparar.value : "periodo";
      const indicadores = piezas()
        .filter((pieza) => pieza.tipo === "indicador" &&
          pieza.opciones && pieza.opciones.arranque &&
          pieza.opciones.arranque.rol &&
          (modo !== "objetivo" ||
            pieza.opciones.arranque.rol === "indicador_medida"))
        .map((pieza) => pieza.id);
      let comparacion = null;
      /* D3 re-QA 0.11.102: con «Todo (sin comparación)» puesto
         no se anuncia una comparación que no ocurre. */
      const filtroPeriodoActual = (definicion().filtros || []).find((f) =>
        f.opciones && f.opciones.arranque &&
        f.opciones.arranque.rol === "filtro_periodo");
      const seleccionPeriodoActual = filtroPeriodoActual &&
        filtroPeriodoActual.datos
        ? filtroPeriodoActual.datos.seleccion : null;
      let motivo = !filtroPeriodoActual ||
          !seleccionPeriodoActual || seleccionPeriodoActual === "todo"
        ? "Sin comparación: miras todo el periodo"
        : "Comparando contra el periodo anterior";
      if (modo === "objetivo") {
        const entrada = barra.querySelector("[data-comparar-objetivo]");
        const textoObjetivo = entrada ? entrada.value.trim() : "";
        /* Vacío no es cero: Number("") === 0 aplicaba objetivo 0. */
        const objetivo = textoObjetivo === "" ? NaN
          : parseNumeroEspanol(textoObjetivo);
        if (!Number.isFinite(objetivo)) {
          /* En llano dentro de la ventana además del anuncio
             (corrección 3 G1 F3, parcial 15): no aplica, no
             cierra y lo escrito se queda en el campo. */
          PD.objetivoSinAplicar = entrada ? entrada.value : "";
          PD.compararErrorObjetivo = textoObjetivo === ""
            ? "Pon la cifra del objetivo para comparar contra " +
              "él: el campo está vacío."
            : "«" + textoObjetivo + "» no es una cifra: pon el " +
              "objetivo en números, por ejemplo 700.";
          anunciar(PD.compararErrorObjetivo);
          pintarFiltros();
          const nueva = barra.querySelector(
            "[data-comparar-objetivo]");
          if (nueva) { nueva.focus(); nueva.select(); }
          return;
        }
        if (!indicadores.length) {
          anunciar(textoComparacionObjetivo() +
            " Añade el indicador de la medida o compara contra " +
            "el periodo anterior.");
          return;
        }
        comparacion = { modo: "objetivo", objetivo };
        PD.objetivoSinAplicar = String(objetivo);
        motivo = "Comparando contra el objetivo " +
          objetivo.toLocaleString("es-ES") + ". " +
          textoComparacionObjetivo();
      } else if (modo === "categoria") {
        const selectorColumna =
          barra.querySelector("[data-comparar-columna]");
        const selector = barra.querySelector("[data-comparar-categoria]");
        if (!selectorColumna || !selector) {
          anunciar("No hay una categoría con la que comparar en este panel.");
          return;
        }
        /* Elegida guardada solo si la cifra se tocó en la
           ventana o ya venía guardada en esta columna: sin
           tocarla manda filtro/cruce como siempre. "" es resto
           elegido a propósito y también gana al filtro. */
        const aplicadaComp = interaccionActual().comparacion || {};
        const elegidaGuardar = PD.elegidaSinAplicar !== undefined
          ? PD.elegidaSinAplicar
          : aplicadaComp.modo === "categoria" &&
              aplicadaComp.columna === selectorColumna.value &&
              aplicadaComp.elegida !== undefined &&
              aplicadaComp.elegida !== null
            ? String(aplicadaComp.elegida)
            : undefined;
        comparacion = {
          modo: "categoria",
          columna: selectorColumna.value,
          valor: selector.value,
          ...(elegidaGuardar !== undefined
            ? { elegida: elegidaGuardar } : {}),
        };
        motivo = textoComparacionCategoria(
          definicion().filtros || [], selectorColumna.value,
          selector.value, elegidaGuardar);
      }
      PD.compararModoPendiente = null;
      PD.categoriaSinAplicar = undefined;
      PD.columnaSinAplicar = undefined;
      PD.elegidaSinAplicar = undefined;
      PD.compararErrorObjetivo = "";
      /* Aplicar con Enter no pasa por el clic de documento que
         cierra el desplegable de categoría: sin esto quedaba
         abierto tapando la primera pieza. */
      PD.filtrosAbiertos.clear();
      /* D3 re-QA 0.11.103: «otra categoría» también recorta el
         detalle y la procedencia del resto de piezas; recalcular
         solo indicadores dejaba el detalle en 22 filas/2.894 €
         frente al indicador de 20/3.713 € hasta recargar. */
      const afectadas = piezas()
        .filter((pieza) => pieza.opciones && pieza.opciones.arranque &&
          pieza.opciones.arranque.rol)
        .map((pieza) => pieza.id);
      PD.compararAbierta = false;
      aplicarInteraccion((def) => {
        def.arranque = def.arranque || {};
        def.arranque.interaccion = def.arranque.interaccion || {};
        if (comparacion) def.arranque.interaccion.comparacion = comparacion;
        else delete def.arranque.interaccion.comparacion;
      }, afectadas.length ? afectadas : indicadores, motivo);
      const resumen = barra.querySelector("[data-comparar-resumen]");
      if (resumen) resumen.focus({ preventScroll: true });
    });
    barra.querySelectorAll("[data-quitar-filtro]").forEach((boton) =>
      boton.addEventListener("click", () => {
        cambiar((def) => {
          def.filtros = def.filtros.filter((f) => f.id !== boton.dataset.quitarFiltro);
        }, "Quitar filtro");
      }));
    /* El foco de los filtros nunca queda fuera de pantalla ni se
       pierde al repintar (F2-21). */
    if (claveFoco) {
      const destino = claveFoco === "objetivo"
        ? barra.querySelector("[data-comparar-objetivo]")
        : claveFoco === "periodo"
          ? barra.querySelector("[data-filtro-panel]")
          : barra.querySelector("[data-comparar-modo]");
      if (destino) {
        if (claveFoco === "objetivo" && valorFoco !== null &&
            destino.value !== valorFoco) destino.value = valorFoco;
        destino.focus({ preventScroll: true });
        destino.scrollIntoView({ block: "nearest", inline: "nearest" });
      }
    }
    const botonQuitarFiltros = barra.querySelector("[data-quitar-filtros]");
    if (botonQuitarFiltros) enlazarActivacion(botonQuitarFiltros, () => {
      /* Buscador y orden del detalle también se quitan, antes de
         recalcular para que la tabla nazca ya sin ellos (T4). */
      for (const estadoDetalle of PD.detalleEstado.values()) {
        estadoDetalle.buscado = "";
        estadoDetalle.orden = null;
        estadoDetalle.coincidencias = undefined;
        estadoDetalle.totalesBusqueda = undefined;
      }
      aplicarInteraccion((def) => {
        for (const filtro of def.filtros || []) {
          const datos = filtro.datos || {};
          if (datos.tipo_filtro === "periodo") {
            const inicial = datos.seleccion_inicial || "ultimo";
            datos.seleccion = (datos.opciones || []).some((o) =>
              String(o.valor) === String(inicial)) ? inicial : null;
          } else {
            datos.seleccion = null;
          }
        }
        if (def.arranque && def.arranque.interaccion) {
          delete def.arranque.interaccion.cruce;
          delete def.arranque.interaccion.comparacion;
        }
      }, afectadasArranque(null), "Filtros quitados: todo el dashboard");
      const periodo = barra.querySelector("[data-filtro-panel]");
      if (periodo) periodo.focus({ preventScroll: true });
    });
    const botonEntendido = barra.querySelector("[data-entendido-filtros]");
    /* Enter y Espacio cierran de verdad, no solo el clic
       sintético del navegador (QA entera F3 0.11.111, G1:
       «Entendido» enfocado + Enter no cerraba el aviso). */
    if (botonEntendido) enlazarActivacion(botonEntendido, () => {
      PD.avisoFiltrosVisto = clavePuestos;
      PD.avisoFiltrosAnunciado = clavePuestos;
      pintarFiltros();
      const periodo = barra.querySelector("[data-filtro-panel]");
      if (periodo) periodo.focus({ preventScroll: true });
    });
    /* Objetivo y rangos seleccionan su contenido al enfocar: el
       valor persistido no se concatena con lo tecleado (T4:
       1.000 + 1000 = 10.001.000). */
    barra.querySelectorAll(
      "[data-comparar-objetivo],[data-filtro-rango-desde]," +
      "[data-filtro-rango-hasta]").forEach((entrada) =>
      entrada.addEventListener("focus", () => entrada.select()));
    restaurarFoco(barra, focoCapturado);
    /* Al envolver a dos filas (objetivo, aviso de persistencia)
       el lienzo baja: la celda se recalcula y el panel sigue
       en una pantalla en vez de crecer por abajo (Extra). */
    const altoBarra = barra.getBoundingClientRect().height;
    if (PD.filtrosAltoPrevio !== undefined &&
        Math.abs(altoBarra - PD.filtrosAltoPrevio) >= 4) {
      requestAnimationFrame(() =>
        ajustarCeldaLienzo($("dashboard-lienzo")));
    }
    PD.filtrosAltoPrevio = altoBarra;
    /* La barra repintada mueve sus controles (chip puesto,
       comparar, aviso de la vez anterior): la guía visible se
       recoloca para no tapar ningún control, minimizada o
       expandida (re-QA acotada 0.11.113 y corrección 3 G1 F3,
       punto 15: la expandida tapaba entero el botón-resumen
       «Comparar» y parte del chip al poner el chip, al recargar
       y en el combo duro). */
    const guiaVisible = $("dashboard-guia");
    if (guiaVisible && !guiaVisible.hidden) {
      const recolocarGuia = () => {
        if (guiaVisible.hidden) return;
        if (PD.guiaMinimizada) {
          posicionarGuia(null);
          return;
        }
        const paso = pasosGuia()[PD.guiaPaso];
        posicionarGuia(paso ? destacarGuia(paso[2], false) : null);
      };
      recolocarGuia();
      /* Y otra vez con el layout asentado: al quitar el chip el
         primer cálculo caía sobre «Aplicar» con la barra a
         medio repintar. */
      requestAnimationFrame(recolocarGuia);
      /* Y con el recálculo y el guardado ya asentados: el
         contexto se mueve unos px al aparecer el texto de
         guardado y la píldora fija quedaba sobre el resumen de
         comparar tras quitar el chip. */
      setTimeout(recolocarGuia, 400);
    }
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
      fin > window.innerHeight + 4 &&
      document.documentElement.scrollHeight > window.innerHeight + 4;
    aviso.hidden = !crece;
    if (crece) {
      /* Una línea: el aviso no estrecha la barra ni empuja el
         lienzo hasta declarar largo un panel que sí cabía. */
      aviso.textContent = "Panel largo: crece más de una pantalla y se lee bajando.";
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
        if (destino) {
          destino.titulo = nuevo;
          destino.opciones = destino.opciones || {};
          if (destino.opciones.arranque) {
            destino.opciones.arranque.titulo_manual = true;
          } else {
            destino.opciones.titulo_manual = true;
          }
        }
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
  function huecoDebajoDe(original) {
    // La copia nace debajo de la original si cabe; si no, en el
    // primer hueco libre desde su fila hacia abajo, sin empujar a
    // las demás piezas del mapa ya compuesto.
    const ancho = original.posicion.ancho;
    const alto = original.posicion.alto;
    const ocupadas = piezas().map((p) => p.posicion);
    const libre = (x, y) => !ocupadas.some((o) =>
      x < o.x + o.ancho && o.x < x + ancho && y < o.y + o.alto && o.y < y + alto);
    const debajo = { x: original.posicion.x,
      y: original.posicion.y + alto, ancho, alto };
    if (libre(debajo.x, debajo.y)) return debajo;
    const fondo = ocupadas.reduce((max, o) => Math.max(max, o.y + o.alto), 0);
    for (let y = original.posicion.y; y <= fondo; y += 1) {
      for (let x = 0; x + ancho <= 12; x += 1) {
        if (libre(x, y)) return { x, y, ancho, alto };
      }
    }
    return { x: 0, y: fondo, ancho, alto };
  }
  function piezaDelAtajo() {
    /* Ctrl+D/Supr actúan sobre la pieza enfocada (parcial 4 QA
       Grupo 6 F3): tabular hasta el asa o un control de una
       pieza la señala para el atajo, aunque la «elegida» del
       inspector sea otra. Sin foco en ninguna pieza (barra de
       edición, por ejemplo) se cae a la elegida de siempre. */
    const activo = document.activeElement;
    const tarjeta = activo && activo.closest
      ? activo.closest("[data-pieza]") : null;
    if (tarjeta && piezaPorId(tarjeta.dataset.pieza)) {
      return tarjeta.dataset.pieza;
    }
    return PD.seleccionada;
  }
  function duplicarPieza(piezaId) {
    /* Duplicar dentro de la sesión de edición: la copia nace debajo
       de la original, seleccionada y resaltada, con aviso de dónde
       quedó (testeo 0.11.56: antes nacía abajo y no se enteraba).
       Sin guardar todavía: se deshace en la sesión y se persiste
       al pulsar Guardar, como el resto de la composición. */
    const original = piezaPorId(piezaId);
    if (!original) return;
    if (rechazoPieza61()) return;
    const copia = JSON.parse(JSON.stringify(original));
    copia.id = idNuevo("copia");
    copia.titulo = (original.titulo + " (copia)").slice(0, 200);
    copia.opciones = copia.opciones || {};
    if (copia.opciones.arranque) copia.opciones.arranque.titulo_manual = true;
    else copia.opciones.titulo_manual = true;
    copia.bloqueada = false;
    copia.posicion = huecoDebajoDe(original);
    cambiar((def) => { def.piezas.push(copia); }, "Duplicar pieza");
    PD.seleccionada = copia.id;
    pintarLienzo();
    const tarjeta = document.querySelector(
      '[data-pieza="' + CSS.escape(copia.id) + '"]');
    if (tarjeta) {
      tarjeta.classList.add("pieza-recien-duplicada", "seleccionada");
      tarjeta.scrollIntoView({ block: "center", behavior: "auto" });
      // La barra de edición pegajosa no debe tapar la copia.
      setTimeout(() => window.scrollBy(0, 190), 450);
      tarjeta.focus({ preventScroll: true });
      setTimeout(() =>
        tarjeta.classList.remove("pieza-recien-duplicada"), 6000);
    }
    const texto = "Copia creada debajo de «" + original.titulo +
      "»: «" + copia.titulo + "», seleccionada y resaltada. " +
      "Cambios sin guardar en esta sesión.";
    mensaje("mensaje-informes", texto, "exito");
    anunciar(texto);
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
    /* Foco tras quitar (defecto 16 QA Grupo 5 F3): el botón
       muere con la pieza y el foco caía a BODY. Queda en la
       pieza que ocupa su sitio (o la anterior, o «Añadir una
       pieza» si el panel queda en blanco). */
    const lista = piezas();
    const indice = lista.findIndex((p) => p.id === piezaId);
    const siguiente = lista[indice + 1] || lista[indice - 1] || null;
    if (PD.seleccionada === piezaId) {
      PD.seleccionada = siguiente ? siguiente.id : null;
    }
    cambiar((def) => {
      def.piezas = def.piezas.filter((p) => p.id !== piezaId);
      compactarTrasBorrar(def);
    }, "Quitar pieza");
    const destino = siguiente
      ? document.querySelector(
          '[data-pieza="' + CSS.escape(siguiente.id) + '"]')
      : $("dashboard-vacio-anadir");
    if (destino) {
      destino.scrollIntoView({ block: "nearest", behavior: "auto" });
      destino.focus({ preventScroll: true });
    }
  }
  let huecoVistaAmpliada = null;
  let tarjetaPantallaCompleta = null;
  let ultimaSalidaCompleta = 0;
  function salirPantallaCompleta() {
    /* D6 re-QA 0.11.102: marca de salida para que el gesto que
       sale no re-entre en otra pieza al caer el clic tras el
       cambio de layout. */
    ultimaSalidaCompleta = Date.now();
    if (document.fullscreenElement) {
      document.exitFullscreen();
      return;
    }
    document.querySelectorAll(".pieza-dashboard.vista-ampliada")
      .forEach((tarjeta) => {
        tarjeta.classList.remove("vista-ampliada");
        /* La tarjeta vuelve a su hueco de la rejilla. */
        if (huecoVistaAmpliada && huecoVistaAmpliada.isConnected) {
          huecoVistaAmpliada.replaceWith(tarjeta);
        }
        huecoVistaAmpliada = null;
        tarjetaPantallaCompleta = null;
        const salir = tarjeta.querySelector("[data-completa]");
        /* Corrección 6 F8 G4 p.3: retorno a viewport, sin
           esperar al siguiente Tab. */
        if (salir) enfocarVisible(salir);
      });
    for (const grafico of PD.graficos) {
      try { grafico.resize(); } catch (e) { /* fuera */ }
    }
  }
  function alternarPantallaCompleta(tarjeta) {
    /* El icono entra y sale: en pantalla completa, el mismo icono,
       el botón «Salir» y Esc salen. Si el navegador no deja
       pantalla completa, vista ampliada limpia con la misma
       salida: la tarjeta sale de la rejilla a un portal en body,
       porque dentro del item con transform de GridStack el
       position:fixed quedaba atrapado en la celda y se solapaba
       con las demás piezas cortando título y cifra (F2-21/T5). */
    if (document.fullscreenElement === tarjeta ||
        tarjeta.classList.contains("vista-ampliada")) {
      salirPantallaCompleta();
      anunciar("Has salido de la vista ampliada.");
      return;
    }
    if (Date.now() - ultimaSalidaCompleta < 700) return;
    cerrarDialogosDashboard();
    cerrarMenus();
    cerrarProcedencia();
    tarjetaPantallaCompleta = tarjeta;
    const preparar = () => {
      /* Vista detallada sin flotantes: la procedencia no se abre
         encima; su texto ya vive en «En detalle» y su botón sigue
         dentro de la pieza ampliada. */
      const salir = tarjeta.querySelector("[data-salir-completa]");
      if (salir) {
        salir.focus({ preventScroll: true });
        salir.scrollIntoView({ block: "nearest" });
      }
      requestAnimationFrame(() => {
        for (const grafico of PD.graficos) {
          try { grafico.resize(); } catch (e) { /* fuera */ }
        }
        ajustarTotalesVisibles();
      });
    };
    const vistaAmpliada = () => {
      huecoVistaAmpliada = document.createComment("hueco-vista-ampliada");
      tarjeta.replaceWith(huecoVistaAmpliada);
      document.body.appendChild(tarjeta);
      tarjeta.classList.add("vista-ampliada");
      preparar();
    };
    if (tarjeta.requestFullscreen) {
      const promesa = tarjeta.requestFullscreen();
      if (promesa && promesa.catch) {
        promesa.then(preparar).catch(vistaAmpliada);
      } else {
        preparar();
      }
    } else {
      vistaAmpliada();
    }
    anunciar("Vista ampliada de «" +
      (tarjeta.getAttribute("aria-label") || "la pieza") +
      "». Sal con el icono, con «Salir de pantalla completa» o con Esc.");
  }
  function textoBusquedaLocal(valor) {
    return String(valor ?? "").toLowerCase()
      .normalize("NFKD").replace(/[\u0300-\u036f]/g, "");
  }
  function pintarFilasDetalle(pieza, filasMuestra, totalCoincidencias, sumas) {
    const tarjeta = document.querySelector(
      '[data-pieza="' + CSS.escape(pieza.id) + '"]');
    if (!tarjeta) return;
    const estadoDetalle = PD.detalleEstado.get(pieza.id) || {};
    const visibles = filasMuestra.slice(0, FILAS_DETALLE_VISIBLES);
    const ordenable = { piezaId: pieza.id, titulo: pieza.titulo,
      orden: estadoDetalle.orden ||
        (pieza.datos.extras && pieza.datos.extras.orden_defecto) || null };
    const semantica = pieza.datos.extras &&
      pieza.datos.extras.columnas_semantica;
    const envoltura = tarjeta.querySelector(".pieza-cuerpo>.tabla-envoltura");
    if (envoltura) {
      envoltura.innerHTML = tablaHtmlDetalle(
        pieza.datos.columnas, visibles, semantica,
        { ...ordenable, compacta: true,
          contexto: "en la vista corta de «" + pieza.titulo + "»" });
    }
    const completa = tarjeta.querySelector("[data-tabla-completa]");
    if (completa) {
      completa.innerHTML = tablaHtmlDetalle(
        pieza.datos.columnas, filasMuestra, semantica,
        { ...ordenable,
          contexto: "en todas las filas de «" + pieza.titulo + "»" });
    }
    const resumenDetalle = tarjeta.querySelector(".resumen-detalle");
    if (resumenDetalle) {
      /* La nota de alcance no desaparece al buscar (parcial
         vecino re-QA2 0.11.125): con comparación puesta, el
         alcance se sigue declarando en la pieza mientras se
         busca dentro de ella. Antes se ocultaba con texto en
         el buscador y el alcance dejaba de decirse justo ahí.
         Corrección 7 F8 G4 p.6: el resumen dice lo de ahora,
         sin residuales de la búsqueda anterior («Muestra de
         100 de 2.000» con 0 coincidencias, o «100 de 500» y
         «100 de 2.000» a la vez buscando «Sevilla»). Al
         limpiar vuelve el texto de nacimiento. */
      if (!resumenDetalle.dataset.resumenNacimiento) {
        resumenDetalle.dataset.resumenNacimiento =
          resumenDetalle.textContent;
      }
      const nacimiento = resumenDetalle.dataset.resumenNacimiento;
      const buscadoAhora = estadoDetalle.buscado || "";
      const baseFilas = (pieza.datos.cuentas &&
        pieza.datos.cuentas.filas_entrada) ??
        (pieza.datos.filas || []).length;
      const cuentaFilas = (n) => Number(n)
        .toLocaleString("es-ES", { useGrouping: "always" });
      if (buscadoAhora) {
        resumenDetalle.textContent = totalCoincidencias
          ? "Buscando «" + buscadoAhora + "»: " +
            cuentaFilas(totalCoincidencias) +
            (totalCoincidencias === 1
              ? " coincidencia de " : " coincidencias de ") +
            cuentaFilas(baseFilas) +
            " filas que pasan periodo y filtros; se enseñan " +
            cuentaFilas(filasMuestra.length) + "."
          : "Sin filas que coincidan con «" + buscadoAhora +
            "» entre las " + cuentaFilas(baseFilas) +
            " filas que pasan periodo y filtros.";
        if (/Sigue en el total/.test(nacimiento)) {
          resumenDetalle.textContent +=
            " Sigue en el total, sin recortar por la comparación.";
        }
      } else {
        resumenDetalle.textContent = nacimiento;
      }
      resumenDetalle.hidden = false;
      /* El texto «En detalle» de la pieza tampoco conserva la
         muestra de nacimiento mientras se busca: dice lo de
         ahora y al limpiar vuelve. */
      const detalleTexto = tarjeta.querySelector(
        ".pieza-ampliada-detalle p");
      if (detalleTexto) {
        if (!detalleTexto.dataset.resumenNacimiento) {
          detalleTexto.dataset.resumenNacimiento =
            detalleTexto.textContent;
        }
        detalleTexto.textContent = buscadoAhora
          ? resumenDetalle.textContent
          : detalleTexto.dataset.resumenNacimiento;
      }
    }
    if (!visibles.length && envoltura) {
      envoltura.innerHTML += '<p class="suave" role="status">' +
        (estadoDetalle.buscado
          ? "Sin filas que coincidan con «" +
            escapar(estadoDetalle.buscado) + "»."
          : "Sin filas en el recorte que miras.") + "</p>";
    }
    const verTodas = tarjeta.querySelector("[data-ver-todas]");
    if (verTodas) {
      /* Sin coincidencias no queda acción vacía «Ver todas
         las filas (0)» (corrección 7 F8 G4 p.6). */
      const desplegable = verTodas.closest("details");
      if (desplegable) desplegable.hidden = !totalCoincidencias;
      verTodas.textContent = filasMuestra.length < totalCoincidencias
        ? "Ver la muestra de coincidencias (" + filasMuestra.length +
          " de " + Number(totalCoincidencias).toLocaleString("es-ES") + " filas)"
        : "Ver todas las filas (" + totalCoincidencias + ")";
    }
    PD.detalleEstado.set(pieza.id, { ...estadoDetalle, filas: visibles,
      coincidencias: totalCoincidencias,
      totalesBusqueda: (estadoDetalle.buscado || estadoDetalle.orden)
        ? { filas: totalCoincidencias, sumas: sumas || {} } : undefined });
    ajustarTotalesVisibles();
    /* Ordenar/buscar hace crecer las herramientas (el total suma
       su sufijo y envuelve a otra línea): con el suelo de la
       envoltura (cabecera + 1 fila, 0.11.127) la pieza recorta y
       la celda sube lo justo en vez de aplastar la tabla. Al
       limpiar, el mismo reajuste devuelve la celda a una
       pantalla. En ampliada/pantalla completa sobra alto y no se
       toca la celda de detrás. */
    if (!tarjeta.classList.contains("vista-ampliada") &&
        !document.fullscreenElement) {
      requestAnimationFrame(() => {
        ajustarCeldaLienzo($("dashboard-lienzo"));
        /* Corrección 8 F8 G4 p.2: reajustar la celda movía el
           buscador enfocado fuera de viewport (y=2353) tras
           buscar; si el foco sigue en esta pieza, se trae a
           la vista sin mover el cursor. */
        if (tarjeta.contains(document.activeElement)) {
          mantenerFocoEnViewport(document.activeElement);
        }
      });
    }
  }
  async function refrescarDetalle(pieza) {
    /* Buscador y orden del detalle (bloque 4; QA 0.11.67, F2-7):
       el productor busca y ordena sobre TODAS las filas que pasan
       periodo y filtros y devuelve el total de coincidencias; el
       lienzo solo pinta la muestra que cabe. Antes se buscaba
       sobre las 100 filas de la muestra y el total mentía. */
    if (!pieza || !pieza.datos || !pieza.datos.columnas) return;
    const estadoDetalle = PD.detalleEstado.get(pieza.id) || {};
    const buscado = estadoDetalle.buscado || "";
    const orden = estadoDetalle.orden || null;
    const receta = (pieza.opciones && pieza.opciones.arranque) || {};
    if (!buscado && !orden) {
      pintarFilasDetalle(pieza, pieza.datos.filas || [],
        (pieza.datos.cuentas && pieza.datos.cuentas.filas_entrada) ??
          (pieza.datos.filas || []).length, null);
      return;
    }
    if (receta.rol === "detalle") {
      const secuencia = (PD.detalleSeq.get(pieza.id) || 0) + 1;
      PD.detalleSeq.set(pieza.id, secuencia);
      try {
        const detalle = await apiJson(
          "/api/proyectos/" + encodeURIComponent(estado.proyectoId) +
            "/dashboard/detalle",
          "POST", { definicion: definicion(), pieza_id: pieza.id,
            buscar: buscado || null,
            orden_columna: orden ? orden.columna : null,
            orden_direccion: orden ? orden.direccion : null });
        if (PD.detalleSeq.get(pieza.id) !== secuencia) return;
        pintarFilasDetalle(pieza, detalle.filas || [],
          detalle.total_filas, detalle.sumas || {});
        anunciar(detalle.total_filas +
          (detalle.total_filas === 1 ? " fila coincide" : " filas coinciden") +
          (buscado ? " con «" + buscado + "»" : "") +
          (orden ? "; ordenado por " + nombreOrdenLlano(orden.columna) + " " +
            (orden.direccion === "desc" ? "de mayor a menor" : "de menor a mayor") : "") +
          ".");
      } catch (error) {
        anunciar("No se ha podido buscar en el detalle: " + error.message);
      }
      return;
    }
    /* Pieza que no sale del arranque: sus filas son las que trae;
       se busca y ordena sobre ellas y el total lo dice. */
    const aguja = textoBusquedaLocal(buscado);
    let coincidencias = (pieza.datos.filas || []).filter((fila) =>
      !aguja || Object.values(fila).some((v) =>
        textoBusquedaLocal(v).includes(aguja)));
    if (orden) {
      const columna = (pieza.datos.columnas || [])
        .find((c) => c.nombre === orden.columna) || {};
      const clave = (fila) => {
        const valor = fila[orden.columna];
        if (valor === null || valor === undefined || valor === "") return null;
        if (["entero", "numero", "porcentaje"].includes(columna.tipo)) {
          const numero = Number(String(valor).replace(",", "."));
          return Number.isFinite(numero) ? numero : null;
        }
        if (["fecha", "fecha_hora", "hora"].includes(columna.tipo)) {
          const fecha = Date.parse(String(valor).replace(
            /^(\d{2})\/(\d{2})\/(\d{4})/, "$3-$2-$1"));
          return Number.isFinite(fecha) ? fecha : null;
        }
        if (columna.tipo === "si_no") {
          return valor === true || valor === "si" || valor === "sí" ? 1 : 0;
        }
        return textoBusquedaLocal(valor);
      };
      const conValor = coincidencias.filter((f) => clave(f) !== null);
      const sinValor = coincidencias.filter((f) => clave(f) === null);
      conValor.sort((a, b) => {
        const ka = clave(a); const kb = clave(b);
        const cmp = ka < kb ? -1 : ka > kb ? 1 : 0;
        return orden.direccion === "desc" ? -cmp : cmp;
      });
      coincidencias = conValor.concat(sinValor);
    }
    const semantica = (pieza.datos.extras &&
      pieza.datos.extras.columnas_semantica) || {};
    const sumas = {};
    for (const columna of pieza.datos.columnas || []) {
      if ((semantica[columna.nombre] || {}).agregacion !== "suma") continue;
      const valores = coincidencias
        .map((f) => Number(f[columna.nombre]))
        .filter((v) => Number.isFinite(v));
      if (valores.length) sumas[columna.nombre] = valores.reduce((a, b) => a + b, 0);
    }
    pintarFilasDetalle(pieza, coincidencias, coincidencias.length, sumas);
  }
  function enlazarPiezas(zona) {
    /* Flechas del grupo roving (corrección 3 F8 G4 p.1): una
       parada Tab por pieza y exploración por flechas dentro del
       grupo; la parada se mueve con el foco para volver a la
       misma opción al tabular de nuevo a la pieza. */
    zona.addEventListener("keydown", (evento) => {
      if (evento.__rovingTratado) return;
      const pasos = { ArrowRight: 1, ArrowDown: 1,
        ArrowLeft: -1, ArrowUp: -1 };
      if (!(evento.key in pasos) && evento.key !== "Home" &&
          evento.key !== "End") return;
      const boton = evento.target.closest &&
        evento.target.closest("[data-roving-grupo]");
      if (!boton) return;
      evento.__rovingTratado = true;
      const grupo = [...document.querySelectorAll(
        '[data-roving-grupo="' +
        CSS.escape(boton.dataset.rovingGrupo) + '"]')]
        .filter((nodo) => !nodo.disabled &&
          nodo.getClientRects().length);
      const indice = grupo.indexOf(boton);
      if (indice < 0 || grupo.length < 2) return;
      evento.preventDefault();
      evento.stopPropagation();
      const destino = evento.key === "Home" ? grupo[0]
        : evento.key === "End" ? grupo[grupo.length - 1]
        : grupo[(indice + pasos[evento.key] + grupo.length) %
            grupo.length];
      grupo.forEach((nodo) => {
        nodo.tabIndex = nodo === destino ? 0 : -1;
      });
      enfocarVisible(destino);
    });
    zona.querySelectorAll("[data-reintentar-pieza]").forEach((boton) =>
      boton.addEventListener("click", (evento) => {
        evento.stopPropagation();
        recalcularAfectadas([boton.dataset.reintentarPieza],
          "Reintento");
      }));
    zona.querySelectorAll("[data-pieza]").forEach((tarjeta) => {
      tarjeta.addEventListener("click", () => {
        PD.seleccionada = tarjeta.dataset.pieza;
        zona.querySelectorAll("[data-pieza]").forEach((otra) =>
          otra.classList.toggle("seleccionada", otra === tarjeta));
        pintarInspector();
      });
    });
    zona.querySelectorAll("[data-cruce-valor]").forEach((boton) => {
      const cruzar = (evento) => {
        evento.stopPropagation();
        const pieza = piezaPorId(boton.dataset.crucePieza);
        const receta = (pieza && pieza.opciones && pieza.opciones.arranque) || {};
        if (!receta.columna) return;
        /* Foco en el botón pulsado y de vuelta a su equivalente
           tras repintar: nunca a BODY (QA F3 G1). */
        boton.focus({ preventScroll: true });
        const etiquetaBoton = boton.getAttribute("aria-label");
        const promesa = boton.dataset.cruceValor === "Otros" &&
            esOtrosAgrupado(pieza)
          ? cruzarPorOtros(pieza, receta)
          : ponerCruce(
            receta.columna, boton.dataset.cruceValor, pieza.id);
        if (promesa && promesa.then) promesa.then(() => {
          if (document.activeElement !== document.body) return;
          const tarjeta = document.querySelector(
            '[data-pieza="' + CSS.escape(pieza.id) + '"]');
          const equivalente = tarjeta && [...tarjeta.querySelectorAll(
            "[data-cruce-valor]")].find((nodo) =>
            nodo.getAttribute("aria-label") === etiquetaBoton);
          if (equivalente) enfocarVisible(equivalente);
        });
      };
      enlazarActivacion(boton, cruzar);
    });
    zona.querySelectorAll("[data-geo-nivel]").forEach((boton) =>
      boton.addEventListener("click", (evento) => {
        evento.stopPropagation();
        const pieza = piezaPorId(boton.dataset.geoPieza);
        if (!pieza) return;
        const estadoGeo = PD.geoEstado.get(pieza.id) || {};
        if (boton.dataset.geoNivel === "comunidad") {
          PD.geoEstado.set(pieza.id, { nivel: "comunidad",
            comunidad: null, comunidadNombre: null,
            provincia: null, provinciaNombre: null });
        } else {
          estadoGeo.nivel = "provincia";
          estadoGeo.provincia = null;
          estadoGeo.provinciaNombre = null;
          PD.geoEstado.set(pieza.id, estadoGeo);
        }
        repintarPieza(pieza);
        anunciar("Mapa de «" + pieza.titulo + "»: " +
          (boton.dataset.geoNivel === "comunidad"
            ? "comunidades de España."
            : "provincias de " +
              (estadoGeo.comunidadNombre || "la comunidad") + "."));
      }));
    zona.querySelectorAll("[data-geo-ver]").forEach((boton) =>
      boton.addEventListener("click", (evento) => {
        evento.stopPropagation();
        const pieza = piezaPorId(boton.dataset.geoPieza);
        const fila = (PD.geoFilas.get(pieza.id) || [])[
          Number(boton.dataset.geoVer)];
        if (!pieza || !fila) return;
        profundizarGeo(pieza, fila);
      }));
    zona.querySelectorAll("[data-geo-filtrar]").forEach((boton) => {
      const filtrarGeo = (evento) => {
        evento.stopPropagation();
        const pieza = piezaPorId(boton.dataset.geoPieza);
        const fila = (PD.geoFilas.get(pieza.id) || [])[
          Number(boton.dataset.geoFiltrar)];
        const receta = (pieza && pieza.opciones &&
          pieza.opciones.arranque) || {};
        if (!pieza || !fila || !receta.columna) return;
        /* Foco en «Filtrar» y de vuelta a su equivalente tras
           repintar la pieza: nunca a BODY (QA F3 G1). */
        boton.focus({ preventScroll: true });
        const etiquetaBoton = boton.getAttribute("aria-label");
        const promesa = ponerCruce(receta.columna,
          fila.valoresOriginales[0], pieza.id,
          fila.valoresOriginales, fila.nombre);
        if (promesa && promesa.then) promesa.then(() => {
          if (document.activeElement !== document.body) return;
          const tarjeta = document.querySelector(
            '[data-pieza="' + CSS.escape(pieza.id) + '"]');
          const equivalente = tarjeta && [...tarjeta.querySelectorAll(
            "[data-geo-filtrar]")].find((nodo) =>
            nodo.getAttribute("aria-label") === etiquetaBoton);
          if (equivalente) enfocarVisible(equivalente);
        });
      };
      enlazarActivacion(boton, filtrarGeo);
    });
    zona.querySelectorAll("[data-asa-pieza]").forEach((asa) =>
      asa.addEventListener("keydown", (evento) => {
        const flechas = { ArrowLeft: [-1, 0], ArrowRight: [1, 0],
          ArrowUp: [0, -1], ArrowDown: [0, 1] };
        const paso = flechas[evento.key];
        if (!paso || !PD.editando) return;
        evento.preventDefault();
        evento.stopPropagation();
        const pieza = piezaPorId(asa.dataset.asaPieza);
        if (!pieza || pieza.bloqueada) {
          anunciar("Esta pieza está bloqueada: desbloquéala para moverla.");
          return;
        }
        const redimensiona = evento.shiftKey;
        /* Mover en la rejilla viva, como al arrastrar
           (parcial 3 QA Grupo 5 F3): mutar la posición y
           repintar el lienzo creaba solapes en la definición
           y GridStack al nacer empujaba piezas (la movida
           saltaba de fila, desplazaba la copia y hacia abajo
           no se movía). En la rejilla viva la pieza aterriza
           donde manda la flecha y las que estorban se corren
           declarándolo, sin solapar en silencio. */
        const antes = JSON.stringify(
          piezas().map((p) => p.posicion));
        const destino = redimensiona
          ? { w: Math.min(12 - pieza.posicion.x, Math.max(2,
                pieza.posicion.ancho + paso[0])),
              h: Math.min(12, Math.max(2,
                pieza.posicion.alto + paso[1])) }
          : { x: Math.min(12 - pieza.posicion.ancho,
                Math.max(0, pieza.posicion.x + paso[0])),
              y: Math.max(0, pieza.posicion.y + paso[1]) };
        const item = asa.closest(".grid-stack-item");
        fotoParaDeshacer();
        if (PD.rejilla && item) {
          PD.moviendoTeclado = true;
          try {
            PD.rejilla.update(item, destino);
          } finally {
            PD.moviendoTeclado = false;
          }
          document.querySelectorAll(
            "#dashboard-rejilla .grid-stack-item")
            .forEach((elemento) => {
              const otra = piezaPorId(
                elemento.getAttribute("gs-id"));
              const nodo = elemento.gridstackNode || {};
              if (otra && !otra.bloqueada &&
                  Number.isFinite(nodo.x)) {
                otra.posicion = { x: nodo.x, y: nodo.y,
                  ancho: nodo.w, alto: nodo.h };
              }
            });
        } else {
          if (redimensiona) {
            pieza.posicion.ancho = destino.w;
            pieza.posicion.alto = destino.h;
          } else {
            pieza.posicion.x = destino.x;
            pieza.posicion.y = destino.y;
          }
          pintarLienzo();
        }
        const despues = JSON.stringify(
          piezas().map((p) => p.posicion));
        if (despues === antes) {
          PD.historial.pop();
          actualizarDeshacer();
          anunciar("«" + pieza.titulo + "» ya está en el borde " +
            "de la rejilla: no se ha movido.");
          return;
        }
        marcarSucioSesion();
        pintarInspector();
        const movida = piezaPorId(pieza.id);
        const corridas = piezas().filter((p, indice) =>
          p.id !== pieza.id &&
          JSON.stringify(p.posicion) !==
            JSON.stringify(JSON.parse(antes)[indice])).length;
        anunciar("«" + pieza.titulo + "»: columna " +
          (movida.posicion.x + 1) + ", fila " + (movida.posicion.y + 1) +
          ", ancho " + movida.posicion.ancho + ", alto " +
          movida.posicion.alto + "." +
          (corridas
            ? " " + corridas + (corridas === 1
                ? " pieza que estorbaba se ha corrido"
                : " piezas que estorbaban se han corrido") +
              "; deshacer lo devuelve."
            : "") +
          " Cambios sin guardar en esta sesión.");
        reordenarRejillaPorPantalla();
        const nuevaAsa = document.querySelector(
          '[data-asa-pieza="' + CSS.escape(pieza.id) + '"]');
        if (nuevaAsa) enfocarVisible(nuevaAsa);
        requestAnimationFrame(ajustarTotalesVisibles);
      }));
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
    zona.querySelectorAll("[data-cifras-exactas]").forEach((boton) => {
      const abrir = (evento) => {
        evento.stopPropagation();
        abrirProcedencia(boton.dataset.cifrasExactas, boton);
      };
      boton.addEventListener("click", abrir);
      boton.addEventListener("keydown", (evento) => {
        if (evento.key === "Enter" || evento.key === " ") {
          evento.preventDefault();
          abrir(evento);
        }
      });
    });
    zona.querySelectorAll("[data-procedencia]").forEach((boton) => {
      boton.addEventListener("click", (evento) => {
        evento.stopPropagation();
        abrirProcedencia(boton.dataset.procedencia, boton);
      });
      /* F2-20: Enter y Espacio abren igual que el ratón, sin mover
         ni seleccionar la pieza al hacerlo. */
      boton.addEventListener("keydown", (evento) => {
        if (evento.key === "Enter" || evento.key === " ") {
          evento.preventDefault();
          evento.stopPropagation();
          abrirProcedencia(boton.dataset.procedencia, boton);
        }
      });
    });
    zona.querySelectorAll("[data-aviso-pieza]").forEach((boton) => {
      boton.addEventListener("click", (evento) => {
        evento.stopPropagation();
        abrirEditorAviso(boton.dataset.avisoPieza, boton);
      });
      boton.addEventListener("keydown", (evento) => {
        if (evento.key === "Enter" || evento.key === " ") {
          evento.preventDefault();
          evento.stopPropagation();
          abrirEditorAviso(boton.dataset.avisoPieza, boton);
        }
      });
    });
    zona.querySelectorAll("[data-completa]").forEach((boton) => {
      if (boton.dataset.enlazadoCompleta) return;
      boton.dataset.enlazadoCompleta = "1";
      const alternar = (evento) => {
        evento.stopPropagation();
        /* La tarjeta del propio icono: buscar por id encontraba
           el duplicado del lienzo tras repintar y el icono de la
           ampliada no salía (QA entera T5). */
        const tarjeta = boton.closest("[data-pieza]") ||
          document.querySelector(
            '[data-pieza="' + CSS.escape(boton.dataset.completa) + '"]');
        if (tarjeta) alternarPantallaCompleta(tarjeta);
      };
      boton.addEventListener("click", alternar);
      /* Enter y Espacio entran igual que el ratón (QA grupo 5,
         D3): sin depender del clic sintético del botón. */
      boton.addEventListener("keydown", (evento) => {
        if (evento.key === "Enter" || evento.key === " ") {
          evento.preventDefault();
          alternar(evento);
        }
      });
    });
    zona.querySelectorAll("[data-salir-completa]").forEach((boton) => {
      if (boton.dataset.enlazadoCompleta) return;
      boton.dataset.enlazadoCompleta = "1";
      boton.addEventListener("click", (evento) => {
        evento.stopPropagation();
        salirPantallaCompleta();
        anunciar("Has salido de la vista ampliada.");
      });
    });
    zona.querySelectorAll("[data-titulo-pieza]").forEach((entrada) =>
      entrada.addEventListener("change", () => {
        const titulo = entrada.value.trim();
        if (!titulo) { mensaje("mensaje-informes", "Pon un título a la pieza.", "fallo"); return; }
        cambiar((def) => {
          const destino = def.piezas.find((p) => p.id === entrada.dataset.tituloPieza);
          if (destino) {
            destino.titulo = titulo;
            destino.opciones = destino.opciones || {};
            if (destino.opciones.arranque) {
              destino.opciones.arranque.titulo_manual = true;
            } else {
              destino.opciones.titulo_manual = true;
            }
          }
        }, "Renombrar pieza");
      }));
    zona.querySelectorAll("[data-quitar-pieza]").forEach((boton) =>
      boton.addEventListener("click", () => {
        /* Sin confirmación nativa: hay deshacer en la sesión
           (F2-15). Solo lo irreversible pide confirmación. */
        const pieza = piezaPorId(boton.dataset.quitarPieza);
        quitarPieza(boton.dataset.quitarPieza);
        anunciar("«" + (pieza ? pieza.titulo : "La pieza") +
          "» quitada. Puedes deshacerlo con «Deshacer» o Ctrl+Z " +
          "en esta sesión de edición.");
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
    zona.querySelectorAll("[data-detalle-cifra]").forEach((boton) =>
      enlazarActivacion(boton, (evento) => {
        evento.stopPropagation();
        boton.focus({ preventScroll: true });
        bajarAlDetalle(boton.dataset.detalleCifra);
      }));
    zona.querySelectorAll("[data-detalle-contexto]").forEach((boton) =>
      enlazarActivacion(boton, (evento) => {
        evento.stopPropagation();
        boton.focus({ preventScroll: true });
        let contexto = null;
        if (boton.dataset.detalleColumna) {
          let valores = [];
          try {
            valores = JSON.parse(boton.dataset.detalleValores || "[]");
          } catch (e) { valores = []; }
          contexto = { columna: boton.dataset.detalleColumna, valores,
            ...(boton.dataset.detalleExcluir ? { excluir: true } : {}) };
        } else if (boton.dataset.detallePeriodo) {
          contexto = { periodo: boton.dataset.detallePeriodo };
        }
        bajarAlDetalle(boton.dataset.detalleContexto, contexto,
          boton.dataset.detalleEtiqueta,
          boton.dataset.detalleCifraTexto);
      }));
    zona.querySelectorAll("[data-cruce-periodo]").forEach((boton) => {
      const cruzarPeriodo = (evento) => {
        evento.stopPropagation();
        boton.focus({ preventScroll: true });
        const filtroPeriodo = (definicion().filtros || []).find((f) =>
          f.opciones && f.opciones.arranque &&
          f.opciones.arranque.rol === "filtro_periodo");
        if (!filtroPeriodo) return;
        const opcion = (filtroPeriodo.datos.opciones || []).find(
          (o) => String(o.valor) === boton.dataset.crucePeriodo);
        if (!opcion) return;
        const yaPuesto = String(filtroPeriodo.datos.seleccion) ===
          String(opcion.valor);
        aplicarInteraccion((def) => {
          const filtro = def.filtros.find(
            (f) => f.id === filtroPeriodo.id);
          if (filtro) {
            filtro.datos.seleccion = yaPuesto ? "todo" : opcion.valor;
          }
        }, afectadasArranque(null),
        yaPuesto ? "Filtro quitado: todo el periodo"
          : "Periodo " + opcion.etiqueta);
      };
      enlazarActivacion(boton, cruzarPeriodo);
    });
    zona.querySelectorAll(".pieza-detalle").forEach((detalle) =>
      detalle.addEventListener("toggle", () =>
        requestAnimationFrame(ajustarTotalesVisibles)));
    zona.querySelectorAll("[data-buscador-detalle]").forEach((entrada) => {
      let temporizador = null;
      entrada.addEventListener("input", () => {
        const pieza = piezaPorId(entrada.dataset.buscadorDetalle);
        if (!pieza || !pieza.datos) return;
        const estado = PD.detalleEstado.get(pieza.id) || {};
        PD.detalleEstado.set(pieza.id,
          { ...estado, buscado: entrada.value.trim() });
        clearTimeout(temporizador);
        temporizador = setTimeout(() => refrescarDetalle(pieza), 250);
      });
      entrada.addEventListener("search", () => {
        const pieza = piezaPorId(entrada.dataset.buscadorDetalle);
        if (pieza && entrada.value === "") {
          const estado = PD.detalleEstado.get(pieza.id) || {};
          PD.detalleEstado.set(pieza.id, { ...estado, buscado: "" });
          refrescarDetalle(pieza);
        }
      });
    });
    if (!zona.dataset.ordenDetalleEnlazado) {
      zona.dataset.ordenDetalleEnlazado = "1";
      const ordenarDesdeBoton = (boton) => {
        const pieza = piezaPorId(boton.dataset.ordenDetalle);
        if (!pieza) return;
        const estado = PD.detalleEstado.get(pieza.id) || {};
        const columna = boton.dataset.ordenColumna;
        const direccion = estado.orden &&
          estado.orden.columna === columna &&
          estado.orden.direccion === "asc" ? "desc" : "asc";
        PD.detalleEstado.set(pieza.id,
          { ...estado, orden: { columna, direccion } });
        refrescarDetalle(pieza).then(() => {
          const nuevo = document.querySelector(
            '[data-pieza="' + CSS.escape(pieza.id) + '"] ' +
            '.pieza-cuerpo>.tabla-envoltura ' +
            '[data-orden-columna="' + CSS.escape(columna) + '"]');
          if (nuevo && document.activeElement === document.body) {
            nuevo.focus({ preventScroll: true });
          }
        });
      };
      zona.addEventListener("click", (evento) => {
        if (evento.__ordenDetalleTratado) return;
        const boton = evento.target.closest("[data-orden-detalle]");
        if (!boton) return;
        evento.__ordenDetalleTratado = true;
        ordenarDesdeBoton(boton);
      });
      zona.addEventListener("keydown", (evento) => {
        /* Enter ordena (QA grupo 2, F2-7): la cabecera es botón
           nativo con aria-sort, pero Enter no llegaba al clic
           delegado; Espacio y ratón siguen por clic. preventDefault
           evita que el clic nativo de Enter ordene dos veces. */
        if (evento.key !== "Enter") return;
        if (evento.__ordenDetalleTratado) return;
        const boton = evento.target.closest &&
          evento.target.closest("[data-orden-detalle]");
        if (!boton) return;
        /* La tarjeta repintada y el lienzo delegan los dos: sin
           guarda, Enter ordenaba dos veces y anunciaba desc
           quedando asc (QA entera F2-7). */
        evento.__ordenDetalleTratado = true;
        evento.preventDefault();
        ordenarDesdeBoton(boton);
      });
    }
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
  /* D8 re-QA 0.11.103: la pieza añadida nacía bajo el pliegue
     y no se veía al añadirla. Se lleva la vista a ella y se
     marca; sigue sin guardar, como anuncia la barra. */
  function mostrarPiezaNueva(id) {
    PD.seleccionada = id;
    const llevar = () => {
      const tarjeta = document.querySelector(
        '[data-pieza="' + CSS.escape(id) + '"]');
      if (!tarjeta) return;
      tarjeta.scrollIntoView({ block: "center", behavior: "auto" });
      /* Foco en la pieza nueva (defecto 16 QA Grupo 5 F3):
         llevar la vista sin enfocar dejaba el foco en BODY
         al morir el botón de la propuesta; duplicar ya
         enfoca su copia. La segunda pasada solo repone si
         el foco sigue en BODY o en ella, sin robarlo. */
      if (!document.activeElement ||
          document.activeElement === document.body ||
          document.activeElement === tarjeta) {
        tarjeta.focus({ preventScroll: true });
      }
      tarjeta.classList.add("guia-destacada");
      setTimeout(() => tarjeta.classList.remove("guia-destacada"), 2400);
    };
    requestAnimationFrame(llevar);
    setTimeout(llevar, 350);
  }
  function mensajeFalloLimite(texto) {
    /* Corrección 6 G3 p.1: un aviso de límite que menciona la
       casa la enlaza en el propio mensaje, no manda a buscarla
       en Ajustes y ayuda. Sin mención, el mensaje de siempre. */
    if (String(texto).includes("«Qué promete ETLMaster»") &&
        typeof mensajeConAccion === "function") {
      mensajeConAccion("mensaje-informes", texto, "fallo",
        "Qué promete ETLMaster", abrirQuePromete);
    } else {
      mensaje("mensaje-informes", texto, "fallo");
    }
  }
  function rechazoPieza61() {
    /* G3 p.9: la pieza 61 se rechaza al añadirla en sesión, no al
       guardar; mismo texto en llano que el servidor, sin añadir
       nada ni marcar cambios sin guardar. */
    const maximo = Number(limitesPanel().piezas_por_panel) || 60;
    if (piezas().length < maximo) return false;
    const texto = "Un panel resumen admite hasta " + maximo +
      " piezas en una pantalla; quita una o parte el panel en " +
      "otro panel nuevo. El detalle vive fuera, en su tabla. " +
      "El porqué está en «Qué promete ETLMaster», en Ajustes " +
      "y ayuda. No se ha añadido nada.";
    mensajeFalloLimite(texto);
    anunciar(texto);
    return true;
  }
  function anadirPieza(pieza) {
    if (rechazoPieza61()) return false;
    cambiar((def) => { def.piezas.push(pieza); }, "Añadir pieza");
    PD.seleccionada = pieza.id;
    anunciar("Pieza «" + pieza.titulo + "» añadida al panel: " +
      "te llevo a ella. Cambios sin guardar en esta sesión.");
    mostrarPiezaNueva(pieza.id);
    return true;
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
    /* Catálogo cerrado desde columnas compatibles (F2-19):
       cada subtipo con su receta recalculable o explicación. */
    const arranqueCat = arranqueActual() || {};
    const perfilCat = arranqueCat.perfil || {};
    const columnasCat = perfilCat.columnas || [];
    const medidaCat = perfilCat.medida_principal || perfilCat.medida_media;
    const dimensionesCat = columnasCat.filter((c) => (c.utilizable ?? c.sana) &&
      ["categorica", "geografica", "booleana"].includes(c.rol));
    const geoCat = columnasCat.find((c) => (c.utilizable ?? c.sana) && c.rol === "geografica");
    const numericasCat = columnasCat.filter((c) => (c.utilizable ?? c.sana) &&
      c.rol === "numerica" && c.agregacion === "suma");
    const anilloCat = dimensionesCat.find((c) =>
      c.cardinalidad >= 2 && c.cardinalidad <= 6);
    const compatCat = {
      linea: perfilCat.temporal && medidaCat ? null
        : "Línea necesita una columna de fecha sana y una cifra.",
      barras: dimensionesCat.length && medidaCat ? null
        : "Barras necesita una categoría y una cifra.",
      anillo: anilloCat && medidaCat ? null
        : "Anillo necesita una categoría de 2 a 6 valores y una cifra.",
      barras_apiladas: dimensionesCat.length >= 2 && medidaCat ? null
        : "Apiladas necesita dos categorías y una cifra.",
      dispersion: numericasCat.length >= 2 ? null
        : "Dispersión necesita dos cifras distintas.",
      mapa: geoCat && medidaCat ? null
        : "Mapa necesita una columna geográfica (provincia, ciudad, municipio…) y una cifra.",
      mapa_calor: dimensionesCat.length >= 2 && medidaCat ? null
        : "Mapa de calor necesita dos categorías y una cifra.",
    };
    const motivosCat = [];
    dialogo.querySelectorAll("[data-anadir-grafico]").forEach((boton) => {
      const subtipo = boton.dataset.anadirGrafico;
      const motivo = compatCat[subtipo];
      boton.disabled = Boolean(motivo);
      boton.title = motivo || "Se calcula desde tu salida final";
      if (motivo) motivosCat.push(motivo);
      boton.onclick = () => {
        if (motivo) return;
        const dimension = perfilCat.dimension_explica ||
          (dimensionesCat[0] && dimensionesCat[0].nombre);
        const segunda = dimensionesCat.find((c) =>
          c.nombre !== dimension);
        const receta = {
          rol: "grafico_manual", subtipo,
          salida_id: perfilCat.salida_id, medida: medidaCat,
          agregacion: (columnasCat.find((c) => c.nombre === medidaCat) || {})
            .agregacion || "suma",
        };
        const llano = (nombre) => String(nombre || "").replaceAll("_", " ");
        let titulo = "¿Qué dice el gráfico?";
        if (subtipo === "linea") {
          titulo = "¿Cómo va " + llano(medidaCat) + " en el tiempo?";
        } else if (subtipo === "dispersion") {
          receta.medida = numericasCat[0].nombre;
          receta.columna = numericasCat[1].nombre;
          titulo = "¿" + llano(numericasCat[0].nombre) + " frente a " +
            llano(numericasCat[1].nombre) + "?";
        } else if (subtipo === "mapa") {
          receta.columna = geoCat.nombre;
          titulo = "¿Dónde pasa? Mapa por comunidades";
        } else if (subtipo === "anillo") {
          receta.columna = anilloCat.nombre;
          titulo = "¿Parte del todo por " + llano(anilloCat.nombre) + "?";
        } else {
          receta.columna = dimension;
          titulo = "¿Cómo se reparte por " + llano(dimension) + "?";
          if (["barras_apiladas", "mapa_calor"].includes(subtipo)) {
            receta.columna2 = segunda.nombre;
            titulo = subtipo === "mapa_calor"
              ? "¿Cómo cruzan " + llano(dimension) + " y " +
                llano(segunda.nombre) + "?"
              : "¿Cómo se compone " + llano(dimension) + " por " +
                llano(segunda.nombre) + "?";
          }
        }
        if (!PD.editando) entrarEdicion();
        const piezaNueva = {
          id: idNuevo("grafico-" + subtipo), tipo: "grafico",
          titulo, posicion: huecoLibre(6, 4), bloqueada: false,
          informe_id: null, datos: {},
          opciones: { arranque: receta,
            procedencia: "Sale de tu salida final. Cálculo: gráfico " +
              subtipo.replaceAll("_", " ") + " desde las columnas " +
              [receta.columna, receta.columna2, receta.medida]
                .filter(Boolean).join(", ") + "." },
        };
        anadirPieza(piezaNueva);
        dialogo.close();
        recalcularAfectadas([piezaNueva.id],
          "Gráfico añadido desde tus columnas");
      };
    });
    const zonaMotivos = $("catalogo-dashboard-graficos-motivos");
    if (zonaMotivos) zonaMotivos.textContent = motivosCat.join(" ");
    /* Pieza en espera de R: con R listo no se añade un aviso
       que diría «falta R» mintiendo; se dice el camino real. */
    const botonR = dialogo.querySelector(
      '[data-anadir-propia="espera_r"]');
    const notaR = $("catalogo-dashboard-r-nota");
    const estadoR = estadoRDashboard();
    const rListo = estadoR && estadoR.disponible &&
      estadoR.estado === "listo";
    if (botonR) {
      botonR.disabled = Boolean(rListo);
      botonR.title = rListo
        ? "R listo: construye el contraste en el banco y envíalo aquí"
        : "Añade la pieza en espera ámbar, sin cifra inventada";
    }
    if (notaR) {
      notaR.textContent = rListo
        ? "R listo en este equipo: construye el contraste en " +
          "el banco de «4 · Salida e informes» y envíalo a este panel."
        : "El contraste se construye en el banco de «4 · " +
          "Salida e informes» y se envía aquí. Sin R, su pieza " +
          "queda en espera en ámbar, sin cifra inventada; " +
          "puedes añadirla ya desde aquí.";
    }
    if (!estadoR && typeof comprobarAvisoPermanenteR === "function") {
      comprobarAvisoPermanenteR().then(() => {
        pintarBandaR();
        if (dialogo.open) abrirCatalogo();
      }).catch(() => {});
    }
    abrirDialogoDashboard(dialogo);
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
      /* Pieza en espera de R alcanzable desde el catálogo
         (QA 0.11.95): aviso ámbar guardable, sin cifra
         inventada; el contraste se construye en el banco. */
      espera_r: { tipo: "texto",
        titulo: "Contraste estadístico (en espera de R)",
        posicion: huecoLibre(6, 3),
        datos: { avisos: [], supuestos: [], resumen: null,
          cuentas: null, cifra: null,
          texto: "En espera: falta R. El contraste estadístico " +
            "se construye en el banco de «4 · Salida e informes» " +
            "y se envía a este panel; sin R esta pieza espera " +
            "en ámbar, sin cifra inventada. El resto del panel " +
            "funciona perfecto sin R.",
          aviso: true, motivo: "espera_r", nivel: "ambar" } },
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

  /* ---------- Modificar pieza: cifras desde la edición ---------- */
  function esArranque(pieza) {
    return Boolean(pieza.opciones && pieza.opciones.arranque &&
      pieza.opciones.arranque.rol);
  }
  /* Grupo 5 · G5A: inspector flotante opaco adaptativo. Todo
     Modificar en un sitio —medida, agregación, formato,
     comparación, título automático/manual y procedencia— sin
     reflujo del lienzo; aplicar recalcula solo la pieza y queda
     como cambio sin guardar de la sesión (sin autosave). */
  let focoAntesInspector = null;
  let selectorFocoInspector = null;
  function cerrarInspector() {
    const dialogo = $("dialogo-modificar-pieza");
    if (dialogo && dialogo.open) dialogo.close();
    devolverFocoSinCaerEnBody(focoAntesInspector,
      selectorFocoInspector);
    focoAntesInspector = null;
    selectorFocoInspector = null;
  }
  function camposTituloInspector(pieza) {
    const receta = (pieza.opciones && pieza.opciones.arranque) || {};
    const manual = Boolean(receta.titulo_manual ||
      (pieza.opciones && pieza.opciones.titulo_manual));
    const automatico = (pieza.datos && pieza.datos.extras &&
      pieza.datos.extras.titulo_automatico) || "";
    return '<label>Título<input id="modificar-titulo" maxlength="200" value="' +
      escapar(pieza.titulo) + '"></label>' +
      '<label class="casilla"><input type="checkbox" ' +
      'id="modificar-titulo-automatico"' + (manual ? "" : " checked") +
      (automatico ? "" : " disabled") +
      '> Título automático' +
      (automatico
        ? " (dice lo que calcula: «" + escapar(automatico) + "»)"
        : " (esta pieza no tiene título automático)") +
      "</label>" +
      '<p class="suave">Si escribes el título a mano, se respeta ' +
      "aunque cambies la medida; con el automático, se actualiza " +
      "con la cifra.</p>";
  }
  function abrirModificar(piezaId) {
    const pieza = piezaPorId(piezaId);
    if (!pieza) return;
    if (!PD.editando) entrarEdicion();
    PD.seleccionada = piezaId;
    document.querySelectorAll("[data-pieza]").forEach((otra) =>
      otra.classList.toggle("seleccionada",
        otra.dataset.pieza === piezaId));
    selectorFocoInspector =
      '[data-modificar="' + CSS.escape(piezaId) + '"]';
    focoAntesInspector = document.querySelector(
      selectorFocoInspector) || document.activeElement;
    const dialogo = $("dialogo-modificar-pieza");
    const datos = pieza.datos || {};
    let campos = "";
    if (pieza.informe_id) {
      /* Modificar desde su productor: la cifra no se teclea aquí;
         se va a la pieza del banco que la produce o se actualiza
         la tarjeta desde esa pieza. */
      const informe = informeDe(pieza);
      campos = '<p class="suave">La cifra la calcula su pieza del ' +
        "banco (su productor): aquí cambias su título, su sitio y su " +
        "tamaño; la cifra se cambia en el banco.</p>" +
        (informe && informe.pieza_id
          ? '<span class="fila-botones">' +
            '<button type="button" class="boton secundario" ' +
            'data-productor-banco="' + escapar(informe.pieza_id) +
            '">Editar en el banco</button>' +
            '<button type="button" class="boton secundario" ' +
            'data-productor-actualizar="' + escapar(informe.pieza_id) +
            '">Actualizar desde el banco</button></span>'
          : '<p class="suave">Este resultado no viene de una pieza ' +
            "del banco: se edita en su informe.</p>") +
        camposTituloInspector(pieza);
    } else if (esArranque(pieza)) {
      /* Pieza de la salida: medida, columna, agregación, formato y
         comparación viven en su receta y el servidor recalcula de
         verdad al aplicar (nunca se teclea una cifra sobre datos
         reales). Solo se ofrece lo que el productor sabe calcular
         con estas columnas. */
      const receta = pieza.opciones.arranque;
      const rol = receta.rol === "grafico_manual"
        ? { linea: "tendencia", barras: "desglose", anillo: "desglose",
            mapa: "geo", dispersion: "dispersion",
            barras_apiladas: "barras_apiladas",
            mapa_calor: "mapa_calor" }[receta.subtipo] || "desglose"
        : receta.rol;
      const perfil = (arranqueActual() || {}).perfil || {};
      const columnas = perfil.columnas || [];
      /* Solo columnas sanas elegibles: la rota (80 % huecos) no
         se ofrece como medida ni dimensión (QA entera F2-16).
         Si la actual ya es la rota, se enseña marcada para que
         se vea qué hay, sin ofrecer otras rotas. */
      const medidaActualPrevia = receta.medida ||
        perfil.medida_principal || perfil.medida_media;
      const medidas = columnas.filter((c) =>
        c.rol === "numerica" && ["suma", "media", "porcentaje"]
          .includes(c.agregacion || "suma") &&
        ((c.utilizable ?? c.sana) || c.nombre === medidaActualPrevia));
      const dimensiones = columnas.filter((c) =>
        ["categorica", "geografica", "booleana", "identificador"]
          .includes(c.rol) &&
        ((c.utilizable ?? c.sana) || c.nombre === receta.columna ||
          c.nombre === receta.columna2));
      const opciones = (lista, elegida) => lista.map((c) =>
        '<option value="' + escapar(c.nombre) + '"' +
        ' data-es-dinero="' + String(Boolean(c.es_dinero)) + '"' +
        ' data-tipo="' + escapar(c.tipo || "") + '"' +
        (c.nombre === elegida ? " selected" : "") + ">" +
        escapar(c.nombre_llano || c.nombre.replaceAll("_", " ")) +
        (c.descartadas
          ? " (con " + c.descartadas + " filas descartadas)"
          : c.sana ? "" : " (rota: " +
            Math.round(c.pct_vacios || 0) + " % vacía)") +
        "</option>").join("");
      const conAgregacion = ["indicador_medida", "indicador_media",
        "indicador_maximo", "tendencia", "desglose",
        "segunda_dimension", "geo", "booleana_grafico",
        "barras_apiladas", "mapa_calor"].includes(rol);
      const esIndicador = rol.startsWith("indicador");
      const medidaActual = receta.medida || perfil.medida_principal ||
        perfil.medida_media;
      const columnaMedida = columnas.find((c) => c.nombre === medidaActual) || {};
      const agregacionActual = receta.agregacion ||
        (rol === "indicador_media" ? "media"
          : rol === "indicador_maximo" ? "maximo"
          : columnaMedida.agregacion || "suma");
      const esNotaOPorcentaje = ["media", "porcentaje"]
        .includes(columnaMedida.agregacion);
      const agregaciones = [
        ["suma", "Suma"], ["media", "Media por fila"],
        ["conteo", "Conteo de filas con valor"],
        ["maximo", "Mayor valor"], ["minimo", "Menor valor"],
      ].filter(([valor]) => !(valor === "suma" && esNotaOPorcentaje));
      const formatoActual = receta.formato ||
        (agregacionActual === "porcentaje" ||
          columnaMedida.tipo === "porcentaje" ? "porcentaje"
          : columnaMedida.es_dinero ? "moneda" : "numero");
      const compReceta = receta.comparacion || {};
      campos = '<p class="suave">Esta cifra sale de tu salida final. ' +
        "Cambia lo que quieras y se recalcula de verdad al aplicar; " +
        "queda como cambio sin guardar de esta sesión" +
        (PD.sucioSesion
          ? " (ya tienes otros cambios sin guardar y siguen así)"
          : "") + ".</p>" +
        camposTituloInspector(pieza) +
        (conAgregacion && medidas.length
          ? '<label>Medida<select id="modificar-medida"' +
            (medidas.length === 1 ? " disabled" : "") + ">" +
            opciones(medidas, medidaActual) + "</select></label>" +
            (medidas.length === 1
              ? '<p class="suave">Solo hay una cifra que se puede ' +
                "agregar en tu salida: no hay otra medida que elegir.</p>"
              : "")
          : "") +
        (receta.columna !== undefined && dimensiones.length &&
          rol !== "dispersion"
          ? '<label>Columna<select id="modificar-columna">' +
            opciones(dimensiones, receta.columna) + "</select></label>"
          : "") +
        (receta.columna2 !== undefined && dimensiones.length
          ? '<label>Segunda columna<select id="modificar-columna2">' +
            opciones(dimensiones, receta.columna2) + "</select></label>"
          : "") +
        (rol === "dispersion" && medidas.length > 1
          ? '<label>Medida (eje vertical)<select id="modificar-medida">' +
            opciones(medidas, medidaActual) + "</select></label>" +
            '<label>Otra cifra (eje horizontal)' +
            '<select id="modificar-columna">' +
            opciones(medidas, receta.columna) + "</select></label>"
          : "") +
        (conAgregacion
          ? '<label>Agregación<select id="modificar-agregacion">' +
            agregaciones.map(([valor, etiqueta]) =>
              '<option value="' + valor + '"' +
              (agregacionActual === valor ||
                (valor === "media" && agregacionActual === "porcentaje")
                ? " selected" : "") + ">" + etiqueta + "</option>").join("") +
            "</select></label>" +
            (esNotaOPorcentaje
              ? '<p class="suave">Es una nota o un porcentaje: no se ' +
                "suma, se promedia o se cuenta.</p>" : "") +
            '<p class="suave" id="modificar-formato-aviso" ' +
            'role="status" hidden></p>' +
            '<label>Formato<select id="modificar-formato">' +
            [["numero", "Número"], ["moneda", "Moneda €"],
             ["porcentaje", "Porcentaje %"]]
              .filter(([valor]) => valor !== "porcentaje" ||
                columnaMedida.tipo === "porcentaje" ||
                agregacionActual === "porcentaje")
              .map(([valor, etiqueta]) =>
                '<option value="' + valor + '"' +
                (formatoActual === valor ? " selected" : "") + ">" +
                etiqueta + "</option>").join("") +
            "</select></label>"
          : '<p class="suave">Esta pieza no agrega una medida: ' +
            "enseña lo que dice su procedencia.</p>") +
        (esIndicador
          ? '<label>Comparación<select id="modificar-comparacion">' +
            [["periodo_anterior", "Periodo anterior"],
             ["objetivo", "Frente a un objetivo"],
             ["ninguna", "Sin comparación"]]
              .map(([valor, etiqueta]) =>
                '<option value="' + valor + '"' +
                ((compReceta.modo || "periodo_anterior") === valor
                  ? " selected" : "") + ">" + etiqueta + "</option>").join("") +
            "</select></label>" +
            '<label>Objetivo<input id="modificar-objetivo" type="number" ' +
            'step="any" value="' +
            escapar(String(compReceta.objetivo ?? "")) +
            '" placeholder="Cifra del objetivo"></label>' +
            '<p class="suave">La comparación de esta pieza manda ' +
            "sobre la comparación general del panel.</p>"
          : "");
    } else if (pieza.tipo === "texto") {
      campos = camposTituloInspector(pieza) +
        '<label>Texto<textarea id="modificar-texto" rows="4">' +
        escapar(datos.texto || "") + "</textarea></label>";
    } else if (pieza.tipo === "alerta") {
      campos = camposTituloInspector(pieza) +
        '<label>Nivel<select id="modificar-nivel">' +
        ["verde", "ambar", "rojo"].map((nivel) =>
          '<option value="' + nivel + '"' +
          (datos.nivel === nivel ? " selected" : "") + ">" + nivel + "</option>").join("") +
        '</select></label><label>Mensaje<input id="modificar-mensaje" value="' +
        escapar(datos.mensaje || "") + '"></label>' +
        '<label>Detalle<input id="modificar-detalle" value="' +
        escapar(datos.detalle || "") + '"></label>';
    } else if (pieza.tipo === "indicador") {
      const modoManual = pieza.opciones &&
        pieza.opciones.ocultar_comparacion ? "ninguna"
        : /objetivo/.test((datos.comparacion || {}).etiqueta || "")
          ? "objetivo" : "periodo_anterior";
      campos = camposTituloInspector(pieza) +
        '<label>Valor<input id="modificar-valor" type="number" step="any" value="' +
        escapar(String(datos.valor ?? 0)) + '"></label>' +
        '<label>Comparación<select id="modificar-comparacion">' +
        [["periodo_anterior", "Periodo anterior"],
         ["objetivo", "Frente a un objetivo"],
         ["ninguna", "Sin comparación"]]
          .map(([valor, etiqueta]) =>
            '<option value="' + valor + '"' +
            (modoManual === valor ? " selected" : "") + ">" +
            etiqueta + "</option>").join("") +
        "</select></label>" +
        '<label>Valor anterior u objetivo<input id="modificar-anterior" ' +
        'type="number" step="any" value="' +
        escapar(String((datos.comparacion || {}).valor_anterior ?? 0)) + '"></label>' +
        '<label>Etiqueta<input id="modificar-etiqueta" value="' +
        escapar(datos.etiqueta || "") + '"></label>' +
        '<label>Formato<select id="modificar-formato">' +
        [["numero", "Número"], ["moneda", "Moneda €"],
         ["porcentaje", "Porcentaje %"]].map(([valor, etiqueta]) =>
          '<option value="' + valor + '"' +
          (datos.formato === valor ? " selected" : "") + ">" + etiqueta +
          "</option>").join("") + "</select></label>";
    } else if (pieza.tipo === "grafico") {
      const puntos = datos.puntos || [];
      campos = camposTituloInspector(pieza) +
        '<label>Tipo de gráfico<select id="modificar-tipo-grafico">' +
        [["linea", "Línea"], ["barras", "Barras"],
         ["barras_apiladas", "Barras apiladas"], ["anillo", "Anillo"]]
          .map(([valor, etiqueta]) =>
            '<option value="' + valor + '"' +
            (datos.tipo_grafico === valor ? " selected" : "") + ">" +
            etiqueta + "</option>").join("") + "</select></label>" +
        '<p class="suave">Cifras del gráfico: cambia cada valor.</p>' +
        puntos.map((punto, indice) =>
          "<label>" + escapar(String(punto.x)) +
          '<input type="number" step="any" data-modificar-punto="' +
          indice + '" value="' + escapar(String(punto.y ?? 0)) +
          '"></label>').join("");
    } else if (pieza.tipo === "tabla") {
      const columnas = (datos.columnas || []).map((c) =>
        typeof c === "string" ? { nombre: c } : c);
      const filas = datos.filas || [];
      campos = camposTituloInspector(pieza) +
        '<p class="suave">Cifras de la tabla: cambia cada celda.</p>' +
        filas.map((fila, indiceFila) =>
          columnas.map((columna) =>
            "<label>" + escapar(columna.nombre) + " · fila " +
            (indiceFila + 1) + '<input data-modificar-celda="' +
            indiceFila + "|" + escapar(columna.nombre) + '" value="' +
            escapar(String(fila[columna.nombre] ?? "")) + '"></label>'
          ).join("")).join("");
    } else {
      campos = camposTituloInspector(pieza) +
        '<p class="suave">Esta pieza se compone moviéndola, ' +
        "redimensionándola, bloqueándola y renombrándola.</p>";
    }
    $("modificar-pieza-campos").innerHTML = campos;
    const exacta = tablaExactaPieza(pieza);
    $("modificar-pieza-procedencia").innerHTML =
      "<h3>De dónde sale</h3><p>" + escapar(textoProcedencia(pieza)) +
      "</p>" +
      (exacta && (exacta.filas || []).length
        ? '<p><strong>Tabla exacta (' + exacta.filas.length +
          ' filas)' + escapar(notaTablaExacta(pieza)) +
          '</strong></p><div class="tabla-envoltura" tabindex="0" ' +
          'role="region" aria-label="Tabla exacta de «' +
          escapar(pieza.titulo) + '»">' +
          tablaHtmlDetalle(exacta.columnas, exacta.filas,
            (datos.extras || {}).columnas_semantica,
            { caption: "Cifras exactas de «" + pieza.titulo +
              "» (" + exacta.filas.length + " filas)" }) + "</div>"
        : "");
    const campoTitulo = $("modificar-titulo");
    const casillaAuto = $("modificar-titulo-automatico");
    if (campoTitulo && casillaAuto) {
      campoTitulo.addEventListener("input", () => {
        if (campoTitulo.value.trim() !== pieza.titulo) {
          casillaAuto.checked = false;
        }
      });
    }
    /* Formato coherente al cambiar medida o agregación (QA grupo
       5, D4): unidades no heredan el € de importe en silencio. Se
       ajusta y se avisa; después se puede re-elegir a mano. */
    const selMedida = $("modificar-medida");
    const selAgregacion = $("modificar-agregacion");
    const selFormato = $("modificar-formato");
    const avisoFormato = $("modificar-formato-aviso");
    if (selMedida && selFormato && avisoFormato) {
      const ajustarFormato = () => {
        const opcion = selMedida.selectedOptions[0];
        if (!opcion) return;
        const coherente =
          (selAgregacion && selAgregacion.value === "conteo")
            ? "numero"
            : opcion.dataset.tipo === "porcentaje" ? "porcentaje"
            : opcion.dataset.esDinero === "true" ? "moneda" : "numero";
        if (![...selFormato.options].some((o) => o.value === coherente)) {
          const nueva = document.createElement("option");
          nueva.value = coherente;
          nueva.textContent = coherente === "porcentaje"
            ? "Porcentaje %" : coherente === "moneda" ? "Moneda €" : "Número";
          selFormato.appendChild(nueva);
        }
        if (selFormato.value !== coherente) {
          selFormato.value = coherente;
          avisoFormato.textContent = "Formato ajustado a «" +
            selFormato.selectedOptions[0].textContent + "» para «" +
            opcion.textContent.trim() + "»: no hereda el formato de " +
            "la medida anterior. Puedes cambiarlo aquí mismo.";
          avisoFormato.hidden = false;
        }
      };
      selMedida.addEventListener("change", ajustarFormato);
      if (selAgregacion) {
        selAgregacion.addEventListener("change", ajustarFormato);
      }
      selFormato.addEventListener("change", () => {
        avisoFormato.hidden = true;
      });
    }
    const botonBanco = dialogo.querySelector("[data-productor-banco]");
    if (botonBanco) botonBanco.addEventListener("click", () => {
      cerrarInspector();
      estado.bancoPiezaPendiente = botonBanco.dataset.productorBanco;
      mostrarEtapa("salida");
      anunciar("Estás en el banco, en la pieza que produce esta " +
        "cifra. Al cambiarla, vuelve al Dashboard y pulsa " +
        "«Actualizar desde el banco» en Modificar.");
    });
    const botonActualizar = dialogo.querySelector(
      "[data-productor-actualizar]");
    if (botonActualizar) botonActualizar.addEventListener(
      "click", async () => {
        /* Corrección 10 F8 G4 p.2/3 (vecino): aria-disabled y no
           disabled, patrón «Actualizar ahora»: deshabilitar el
           botón enfocado echaba el foco a BODY durante la espera. */
        if (botonActualizar.getAttribute("aria-disabled") ===
            "true") return;
        botonActualizar.setAttribute("aria-disabled", "true");
        botonActualizar.textContent = "Actualizando desde el banco…";
        try {
          const respuesta = await apiJson(
            "/api/proyectos/" + encodeURIComponent(estado.proyectoId) +
              "/banco/piezas/" +
              encodeURIComponent(botonActualizar.dataset.productorActualizar) +
              "/enviar-dashboard",
            "POST", {});
          cerrarInspector();
          anunciar(respuesta.mensaje ||
            "Tarjeta actualizada desde su pieza del banco.");
          await cargarInformes();
        } catch (error) {
          botonActualizar.removeAttribute("aria-disabled");
          botonActualizar.textContent = "Actualizar desde el banco";
          mensaje("mensaje-informes",
            "No se ha podido actualizar desde el banco: " +
            error.message, "fallo");
        }
      });
    $("modificar-pieza-titulo").textContent = "Modificar «" + pieza.titulo + "»";
    dialogo.dataset.pieza = piezaId;
    cerrarMenus();
    cerrarProcedencia();
    if (!dialogo.open) dialogo.show();
    dialogo.scrollTop = 0;
    const tarjeta = document.querySelector(
      '[data-pieza="' + CSS.escape(piezaId) + '"]');
    posicionarFlotante(dialogo, tarjeta);
    const primero = dialogo.querySelector(
      "#modificar-titulo, select, input, textarea");
    if (primero) primero.focus({ preventScroll: true });
  }
  function aplicarTituloInspector(destino) {
    const titulo = $("modificar-titulo");
    const automatico = $("modificar-titulo-automatico");
    if (!titulo) return;
    destino.opciones = destino.opciones || {};
    const esAuto = Boolean(automatico && automatico.checked &&
      !automatico.disabled);
    if (destino.opciones.arranque) {
      destino.opciones.arranque.titulo_manual = !esAuto;
    } else {
      destino.opciones.titulo_manual = !esAuto;
    }
    if (!esAuto && titulo.value.trim()) destino.titulo = titulo.value.trim();
  }
  async function guardarModificar() {
    const dialogo = $("dialogo-modificar-pieza");
    const piezaId = dialogo.dataset.pieza;
    const pieza = piezaPorId(piezaId);
    if (!pieza) { cerrarInspector(); return false; }
    if (esArranque(pieza) && !pieza.informe_id) {
      const medida = $("modificar-medida");
      const columna = $("modificar-columna");
      const columna2 = $("modificar-columna2");
      const agregacion = $("modificar-agregacion");
      const formato = $("modificar-formato");
      const comparacion = $("modificar-comparacion");
      const objetivo = $("modificar-objetivo");
      if (comparacion && comparacion.value === "objetivo" &&
          (!objetivo || objetivo.value.trim() === "" ||
            !Number.isFinite(Number(objetivo.value)))) {
        mensaje("mensaje-informes",
          "Pon la cifra del objetivo para comparar contra él.", "fallo");
        if (objetivo) objetivo.focus();
        return false;
      }
      /* Solo esta pieza (parciales 6 y 17 QA Grupo 5 F3):
         cambiar() repintaba el lienzo entero y recreaba los
         nodos de las demás piezas. Se muta la receta, se
         repinta solo esta tarjeta y se recalcula solo ella;
         el resto ni se toca ni parpadea. */
      const crucePuesto = interaccionActual().cruce;
      const recetaAntes = (pieza.opciones &&
        pieza.opciones.arranque) || {};
      const casabaConCruce = Boolean(crucePuesto &&
        crucePuesto.pieza_id === piezaId &&
        recetaAntes.columna === crucePuesto.columna &&
        recetaAntes.rol !== "geo" &&
        recetaAntes.subtipo !== "mapa");
      fotoParaDeshacer();
      aplicarTituloInspector(pieza);
      const receta = pieza.opciones.arranque;
      if (medida && !medida.disabled) receta.medida = medida.value;
      if (columna) receta.columna = columna.value;
      if (columna2) receta.columna2 = columna2.value;
      if (agregacion) receta.agregacion = agregacion.value;
      if (formato) receta.formato = formato.value;
      if (comparacion) {
        receta.comparacion = comparacion.value === "objetivo"
          ? { modo: "objetivo", objetivo: Number(objetivo.value) }
          : { modo: comparacion.value };
      }
      marcarSucioSesion();
      pintarPropuestas();
      repintarPieza(pieza);
      pintarInspector();
      cerrarInspector();
      const recalculada = await recalcularAfectadas([piezaId],
        "Cifra recalculada desde tu salida");
      pintarEstadoSesion();
      if (recalculada !== false) {
        /* Descasado declarado (parcial 6): la origen que deja
           de desglosar por la columna del cruce pasa a
           mirarlo como el resto, y se dice; si vuelve a
           desglosar por ella, enseña su reparto entero. */
        const casaConCruce = Boolean(crucePuesto &&
          crucePuesto.pieza_id === piezaId &&
          receta.columna === crucePuesto.columna &&
          receta.rol !== "geo" && receta.subtipo !== "mapa");
        const filtroCruce = crucePuesto
          ? String(crucePuesto.columna).replaceAll("_", " ") +
            " = " + (crucePuesto.etiqueta || crucePuesto.valor)
          : "";
        anunciar("Pieza modificada. Cambios sin guardar en esta " +
          "sesión: el deshacer sigue disponible." +
          (casabaConCruce && !casaConCruce
            ? " Ya no desglosa por " +
              String(crucePuesto.columna).replaceAll("_", " ") +
              ", así que el filtro " + filtroCruce +
              " también le aplica: sus cifras son las de ese " +
              "filtro, como el resto del panel."
            : !casabaConCruce && casaConCruce
              ? " Vuelve a desglosar por " +
                String(crucePuesto.columna).replaceAll("_", " ") +
                ": enseña todo su reparto con el filtro " +
                filtroCruce + " marcado, sin recortarse."
              : ""));
      }
      return true;
    }
    /* Manual también solo esta pieza (parcial 17): sin
       repintar el lienzo entero por cambiar un texto. */
    fotoParaDeshacer();
    {
      const destino = pieza;
      aplicarTituloInspector(destino);
      if (destino.informe_id) {
        /* Solo el título: su contenido lo calcula su productor. */
      } else if (destino.tipo === "texto") {
        destino.datos = { ...destino.datos,
          texto: $("modificar-texto").value };
      } else if (destino.tipo === "alerta") {
        destino.datos = { ...destino.datos,
          nivel: $("modificar-nivel").value,
          mensaje: $("modificar-mensaje").value,
          detalle: $("modificar-detalle").value || null };
      } else if (destino.tipo === "grafico") {
        const puntos = (destino.datos.puntos || []).map((punto, indice) => {
          const entrada = dialogo.querySelector(
            '[data-modificar-punto="' + indice + '"]');
          return { ...punto,
            y: entrada ? Number(entrada.value) : punto.y };
        });
        destino.datos = { ...destino.datos,
          tipo_grafico: $("modificar-tipo-grafico").value, puntos };
      } else if (destino.tipo === "tabla") {
        const columnas = (destino.datos.columnas || []).map((c) =>
          typeof c === "string" ? { nombre: c } : c);
        const filas = (destino.datos.filas || []).map((fila, indiceFila) => {
          const nueva = { ...fila };
          for (const columna of columnas) {
            const entrada = dialogo.querySelector(
              '[data-modificar-celda="' + indiceFila + "|" +
              CSS.escape(columna.nombre) + '"]');
            if (entrada) {
              const numero = Number(entrada.value.replace(",", "."));
              nueva[columna.nombre] =
                entrada.value.trim() !== "" && !Number.isNaN(numero) &&
                columna.tipo !== "texto"
                  ? numero : entrada.value;
            }
          }
          return nueva;
        });
        destino.datos = { ...destino.datos, filas };
      } else if (destino.tipo === "indicador") {
        const valor = Number($("modificar-valor").value);
        const anterior = Number($("modificar-anterior").value);
        const formato = $("modificar-formato").value;
        const modo = $("modificar-comparacion").value;
        const decimales = formato === "porcentaje" ? 1 : 2;
        const formatear = (n, conSigno) => n.toLocaleString("es-ES", {
          minimumFractionDigits: decimales, maximumFractionDigits: decimales,
          useGrouping: "always",
          signDisplay: conSigno ? "always" : "auto" }) +
          (formato === "moneda" ? " €" : formato === "porcentaje" ? " %" : "");
        /* D2 re-QA 0.11.103: la diferencia entre dos % son
           puntos porcentuales (pp), no otro %. */
        const formatearVariacion = (n) => formato === "porcentaje"
          ? n.toLocaleString("es-ES", {
              minimumFractionDigits: decimales,
              maximumFractionDigits: decimales,
              useGrouping: "always", signDisplay: "always" }) + " pp"
          : formatear(n, true);
        destino.opciones = destino.opciones || {};
        destino.opciones.ocultar_comparacion = modo === "ninguna";
        destino.datos = { ...destino.datos, valor,
          valor_anterior: anterior, formato,
          moneda: formato === "moneda" ? "EUR" : null,
          etiqueta: $("modificar-etiqueta").value || null,
          valor_formateado: formatear(valor, false),
          comparacion: { valor_anterior: anterior,
            variacion_absoluta: valor - anterior,
            variacion_formateada: formatearVariacion(valor - anterior),
            variacion_porcentual: anterior
              ? (valor - anterior) / Math.abs(anterior) * 100 : null,
            etiqueta: modo === "objetivo"
              ? "frente al objetivo " + formatear(anterior, false)
              : modo === "ninguna"
                ? "sin comparación, elegido en «Modificar»"
                : "vs. periodo anterior" } };
      }
    }
    marcarSucioSesion();
    repintarPieza(pieza);
    pintarInspector();
    cerrarInspector();
    anunciar("Pieza modificada. Cambios sin guardar en esta sesión.");
    return true;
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
    const paneles = [...(estado.dashboard.paneles || [])];
    /* Blanco solo local: su pestaña vive en esta sesión y se va
       si se sale sin guardar; no existe en la API (D1 grupo 5). */
    if (PD.blancoSinGuardar && PD.panel &&
        !paneles.some((p) => p.id === PD.panel.id)) {
      paneles.push({ id: PD.panel.id, nombre: PD.panel.nombre });
    }
    zona.innerHTML = paneles.map((panel) =>
      '<button type="button" class="boton secundario pestana-panel' +
      (PD.panel && panel.id === PD.panel.id ? " activa" : "") +
      '" data-panel="' + escapar(panel.id) + '" aria-pressed="' +
      String(Boolean(PD.panel && panel.id === PD.panel.id)) + '">' +
      escapar(panel.nombre) + "</button>").join("");
    zona.querySelectorAll("[data-panel]").forEach((boton) =>
      boton.addEventListener("click", async () => {
        const panel = paneles.find((p) => p.id === boton.dataset.panel);
        if (panel && PD.panel && panel.id === PD.panel.id) return;
        if (panel && PD.editando && PD.sucioSesion) {
          // Nada se pierde en silencio al cambiar de panel editando.
          if (!await confirmarDashboard("Cambiar de panel",
              "Tienes cambios sin guardar en esta sesión. " +
              "¿Guardarlos y cambiar de panel?",
              "Guardar y cambiar", "Seguir aquí")) return;
          if (!await guardarSesion()) return;
          PD.editando = false;
          PD.historial = [];
        }
        if (panel) {
          const pendiente = PD.pendientes.get(
            claveGuardado(estado.proyectoId, panel.id));
          PD.panel = JSON.parse(JSON.stringify(
            pendiente ? pendiente.panel : panel));
          PD.historial = [];
          PD.sucioSesion = false;
          PD.fotoInicialSesion = null;
          PD.seleccionada = null;
          limpiarMensajeHeredado();
          /* D3 también al cambiar de panel: el esqueleto no se
             enseña antes de 400 ms desde el clic. */
          iniciarUmbralEsqueleto();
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
  function entrarEdicion(desdeAtajo) {
    PD.editando = true;
    PD.historial = [];
    PD.sucioSesion = false;
    PD.fotoInicialSesion = PD.panel ? fotoSesion() : null;
    cerrarMenus();
    pintarTodo();
    /* Foco al entrar (parcial 5 QA Grupo 6 F3): desde el menú
       «Editar ▾» el botón pulsado queda oculto con el menú
       y el foco caía a BODY. Queda en la primera pieza; si el foco ya
       está en un control vivo (tecla E, propuesta), no se toca. */
    /* F8 G4: con la guía minimizada el foco quedaba en su H2 al
       entrar con la tecla E —un título de la pastilla, no un
       control de edición—. La guía no es sitio de trabajo: el
       foco va a la barra de edición (o la primera pieza). */
    const activo = document.activeElement;
    /* Corrección 11 F8 G4 p.1: con el atajo E el foco entra
       en la barra de edición aunque estuviera en un control
       vivo ajeno («5 · Dashboard»): entrar en edición sin
       foco útil de edición dejaba a la persona fuera. Las
       demás entradas (menú, propuesta) conservan su foco. */
    if (desdeAtajo || !activo || activo === document.body ||
        !esVisibleParaFoco(activo) ||
        activo.closest(".dashboard-guia")) {
      const destino = document.querySelector(
        ".dashboard-barra-edicion .boton, " +
        ".dashboard-barra-edicion button") ||
        document.querySelector("#dashboard-lienzo [data-pieza]") ||
        $("dashboard-anadir");
      if (destino) enfocarVisible(destino);
    }
    anunciar("Editando el panel: mueve y redimensiona arrastrando, " +
      "cambia las cifras con «Modificar» y la vista en la barra de " +
      "edición. Sin guardado automático: guarda con «Guardar y salir».");
  }
  function confirmarDashboard(titulo, texto, aceptar, cancelar) {
    /* Diálogo propio opaco, sin confirm() nativo (D2 re-QA
       0.11.102): el nativo bloquea el renderer y en Chromium
       sin gestor de diálogos «Borrar todo»/«Editar» colgaban
       la página >20 s. Foco al botón seguro, Esc cancela y el
       foco vuelve a quien lo abrió. */
    return new Promise((resolver) => {
      const dialogo = $("dialogo-confirmar-dashboard");
      if (!dialogo) { resolver(false); return; }
      $("confirmar-dashboard-titulo").textContent = titulo;
      $("confirmar-dashboard-texto").textContent = texto;
      const botonAceptar = $("confirmar-dashboard-aceptar");
      const botonCancelar = $("confirmar-dashboard-cancelar");
      botonAceptar.textContent = aceptar || "Confirmar";
      botonCancelar.textContent = cancelar || "Cancelar";
      const focoPrevio = document.activeElement;
      let resuelto = false;
      const terminar = (valor) => {
        if (resuelto) return;
        resuelto = true;
        dialogo.removeEventListener("cancel", alCancelar);
        dialogo.removeEventListener("close", alCerrar);
        if (dialogo.open) dialogo.close();
        /* Corrección 8 F8 G4 p.3: retorno exacto y visible por
           la vía central; enfocar el nodo capturado dejaba
           «Borrar todo» en BODY al abrir desde el menú cerrado
           (desde el editor sigue volviendo a su botón exacto). */
        devolverFocoSinCaerEnBody(focoPrevio, null);
        resolver(valor);
      };
      const alCancelar = (evento) => {
        evento.preventDefault();
        terminar(false);
      };
      const alCerrar = () => terminar(false);
      dialogo.addEventListener("cancel", alCancelar);
      dialogo.addEventListener("close", alCerrar);
      botonAceptar.onclick = () => terminar(true);
      botonCancelar.onclick = () => terminar(false);
      cerrarMenus();
      if (!dialogo.open) dialogo.showModal();
      botonCancelar.focus({ preventScroll: true });
    });
  }
  function confirmarSalirSinGuardar() {
    /* Diálogo propio opaco, sin confirm() nativo (T4): el
       nativo bloquea el renderer hasta responder y en
       Chromium sin gestor de diálogos la página quedaba
       muerta («cuelgue al salir sin guardar»). Esc o «Seguir
       editando» no descarta nada; el foco vuelve al botón. */
    return new Promise((resolver) => {
      const dialogo = $("dialogo-salir-sin-guardar");
      if (!dialogo) { resolver(true); return; }
      const texto = $("salir-sin-guardar-texto");
      if (texto) {
        texto.textContent = PD.blancoSinGuardar
          ? "Salir sin guardar retira este panel en blanco: nunca " +
            "se creó en el servidor. ¿Retirarlo?"
          : "Salir sin guardar descarta los cambios de esta " +
            "sesión de edición. ¿Descartarlos?";
      }
      const botonDescartar = $("salir-sin-guardar-descartar");
      const botonSeguir = $("salir-sin-guardar-seguir");
      const focoPrevio = document.activeElement;
      const terminar = (valor) => {
        dialogo.removeEventListener("cancel", alCancelar);
        if (dialogo.open) dialogo.close();
        /* Corrección 8 F8 G4 p.3: retorno exacto y visible por
           la vía central; enfocar el nodo capturado dejaba
           «Borrar todo» en BODY al abrir desde el menú cerrado
           (desde el editor sigue volviendo a su botón exacto). */
        devolverFocoSinCaerEnBody(focoPrevio, null);
        resolver(valor);
      };
      const alCancelar = (evento) => {
        evento.preventDefault();
        terminar(false);
      };
      dialogo.addEventListener("cancel", alCancelar);
      if (botonDescartar) botonDescartar.onclick = () => terminar(true);
      if (botonSeguir) botonSeguir.onclick = () => terminar(false);
      abrirDialogoDashboard(dialogo);
      if (botonSeguir) botonSeguir.focus({ preventScroll: true });
    });
  }
  async function salirEdicion(guardar) {
    if (!PD.editando) return;
    if (guardar) {
      if (!await guardarSesion("Guardar al salir de editar")) return;
    } else if (PD.sucioSesion || PD.blancoSinGuardar) {
      if (!await confirmarSalirSinGuardar()) return;
      if (PD.blancoSinGuardar) {
        /* El blanco nunca llegó a la API: se retira y se vuelve
           al panel anterior (D1 grupo 5). */
        PD.panel = PD.panelAnteriorBlanco
          ? JSON.parse(JSON.stringify(PD.panelAnteriorBlanco)) : null;
        PD.blancoSinGuardar = false;
        PD.panelAnteriorBlanco = null;
        PD.seleccionada = null;
        limpiarMensajeHeredado();
      } else {
        const inicial = JSON.parse(PD.fotoInicialSesion || "{}");
        if (inicial.definicion) {
          PD.panel.nombre = inicial.nombre;
          PD.panel.definicion = inicial.definicion;
        }
      }
    }
    PD.editando = false;
    PD.historial = [];
    PD.sucioSesion = false;
    PD.fotoInicialSesion = null;
    cerrarMenus();
    cerrarDialogosDashboard();
    if (!guardar) limpiarAvisoCopia();
    pintarTodo();
    marcarGuardado(guardar ? "Guardado" : "");
    /* Foco al salir (defecto 16 QA Grupo 5 F3): la barra de
       edición se oculta con «Guardar y salir» enfocado y el
       foco caía a BODY. Queda en «Editar ▾», visible en la
       barra del panel. */
    const botonEditarMenu = document.querySelector(
      '[data-menu-dashboard="editar"]');
    if (botonEditarMenu) {
      /* Corrección 5 F8 G4 p.2: terminar con E dejaba «Editar ▾»
         enfocado fuera de viewport (y=-67); a la vista. */
      enfocarVisible(botonEditarMenu);
    }
    anunciar(guardar
      ? "Cambios guardados. Sesión de edición cerrada: Deshacer ya " +
        "no vuelve atrás; para volver, restaura una versión pasada."
      : "Has salido sin guardar: el panel queda como estaba.");
  }
  function pintarBotonEjecutar() {
    /* Ejecutar desde el Dashboard cuando falta ejecutar o hay
       cambios sin ejecutar: el aviso no manda a otra etapa sin
       dar el botón aquí mismo. */
    const boton = $("dashboard-ejecutar");
    if (!boton) return;
    const ejecucion = (estado.dashboard && estado.dashboard.ejecucion) || {};
    const codigos = Object.values(ejecucion.nodos || {})
      .map((nodo) => nodo && nodo.codigo);
    const falta = codigos.some((codigo) =>
      ["sin_ejecutar", "cambios_sin_ejecutar", "error", "parcial"]
        .includes(codigo));
    const arranque = estado.dashboard && estado.dashboard.arranque;
    const ocultar = !(falta || ejecucion.ejecutando ||
      (arranque && !arranque.hay_datos));
    /* Corrección 10 F8 G4 p.2/3 (vecino): si se oculta estando
       enfocado (terminó la ejecución), el foco va visible a
       «Exportar», su vecino en la barra, nunca a BODY. */
    if (ocultar && document.activeElement === boton) {
      enfocarVisible($("dashboard-exportar"));
    }
    boton.hidden = ocultar;
    const actualizando = Boolean(actualizacionEnCurso);
    /* aria-disabled y no disabled: deshabilitarlo ejecutando
       echaba el foco a BODY a quien lo pulsó con teclado. */
    if (ejecucion.ejecutando || actualizando) {
      boton.setAttribute("aria-disabled", "true");
    } else {
      boton.removeAttribute("aria-disabled");
    }
    boton.textContent = actualizando
      ? "◐ Actualizando fuentes…"
      : ejecucion.ejecutando
        ? "◐ Ejecutando…"
        : "▶ Ejecutar transformación";
    boton.title = actualizando
      ? "No disponible mientras se actualizan las fuentes: " +
        "«Actualizar ahora» ya recalcula al terminar."
      : "Solo recalcula con lo ya cargado; no trae datos nuevos " +
        "de ninguna fuente.";
  }
  function pintarTodo() {
    /* F7 G3-3: dónde estaba (proyecto y panel), sin datos del
       trabajo, para volver ahí si la sesión se cierra y se entra
       de nuevo. El blanco sin guardar no se recuerda: no existe
       en el servidor y no se finge guardado. */
    try {
      if (PD.panel && !PD.blancoSinGuardar && estado.proyectoId) {
        localStorage.setItem(
          "etlmaster-panel-" + estado.proyectoId, PD.panel.id);
      }
    } catch (error) { /* sin guardar, como siempre */ }
    pintarBotonEjecutar();
    pintarPestanas();
    pintarContexto();
    pintarPropuestas();
    quizaPrimeraVisita();
    pintarLienzo();
    const botonEditar = $("dashboard-editar");
    if (botonEditar) {
      botonEditar.textContent = PD.editando ? "Guardar y salir" : "Editar panel";
      botonEditar.setAttribute("aria-pressed", String(PD.editando));
    }
    const barra = $("dashboard-barra-edicion");
    if (barra) barra.hidden = !PD.editando;
    document.querySelectorAll(".solo-edicion-dashboard").forEach((nodo) => {
      nodo.hidden = !PD.editando;
    });
    pintarEstadoSesion();
    /* Corrección 5 G3 p.9: un panel pintado con piezas
       calculando pide sus cifras sea cual sea el camino que lo
       trajo (abrir, cambiar de pestaña, componer, plantilla);
       sin esto el esqueleto esperaba una petición que nunca
       salía. La guardia por panel evita duplicar la carga. */
    if (PD.panel && piezas().some((pieza) =>
        pieza.datos && pieza.datos.calculando)) {
      cargarPiezasCalculando();
    }
  }
  async function accionPanel(accion) {
    /* Corrección 7 F8 G4 p.3: quien abre desde el menú se
       captura antes de cualquier await y de que el menú se
       cierre; si no, el retorno del historial caía a BODY. */
    const abridorAccion = document.activeElement &&
        document.activeElement !== document.body
      ? document.activeElement : null;
    try {
      if (accion === "nuevo") { abrirPlantillas(abridorAccion); return; }
      if (!await asegurarPanelGuardado()) return;
      if (accion === "duplicar") {
        const copia = await apiJson(rutaPaneles() + "/" +
          encodeURIComponent(PD.panel.id) + "/duplicar", "POST", {});
        mensaje("mensaje-informes", "Panel duplicado: «" + copia.nombre +
          "», sin las fotos históricas del original.", "exito");
        await cargarInformes();
      } else if (accion === "borrar") {
        if (!await confirmarDashboard("Borrar panel",
          "¿Borrar el panel «" + PD.panel.nombre +
          "»? Sus piezas, su historial de versiones y sus fotos " +
          "históricas se van con él; los resultados del proyecto " +
          "no se tocan.",
          "Borrar panel", "Cancelar")) return;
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
        if (!await confirmarDashboard("Copiar panel a otro proyecto",
          "Se copia solo la composición del panel «" + PD.panel.nombre +
          "»: no viajan cifras ni fotos históricas de este proyecto.",
          "Copiar panel", "Cancelar")) return;
        const copia = await apiJson(rutaPaneles() + "/" +
          encodeURIComponent(PD.panel.id) + "/copiar", "POST",
          { proyecto_destino_id: destino });
        mensaje("mensaje-informes",
          "Panel copiado al otro proyecto como «" + copia.nombre +
          "», sin cifras ni fotos históricas de este proyecto.",
          "exito");
      } else if (accion === "historial") {
        await abrirHistorial(abridorAccion);
      }
    } catch (error) {
      const que = { duplicar: "duplicar el panel",
        borrar: "borrar el panel",
        copiar: "copiar el panel a otro proyecto",
        historial: "abrir las versiones del panel" }[accion] ||
        "completar la acción";
      mensajeFalloLimite(
        "No se ha podido " + que + ": " +
        detalleErrorLlano(error) +
        " Tu panel sigue como estaba en pantalla; " +
        "vuelve a intentarlo.");
    }
  }
  function abrirPlantillas(abridorExacto) {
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
          if (panel) {
            PD.panel = JSON.parse(JSON.stringify(panel));
            PD.historial = [];
            PD.editando = false;
            PD.sucioSesion = false;
            PD.fotoInicialSesion = null;
            iniciarUmbralEsqueleto();
            pintarTodo();
          }
          mensaje("mensaje-informes",
            "Panel «" + creado.nombre + "» creado desde plantilla.", "exito");
        } catch (error) { mensajeFalloLimite(error.message); }
      }));
    abrirDialogoDashboard(dialogo, abridorExacto);
  }
  async function abrirHistorial(abridorExacto) {
    const abridorHistorial = abridorExacto ||
      (document.activeElement &&
        document.activeElement !== document.body
        ? document.activeElement : null);
    const dialogo = $("dialogo-historial-panel");
    const versiones = await api(rutaPaneles() + "/" +
      encodeURIComponent(PD.panel.id) + "/versiones");
    $("historial-panel-lista").innerHTML = versiones.length
      ? versiones.map((version) =>
          "<li>" + escapar(fechaLegible(version.creada_en)) + " · " +
          escapar(version.motivo || "Guardado") + " · " +
          version.num_piezas + " piezas " +
          '<button type="button" class="boton secundario" data-restaurar="' +
          escapar(version.id) + '">Volver a esta versión</button></li>').join("")
      : '<li class="suave">Todavía no hay versiones anteriores: cada ' +
        "guardado deja aquí la composición previa.</li>";
    dialogo.querySelectorAll("[data-restaurar]").forEach((boton) =>
      boton.addEventListener("click", async () => {
        try {
          if (PD.editando && PD.sucioSesion && !await confirmarDashboard(
              "Restaurar versión",
              "Restaurar una versión descarta los cambios sin " +
              "guardar de esta sesión. ¿Restaurar igualmente?",
              "Restaurar", "Seguir editando")) return;
          if (!await vaciarGuardados()) return;
          const base = JSON.parse(JSON.stringify(PD.panel));
          const clave = claveGuardado(estado.proyectoId, PD.panel.id);
          const revision = PD.revisiones.get(clave) || 0;
          const respuesta = await apiJson(rutaPaneles() + "/" +
            encodeURIComponent(PD.panel.id) + "/versiones/" +
            encodeURIComponent(boton.dataset.restaurar) + "/restaurar", "POST", {});
          adoptarRespuestaServidor(base, clave, revision, respuesta);
          dialogo.close();
          // Restaurar es guardar un estado pasado: el deshacer de
          // la sesión se cierra, no se vuelve con Ctrl+Z.
          cerrarDeshacerSesion();
          pintarTodo();
          mensaje("mensaje-informes",
            "Versión restaurada y guardada. Para volver a otra, " +
            "restaura otra versión pasada.", "exito");
          anunciar("Versión pasada restaurada y guardada.");
        } catch (error) { mensajeFalloLimite(error.message); }
      }));
    abrirDialogoDashboard(dialogo, abridorHistorial);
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
    /* Corrección QA 0.11.133 p5: panel en blanco (sin piezas) y
       salida sin ejecutar/sin filas: el reloj de esa salida sí se
       enseña en cabecera. Panel manual o con piezas de otro
       origen sigue sin heredar contexto ajeno. */
    if (!arranque.hay_datos && arranque.contexto && !piezas().length) {
      return arranque;
    }
    // Panel en blanco o manual: sin contexto ni propuestas de otra
    // salida; solo el motivo si aún no hay datos que componer.
    return { ...arranque, hay_datos: false, contexto: null,
      perfil: null, propuestas: [] };
  }
  function estadoRDashboard() {
    /* Una sola verdad de R: la de la cabecera/Ajustes. */
    if (typeof estadoRCabecera !== "undefined" && estadoRCabecera) {
      return estadoRCabecera;
    }
    if (typeof ultimoEstadoR !== "undefined" && ultimoEstadoR) {
      return ultimoEstadoR;
    }
    return null;
  }
  function pintarBandaR() {
    /* Banda falta R donde se trabaja (QA 0.11.95): en
       Dashboard la franja de estado está oculta y la cabecera
       decía «Sin avisos»; sin R el panel lo declara en ámbar
       con enlace oficial y «Comprobar R». Con R listo o sin
       comprobar todavía, no se pinta nada. */
    const zona = $("dashboard-banda-r");
    if (!zona) return;
    const estadoR = estadoRDashboard();
    const listo = estadoR && estadoR.disponible &&
      estadoR.estado === "listo";
    const estabaOculta = zona.hidden;
    if (!estadoR || listo) {
      zona.hidden = true;
      zona.dataset.clave = "";
      if (!estabaOculta && PD.panel) {
        requestAnimationFrame(() => pintarLienzo());
        /* Corrección 6 G1 F3: la banda es intocable para la
           guía; al desaparecer, la guía se recoloca sin taparla
           ni quedar desplazada por un aviso que ya no está. */
        recolocarGuiaVisible();
      }
      return;
    }
    /* En servidor R vive en el servidor (F7 G3 P13): la banda no
       ofrece descargar R en tu equipo. El modo lo declara la
       interfaz desde /api/servidor/estado. */
    const enServidor = window.modoUsoETLMaster === "servidor";
    const clave = "falta-r|" + (enServidor ? "servidor|" : "") +
      (estadoR.enlace_oficial || "");
    if (zona.dataset.clave === clave && !zona.hidden) return;
    zona.dataset.clave = clave;
    zona.hidden = false;
    if (estabaOculta && PD.panel) {
      requestAnimationFrame(() => pintarLienzo());
    }
    /* D8: enlace oficial del sistema del servidor, no siempre
       el instalador de Windows. */
    const enlaceR = estadoR.enlace_oficial &&
      String(estadoR.enlace_oficial).startsWith("https://cran.r-project.org/")
      ? estadoR.enlace_oficial : "https://cran.r-project.org/";
    zona.innerHTML = "<span>⏳ Falta R: el resto del panel " +
      "funciona; el contraste espera en ámbar, " +
      "sin cifra inventada." +
      (enServidor
        ? " R vive en el servidor: pide a quien administra que " +
          "lo instale allí."
        : "") +
      "</span>" +
      '<span class="fila-botones">' +
      (enServidor ? "" :
        '<a class="boton secundario" href="' + escapar(enlaceR) + '" ' +
        'target="_blank" rel="noopener" ' +
        'title="Descargar la última versión de R desde CRAN (sitio oficial)">' +
        "Descargar R desde CRAN (oficial)</a>") +
      '<button type="button" class="boton secundario" ' +
      "data-comprobar-r>Comprobar R</button></span>";
    /* Corrección 6 G1 F3: si la banda acaba de aparecer (p. ej.
       refresco del estado de R sin repintar filtros), la guía
       visible se recoloca para no tapar su texto. */
    if (estabaOculta) recolocarGuiaVisible();
  }
  /* F4 G1: reloj de verdad de llegada. El «hace X» avanza sin
     recargar ni recalcular piezas y sin robar el foco; llegada y
     ejecución son dos verdades y nunca se sustituyen. Sin chip
     nuevo: el de fuente tarde es G3 y espera decisión. */
  function haceLlano(segundos) {
    if (segundos < 90) return "ahora mismo";
    const plural = (n, s, p) => n + " " + (n === 1 ? s : p);
    if (segundos < 3600) return "hace " + plural(Math.round(segundos / 60), "minuto", "minutos");
    if (segundos < 86400) return "hace " + plural(Math.round(segundos / 3600), "hora", "horas");
    return "hace " + plural(Math.round(segundos / 86400), "día", "días");
  }
  function momentoMadridLlano(ms) {
    const partes = new Intl.DateTimeFormat("es-ES", {
      timeZone: "Europe/Madrid", day: "2-digit", month: "2-digit",
      year: "numeric", hour: "2-digit", minute: "2-digit",
      hourCycle: "h23",
    }).formatToParts(new Date(ms));
    const de = (tipo) => (partes.find((x) => x.type === tipo) || {}).value || "";
    return de("day") + "/" + de("month") + "/" + de("year") +
      " a las " + de("hour") + ":" + de("minute") + " (hora de Madrid)";
  }
  /* F4 G3 (D1 A): fuente tarde sin fingir. Espejo de
     _resumen_llegada: tarde solo con cadencia declarada, última
     carga no futura y ahora > llegada + cadencia (en el límite
     exacto aún no). Sin cadencia, foto, sin cargar o futura nunca
     son «tarde». Recalcular en cliente hace que el aviso nazca al
     cumplirse la cadencia con la pantalla abierta. */
  function cadenciaLlana(dias) {
    if (dias === 1) return "cada día";
    if (dias === 7) return "cada semana";
    if (dias === 30) return "cada mes (30 días)";
    return "cada " + dias + " días";
  }
  function fuenteTarde(fuente, ahoraMs) {
    const dias = fuente && fuente.cadencia_dias;
    if (!Number.isInteger(dias) || dias < 1 || dias > 365) return false;
    if (fuente.origen === "foto" || !fuente.llegada_en) return false;
    const llegada = Date.parse(fuente.llegada_en);
    if (Number.isNaN(llegada) || llegada > ahoraMs) return false;
    return ahoraMs > llegada + dias * 86400000;
  }
  function fuentesTardeDeContexto(contexto, ahoraMs) {
    const reloj = (contexto && contexto.reloj) || {};
    const fuentes = reloj.fuentes || (contexto && contexto.fuentes) || [];
    const ahora = ahoraMs === undefined ? Date.now() : ahoraMs;
    return fuentes.filter((f) => fuenteTarde(f, ahora));
  }
  function contextoDeSalida(salidaId) {
    const arranque = (estado.dashboard && estado.dashboard.arranque) || null;
    if (!arranque || !salidaId) return null;
    const propio = arranque.por_salida
      ? arranque.por_salida[salidaId] : null;
    if (propio) return propio.contexto || null;
    const actual = arranqueActual();
    return actual && actual.contexto &&
      actual.contexto.reloj &&
      actual.contexto.reloj.salida_id === salidaId
      ? actual.contexto : null;
  }
  function textoUltimaVezTarde(fuente) {
    return "«" + (fuente.nombre || "Fuente") + "» llega tarde: " +
      "última vez el " +
      momentoMadridLlano(Date.parse(fuente.llegada_en));
  }
  function textoChipTarde(tardes) {
    if (tardes.length === 1) return "⚠ " + textoUltimaVezTarde(tardes[0]);
    return "⚠ " + tardes.length + " fuentes llegan tarde: " +
      tardes.map((f) => "«" + (f.nombre || "Fuente") +
        "» (última vez el " +
        momentoMadridLlano(Date.parse(f.llegada_en)) + ")").join(", ");
  }
  function avisoTardePiezaHtml(pieza) {
    /* Aviso en el hueco de las piezas afectadas (Bloque 6): solo
       piezas de arranque de la salida que la fuente alimenta; las
       de banco, manuales o de informe no heredan aviso ajeno. La
       cifra sigue visible y viva: el aviso no la tapa ni la
       recalcula. */
    const receta = (pieza.opciones && pieza.opciones.arranque) || {};
    if (!receta.salida_id || pieza.informe_id) return "";
    const tardes = fuentesTardeDeContexto(
      contextoDeSalida(receta.salida_id));
    if (!tardes.length) return "";
    const partes = tardes.map((f) =>
      "⚠ «" + escapar(f.nombre || "Fuente") + "» llega tarde: " +
      "última hora buena el " +
      escapar(momentoMadridLlano(Date.parse(f.llegada_en))) +
      "; esperabas datos nuevos " +
      escapar(cadenciaLlana(f.cadencia_dias)) + ".");
    return '<p class="aviso-fuente-tarde" data-aviso-tarde>' +
      partes.join(" ") +
      " Las cifras son de esa última llegada.</p>";
  }
  function textoRelojLlegada(contexto) {
    /* Espejo de _frescura_llana (corrección QA 0.11.133): dato
       nuevo, recarga idéntica y fecha futura se miran por
       alimentadora, no solo en la más antigua. */
    const reloj = contexto && contexto.reloj;
    if (!reloj) return (contexto && contexto.frescura) || "";
    const ahora = Date.now();
    const partes = [];
    const fuentes = reloj.fuentes || [];
    const ejecutado = reloj.ejecutado_en ? Date.parse(reloj.ejecutado_en) : NaN;
    const conFecha = fuentes
      .map((f) => ({ ...f, llegadaMs: f.llegada_en ? Date.parse(f.llegada_en) : NaN }))
      .filter((f) => !Number.isNaN(f.llegadaMs));
    const futuras = conFecha.filter((f) => f.llegadaMs > ahora);
    const trasEjecutar = conFecha.filter((f) =>
      !Number.isNaN(ejecutado) && f.llegadaMs > ejecutado && f.llegadaMs <= ahora);
    const nuevas = trasEjecutar.filter((f) => !f.recarga_identica);
    const identicas = trasEjecutar.filter((f) => f.recarga_identica);
    if (fuentes.length) {
      if ((reloj.sin_cargar || []).length) {
        partes.push(reloj.sin_cargar.map((n) => "«" + n + "»").join(", ") +
          " aún sin cargar");
      } else if (reloj.llegada_en) {
        const llegada = Date.parse(reloj.llegada_en);
        if (!Number.isNaN(llegada) && llegada <= ahora) {
          if (reloj.es_foto) {
            partes.push("datos de foto fija de " +
              haceLlano((ahora - llegada) / 1000) + ", no se actualiza");
          } else {
            let texto = "datos llegados " + haceLlano((ahora - llegada) / 1000);
            if (fuentes.length > 1 && reloj.fuente_mas_antigua) {
              texto += " (lo más antiguo, «" + reloj.fuente_mas_antigua + "»)";
            }
            partes.push(texto);
          }
        }
      }
      for (const fuente of futuras) {
        partes.push("la llegada de «" + (fuente.nombre || "Fuente") +
          "» tiene fecha futura (" + momentoMadridLlano(fuente.llegadaMs) +
          "): revisa el reloj del equipo");
      }
      if (nuevas.length) {
        const detalle = nuevas.map((f) => "«" + (f.nombre || "Fuente") +
          "» llegó " + haceLlano((ahora - f.llegadaMs) / 1000)).join(", ");
        partes.push("llegó dato nuevo y lo que se ve es de la ejecución " +
          "anterior (" + detalle + ")");
      } else if (identicas.length) {
        partes.push("la última recarga de " +
          identicas.map((f) => "«" + (f.nombre || "Fuente") + "»").join(", ") +
          " era idéntica a la anterior, así que los datos no han cambiado");
      }
    }
    if (!reloj.ejecutado_en) {
      partes.push("sin ejecutar todavía");
    } else if (!Number.isNaN(ejecutado) && ejecutado > ahora) {
      partes.push("la ejecución tiene fecha futura (" +
        momentoMadridLlano(ejecutado) + "): revisa el reloj del equipo");
    } else if (!Number.isNaN(ejecutado)) {
      partes.push("ejecutado " + haceLlano((ahora - ejecutado) / 1000));
    }
    let texto = partes.join(" · ");
    const codigo = reloj.estado_codigo;
    if (codigo && codigo !== "actual" && codigo !== "sin_ejecutar" &&
        codigo !== "cambios_sin_ejecutar") {
      texto = (reloj.estado_etiqueta || "datos no al día") + " · " + texto;
    } else if (codigo === "cambios_sin_ejecutar" && (!fuentes.length ||
        (identicas.length && !reloj.solo_recarga_identica && !nuevas.length))) {
      texto = (reloj.estado_etiqueta || "cambios sin ejecutar") + " · " + texto;
    }
    return texto || contexto.frescura || "";
  }
  let temporizadorReloj = null;
  let tardeEnPantalla = null;
  function claveTardeEnPantalla() {
    /* Conjunto de tarde de todas las salidas del payload: si
       cambia con la pantalla abierta (se cumplió una cadencia),
       chip y avisos se repintan en sitio. */
    const arranque = (estado.dashboard && estado.dashboard.arranque) || {};
    const contextos = [];
    if (arranque.contexto) contextos.push(arranque.contexto);
    for (const propio of Object.values(arranque.por_salida || {})) {
      if (propio && propio.contexto) contextos.push(propio.contexto);
    }
    const claves = new Set();
    for (const contexto of contextos) {
      for (const f of fuentesTardeDeContexto(contexto)) {
        claves.add(((contexto.reloj || {}).salida_id || "") +
          "|" + (f.nombre || ""));
      }
    }
    return [...claves].sort().join(";");
  }
  /* Anuncio único de fuente tarde al entrar (corrección 3 F8
     G4 p.14): texto visible y chip ya existían, pero la región
     viva solo decía «Dashboard listo…». Una vez por visita y
     por fuente+llegada; tabular o esperar no repite, y los
     recálculos siguientes no lo vuelven a anunciar. */
  let tardeAnunciadaEnVisita = null;
  function textoAnuncioTardePendiente() {
    const arranque = (estado.dashboard && estado.dashboard.arranque) || {};
    const contextos = [];
    if (arranque.contexto) contextos.push(arranque.contexto);
    for (const propio of Object.values(arranque.por_salida || {})) {
      if (propio && propio.contexto) contextos.push(propio.contexto);
    }
    const tardes = new Map();
    for (const contexto of contextos) {
      for (const f of fuentesTardeDeContexto(contexto)) {
        tardes.set((f.nombre || "") + "|" + (f.llegada_en || ""), f);
      }
    }
    if (!tardes.size) return "";
    const clave = [...tardes.keys()].sort().join(";");
    if (clave === tardeAnunciadaEnVisita) return "";
    tardeAnunciadaEnVisita = clave;
    return [...tardes.values()].map((f) =>
      "⚠ «" + (f.nombre || "Fuente") + "» llega tarde: " +
      "última hora buena el " +
      momentoMadridLlano(Date.parse(f.llegada_en)) +
      "; esperabas datos nuevos " +
      cadenciaLlana(f.cadencia_dias) +
      ". Las cifras son de esa última llegada.").join(" ");
  }
  function anunciarFuenteTardePendiente() {
    /* Corrección 8 F8 G4 p.14: región viva propia, que ni el
       recálculo «Dashboard listo» ni la foto automática pisan.
       Una vez por entrada y por fuente+llegada; si el dato
       llega después de entrar, se completa entonces y tabular
       o esperar no repite. */
    const texto = textoAnuncioTardePendiente();
    if (!texto) return;
    const zona = $("anuncio-fuente-tarde");
    if (!zona) { anunciar(texto); return; }
    zona.textContent = "";
    requestAnimationFrame(() => { zona.textContent = texto; });
  }
  function repintarAvisosTarde() {
    /* Avisos de pieza en sitio, sin reconstruir tarjetas (foco,
       gráficos y filtros intactos): se inserta o retira solo el
       <p data-aviso-tarde> de cada pieza afectada. */
    document.querySelectorAll("[data-pieza]").forEach((tarjeta) => {
      const pieza = piezaPorId(tarjeta.dataset.pieza);
      if (!pieza) return;
      const cuerpo = tarjeta.querySelector(".pieza-cuerpo");
      if (!cuerpo) return;
      const html = avisoTardePiezaHtml(pieza);
      const actual = cuerpo.querySelector("[data-aviso-tarde]");
      if (!html && actual) actual.remove();
      else if (html && !actual) {
        cuerpo.insertAdjacentHTML("afterbegin", html);
      } else if (html && actual && actual.outerHTML !== html) {
        actual.outerHTML = html;
      }
    });
  }
  function programarRelojLlegada() {
    if (temporizadorReloj) return;
    temporizadorReloj = setInterval(() => {
      const span = document.querySelector("[data-reloj-llegada]");
      if (!span) return;
      const arranque = arranqueActual();
      if (!arranque || !arranque.contexto) return;
      const nuevo = textoRelojLlegada(arranque.contexto);
      if (nuevo && span.textContent !== nuevo) {
        span.textContent = nuevo;
        span.setAttribute("aria-label", nuevo +
          ". Ver fuentes e historial de cargas");
      }
      /* F4 G3 P12: si una cadencia se cumple con el Dashboard
         abierto, chip y avisos nacen en este avance sin robar el
         foco: si el foco estaba en reloj/chip, vuelve a su
         equivalente tras repintar la cabecera. */
      const clave = claveTardeEnPantalla();
      if (tardeEnPantalla !== null && clave !== tardeEnPantalla) {
        const activo = document.activeElement;
        const selectorFoco = activo && activo.hasAttribute &&
          activo.hasAttribute("data-chip-tarde")
          ? "[data-chip-tarde]"
          : activo && activo.hasAttribute &&
            activo.hasAttribute("data-reloj-llegada")
            ? "[data-reloj-llegada]" : null;
        pintarContexto();
        repintarAvisosTarde();
        if (selectorFoco) {
          const destino = document.querySelector(selectorFoco) ||
            document.querySelector("[data-reloj-llegada]");
          if (destino) destino.focus({ preventScroll: true });
        }
        if (clave) {
          /* Corrección 8 F8 G4 p.14: cadencia cumplida con la
             pantalla abierta, mismo anuncio único con nombre
             y última hora buena en su región propia. */
          anunciarFuenteTardePendiente();
        }
      }
      tardeEnPantalla = clave;
    }, 30000);
  }
  /* F4 G2 (visual C): detalle de fuentes e historial de cargas al
     pulsar el reloj (y «De dónde sale» de la cabecera abre el mismo
     panel: una sola verdad). F4 G3 añade el editor de cadencia
     declarada por fuente (D1 A) y el chip de tarde abre este mismo
     panel. Sin actualizar/recargar (G4/D2), sin borrar ni restaurar
     cargas. Abrir no hace peticiones ni ejecuta nada; solo guardar
     una cadencia pide al servidor, y no recarga ni ejecuta. */
  const VIA_FUENTE = {
    archivo: "la trajiste tú, a mano, desde un archivo",
    base_datos: "desde una tabla de tu base de datos",
    api: "desde una API",
    url: "desde una dirección web",
    sheets: "desde una hoja de Sheets",
    foto: "foto fija de una salida, no se actualiza",
  };
  function filasAvisosLlano(numFilas, avisoTotal) {
    const filas = Number(numFilas || 0).toLocaleString("es-ES") +
      (Number(numFilas || 0) === 1 ? " fila" : " filas");
    const avisos = Number(avisoTotal || 0);
    if (!avisos) return filas + " · sin avisos de tipos";
    return filas + " · " + avisos.toLocaleString("es-ES") +
      (avisos === 1 ? " aviso" : " avisos") +
      " (valores que no encajan con el tipo detectado de su columna)";
  }
  function cadenciaFuenteHtml(fuente, indice, ahora) {
    /* F4 G3 (D1 A): cadencia declarada editable en el detalle C.
       La foto no admite cadencia (no se actualiza). La propuesta
       del historial solo rellena el editor: guardar es el acto de
       confirmación de la persona, nunca se aplica sola. */
    if (fuente.origen === "foto") return "";
    const dias = Number.isInteger(fuente.cadencia_dias)
      ? fuente.cadencia_dias : null;
    const llegada = fuente.llegada_en
      ? Date.parse(fuente.llegada_en) : NaN;
    let html = '<div class="cadencia-fuente" data-cadencia-fuente="' +
      indice + '">';
    if (dias) {
      html += "<p><strong>Cadencia declarada:</strong> esperas datos " +
        "nuevos " + escapar(cadenciaLlana(dias)) + ".";
      if (!Number.isNaN(llegada) && llegada <= ahora) {
        const esperada = llegada + dias * 86400000;
        html += fuenteTarde(fuente, ahora)
          ? " <strong>Llega tarde:</strong> se esperaba hacia el " +
            escapar(momentoMadridLlano(esperada)) +
            " y la última vez fue el " +
            escapar(momentoMadridLlano(llegada)) + "."
          : " La próxima se espera hacia el " +
            escapar(momentoMadridLlano(esperada)) + ".";
      } else if (Number.isNaN(llegada)) {
        html += " Aún sin cargar: la cuenta empieza con la " +
          "primera carga.";
      }
      html += "</p>";
    } else {
      html += "<p>Sin cadencia declarada: esta fuente no avisará " +
        "de que llega tarde.</p>";
      if (Number.isInteger(fuente.cadencia_propuesta_dias)) {
        html += "<p>Por tu historial (" +
          Number(fuente.cadencia_propuesta_cargas || 0)
            .toLocaleString("es-ES") +
          " cargas) sueles cargarla " +
          escapar(cadenciaLlana(fuente.cadencia_propuesta_dias)) +
          ". Si te encaja, confírmala: " +
          '<button type="button" class="boton secundario" ' +
          'data-cadencia-propuesta="' + indice + '" data-dias="' +
          fuente.cadencia_propuesta_dias + '">Usar la propuesta (' +
          escapar(cadenciaLlana(fuente.cadencia_propuesta_dias)) +
          ")</button> y pulsa «Guardar cadencia».</p>";
      }
    }
    const esN = dias !== null && dias !== 1 && dias !== 7 && dias !== 30;
    const opcion = (valor, texto, marcada) =>
      '<option value="' + valor + '"' +
      (marcada ? " selected" : "") + ">" + texto + "</option>";
    html += '<label>Espero datos nuevos cada… ' +
      '<select data-cadencia-select="' + indice + '" ' +
      'aria-label="Cadencia esperada de «' +
      escapar(fuente.nombre || "Fuente") + '">' +
      opcion("", "sin cadencia (no avisar)", dias === null) +
      opcion("1", "cada día", dias === 1) +
      opcion("7", "cada semana", dias === 7) +
      opcion("30", "cada mes (30 días)", dias === 30) +
      opcion("n", "cada N días…", esN) +
      "</select></label> " +
      '<label data-cadencia-dias-zona="' + indice + '"' +
      (esN ? "" : " hidden") + '>N = ' +
      '<input type="number" min="1" max="365" step="1" ' +
      'data-cadencia-dias="' + indice + '" value="' +
      (esN ? dias : "") + '" aria-label="Número de días de la ' +
      'cadencia de «' + escapar(fuente.nombre || "Fuente") +
      '"> días</label> ' +
      '<button type="button" class="boton secundario" ' +
      'data-cadencia-guardar="' + indice + '">Guardar cadencia</button>' +
      '<p class="cadencia-error" data-cadencia-error="' + indice +
      '" role="alert" hidden></p></div>';
    return html;
  }
  function detalleFuentesHtml(contexto) {
    const reloj = (contexto && contexto.reloj) || {};
    const fuentes = reloj.fuentes || contexto.fuentes || [];
    const ahora = Date.now();
    const ejecutado = reloj.ejecutado_en
      ? Date.parse(reloj.ejecutado_en) : NaN;
    /* Sin ejecutar se declara también por fuente (matriz G2 P11):
       su carga aún no está en ninguna cifra, y el historial no la
       marca vigente. */
    const sinEjecutar = Number.isNaN(ejecutado);
    const partes = [];
    if (contexto.procedencia) {
      partes.push("<p>" + escapar(contexto.procedencia) + "</p>");
    }
    if (!fuentes.length) {
      partes.push("<p>Esta salida no tiene fuentes alimentadoras " +
        "conectadas en el lienzo, así que no hay llegadas que " +
        "enseñar.</p>");
    }
    for (const [indiceFuente, fuente] of fuentes.entries()) {
      const nombre = fuente.nombre || "Fuente";
      const via = VIA_FUENTE[fuente.origen] || "desde su origen";
      const llegada = fuente.llegada_en
        ? Date.parse(fuente.llegada_en) : NaN;
      let html = '<section class="detalle-fuente"><h4>«' +
        escapar(nombre) + "»</h4><p>" + escapar(via) +
        (fuente.de_donde
          ? ": " + escapar(fuente.de_donde) + "." : ".") + "</p>";
      if (fuente.sin_cargar || Number.isNaN(llegada)) {
        html += "<p><strong>Aún sin cargar:</strong> todavía no ha " +
          "llegado ningún dato de esta fuente, así que no hay fecha, " +
          "filas ni historial que enseñar.</p>";
        if (sinEjecutar) {
          html += "<p>La salida aún no se ha ejecutado, así que " +
            "aún no hay cifras de esta fuente.</p>";
        }
      } else {
        html += "<p><strong>Última carga:</strong> llegó el " +
          escapar(momentoMadridLlano(llegada)) +
          (llegada <= ahora
            ? " (" + escapar(haceLlano((ahora - llegada) / 1000)) + ")"
            : "") + " · " +
          escapar(filasAvisosLlano(fuente.num_filas,
            fuente.aviso_total)) + ".</p>";
        if (llegada > ahora) {
          html += "<p>Esa llegada tiene fecha futura: revisa el " +
            "reloj del equipo.</p>";
        } else if (!sinEjecutar && llegada > ejecutado &&
            !fuente.recarga_identica) {
          html += "<p>Llegó después de la última ejecución, así que " +
            "este dato nuevo aún no está en las cifras que se ven.</p>";
        }
        if (sinEjecutar) {
          html += "<p>La salida aún no se ha ejecutado, así que " +
            "esta carga aún no está en ninguna cifra.</p>";
        }
        if (fuente.recarga_identica) {
          html += "<p>La última recarga era idéntica a la anterior, " +
            "así que los datos no han cambiado.</p>";
        }
        if (fuente.origen === "foto") {
          html += "<p>Es una foto fija: no se actualiza ni se puede " +
            "volver a cargar; su historial no son recargas vivas.</p>";
        }
      }
      const clase = claseReconsulta(fuente);
      if (clase === "archivo") {
        html += "<p>Es un archivo: «Actualizar ahora» no lo trae; " +
          "vuelve a cargarlo en «2 · Llegada de datos» si hay uno " +
          "nuevo.</p>";
      } else if (clase === "contrasena" && fuente.llave_guardada) {
        html += "<p>«Actualizar ahora» y la pasada automática la " +
          "traen con su llave guardada, sin pedirla.</p>";
      } else if (clase === "contrasena") {
        html += "<p>«Actualizar ahora» te pedirá su contraseña en " +
          "el momento para traerla; si guardas su llave en " +
          "Ajustes, «Llaves de fuentes», la pasada automática la " +
          "traerá sola.</p>";
      } else if (clase === "directa") {
        html += "<p>«Actualizar ahora» la vuelve a traer desde " +
          "su origen y después recalcula.</p>";
      } else if (clase === "no_en_servidor") {
        html += "<p>Es una base de datos de archivo: en el " +
          "servicio web no se conecta a archivos del servidor, " +
          "así que «Actualizar ahora» la declara y no la intenta.</p>";
      }
      html += cadenciaFuenteHtml(fuente, indiceFuente, ahora);
      const historial = fuente.historial || [];
      const total = Number(fuente.historial_total ?? historial.length);
      if (!total) {
        html += "<p>Historial de cargas: vacío, sin ninguna carga " +
          "registrada.</p>";
      } else {
        html += "<p><strong>Historial de cargas</strong> (de la más " +
          "reciente a la más antigua" +
          (total > historial.length
            ? "; se enseñan las " + historial.length +
              " más recientes de " + total.toLocaleString("es-ES")
            : "") + "):</p>" +
          (total === 1
            ? "<p>Solo consta esta carga; no hay cargas " +
              "anteriores.</p>" : "") +
          '<ul class="historial-cargas">' + historial.map((carga) => {
            const fecha = Date.parse(carga.fecha);
            return "<li>" + (carga.es_ultima
              ? (sinEjecutar
                ? "<strong>Última carga:</strong> "
                : "<strong>Última carga (la vigente):</strong> ")
              : "Carga anterior: ") +
              escapar(Number.isNaN(fecha)
                ? String(carga.fecha || "")
                : momentoMadridLlano(fecha)) + " · " +
              escapar(filasAvisosLlano(carga.num_filas,
                carga.aviso_total)) + ".</li>";
          }).join("") + "</ul>";
      }
      html += "</section>";
      partes.push(html);
    }
    const retencion = Number(reloj.retencion_cargas || 0);
    partes.push('<p class="suave">' + (retencion > 0
      ? "Retención configurada: se conservan las " + retencion +
        (retencion === 1 ? " carga más reciente" : " cargas más recientes") +
        " de cada fuente y las anteriores se purgan al recargar."
      : "Se conservan todas las cargas de cada fuente: el historial " +
        "no se purga.") + "</p>");
    /* F4 G5 (D3 A): histórico de fotos del panel dentro del mismo
       detalle C. Se rellena al abrir (lectura; no ejecuta ni
       recarga nada) y comparar contra una foto vive aquí dentro:
       la cabecera y el reloj siguen diciendo la frescura viva. */
    partes.push(historicoFotosPlaceholderHtml());
    return partes.join("");
  }
  let historicoFotosSeq = 0;
  let comparacionFotoAbierta = null;
  let historicoFocoPendiente = null;
  function historicoFotosPlaceholderHtml() {
    const nombre = (PD.panel && PD.panel.nombre) || "Panel";
    return '<section class="historico-fotos" data-historico-fotos>' +
      "<h4>Histórico del panel «" + escapar(nombre) + "»</h4>" +
      "<p>Cargando las fotos históricas…</p></section>";
  }
  function rutaFotosPanel() {
    return rutaPaneles() + "/" + encodeURIComponent(PD.panel.id) +
      "/fotos";
  }
  function cifraFotoLlana(cifra, resumen) {
    if (cifra && cifra.valor_formateado) {
      return cifra.valor_formateado +
        (cifra.etiqueta ? " (" + cifra.etiqueta + ")" : "");
    }
    if (cifra && typeof cifra.valor === "number") {
      return String(cifra.valor) +
        (cifra.etiqueta ? " (" + cifra.etiqueta + ")" : "");
    }
    return resumen || "sin cifra única";
  }
  function historicoFotosHtml(datos) {
    const panel = datos.panel || {};
    const fotos = datos.fotos || [];
    let html = "<h4>Histórico del panel «" +
      escapar(panel.nombre || "") + "»</h4>" +
      "<p>Fotos fechadas e inmutables de este panel (definición, " +
      "agregados y procedencia de ese momento) para comparar tal " +
      "como se vio, aunque el origen se corrija después. No " +
      "sustituyen a la cifra viva ni restauran el panel.</p>" +
      "<p>" + escapar((datos.automatica || {}).texto || "") + "</p>" +
      "<p>" + escapar(datos.limite_automatica || "") + "</p>" +
      "<p>" + escapar((datos.retencion || {}).texto || "") + "</p>" +
      "<p>" + escapar((datos.limites || {}).texto || "") + "</p>" +
      '<button type="button" class="boton secundario" ' +
      'data-que-promete="1">Qué promete ETLMaster</button>';
    if (Number(panel.num_piezas || 0) > 0) {
      html += '<button type="button" class="boton" ' +
        'data-guardar-foto-hoy>Guardar foto de hoy del panel «' +
        escapar(panel.nombre || "") + "»</button>";
    } else {
      html += '<button type="button" class="boton" disabled ' +
        'data-guardar-foto-hoy>Guardar foto de hoy del panel «' +
        escapar(panel.nombre || "") + "»</button>" +
        "<p>Este panel no tiene piezas: añade alguna antes de " +
        "guardar su foto de hoy.</p>";
    }
    html += '<p data-historico-mensaje role="status"></p>';
    if (!fotos.length) {
      html += "<p>Todavía no hay fotos guardadas de este panel: el " +
        "histórico nace vacío. Guarda la foto de hoy o espera al " +
        "cierre del periodo de comparación.</p>";
    } else {
      html += '<ul class="lista-fotos-panel">' + fotos.map((foto) => {
        const procedencia = foto.procedencia || {};
        const salidas = (procedencia.salidas || []).map((salida) =>
          "<p>Salida «" + escapar(salida.salida || "") + "» · " +
          escapar(salida.periodo || "") + " · " +
          escapar(salida.frescura || "") + "</p>" +
          (salida.fuentes || []).map((fuente) =>
            "<p>Fuente «" + escapar(fuente.nombre || "") + "»" +
            (fuente.de_donde
              ? ": " + escapar(fuente.de_donde) : "") +
            (fuente.llegada_en
              ? " · llegó el " +
                escapar(momentoMadridLlano(Date.parse(fuente.llegada_en)))
              : " · aún sin cargar") + ".</p>").join("")
        ).join("");
        const piezas = (foto.piezas || []).map((pieza) =>
          "<li>«" + escapar(pieza.titulo || "") + "»: " +
          escapar(cifraFotoLlana(pieza.cifra, pieza.resumen)) +
          (pieza.declaracion
            ? " " + escapar(pieza.declaracion) : "") + "</li>").join("");
        return "<li><strong>" + escapar(foto.periodo_etiqueta) +
          "</strong> · foto " + escapar(foto.disparador_texto) +
          " · tomada el " + escapar(foto.tomada_texto) + " · " +
          Number(foto.num_piezas || 0) + " piezas" +
          "<p>" + escapar((foto.filtros_declarados || []).join(" · ")) +
          "</p>" +
          "<details><summary>Procedencia y cifras guardadas de " +
          "esta foto</summary>" + salidas +
          "<p>" + escapar(procedencia.nota || "") + "</p>" +
          "<ul>" + piezas + "</ul></details>" +
          '<button type="button" class="boton secundario" ' +
          'data-comparar-foto="' + escapar(foto.id) + '" ' +
          'aria-label="Comparar lo vivo de hoy con la foto de ' +
          escapar(foto.periodo_etiqueta) + " tomada el " +
          escapar(foto.tomada_texto) + '">Comparar con hoy</button>' +
          "</li>";
      }).join("") + "</ul>";
    }
    html += '<div data-comparacion-foto></div>';
    return html;
  }
  function comparacionFotoHtml(datos) {
    const foto = datos.foto || {};
    let html = '<section class="comparacion-foto">' +
      '<h5 tabindex="-1" data-comparacion-titulo>Comparando con ' +
      "la foto de " + escapar(foto.periodo_etiqueta || "") +
      " tomada el " + escapar(foto.tomada_texto || "") + "</h5>" +
      "<p>" + escapar(datos.declaracion || "") + "</p><ul>";
    for (const fila of datos.filas || []) {
      html += "<li><strong>«" + escapar(fila.titulo || "") +
        "»</strong>";
      if (fila.hoy) {
        html += "<p>Hoy (" + escapar(fila.hoy.periodo || "") +
          "): " + escapar(cifraFotoLlana(fila.hoy.cifra,
            fila.hoy.resumen)) + ".</p>";
      }
      if (fila.foto) {
        html += "<p>Foto (" + escapar(fila.foto.periodo || "") +
          ", tomada el " + escapar(fila.foto.tomada_texto || "") +
          "): " + escapar(cifraFotoLlana(fila.foto.cifra,
            fila.foto.resumen)) + ".</p>";
      }
      if (fila.diferencia) {
        html += "<p><strong>Diferencia hoy − foto: " +
          escapar(fila.diferencia.texto) + ".</strong></p>";
      }
      if (fila.declaracion) {
        html += "<p>" + escapar(fila.declaracion) + "</p>";
      }
      html += "</li>";
    }
    html += "</ul>" +
      '<button type="button" class="boton secundario" ' +
      'data-salir-comparacion-foto>Salir de la comparación</button>' +
      "<p>Al salir, la vista viva queda intacta, con sus filtros, " +
      "cruce y comparación como estaban.</p></section>";
    return html;
  }
  async function cargarHistoricoFotos(zona, opciones) {
    const seq = ++historicoFotosSeq;
    const opts = opciones || {};
    if (!PD.panel) return;
    if (!PD.panel.guardado) {
      /* Panel compuesto aún sin guardar: no se guarda en silencio
         al abrir; guardar la foto guarda antes el panel, declarado. */
      zona.innerHTML = "<h4>Histórico del panel «" +
        escapar(PD.panel.nombre || "") + "»</h4>" +
        "<p>Este panel aún no está guardado, así que todavía no " +
        "tiene histórico ni foto automática. Se conservan las " +
        "fotos de los últimos 13 meses desde su fecha de toma. " +
        "Al pulsar «Guardar foto de hoy» se guarda primero el " +
        "panel y después su foto.</p>" +
        '<button type="button" class="boton secundario" ' +
        'data-que-promete="1">Qué promete ETLMaster</button>' +
        '<button type="button" class="boton" ' +
        'data-guardar-foto-hoy>Guardar foto de hoy del panel «' +
        escapar(PD.panel.nombre || "") + "»</button>" +
        '<p data-historico-mensaje role="status"></p>' +
        '<div data-comparacion-foto></div>';
      enlazarBotonesHistorico(zona);
      return;
    }
    try {
      const datos = await api(rutaFotosPanel());
      if (seq !== historicoFotosSeq || !zona.isConnected) return;
      zona.innerHTML = historicoFotosHtml(datos);
      enlazarBotonesHistorico(zona);
      if (opts.mensaje) {
        const mensaje = zona.querySelector("[data-historico-mensaje]");
        if (mensaje) mensaje.textContent = opts.mensaje;
      }
      if (opts.enfocarGuardar) {
        const boton = zona.querySelector("[data-guardar-foto-hoy]");
        if (boton) boton.focus({ preventScroll: true });
      }
      if (comparacionFotoAbierta) {
        await mostrarComparacionFoto(zona, comparacionFotoAbierta,
          { sinFoco: true });
      }
      if (historicoFocoPendiente) {
        const destino = zona.querySelector(historicoFocoPendiente);
        historicoFocoPendiente = null;
        if (destino) destino.focus({ preventScroll: true });
      }
    } catch (error) {
      if (seq !== historicoFotosSeq || !zona.isConnected) return;
      zona.innerHTML = "<h4>Histórico del panel</h4><p>No se ha " +
        "podido cargar el histórico: " +
        escapar(detalleErrorLlano(error)) +
        " Las cifras vivas no se han tocado.</p>";
    }
  }
  function salirComparacionFoto(zona) {
    /* Corrección 10 F8 G4 p.3 (vecino QA): la comparación es la
       capa superior dentro del flotante de procedencia. Salir de
       ella —botón o Escape— deja la procedencia abierta y el
       foco visible en «Comparar con hoy» de esa foto. */
    const fotoId = comparacionFotoAbierta;
    if (!fotoId || !zona) return false;
    const destino = zona.querySelector("[data-comparacion-foto]");
    if (!destino || !destino.innerHTML) return false;
    comparacionFotoAbierta = null;
    destino.innerHTML = "";
    const boton = zona.querySelector(
      '[data-comparar-foto="' + CSS.escape(fotoId) + '"]');
    if (boton) enfocarVisible(boton);
    anunciar("Comparación contra la foto cerrada. La vista " +
      "viva sigue intacta.");
    return true;
  }
  async function mostrarComparacionFoto(zona, fotoId, opciones) {
    const opts = opciones || {};
    const destino = zona.querySelector("[data-comparacion-foto]");
    if (!destino) return;
    destino.innerHTML = "<p>Comparando con la foto…</p>";
    try {
      const datos = await api(rutaFotosPanel() + "/" +
        encodeURIComponent(fotoId) + "/comparar");
      if (!destino.isConnected) return;
      comparacionFotoAbierta = fotoId;
      destino.innerHTML = comparacionFotoHtml(datos);
      const salir = destino.querySelector(
        "[data-salir-comparacion-foto]");
      if (salir) salir.addEventListener("click", () =>
        salirComparacionFoto(zona));
      if (!opts.sinFoco) {
        const titulo = destino.querySelector(
          "[data-comparacion-titulo]");
        if (titulo) titulo.focus({ preventScroll: true });
        anunciar("Comparación contra la foto abierta. La cabecera " +
          "sigue diciendo la frescura viva de hoy.");
      }
    } catch (error) {
      if (!destino.isConnected) return;
      destino.innerHTML = "<p>No se ha podido comparar con la " +
        "foto: " + escapar(detalleErrorLlano(error)) + "</p>";
    }
  }
  function enlazarBotonesHistorico(zona) {
    const promete = zona.querySelector("[data-que-promete]");
    if (promete) promete.addEventListener("click", abrirQuePromete);
    const guardar = zona.querySelector("[data-guardar-foto-hoy]");
    if (guardar && !guardar.disabled) {
      guardar.addEventListener("click", async () => {
        /* Corrección 10 F8 G4 p.2/3 (vecino): aria-disabled y no
           disabled; el foco visible se queda en el botón. */
        if (guardar.getAttribute("aria-disabled") === "true") {
          return;
        }
        guardar.setAttribute("aria-disabled", "true");
        guardar.textContent = "Guardando foto…";
        try {
          if (!await asegurarPanelGuardado()) {
            throw new Error("No se ha podido guardar el panel " +
              "antes de su foto; no se ha guardado ninguna foto.");
          }
          const respuesta = await apiJson(rutaFotosPanel(), "POST", {});
          anunciar(respuesta.anuncio || "Foto de hoy guardada.");
          await cargarHistoricoFotos(zona, {
            mensaje: respuesta.anuncio || "Foto de hoy guardada.",
            enfocarGuardar: true,
          });
        } catch (error) {
          const texto = detalleErrorLlano(error);
          const mensaje = zona.querySelector(
            "[data-historico-mensaje]");
          if (mensaje) mensaje.textContent = texto;
          anunciar(texto);
          guardar.removeAttribute("aria-disabled");
          guardar.textContent = "Guardar foto de hoy del panel «" +
            ((PD.panel && PD.panel.nombre) || "") + "»";
          guardar.focus({ preventScroll: true });
        }
      });
    }
    zona.querySelectorAll("[data-comparar-foto]")
      .forEach((boton) => boton.addEventListener("click", () =>
        mostrarComparacionFoto(zona, boton.dataset.compararFoto)));
  }
  function enlazarHistoricoFotos() {
    const cuerpo = $("procedencia-flotante-cuerpo");
    if (!cuerpo) return;
    const zona = cuerpo.querySelector("[data-historico-fotos]");
    if (zona) cargarHistoricoFotos(zona);
  }
  function abrirHistoricoPanel(boton) {
    /* Entrada al histórico también en paneles manuales o de banco,
       sin contexto de salida: misma flotante C, mismo foco/Esc. */
    const zonaFlotante = $("dashboard-procedencia-flotante");
    if (!PD.panel || !zonaFlotante) return;
    cerrarMenus();
    flotanteProcedenciaModo = { tipo: "historico" };
    focoAntesProcedencia = boton || document.activeElement;
    selectorFocoProcedencia = "[data-historico-panel]";
    $("procedencia-flotante-titulo").textContent =
      "Histórico del panel «" + PD.panel.nombre + "»";
    $("procedencia-flotante-cuerpo").innerHTML =
      historicoFotosPlaceholderHtml();
    enlazarHistoricoFotos();
    zonaFlotante.hidden = false;
    /* Corrección 7 F8 G4 p.3: sin heredar el scroll de la
       apertura anterior, «Cerrar» nacía fuera de viewport. */
    zonaFlotante.scrollTop = 0;
    posicionarFlotante(zonaFlotante, boton);
    enfocarVisible($("procedencia-flotante-cerrar"));
    anunciar("Histórico del panel abierto. Ciérralo con Esc o " +
      "con «Cerrar».");
  }
  function actualizarCadenciaEnMemoria(nombre, respuesta) {
    /* Todas las copias de la fuente en el payload cargado dicen lo
       mismo sin refetch del dashboard: filtros, cruce y comparación
       no se pierden por guardar una cadencia. */
    const arranque = (estado.dashboard && estado.dashboard.arranque) || {};
    const listas = [];
    const recoger = (contexto, perfil) => {
      if (contexto) {
        if (contexto.fuentes) listas.push(contexto.fuentes);
        if (contexto.reloj && contexto.reloj.fuentes) {
          listas.push(contexto.reloj.fuentes);
        }
      }
      if (perfil && perfil.fuentes_alimentadoras) {
        listas.push(perfil.fuentes_alimentadoras);
      }
    };
    recoger(arranque.contexto, arranque.perfil);
    for (const propio of Object.values(arranque.por_salida || {})) {
      if (propio) recoger(propio.contexto, propio.perfil);
    }
    for (const lista of listas) {
      for (const fuente of lista) {
        if (fuente.nombre !== nombre) continue;
        fuente.cadencia_dias = respuesta.cadencia_dias;
        fuente.cadencia_propuesta_dias =
          respuesta.cadencia_propuesta_dias;
        fuente.cadencia_propuesta_cargas =
          respuesta.cadencia_propuesta_cargas;
        fuente.tarde = fuenteTarde(fuente, Date.now());
        fuente.esperada_en = fuente.cadencia_dias && fuente.llegada_en
          ? new Date(Date.parse(fuente.llegada_en) +
              fuente.cadencia_dias * 86400000).toISOString()
          : null;
      }
    }
  }
  async function refrescarVerdadFuentes() {
    /* Tras guardar una cadencia, la procedencia (contexto y
       piezas) la reescribe el servidor: se refrescan solo
       contextos/perfiles y textos de procedencia, sin tocar la
       definición local (filtros, cruce y comparación intactos). */
    const tablero = await api("/api/proyectos/" +
      encodeURIComponent(estado.proyectoId) + "/dashboard");
    const arranque = estado.dashboard && estado.dashboard.arranque;
    const nuevo = tablero && tablero.arranque;
    if (!arranque || !nuevo) return;
    arranque.contexto = nuevo.contexto;
    arranque.perfil = nuevo.perfil;
    arranque.por_salida = nuevo.por_salida;
    arranque.propuestas = nuevo.propuestas;
    const procedenciaPorPieza = new Map();
    const recoger = (piezasLista) => {
      for (const pieza of piezasLista || []) {
        if (pieza && pieza.id && pieza.opciones &&
            pieza.opciones.procedencia) {
          procedenciaPorPieza.set(pieza.id, pieza.opciones.procedencia);
        }
      }
    };
    for (const panel of tablero.paneles || []) {
      recoger(panel.definicion && panel.definicion.piezas);
    }
    for (const propuesta of nuevo.propuestas || []) {
      recoger([propuesta.pieza]);
    }
    for (const propio of Object.values(nuevo.por_salida || {})) {
      for (const propuesta of (propio && propio.propuestas) || []) {
        recoger([propuesta.pieza]);
      }
    }
    for (const pieza of piezas()) {
      const texto = procedenciaPorPieza.get(pieza.id);
      if (texto && pieza.opciones) pieza.opciones.procedencia = texto;
    }
  }
  function enlazarCadenciaFuentes(contexto) {
    const cuerpo = $("procedencia-flotante-cuerpo");
    if (!cuerpo) return;
    const reloj = (contexto && contexto.reloj) || {};
    const fuentes = reloj.fuentes || contexto.fuentes || [];
    cuerpo.querySelectorAll("[data-cadencia-propuesta]")
      .forEach((boton) => boton.addEventListener("click", () => {
        const indice = boton.dataset.cadenciaPropuesta;
        const dias = Number(boton.dataset.dias);
        const select = cuerpo.querySelector(
          '[data-cadencia-select="' + indice + '"]');
        const entrada = cuerpo.querySelector(
          '[data-cadencia-dias="' + indice + '"]');
        const zonaDias = cuerpo.querySelector(
          '[data-cadencia-dias-zona="' + indice + '"]');
        if ([1, 7, 30].includes(dias)) {
          select.value = String(dias);
          zonaDias.hidden = true;
        } else {
          select.value = "n";
          entrada.value = String(dias);
          zonaDias.hidden = false;
        }
        const guardar = cuerpo.querySelector(
          '[data-cadencia-guardar="' + indice + '"]');
        if (guardar) guardar.focus({ preventScroll: true });
        anunciar("Propuesta puesta en el editor: pulsa «Guardar " +
          "cadencia» para confirmarla. Aún no se ha guardado nada.");
      }));
    cuerpo.querySelectorAll("[data-cadencia-select]")
      .forEach((select) => select.addEventListener("change", () => {
        const zonaDias = cuerpo.querySelector(
          '[data-cadencia-dias-zona="' +
          select.dataset.cadenciaSelect + '"]');
        if (zonaDias) zonaDias.hidden = select.value !== "n";
      }));
    cuerpo.querySelectorAll("[data-cadencia-guardar]")
      .forEach((boton) => boton.addEventListener("click", async () => {
        const indice = Number(boton.dataset.cadenciaGuardar);
        const fuente = fuentes[indice];
        if (!fuente) return;
        const error = cuerpo.querySelector(
          '[data-cadencia-error="' + indice + '"]');
        const mostrarError = (texto) => {
          if (error) { error.textContent = texto; error.hidden = false; }
          anunciar(texto);
        };
        const select = cuerpo.querySelector(
          '[data-cadencia-select="' + indice + '"]');
        let dias = null;
        if (select.value === "n") {
          const entrada = cuerpo.querySelector(
            '[data-cadencia-dias="' + indice + '"]');
          dias = Number(entrada.value);
          if (!Number.isInteger(dias) || dias < 1 || dias > 365) {
            mostrarError("La cadencia tiene que ser un número " +
              "entero de días entre 1 y 365. No se ha guardado nada.");
            entrada.focus({ preventScroll: true });
            return;
          }
        } else if (select.value !== "") {
          dias = Number(select.value);
        }
        /* Corrección 10 F8 G4 p.2/3 (vecino): aria-disabled y no
           disabled; el foco visible se queda en el botón. */
        if (boton.getAttribute("aria-disabled") === "true") return;
        boton.setAttribute("aria-disabled", "true");
        boton.textContent = "Guardando…";
        try {
          const respuesta = await apiJson(
            "/api/proyectos/" + encodeURIComponent(estado.proyectoId) +
            "/dashboard/cadencia-fuente", "PUT", {
              salida_id: reloj.salida_id,
              nombre_fuente: fuente.nombre,
              cadencia_dias: dias,
            });
          actualizarCadenciaEnMemoria(fuente.nombre, respuesta);
          try { await refrescarVerdadFuentes(); } catch (e) { /* la cadencia ya está guardada; la procedencia se pone al día al recargar */ }
          pintarContexto();
          repintarAvisosTarde();
          tardeEnPantalla = claveTardeEnPantalla();
          const actual = arranqueActual();
          const contextoActual = (actual && actual.contexto) || contexto;
          cuerpo.innerHTML = detalleFuentesHtml(contextoActual);
          enlazarCadenciaFuentes(contextoActual);
          enlazarHistoricoFotos();
          const guardar = cuerpo.querySelector(
            '[data-cadencia-guardar="' + indice + '"]');
          if (guardar) guardar.focus({ preventScroll: true });
          anunciar(dias
            ? "Cadencia guardada: esperas datos nuevos " +
              cadenciaLlana(dias) + " de «" + fuente.nombre + "»."
            : "Cadencia quitada de «" + fuente.nombre +
              "»: ya no avisará de que llega tarde.");
        } catch (fallo) {
          boton.removeAttribute("aria-disabled");
          boton.textContent = "Guardar cadencia";
          mostrarError((fallo && fallo.message) ||
            "No se ha podido guardar la cadencia. " +
            "No se ha guardado nada.");
          boton.focus({ preventScroll: true });
        }
      }));
  }
  function abrirDetalleFuentes(boton) {
    const arranque = arranqueActual();
    const contexto = arranque && arranque.contexto;
    const zonaFlotante = $("dashboard-procedencia-flotante");
    if (!contexto || !zonaFlotante) return;
    cerrarMenus();
    flotanteProcedenciaModo = { tipo: "historial",
      salidaId: (contexto.reloj && contexto.reloj.salida_id) || null };
    focoAntesProcedencia = boton || document.activeElement;
    selectorFocoProcedencia = boton &&
      boton.hasAttribute("data-chip-tarde")
      ? "[data-chip-tarde]"
      : boton && boton.hasAttribute("data-reloj-llegada")
        ? "[data-reloj-llegada]" : "[data-procedencia-contexto]";
    const salida = (contexto.reloj && contexto.reloj.salida) ||
      contexto.que_se_mira || "";
    $("procedencia-flotante-titulo").textContent =
      "Fuentes e historial de cargas" +
      (salida ? " de la salida «" + salida + "»" : "");
    $("procedencia-flotante-cuerpo").innerHTML =
      detalleFuentesHtml(contexto);
    enlazarCadenciaFuentes(contexto);
    enlazarHistoricoFotos();
    zonaFlotante.hidden = false;
    /* Corrección 7 F8 G4 p.3: sin heredar el scroll de la
       apertura anterior, «Cerrar» nacía fuera de viewport. */
    zonaFlotante.scrollTop = 0;
    posicionarFlotante(zonaFlotante, boton);
    enfocarVisible($("procedencia-flotante-cerrar"));
    anunciar("Fuentes e historial de cargas abierto. " +
      "Ciérralo con Esc o con «Cerrar».");
  }
  function repintarHistorialFuentesAbierto() {
    /* P20: con el historial abierto, «Actualizar ahora» puede
       terminar (flotante no modal) y el cuerpo quedaba con la
       última carga de antes junto al resumen nuevo. Se repinta en
       sitio con el contexto ya refrescado por cargarInformes, sin
       peticiones nuevas y con el mismo HTML de siempre. Solo en
       modo historial y solo si sigue siendo la misma salida: una
       «De dónde sale» de pieza no se pisa y otro panel no cambia
       el sujeto en silencio. Editor de cadencia sin guardar, foco
       dentro del cuerpo y scroll se conservan. */
    const zona = $("dashboard-procedencia-flotante");
    const cuerpo = $("procedencia-flotante-cuerpo");
    if (!zona || zona.hidden || !cuerpo ||
        !flotanteProcedenciaModo ||
        flotanteProcedenciaModo.tipo !== "historial") return false;
    const arranque = arranqueActual();
    const contexto = arranque && arranque.contexto;
    const salidaId = contexto && contexto.reloj &&
      contexto.reloj.salida_id;
    if (!contexto || !salidaId ||
        salidaId !== flotanteProcedenciaModo.salidaId) return false;
    const editores = new Map();
    cuerpo.querySelectorAll("[data-cadencia-select]")
      .forEach((select) => {
        const indice = select.dataset.cadenciaSelect;
        const entrada = cuerpo.querySelector(
          '[data-cadencia-dias="' + indice + '"]');
        const error = cuerpo.querySelector(
          '[data-cadencia-error="' + indice + '"]');
        editores.set(indice, { select: select.value,
          dias: entrada ? entrada.value : "",
          error: error && !error.hidden ? error.textContent : "" });
      });
    const activo = document.activeElement;
    let selectorFoco = null;
    let cursorFoco = null;
    if (activo && cuerpo.contains(activo) &&
        activo.hasAttribute) {
      for (const atributo of ["data-cadencia-select",
          "data-cadencia-dias", "data-cadencia-guardar",
          "data-cadencia-propuesta", "data-guardar-foto-hoy",
          "data-comparar-foto", "data-salir-comparacion-foto"]) {
        if (activo.hasAttribute(atributo)) {
          const valorAtributo = activo.getAttribute(atributo);
          selectorFoco = valorAtributo
            ? "[" + atributo + '="' + valorAtributo + '"]'
            : "[" + atributo + "]";
          break;
        }
      }
      if (typeof activo.selectionStart === "number") {
        cursorFoco = activo.selectionStart;
      }
    }
    const scrollZona = zona.scrollTop;
    const scrollCuerpo = cuerpo.scrollTop;
    const salida = (contexto.reloj && contexto.reloj.salida) ||
      contexto.que_se_mira || "";
    $("procedencia-flotante-titulo").textContent =
      "Fuentes e historial de cargas" +
      (salida ? " de la salida «" + salida + "»" : "");
    cuerpo.innerHTML = detalleFuentesHtml(contexto);
    enlazarCadenciaFuentes(contexto);
    for (const [indice, editor] of editores) {
      const select = cuerpo.querySelector(
        '[data-cadencia-select="' + indice + '"]');
      if (!select) continue;
      if ([...select.options].some((o) => o.value === editor.select)) {
        select.value = editor.select;
      }
      const zonaDias = cuerpo.querySelector(
        '[data-cadencia-dias-zona="' + indice + '"]');
      if (zonaDias) zonaDias.hidden = select.value !== "n";
      const entrada = cuerpo.querySelector(
        '[data-cadencia-dias="' + indice + '"]');
      if (entrada) entrada.value = editor.dias;
      if (editor.error) {
        const error = cuerpo.querySelector(
          '[data-cadencia-error="' + indice + '"]');
        if (error) {
          error.textContent = editor.error;
          error.hidden = false;
        }
      }
    }
    zona.scrollTop = scrollZona;
    cuerpo.scrollTop = scrollCuerpo;
    if (selectorFoco) {
      const destino = cuerpo.querySelector(selectorFoco);
      if (destino) {
        destino.focus({ preventScroll: true });
        if (cursorFoco !== null && destino.setSelectionRange) {
          try { destino.setSelectionRange(cursorFoco, cursorFoco); }
          catch (e) { /* foco basta */ }
        }
      } else if (selectorFoco.includes("foto")) {
        /* El histórico se rellena al llegar su lectura: el foco
           vuelve a su botón equivalente cuando aparece. */
        historicoFocoPendiente = selectorFoco;
      }
    }
    return true;
  }
  /* F4 G4 (D2 A): «Actualizar ahora» manual y honesto. Trae datos
     nuevos de las fuentes conectadas que alimentan esta salida
     (URL/API/Sheets/BD y archivo con ruta vigilada declarada,
     que se relee de su ruta si encaja) y después recalcula; un
     archivo sin ruta se declara con enlace a Llegada y la foto
     fija no se toca. La
     contraseña de una BD de servidor sin llave guardada se pide
     en el momento, viaja solo en esa petición y la tecleada no
     se guarda; con llave guardada se usa esa. Sin tocar
     Programar. */
  function claseReconsulta(fuente) {
    if (fuente && fuente.reconsulta) return fuente.reconsulta;
    if (!fuente) return "sin_conexion";
    if (fuente.origen === "archivo") return "archivo";
    if (fuente.origen === "foto") return "foto";
    return "directa";
  }
  function textoAyudaActualizar(fuentes) {
    const traibles = fuentes.filter((f) =>
      ["directa", "ruta_vigilada", "contrasena", "sin_conexion"]
        .includes(claseReconsulta(f)));
    const archivos = fuentes.filter((f) =>
      claseReconsulta(f) === "archivo");
    const fotos = fuentes.filter((f) => claseReconsulta(f) === "foto");
    const noEnServidor = fuentes.filter((f) =>
      claseReconsulta(f) === "no_en_servidor");
    const nombres = (lista) => lista.map((f) =>
      "«" + f.nombre + "»").join(", ");
    /* Lo no traíble se declara por clase y nombre, con las mismas
       palabras del diálogo al pulsar (P6), haya o no traíbles. */
    let declaraciones = "";
    if (archivos.length) {
      declaraciones += " Los archivos sin ruta vigilada declarada (" +
        nombres(archivos) +
        ") se vuelven a cargar en «2 · Llegada de datos»: " +
        "desde aquí no se traen.";
    }
    const conRuta = fuentes.filter((f) =>
      claseReconsulta(f) === "ruta_vigilada");
    if (conRuta.length) {
      declaraciones += " El archivo con ruta vigilada (" +
        nombres(conRuta) + ") se relee de su ruta declarada " +
        "en «6 · Programar» si encaja.";
    }
    if (fotos.length) {
      declaraciones += fotos.length === 1
        ? " La foto fija (" + nombres(fotos) + ") no se actualiza."
        : " Las fotos fijas (" + nombres(fotos) +
          ") no se actualizan.";
    }
    if (noEnServidor.length) {
      declaraciones += noEnServidor.length === 1
        ? " La base de datos de archivo (" + nombres(noEnServidor) +
          ") en el servicio web no se conecta a archivos del " +
          "servidor."
        : " Las bases de datos de archivo (" +
          nombres(noEnServidor) + ") en el servicio web no se " +
          "conectan a archivos del servidor.";
    }
    if (!traibles.length) {
      /* Sin traíbles la ayuda no promete traer de una lista vacía
         (parcial P1, QA final 0.11.140): declara que ninguna se
         trae desde aquí y lo que sí se puede al pulsar. */
      return "Ninguna fuente de esta salida se puede traer desde " +
        "aquí, así que «Actualizar ahora» no traería datos " +
        "nuevos." + declaraciones + (archivos.length
          ? " Al pulsar puedes ir a «2 · Llegada de datos» o solo " +
            "recalcular con lo ya cargado, sin que la llegada de " +
            "ninguna fuente se mueva."
          : " Al pulsar puedes solo recalcular con lo ya cargado, " +
            "sin que la llegada de ninguna fuente se mueva.") +
        " «▶ Ejecutar transformación» también solo recalcula con " +
        "lo ya cargado.";
    }
    return "Trae datos nuevos de las fuentes conectadas de " +
      "esta salida (" + nombres(traibles) + ") y después " +
      "recalcula las cifras. «▶ Ejecutar transformación» " +
      "solo recalcula con lo ya cargado." + declaraciones;
  }
  function botonActualizarHtml(contexto) {
    const fuentes = (contexto.reloj && contexto.reloj.fuentes) ||
      contexto.fuentes || [];
    if (!fuentes.length) return "";
    const enCurso = actualizacionEnCurso &&
      actualizacionEnCurso.proyectoId === estado.proyectoId;
    const estadoVisible = enCurso && actualizacionEnCurso.estado;
    const resumen = (estadoVisible && estadoVisible.resumen) || "";
    const etiqueta = enCurso
      ? "◐ " + (resumen || "Actualizando…")
      : "↻ Actualizar ahora";
    /* aria-disabled y no disabled: un botón disabled echa el foco
       a BODY y se pierde dónde estaba la persona (F3 p15); el
       clic en curso se rechaza en llano en alPulsarActualizar. */
    let html = '<button type="button" class="boton secundario" ' +
      'data-actualizar-ahora' +
      (enCurso ? ' aria-disabled="true"' : "") +
      ' title="' + escapar(textoAyudaActualizar(fuentes)) + '"' +
      ' aria-label="' + escapar(enCurso
        ? etiqueta + ". Actualización en curso: el resto de la " +
          "pantalla sigue respondiendo."
        : "Actualizar ahora") + '"' +
      ' aria-description="' +
      escapar(textoAyudaActualizar(fuentes)) +
      '">' + escapar(etiqueta) + "</button>";
    if (enCurso) {
      html += '<button type="button" class="boton secundario" ' +
        'data-detener-actualizacion aria-label="Detener la ' +
        "actualización: no se traerá ninguna fuente más ni se " +
        'recalculará a medias">■ Detener</button>' +
        '<span class="solo-lector" role="status">' +
        escapar(resumen || "Actualizando…") + "</span>";
    }
    return html;
  }
  function abrirDialogoActualizar(cuerpoHtml, textoConfirmar,
      alConfirmar, mostrarLlegada) {
    const dialogo = $("dialogo-actualizar-ahora");
    if (!dialogo) return;
    $("actualizar-ahora-cuerpo").innerHTML = cuerpoHtml;
    const confirmar = $("actualizar-ahora-confirmar");
    confirmar.textContent = textoConfirmar;
    confirmarActualizacionPendiente = alConfirmar;
    const llegada = $("actualizar-ahora-llegada");
    if (llegada) llegada.hidden = !mostrarLlegada;
    abrirDialogoDashboard(dialogo);
    const primerCampo = dialogo.querySelector(
      'input[type="password"]');
    (primerCampo || confirmar).focus({ preventScroll: true });
  }
  function cerrarDialogoActualizar() {
    const dialogo = $("dialogo-actualizar-ahora");
    if (dialogo) {
      dialogo.querySelectorAll('input[type="password"]')
        .forEach((campo) => { campo.value = ""; });
      if (dialogo.open) dialogo.close();
    }
    confirmarActualizacionPendiente = null;
  }
  function alPulsarActualizar(boton) {
    if (actualizacionEnCurso) {
      anunciar("Ya se están actualizando las fuentes de esta " +
        "salida: espera a que termine o pulsa «Detener».");
      return;
    }
    const arranque = arranqueActual();
    const contexto = arranque && arranque.contexto;
    const reloj = (contexto && contexto.reloj) || {};
    const fuentes = reloj.fuentes || (contexto && contexto.fuentes) || [];
    if (!contexto || !reloj.salida_id || !fuentes.length) {
      mensaje("mensaje-informes",
        "Esta salida no tiene fuentes alimentadoras conectadas en " +
        "el lienzo, así que no hay nada que traer desde aquí. " +
        "Conecta una fuente en «3 · Trabajo» y vuelve a " +
        "intentarlo; no se ha cambiado nada.", "fallo");
      anunciar("Sin fuentes alimentadoras: no hay nada que traer " +
        "desde aquí.");
      return;
    }
    const salidaId = reloj.salida_id;
    const traibles = fuentes.filter((f) =>
      ["directa", "ruta_vigilada", "contrasena", "sin_conexion"]
        .includes(claseReconsulta(f)));
    const archivos = fuentes.filter((f) =>
      claseReconsulta(f) === "archivo");
    const fotos = fuentes.filter((f) => claseReconsulta(f) === "foto");
    if (!traibles.length) {
      /* Sin ninguna reconsultable no se promete frescura (p6):
         elegir entre ir a Llegada o solo recalcular, declarado. */
      const lista = fuentes.map((f) => "<li>«" +
        escapar(f.nombre || "Fuente") + "»: " +
        (claseReconsulta(f) === "foto"
          ? "foto fija, no se actualiza."
          : claseReconsulta(f) === "no_en_servidor"
            ? "base de datos de archivo: en el servicio web no se " +
              "conecta a archivos del servidor."
            : "es un archivo; vuelve a cargarlo en " +
              "«2 · Llegada de datos».") + "</li>").join("");
      abrirDialogoActualizar(
        "<p>Ninguna fuente de esta salida se puede traer desde " +
        "aquí, así que «Actualizar ahora» no traería datos " +
        "nuevos:</p><ul>" + lista + "</ul><p>Puedes ir a " +
        "«2 · Llegada de datos» a volver a cargar los archivos, " +
        "o solo recalcular con lo ya cargado, sin que la llegada " +
        "de ninguna fuente se mueva.</p>",
        "Solo recalcular con lo cargado",
        () => lanzarActualizacion(
          { salida_id: salidaId, contrasenas: [],
            solo_recalcular: true }),
        true);
      return;
    }
    const bds = fuentes.filter((f) =>
      claseReconsulta(f) === "contrasena" && !f.llave_guardada);
    if (!bds.length) {
      lanzarActualizacion(
        { salida_id: salidaId, contrasenas: [], solo_recalcular: false });
      return;
    }
    /* BD de servidor sin llave guardada: contraseña en el
       momento y la tecleada no se guarda.
       Marcar «No traerla ahora» deja esa fuente sin tocar y
       declarada en el resumen; el resto sigue su curso. */
    const campos = bds.map((fuente, indice) =>
      '<div class="actualizar-fuente-bd">' +
      "<p><strong>«" + escapar(fuente.nombre || "Fuente") +
      "»</strong> (tabla «" + escapar(fuente.tabla_bd || "") +
      (fuente.contrasena_opcional
        ? "») es un archivo Access que puede llevar contraseña: " +
          "si la lleva, escríbela; si no, deja el campo vacío y " +
          "se traerá igual. No está guardada.</p>"
        : "») es una base de datos de servidor y su contraseña no " +
          "está guardada: escríbela aquí o guarda su llave en " +
          "Ajustes, «Llaves de fuentes».</p>") +
      '<label>Contraseña de «' + escapar(fuente.nombre || "Fuente") +
      '» <input type="password" autocomplete="off" ' +
      'data-contrasena-bd="' + indice + '"></label> ' +
      '<label><input type="checkbox" data-no-traer-bd="' + indice +
      '"> No traerla ahora (queda como está)</label></div>').join("");
    const notaArchivos = archivos.length
      ? "<p>Los archivos sin ruta vigilada declarada (" +
        archivos.map((f) =>
          "«" + escapar(f.nombre) + "»").join(", ") +
        ") no se traen desde aquí: se vuelven a cargar en " +
        "«2 · Llegada de datos».</p>" : "";
    const notaFotos = fotos.length
      ? "<p>La foto fija (" + fotos.map((f) =>
          "«" + escapar(f.nombre) + "»").join(", ") +
        ") no se actualiza.</p>" : "";
    abrirDialogoActualizar(
      "<p>Para traer datos nuevos de " +
      traibles.map((f) => "«" + escapar(f.nombre) + "»").join(", ") +
      " y recalcular después, hace falta la contraseña de cada " +
      "base de datos de servidor (en un archivo Access, solo si " +
      "la lleva). Solo se usa para conectar " +
      "ahora en solo lectura: la que escribas aquí no se " +
      "guarda, se olvida al terminar " +
      "o fallar, no queda en registros ni se enseña " +
      "en ningún resumen.</p>" + campos + notaArchivos + notaFotos,
      "Traer datos nuevos y recalcular",
      () => {
        const dialogo = $("dialogo-actualizar-ahora");
        const contrasenas = [];
        bds.forEach((fuente, indice) => {
          const noTraer = dialogo.querySelector(
            '[data-no-traer-bd="' + indice + '"]');
          if (noTraer && noTraer.checked) return;
          const campo = dialogo.querySelector(
            '[data-contrasena-bd="' + indice + '"]');
          contrasenas.push({
            nombre: fuente.nombre,
            tabla: fuente.tabla_bd || "",
            contrasena: campo ? campo.value : "",
          });
        });
        lanzarActualizacion(
          { salida_id: salidaId, contrasenas, solo_recalcular: false });
      },
      false);
  }
  async function lanzarActualizacion(cuerpo) {
    const proyectoId = estado.proyectoId;
    const token = (actualizacionEnCurso
      ? actualizacionEnCurso.token + 1 : 1) + Date.now();
    actualizacionEnCurso = {
      proyectoId, salidaId: cuerpo.salida_id, token, estado: null,
      temporizador: null, ultimoResumen: "",
    };
    pintarContexto();
    pintarBotonEjecutar();
    anunciar(cuerpo.solo_recalcular
      ? "Recalculando con lo ya cargado, sin traer datos nuevos…"
      : "Trayendo datos nuevos de las fuentes conectadas de esta " +
        "salida…");
    try {
      const estadoNuevo = await apiJson(
        "/api/proyectos/" + encodeURIComponent(proyectoId) +
        "/dashboard/actualizar-ahora", "POST", cuerpo);
      if (!actualizacionEnCurso ||
          actualizacionEnCurso.token !== token) return;
      aplicarEstadoActualizacion(estadoNuevo);
      if (actualizacionEnCurso &&
          actualizacionEnCurso.token === token) {
        actualizacionEnCurso.temporizador = setInterval(async () => {
          if (!actualizacionEnCurso ||
              actualizacionEnCurso.token !== token ||
              estado.proyectoId !== proyectoId) return;
          try {
            const nuevo = await api(
              "/api/proyectos/" + encodeURIComponent(proyectoId) +
              "/dashboard/actualizar-ahora");
            if (actualizacionEnCurso &&
                actualizacionEnCurso.token === token) {
              aplicarEstadoActualizacion(nuevo);
            }
          } catch (error) { /* el siguiente tick lo reintenta */ }
        }, 400);
      }
    } catch (error) {
      if (actualizacionEnCurso &&
          actualizacionEnCurso.token === token) {
        actualizacionEnCurso = null;
      }
      pintarContexto();
      pintarBotonEjecutar();
      mensaje("mensaje-informes",
        (error && error.message) ||
        "No se ha podido actualizar. No se ha cambiado nada.",
        "fallo");
      anunciar("No se ha podido actualizar: " +
        ((error && error.message) || "error desconocido"));
    }
  }
  function aplicarEstadoActualizacion(estadoNuevo) {
    if (!actualizacionEnCurso || !estadoNuevo) return;
    actualizacionEnCurso.estado = estadoNuevo;
    if (estadoNuevo.actualizando) {
      pintarContexto();
      if (estadoNuevo.resumen &&
          estadoNuevo.resumen !== actualizacionEnCurso.ultimoResumen) {
        actualizacionEnCurso.ultimoResumen = estadoNuevo.resumen;
        anunciar(estadoNuevo.resumen);
      }
      return;
    }
    const enCurso = actualizacionEnCurso;
    if (enCurso.temporizador) clearInterval(enCurso.temporizador);
    actualizacionEnCurso = null;
    terminarActualizacion(estadoNuevo, enCurso.proyectoId);
  }
  function descriptorFocoActual() {
    const activo = document.activeElement;
    if (!activo || activo === document.body) return null;
    if (activo.hasAttribute && activo.hasAttribute("data-actualizar-ahora")) {
      return "[data-actualizar-ahora]";
    }
    if (activo.hasAttribute &&
        activo.hasAttribute("data-detener-actualizacion")) {
      return "[data-actualizar-ahora]";
    }
    if (activo.id) return "#" + CSS.escape(activo.id);
    const tarjeta = activo.closest
      ? activo.closest("[data-pieza]") : null;
    if (tarjeta) {
      const etiqueta = activo.getAttribute &&
        activo.getAttribute("aria-label");
      return { pieza: tarjeta.dataset.pieza, etiqueta,
        texto: (activo.textContent || "").trim().slice(0, 60) };
    }
    return null;
  }
  /* Nombre distinto de restaurarFoco(zona, capturado) de F2/F3:
     con el mismo nombre, esta declaración sombreaba aquella por
     hoisting y la devolución del foco al repintar no funcionaba. */
  function restaurarFocoActualizacion(descriptor) {
    if (!descriptor) return;
    if (document.activeElement &&
        document.activeElement !== document.body) return;
    let destino = null;
    if (typeof descriptor === "string") {
      destino = document.querySelector(descriptor);
    } else {
      const tarjeta = document.querySelector(
        '[data-pieza="' + CSS.escape(descriptor.pieza) + '"]');
      if (tarjeta) {
        const candidatos = tarjeta.querySelectorAll(
          "button, select, input, [tabindex]");
        destino = [...candidatos].find((c) =>
          (descriptor.etiqueta &&
            c.getAttribute("aria-label") === descriptor.etiqueta) ||
          (descriptor.texto &&
            (c.textContent || "").trim().slice(0, 60) ===
              descriptor.texto)) || tarjeta;
      }
    }
    if (destino && typeof destino.focus === "function") {
      destino.focus({ preventScroll: true });
    }
  }
  async function terminarActualizacion(estadoFinal, proyectoId) {
    /* F3 intacto: filtros, cruce, comparación, detalle y foco
       quedan como estaban; una sesión de edición sin guardar no se
       pisa ni se guarda en silencio. cargarInformes limpia el
       mensaje, así que el resumen se pinta después. */
    const foco = descriptorFocoActual();
    const panelId = PD.panel ? PD.panel.id : null;
    const editando = PD.editando;
    const filtrosAntes = PD.panel
      ? JSON.parse(JSON.stringify(definicion().filtros || [])) : null;
    const interaccionAntes = PD.panel && definicion().arranque
      ? JSON.parse(JSON.stringify(
          definicion().arranque.interaccion || null)) : null;
    if (estado.proyectoId === proyectoId &&
        estado.etapa === "informes" &&
        typeof cargarInformes === "function") {
      try { await cargarInformes(); } catch (error) { /* el resumen manda */ }
    }
    if (estado.proyectoId === proyectoId && PD.panel &&
        PD.panel.id === panelId) {
      let restaurar = false;
      if (!editando && !PD.editando) {
        if (JSON.stringify(definicion().filtros || []) !==
            JSON.stringify(filtrosAntes)) {
          definicion().filtros = filtrosAntes;
          restaurar = true;
        }
        const interaccionAhora = definicion().arranque
          ? definicion().arranque.interaccion || null : null;
        if (JSON.stringify(interaccionAhora) !==
            JSON.stringify(interaccionAntes)) {
          definicion().arranque = definicion().arranque || {};
          if (interaccionAntes) {
            definicion().arranque.interaccion = interaccionAntes;
          } else {
            delete definicion().arranque.interaccion;
          }
          restaurar = true;
        }
      }
      if (restaurar) pintarTodo();
      if (editando && PD.editando && estadoFinal.ejecutado) {
        /* En sesión de edición el panel local no se sustituye:
           las cifras se recalculan en sitio con el dato nuevo. */
        await recalcularAfectadas(
          piezas().map((pieza) => pieza.id),
          "Actualizar ahora");
      } else if (restaurar && estadoFinal.ejecutado) {
        await recalcularAfectadas(
          piezas().map((pieza) => pieza.id),
          "Actualizar ahora");
      }
    }
    pintarContexto();
    pintarBotonEjecutar();
    /* Paneles abiertos repintan la verdad nueva (P15/P20): el
       historial con el contexto ya refrescado y el detalle
       pidiendo sus filas ahora, con filtro/buscador/orden como
       estaban. Solo mismo proyecto y panel: otro sujeto no se
       repinta en silencio. En éxito, fallo con cargas que sí
       llegaron, detenida y solo-recalcular por igual: la verdad
       es la que haya ahora, sin fingir la que no llegó. */
    let historialRepintado = false;
    let detalleRepintado = null;
    if (estado.proyectoId === proyectoId && PD.panel &&
        PD.panel.id === panelId) {
      historialRepintado = repintarHistorialFuentesAbierto();
      if (historialRepintado) enlazarHistoricoFotos();
      detalleRepintado = await repintarDetalleCifraAbierto();
    }
    pintarResumenActualizacion(estadoFinal);
    restaurarFocoActualizacion(foco);
    anunciar(estadoFinal.resumen +
      " El detalle por fuente está en el aviso de la cabecera." +
      (historialRepintado
        ? " El historial de fuentes abierto se ha repintado con " +
          "la verdad nueva." : "") +
      (detalleRepintado && detalleRepintado.texto
        ? " El detalle abierto se ha repintado: " +
          detalleRepintado.texto
        : detalleRepintado && detalleRepintado.error
          ? " El detalle abierto no se ha podido repintar: " +
            detalleRepintado.error
          : ""));
  }
  function pintarResumenActualizacion(estadoFinal) {
    const caja = $("mensaje-informes");
    if (!caja) return;
    if (typeof temporizadoresMensaje !== "undefined") {
      clearTimeout(temporizadoresMensaje.get("mensaje-informes"));
    }
    const hayFallo = (estadoFinal.fuentes || []).some((f) =>
      f.estado === "fallo");
    const hayAviso = estadoFinal.detenida ||
      (estadoFinal.fuentes || []).some((f) =>
        ["sin_tocar", "detenida", "archivo", "foto", "declarada"]
          .includes(f.estado));
    caja.className = "mensaje " +
      (hayFallo ? "fallo" : hayAviso ? "aviso-msg" : "exito");
    caja.setAttribute("role", hayFallo ? "alert" : "status");
    const lineas = (estadoFinal.fuentes || [])
      .filter((f) => f.texto)
      .map((f) => "<li>" + escapar(f.texto) + "</li>").join("");
    caja.innerHTML = "<strong>" + escapar(estadoFinal.resumen) +
      "</strong>" + (lineas
        ? '<ul class="resumen-actualizacion">' + lineas + "</ul>"
        : "") +
      '<span class="fila-botones">' +
      (estadoFinal.hay_archivos
        ? '<button type="button" class="boton secundario" ' +
          'data-actualizar-ir-llegada>Ir a «2 · Llegada de ' +
          "datos»</button>" : "") +
      '<button type="button" class="boton secundario" ' +
      'data-actualizar-cerrar-aviso>Cerrar aviso</button></span>';
    const irLlegada = caja.querySelector("[data-actualizar-ir-llegada]");
    if (irLlegada) irLlegada.addEventListener("click", () => {
      if (typeof mostrarEtapa === "function") mostrarEtapa("llegada");
    });
    const cerrar = caja.querySelector("[data-actualizar-cerrar-aviso]");
    if (cerrar) cerrar.addEventListener("click", () => {
      caja.innerHTML = "";
      caja.className = "mensaje";
      const boton = document.querySelector("[data-actualizar-ahora]");
      if (boton) boton.focus({ preventScroll: true });
    });
  }
  async function detenerActualizacion() {
    if (!actualizacionEnCurso) return;
    const proyectoId = actualizacionEnCurso.proyectoId;
    try {
      const estadoNuevo = await apiJson(
        "/api/proyectos/" + encodeURIComponent(proyectoId) +
        "/dashboard/actualizar-ahora/detener", "POST", {});
      aplicarEstadoActualizacion(estadoNuevo);
      /* El anuncio es el resumen del servidor, honesto por fase:
         trayendo habla de la fuente en curso y ya recalculando
         habla de cortar entre pasos, nunca de una fuente que ya
         no está llegando. */
      anunciar((estadoNuevo && estadoNuevo.resumen) ||
        "Deteniendo la actualización.");
    } catch (error) {
      anunciar("No se ha podido pedir la detención: " +
        ((error && error.message) || "error desconocido"));
    }
  }
  async function reanudarActualizacionSiEnCurso() {
    /* Recargar la página o volver a Dashboard con una actualización
       en marcha: se reengancha el sondeo, no se lanza otra. */
    if (actualizacionEnCurso || !estado.proyectoId) return;
    const proyectoId = estado.proyectoId;
    try {
      const estadoNuevo = await api(
        "/api/proyectos/" + encodeURIComponent(proyectoId) +
        "/dashboard/actualizar-ahora");
      if (!estadoNuevo || !estadoNuevo.actualizando ||
          actualizacionEnCurso || estado.proyectoId !== proyectoId) {
        return;
      }
      actualizacionEnCurso = {
        proyectoId, salidaId: null, token: Date.now(),
        estado: estadoNuevo, temporizador: null, ultimoResumen: "",
      };
      const token = actualizacionEnCurso.token;
      aplicarEstadoActualizacion(estadoNuevo);
      if (actualizacionEnCurso &&
          actualizacionEnCurso.token === token) {
        actualizacionEnCurso.temporizador = setInterval(async () => {
          if (!actualizacionEnCurso ||
              actualizacionEnCurso.token !== token ||
              estado.proyectoId !== proyectoId) return;
          try {
            const nuevo = await api(
              "/api/proyectos/" + encodeURIComponent(proyectoId) +
              "/dashboard/actualizar-ahora");
            if (actualizacionEnCurso &&
                actualizacionEnCurso.token === token) {
              aplicarEstadoActualizacion(nuevo);
            }
          } catch (error) { /* el siguiente tick lo reintenta */ }
        }, 400);
      }
    } catch (error) { /* sin actualización que reanudar */ }
  }

  function limitesPanel() {
    /* F8 G3: los números vienen del servidor (una sola fuente de
       verdad con Ayuda y archivo); el respaldo solo cubre un
       payload viejo sin declaración. */
    const limites = (estado.dashboard && estado.dashboard.arranque &&
      estado.dashboard.arranque.limites) ||
      (estado.esqueletoLimite && estado.esqueletoLimite.limites);
    return limites || { filas_prometidas: 200000, filas_muestra: 1000,
      filas_seguir_seguro: 500000, piezas_por_panel: 60,
      paneles_por_proyecto: 20 };
  }
  function salidaLimiteActual() {
    const interaccion = (definicion().arranque || {}).interaccion || {};
    return ["agregar", "muestra", "seguir"].includes(
      interaccion.salida_limite) ? interaccion.salida_limite : null;
  }
  function salidaLimiteOrigenActual() {
    const interaccion = (definicion().arranque || {}).interaccion || {};
    return ["limite", "espera"].includes(
      interaccion.salida_limite_origen)
      ? interaccion.salida_limite_origen : null;
  }
  function elegirSalidaLimite(modo, origen) {
    /* D4: elegir, cambiar o deshacer la salida sin perder
       composición ni filtros (matriz p.16). Desde la banda del
       esqueleto (antes de que cargue el panel) la elección queda
       pendiente y se aplica en cuanto el panel existe. El origen
       manda al volver dentro del límite (p.15, corrección 4): la
       elección de la banda caduca y restaura las cifras enteras;
       la muestra del aviso de espera G2 sigue dentro, con banda
       y deshacer en pantalla. */
    const origenEfectivo = modo
      ? (origen === "espera" ? "espera" : "limite") : null;
    if (!PD.panel) {
      estado.salidaLimitePendiente = modo;
      estado.salidaLimiteOrigenPendiente = origenEfectivo;
      if (estado.esqueletoLimite) {
        estado.esqueletoLimite.salida_limite = modo;
        estado.esqueletoLimite.salida_limite_origen = origenEfectivo;
      }
      pintarLimitePanel();
      anunciar("Salida elegida: se aplicará en cuanto cargue el panel.");
      return;
    }
    aplicarInteraccion((def) => {
      def.arranque = def.arranque || {};
      def.arranque.interaccion = def.arranque.interaccion || {};
      if (modo) {
        def.arranque.interaccion.salida_limite = modo;
        def.arranque.interaccion.salida_limite_origen =
          origenEfectivo;
      } else {
        delete def.arranque.interaccion.salida_limite;
        delete def.arranque.interaccion.salida_limite_origen;
      }
    }, afectadasArranque(null),
    modo === "agregar" ? "Agregando antes de pintar"
      : modo === "muestra" ? "Trabajando con muestra declarada"
      : modo === "seguir" ? "Siguiendo con todas las filas"
      : "Salida al superar el límite deshecha");
    /* Cabecera y banda a la vez (corrección 3 G3 p.14). */
    pintarContexto();
  }
  function abrirDeclaracionAccesibilidad() {
    const boton = document.querySelector(
      'nav.etapas button[data-etapa="herramientas"]');
    if (boton) boton.click();
    const casa = document.getElementById(
      "declaracion-accesibilidad");
    if (casa) {
      casa.open = true;
      casa.scrollIntoView({ block: "start" });
      const resumen = casa.querySelector("summary");
      if (resumen) resumen.focus();
    }
  }
  function abrirQuePromete() {
    const boton = document.querySelector(
      'nav.etapas button[data-etapa="herramientas"]');
    if (boton) boton.click();
    const casa = document.getElementById("que-promete-etlmaster");
    if (casa) {
      casa.open = true;
      casa.scrollIntoView({ block: "start" });
      const resumen = casa.querySelector("summary");
      if (resumen) resumen.focus({ preventScroll: true });
    }
  }
  function pintarLimitePanel() {
    /* Esencia C (corrección QA 0.11.205): aviso en contexto al
       superar, también desde el esqueleto antes del cálculo
       pesado (p.4/p.7). Sin elección manda la muestra guardada
       declarada (p.3); seguir solo hasta el tope seguro y por
       encima se dice por qué no. El botón en teal es el elegido. */
    const zona = $("dashboard-limite");
    if (!zona) return;
    if (PD.panel && estado.salidaLimitePendiente !== undefined) {
      /* Pendiente puede ser deshacer (null): también se aplica. */
      const pendiente = estado.salidaLimitePendiente;
      const origenPendiente = estado.salidaLimiteOrigenPendiente;
      estado.salidaLimitePendiente = undefined;
      estado.salidaLimiteOrigenPendiente = undefined;
      if (salidaLimiteActual() !== pendiente ||
          salidaLimiteOrigenActual() !== (origenPendiente || null)) {
        setTimeout(
          () => elegirSalidaLimite(pendiente, origenPendiente), 0);
      }
    }
    const esq = estado.esqueletoLimite || {};
    const filas = filasConocidasPanel() || esq.filas || null;
    const limites = limitesPanel();
    const prometidas = Number(limites.filas_prometidas) || 200000;
    const seguro = Number(limites.filas_seguir_seguro) || 500000;
    const fmt0 = (n) => String(Number(n)).replace(
      /\B(?=(\d{3})+(?!\d))/g, ".");
    if (!filas || filas <= prometidas) {
      /* Dentro del límite la elección de la banda caducó y las
         cifras son enteras (p.15): sin banda. Solo la muestra
         elegida por la espera G2 sigue puesta, y se declara con
         su salida a las cifras enteras, nunca atrapada. */
      const modoDentro = PD.panel ? salidaLimiteActual()
        : (esq.salida_limite || null);
      const origenDentro = PD.panel ? salidaLimiteOrigenActual()
        : (esq.salida_limite_origen || null);
      if (filas && modoDentro === "muestra" &&
          origenDentro === "espera") {
        zona.hidden = false;
        zona.innerHTML =
          "<span><strong>Estás trabajando con una muestra " +
          "declarada de " + fmt0(limites.filas_muestra) +
          " filas repartidas de las " + fmt0(filas) +
          " de la salida</strong> por la espera larga: ninguna " +
          "cifra de la muestra es el total y no se compara " +
          "contra la muestra.</span>" +
          '<span class="fila-botones" role="group" ' +
          'aria-label="Salir de la muestra de espera">' +
          '<button type="button" class="boton" ' +
          'data-salida-limite="">Volver a las cifras enteras' +
          "</button>" +
          '<button type="button" class="boton secundario" ' +
          'data-que-promete="1">Qué promete ETLMaster</button>' +
          "</span>";
        zona.querySelectorAll("[data-salida-limite]").forEach(
          (boton) => boton.addEventListener("click", () =>
            elegirSalidaLimite(boton.dataset.salidaLimite || null)));
        const prometeDentro = zona.querySelector("[data-que-promete]");
        if (prometeDentro) prometeDentro.addEventListener(
          "click", abrirQuePromete);
        return;
      }
      zona.hidden = true;
      zona.innerHTML = "";
      return;
    }
    const modo = PD.panel ? salidaLimiteActual()
      : (esq.salida_limite || null);
    const efectivo = modo === "agregar" ? "agregar"
      : modo === "seguir" && filas <= seguro ? "seguir" : "muestra";
    const fmt = (n) => String(Number(n)).replace(/\B(?=(\d{3})+(?!\d))/g, ".");
    const efecto = efectivo === "agregar"
      ? " Has elegido agregar antes de pintar: las sumas se " +
        "agrupan por mes y categoría y el total se conserva; el " +
        "conteo cuenta grupos y los valores distintos cuentan " +
        "grupos, no clientes ni filas. La comparación es contra " +
        "el mismo periodo anterior, ya agregado."
      : efectivo === "seguir"
        ? " Has elegido seguir con todas las filas asumiendo la " +
          "espera: las cifras son los totales exactos, pero puede " +
          "tardar más de lo prometido."
        : modo === "seguir"
          ? " Seguir con todas no es seguro con " + fmt(filas) +
            " filas: el cálculo entero solo se ofrece hasta las " +
            fmt(seguro) + " filas, porque por encima puede dejar " +
            "la aplicación sin responder. Quedan agregar antes de " +
            "pintar (recomendada) o la muestra guardada declarada " +
            "de " + fmt(limites.filas_muestra) + " filas repartidas: " +
            "ninguna cifra de la muestra es el total."
          : modo === "muestra"
            ? " Has elegido muestra guardada declarada de " +
              fmt(limites.filas_muestra) + " filas repartidas: " +
              "ninguna cifra de la muestra es el total y no se " +
              "compara contra la muestra."
            : " Sin elegir otra salida se trabaja con una muestra " +
              "guardada declarada de " + fmt(limites.filas_muestra) +
              " filas repartidas: ninguna cifra de la muestra es " +
              "el total y no se compara contra la muestra." +
              (filas > seguro
                ? " Seguir con todas no es seguro por encima de " +
                  fmt(seguro) + " filas, porque el cálculo entero " +
                  "puede dejar la aplicación sin responder."
                : "");
    const clase = (nombre) => efectivo === nombre
      ? "boton" : "boton secundario";
    zona.hidden = false;
    zona.innerHTML =
      "<span><strong>Esta salida tiene " + fmt(filas) +
      " filas, por encima de las " + fmt(prometidas) +
      " probadas.</strong>" + escapar(efecto) + "</span>" +
      '<span class="fila-botones" role="group" ' +
      'aria-label="Salidas al superar el límite">' +
      '<button type="button" class="' + clase("agregar") +
      '" data-salida-limite="agregar" aria-pressed="' +
      (efectivo === "agregar") + '">' +
      "Agregar antes de pintar (recomendada)</button>" +
      '<button type="button" class="' + clase("muestra") +
      '" data-salida-limite="muestra" aria-pressed="' +
      (efectivo === "muestra") + '">Muestra declarada de ' +
      fmt(limites.filas_muestra) + " filas</button>" +
      (filas <= seguro
        ? '<button type="button" class="' + clase("seguir") +
          '" data-salida-limite="seguir" aria-pressed="' +
          (efectivo === "seguir") +
          '">Seguir con todas asumiendo la espera</button>'
        : '<button type="button" class="boton secundario" disabled ' +
          'aria-pressed="false" title="No es seguro por encima de ' +
          fmt(seguro) + ' filas">Seguir con todas (no seguro con ' +
          fmt(filas) + " filas)</button>") +
      (modo
        ? '<button type="button" class="boton secundario" ' +
          'data-salida-limite="">Deshacer la elección</button>'
        : "") +
      '<button type="button" class="boton secundario" ' +
      'data-que-promete="1">Qué promete ETLMaster</button></span>';
    zona.querySelectorAll("[data-salida-limite]").forEach((boton) =>
      boton.addEventListener("click", () =>
        elegirSalidaLimite(boton.dataset.salidaLimite || null)));
    const promete = zona.querySelector("[data-que-promete]");
    if (promete) promete.addEventListener("click", abrirQuePromete);
  }
  function pintarContexto() {
    pintarLimitePanel();
    const zona = $("dashboard-contexto");
    if (!zona) return;
    if (!PD.panel) { zona.hidden = true; return; }
    const arranque = arranqueActual();
    const esArranque = definicion().arranque ||
      piezas().some((pieza) => pieza.opciones && pieza.opciones.arranque);
    const texto = $("dashboard-contexto-texto");
    /* Sin filas pero con reloj (sin ejecutar): cabecera visible
       en el panel blanco o en el de arranque de esa salida. */
    const sinDatosConReloj = Boolean(arranque && !arranque.hay_datos &&
      arranque.contexto && (esArranque || !piezas().length));
    if (!arranque || (!arranque.hay_datos && !sinDatosConReloj) ||
        (!esArranque && !sinDatosConReloj)) {
      // Sin contexto de arranque el filtro sigue viviendo en la fila.
      zona.hidden = !definicion().filtros.length;
      if (texto) texto.innerHTML = "";
      return;
    }
    const contexto = arranque.contexto || {};
    /* La cabecera y la pieza «Que me avise» dicen lo mismo: si la
       pieza ya recalculó con los filtros puestos, manda ella. */
    const piezaAlertas = piezas().find((pieza) =>
      pieza.opciones && pieza.opciones.arranque &&
      pieza.opciones.arranque.rol === "alertas" &&
      pieza.datos && pieza.datos.nivel);
    let alerta = piezaAlertas
      ? { nivel: piezaAlertas.datos.nivel,
          mensaje: piezaAlertas.datos.mensaje }
      : (contexto.alerta || null);
    /* Corrección 3 G3 p.14: el chip de volumen sigue la salida
       elegida en cuanto se elige, aunque la pieza alertas aún esté
       recalculando o el contexto naciera sin elección: cabecera y
       banda dicen lo mismo. */
    if (alerta && /^Volumen grande:/.test(alerta.mensaje || "")) {
      const filasChip = filasConocidasPanel();
      const limitesChip = limitesPanel();
      if (filasChip > (Number(limitesChip.filas_prometidas) || 200000)) {
        const modoChip = salidaLimiteActual();
        const efectivoChip = modoChip === "agregar" ? "agregar"
          : modoChip === "seguir" &&
            filasChip <= (Number(limitesChip.filas_seguir_seguro) || 500000)
            ? "seguir" : "muestra";
        alerta = { ...alerta, mensaje: efectivoChip === "agregar"
          ? "Volumen grande: agregado antes de pintar"
          : efectivoChip === "seguir"
            ? "Volumen grande: siguiendo con todas las filas"
            : "Volumen grande: muestra declarada" };
      }
    }
    const salidas = arranque.salidas || [];
    const textoReloj = textoRelojLlegada(contexto);
    /* F4 G3: chip ámbar de fuente tarde (visual A) tras el reloj,
       con la última hora buena; abre el detalle C. Sin cadencia
       declarada no hay chip, aunque el dato sea viejo. */
    const tardes = fuentesTardeDeContexto(contexto);
    const textoChip = tardes.length ? textoChipTarde(tardes) : "";
    zona.hidden = false;
    const focoCabecera = texto.contains(document.activeElement)
      ? descriptorFocoActual() : null;
    texto.innerHTML = "<strong>" + escapar(contexto.que_se_mira || "") + "</strong>" +
      "<span>" + escapar(contexto.periodo || "") + "</span>" +
      (salidas.length > 1
        ? '<span title="Salidas finales: ' +
          escapar(salidas.map((sal) => sal.nombre).join(" · ")) +
          '">+' + (salidas.length - 1) +
          (salidas.length - 1 === 1 ? " salida más" : " salidas más") +
          " en Calcular</span>"
        : "") +
      /* F4 G2: el reloj es pulsable y abre el detalle C; su texto
         sigue avanzando cada 30 s sin robar el foco. */
      '<button type="button" class="reloj-llegada" data-reloj-llegada ' +
      'aria-haspopup="dialog" aria-label="' + escapar(textoReloj) +
      '. Ver fuentes e historial de cargas">' +
      escapar(textoReloj) + "</button>" +
      (textoChip
        ? '<button type="button" class="chip-alerta nivel-ambar ' +
          'chip-tarde" data-chip-tarde aria-haspopup="dialog" ' +
          'aria-label="' + escapar(textoChip) +
          '. Ver fuentes e historial de cargas">' +
          escapar(textoChip) + "</button>" : "") +
      (alerta && alerta.mensaje
        ? '<span class="chip-alerta nivel-' + escapar(alerta.nivel) + '">' +
          escapar(alerta.mensaje) + "</span>" : "") +
      (contexto.procedencia
        ? '<button type="button" class="boton secundario" ' +
          'data-procedencia-contexto="' + escapar(contexto.procedencia) +
          '" aria-haspopup="dialog">De dónde sale</button>' : "") +
      '<button type="button" class="boton secundario" ' +
      'data-que-promete-contexto="1">Qué promete ETLMaster</button>' +
      /* F4 G4 (D2 A): «Actualizar ahora» en la cabecera del panel
         de arranque, junto a reloj y chip, sin abrir menús. */
      botonActualizarHtml(contexto);
    const botonReloj = texto.querySelector("[data-reloj-llegada]");
    if (botonReloj) botonReloj.addEventListener("click", () =>
      abrirDetalleFuentes(botonReloj));
    const botonContexto = texto.querySelector("[data-procedencia-contexto]");
    if (botonContexto) botonContexto.addEventListener("click", () =>
      abrirDetalleFuentes(botonContexto));
    const botonPromete = texto.querySelector(
      "[data-que-promete-contexto]");
    if (botonPromete) botonPromete.addEventListener(
      "click", abrirQuePromete);
    const botonChip = texto.querySelector("[data-chip-tarde]");
    if (botonChip) botonChip.addEventListener("click", () =>
      abrirDetalleFuentes(botonChip));
    const botonActualizar = texto.querySelector("[data-actualizar-ahora]");
    if (botonActualizar) botonActualizar.addEventListener("click", () =>
      alPulsarActualizar(botonActualizar));
    const botonDetenerAct = texto.querySelector(
      "[data-detener-actualizacion]");
    if (botonDetenerAct) botonDetenerAct.addEventListener("click", () =>
      detenerActualizacion());
    if (focoCabecera) restaurarFocoActualizacion(focoCabecera);
    tardeEnPantalla = claveTardeEnPantalla();
    /* Corrección 8 F8 G4 p.14: si el chip de tarde nace al
       repintar la cabecera (dato recién llegado), su anuncio
       único se completa aquí; ya anunciado, no repite. */
    anunciarFuenteTardePendiente();
    programarRelojLlegada();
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
    /* D4 re-QA 0.11.103: ya hay mapa por comunidades en el
       panel; ninguna propuesta añade otro, sea de la columna
       geográfica que sea (municipio duplicaba provincia). */
    const geoYaEnPanel = [...recetaEnPanel.values()]
      .some((r) => r.rol === "geo");
    return (arranque.propuestas || []).filter((propuesta) => {
      if (descartadas.has(propuesta.clave)) return false;
      const receta = (propuesta.pieza.opciones &&
        propuesta.pieza.opciones.arranque) || {};
      const columna = receta.columna;
      if (geoYaEnPanel && receta.rol === "geo" &&
          !(propuesta.cambia &&
            (recetaEnPanel.get(propuesta.cambia) || {}).rol === "geo" &&
            (recetaEnPanel.get(propuesta.cambia) || {}).columna === columna)) {
        /* Cambiar el propio mapa por sí mismo ya lo filtra el
           bloque de abajo; añadir/cambiar a otro mapa, no. */
        if (!propuesta.cambia) return false;
        const destino = recetaEnPanel.get(propuesta.cambia) || {};
        if (destino.rol !== "geo") return false;
      }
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
      /* Calor y puntos cruzan columnas ya visibles: añadir el
         mapa no consume la propuesta de calor (QA entera F2-9). */
      if (["mapa_calor", "mapa_puntos", "dispersion",
           "barras_apiladas"].includes(receta.rol)) {
        return !piezaPorId(propuesta.pieza.id);
      }
      return !piezaPorId(propuesta.pieza.id) &&
        (!columna || !columnasVistas.has(columna));
    });
  }
  function pintarBotonPropuestas(cuenta) {
    // Las propuestas se ven sin abrir menús (testeo 0.11.56: no se
    // veían): botón con cuenta en la barra y en la barra de edición.
    for (const id of ["dashboard-propuestas-boton",
                      "dashboard-propuestas-edicion"]) {
      const boton = $(id);
      if (!boton) continue;
      /* Corrección 11 F8 G4 p.1/3 (vecino): si se oculta
         estando enfocado (la cuenta bajó a 0 al repintar), el
         foco va visible a «Exportar», su vecino en la barra,
         nunca a BODY. */
      if (!cuenta && document.activeElement === boton) {
        enfocarVisible($("dashboard-exportar"));
      }
      boton.hidden = !cuenta;
      boton.textContent = "✦ Propuestas según tus datos (" + cuenta + ")";
      boton.setAttribute("aria-label",
        "Propuestas según tus datos (" + cuenta + "): verlas para " +
        "añadir, quitar o cambiar en el panel");
    }
  }
  function pintarPropuestas() {
    const zona = $("dashboard-propuestas");
    if (!zona) return;
    const arranque = arranqueActual();
    if (!arranque || !arranque.hay_datos) {
      pintarBotonPropuestas(0);
      // Panel en blanco o manual con salidas listas: componer
      // sigue ofrecido, sin propuestas de otra salida.
      const salidasListas = ((arranque && arranque.salidas) || [])
        .filter((salida) => salida.con_filas);
      zona.innerHTML = salidasListas.length
        ? "<h2>Tus salidas finales: componer desde…</h2>" +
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
    pintarBotonPropuestas(propuestas.length);
    const salidas = arranque.salidas || [];
    const listaSalidas = salidas.length > 1
      ? "<h2>Tus salidas finales: componer desde…</h2>" +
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
      ? "<h2>Propuestas según tus datos</h2>" + propuestas.map((propuesta) =>
          '<div class="propuesta-arranque"><strong>' +
          escapar(propuesta.titulo) + "</strong><p class='suave'>" +
          escapar(propuesta.motivo) + "</p>" +
          '<span class="fila-botones">' +
          '<button type="button" class="boton secundario" data-aceptar-propuesta="' +
          escapar(propuesta.clave) + '" aria-label="' +
          (propuesta.cambia ? "Cambiar por la propuesta «" : "Añadir la propuesta «") +
          escapar(propuesta.titulo) + '»">' +
          (propuesta.cambia ? "Cambiar" : "Añadir") + "</button>" +
          '<button type="button" class="boton secundario" data-quitar-propuesta="' +
          escapar(propuesta.clave) + '" aria-label="Quitar la propuesta «' +
          escapar(propuesta.titulo) + '»">Quitar propuesta</button></span></div>'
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
    if (!propuesta.cambia && rechazoPieza61()) return;
    // Aceptar/quitar es editar: entra en sesión y no guarda solo.
    if (!PD.editando) entrarEdicion();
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
    anunciar("Propuesta «" + propuesta.titulo + "» en tu panel: " +
      "te llevo a ella. Cambios sin guardar en esta sesión: " +
      "pulsa «Guardar» cuando termines.");
    cerrarMenus();
    pintarEstadoSesion();
    mostrarPiezaNueva(pieza.id);
    /* La propuesta viajaba calculada con todo el periodo: al
       entrar sigue el periodo y los filtros puestos, como
       anuncia su motivo (mapa de puntos con 72 puntos de todo
       el periodo, QA entera F2-9). */
    recalcularAfectadas([pieza.id],
      "Propuesta «" + propuesta.titulo + "» con el filtro puesto");
  }
  function quitarPropuesta(clave) {
    const propuesta = propuestasVisibles().find((p) => p.clave === clave);
    const anotarDescartada = (def) => {
      def.arranque = def.arranque || {
        salida_id: null, primera_visita_hecha: false, descartadas: [],
      };
      def.arranque.descartadas = def.arranque.descartadas || [];
      if (!def.arranque.descartadas.includes(clave)) {
        def.arranque.descartadas.push(clave);
      }
    };
    if (PD.editando) {
      /* Ya editando, quitar es un cambio más de la sesión:
         deshacible y sin guardar hasta «Guardar». */
      cambiar(anotarDescartada, "Quitar propuesta del arranque");
      pintarPropuestas();
      return;
    }
    /* Fuera de edición, quitar una propuesta no es editar el
       panel (DT3′ re-QA 0.11.104): no abre sesión ni deja
       «Cambios sin guardar». Solo se anota la descartada y se
       guarda como la memoria de filtros y de la guía, para
       que no vuelva al recargar. */
    anotarDescartada(definicion());
    pintarPropuestas();
    programarGuardado("Quitar propuesta del arranque");
    anunciar("Propuesta" +
      (propuesta ? " «" + propuesta.titulo + "»" : "") +
      " quitada: no volverá a proponerse. El panel no se ha " +
      "editado; se guarda solo esta elección.");
    const zona = $("dashboard-propuestas");
    const siguiente = zona && zona.querySelector(
      "[data-quitar-propuesta],[data-aceptar-propuesta]");
    const boton = $("dashboard-propuestas-boton");
    if (siguiente) siguiente.focus({ preventScroll: true });
    else if (boton && !boton.hidden) boton.focus({ preventScroll: true });
  }
  function pasosGuia() {
    // Visita guiada propuesta C (decisión Angel, grupo 4): ventana
    // flotante opaca sobre la pantalla ya compuesta, pieza destacada
    // en cada paso, serie breve con Anterior / Siguiente y sin botón
    // de saltar inmediato: son pocos pasos y así nadie se pierde la
    // película. Habla de esta pantalla, no de una genérica.
    const arranque = arranqueActual() || {};
    const perfil = arranque.perfil || {};
    const hayTendencia = piezas().some((pieza) =>
      pieza.opciones && pieza.opciones.arranque &&
      pieza.opciones.arranque.rol === "tendencia");
    const hayFiltro = (definicion().filtros || []).length > 0;
    const filtroPeriodo = (definicion().filtros || []).find((filtro) =>
      filtro.opciones && filtro.opciones.arranque &&
      filtro.opciones.arranque.rol === "filtro_periodo" &&
      filtro.datos && filtro.datos.seleccion &&
      filtro.datos.seleccion !== "todo");
    const hayPeriodo = Boolean(filtroPeriodo);
    /* F8 G5 hueco 2: la cifra es del periodo elegido en el filtro,
       no del rango entero de los datos. Se nombra el periodo
       verdadero desde la seleccion y las etiquetas del perfil, sin
       tocar calculo; si no se resuelve (seleccion caducada) no se
       afirma periodo. */
    const seleccionPeriodo = filtroPeriodo
      ? filtroPeriodo.datos.seleccion : null;
    const periodosPerfil = perfil.periodos || [];
    const periodoElegido = seleccionPeriodo === "ultimo"
      ? periodosPerfil[periodosPerfil.length - 1]
      : periodosPerfil.find((periodo) =>
          periodo.valor === seleccionPeriodo);
    const frasePeriodo = periodoElegido
      ? (seleccionPeriodo === "ultimo"
          ? " son del último periodo («" + periodoElegido.etiqueta + "»)"
          : " son del periodo elegido en el filtro («" +
            periodoElegido.etiqueta + "»)")
      : "";
    const desglose = piezas().find((pieza) =>
      pieza.opciones && pieza.opciones.arranque &&
      ["desglose", "segunda_dimension", "geo"].includes(
        pieza.opciones.arranque.rol));
    const propuestas = propuestasVisibles();
    const rota = perfil.temporal_rota;
    const rango = perfil.rango_tiempo || {};
    const fechaLlana = (iso) => {
      const partes = String(iso || "").slice(0, 10).split("-");
      return partes.length === 3
        ? partes[2] + "/" + partes[1] + "/" + partes[0] : iso;
    };
    const fechas = rango.desde && rango.hasta
      ? " del " + fechaLlana(rango.desde) + " al " +
        fechaLlana(rango.hasta) : "";
    const indicador = piezas().find((pieza) => pieza.tipo === "indicador");
    const grafico = piezas().find((pieza) => pieza.tipo === "grafico");
    const tabla = piezas().find((pieza) => pieza.tipo === "tabla");
    /* Un solo día/mes de datos: la guía no promete comparación
       contra un anterior que no existe (D21′). */
    const soloUnPeriodo = (perfil.periodos || []).length === 1;
    return [
      ["Esto es lo que importa",
       soloUnPeriodo && hayPeriodo
         ? "Las cifras grandes" + fechas + ": solo hay ese tramo " +
           "de datos, aún sin anterior con el que comparar. " +
           "Arriba dice qué miras y cuándo se actualizó."
         : hayPeriodo
         ? "Las cifras grandes" + frasePeriodo + ", con su comparación " +
           "contra el periodo anterior. Arriba dice qué miras y " +
           "cuándo se actualizó."
         : rota
           ? "Las cifras de «" + (perfil.nombre || "tu salida") + "». La " +
             "columna «" + rota.nombre + "» está rota (" +
             Math.round(rota.pct_vacios || 0) + " % vacía): sin " +
             "comparación fiable, y se declara en vez de inventarla."
           : perfil.temporal
             ? "Las cifras grandes" + fechas + ", de todo el periodo: " +
               "sin comparación contra un anterior hasta que elijas " +
               "un periodo en el filtro. Arriba dice qué miras y " +
               "cuándo se actualizó."
             : "Las cifras de «" + (perfil.nombre || "tu salida") + "». " +
               "Sin columna temporal no hay periodo anterior con el que " +
               "comparar: se declara en vez de inventarlo.",
       indicador ? indicador.id : null],
      ["El mapa de tu información",
       (hayTendencia
         ? "La tendencia enseña cómo va en el tiempo"
         : "Sin tendencia que enseñar, el desglose manda") +
       (desglose
         ? " y «" + desglose.titulo + "» dice qué parte tira del resultado."
         : ".") +
       " Cada cifra dice de dónde sale en «De dónde sale».",
       (grafico || desglose) ? (grafico || desglose).id : null],
      ["Comprueba y ajusta",
       "La tabla de detalle es donde las cifras cuadran" +
       ((definicion().filtros || []).some((filtro) =>
          filtro.opciones && filtro.opciones.arranque &&
          filtro.opciones.arranque.rol === "filtro_periodo")
         ? ". El filtro de periodo recalcula la pantalla"
         : hayFiltro ? ". Los filtros recalculan la pantalla" : "") +
       (propuestas.length
         ? ". El botón «✦ Propuestas según tus datos» trae piezas " +
           "nuevas para añadir, quitar o cambiar."
         : ". En «Calcular» compones de nuevo desde tus salidas."),
       tabla ? tabla.id : null],
      ["Haz tu primer resultado",
       propuestas.length
         ? "Acepta una propuesta o entra en «Editar»: mover, cambiar " +
           "cifras y vista, y guardar cuando termines. Deshacer vale " +
           "dentro de la sesión de edición."
         : "Entra en «Editar» y mueve, cambia una cifra o añade una " +
           "pieza: la pantalla pasa a ser tuya. Deshacer vale dentro " +
           "de la sesión de edición.",
       propuestas.length ? "#dashboard-propuestas-boton"
         : "[data-menu-dashboard=\"editar\"]"],
    ];
  }
  function destacarGuia(piezaId, desplazar) {
    document.querySelectorAll(".guia-destacada").forEach((nodo) =>
      nodo.classList.remove("guia-destacada"));
    if (!piezaId) return null;
    /* El paso puede destacar una pieza o un botón de la barra
       (propuestas / Editar en el último paso): sin foco visual
       la guía flotaba sin decir de qué habla (F2-14/T1). */
    const tarjeta = piezaId.startsWith("#") || piezaId.startsWith("[")
      ? document.querySelector(piezaId)
      : document.querySelector(
          '[data-pieza="' + CSS.escape(piezaId) + '"]');
    if (tarjeta) {
      tarjeta.classList.add("guia-destacada");
      const rect = tarjeta.getBoundingClientRect();
      const seVe = rect.top >= 0 && rect.bottom <= window.innerHeight;
      if (desplazar !== false && !seVe) {
        tarjeta.scrollIntoView({ block: "center", behavior: "auto" });
      }
    }
    return tarjeta;
  }
  function recolocarGuiaVisible() {
    /* Corrección 6 G1 F3: recoloca la guía visible (expandida o
       minimizada) cuando algo intocable aparece o desaparece sin
       repintar la barra de filtros (la banda «Falta R» al
       refrescarse el estado de R). Sin desplazar el lienzo. */
    const guia = $("dashboard-guia");
    if (!guia || guia.hidden) return;
    requestAnimationFrame(() => {
      if (guia.hidden) return;
      if (PD.guiaMinimizada) {
        posicionarGuia(null);
        return;
      }
      const paso = pasosGuia()[PD.guiaPaso];
      posicionarGuia(paso ? destacarGuia(paso[2], false) : null);
    });
  }
  let apartandoGuiaDelFoco = false;
  function apartarGuiaMinimizadaDelFoco() {
    /* Corrección 2 G6 F3 (parcial 6): la pastilla minimizada es
       fija y al tabular el navegador desplaza la página para
       traer el foco a la vista, metiéndolo bajo la pastilla
       («De dónde sale» y «Pantalla completa» de «¿% pagado?» a
       1366×768). La excepción de Angel cubre la guía expandida
       temporal, no la minimizada: si el elemento enfocado (fuera
       de la guía) queda bajo la pastilla, esta se recoloca
       apartándose de él; si no solapa, no se mueve. */
    if (apartandoGuiaDelFoco) return;
    apartandoGuiaDelFoco = true;
    requestAnimationFrame(() => {
      apartandoGuiaDelFoco = false;
      const guia = $("dashboard-guia");
      if (!guia || guia.hidden || !PD.guiaMinimizada) return;
      const foco = document.activeElement;
      if (!foco || foco === document.body || guia.contains(foco)) {
        return;
      }
      const cajaGuia = guia.getBoundingClientRect();
      const cajaFoco = foco.getBoundingClientRect();
      if (!cajaFoco.width || !cajaFoco.height) return;
      const solapa = cajaFoco.left - 6 < cajaGuia.right &&
        cajaFoco.right + 6 > cajaGuia.left &&
        cajaFoco.top - 6 < cajaGuia.bottom &&
        cajaFoco.bottom + 6 > cajaGuia.top;
      if (solapa) posicionarGuia(null, foco);
    });
  }
  function posicionarGuia(destacada, elementoFoco) {
    /* Propuesta C: la ventana flotante no vive anclada en una
       posición; se mueve y adopta la forma que mejor convenga al
       paso y a lo que señala. D7 re-QA 0.11.102: antes se ponía
       debajo de la destacada y tapaba la mitad izquierda de la
       tendencia en los pasos 1-3. Ahora cada candidato (4 lados
       y 4 esquinas, dentro de pantalla) se puntúa por solape:
       tapar la pieza destacada pesa 10, tapar otra tarjeta 1, y
       se elige el de menos solape. Guía opaca sin «Saltar»,
       decisión de Angel intacta. */
    const zona = $("dashboard-guia");
    if (!zona || zona.hidden) return;
    if (PD.guiaMinimizada) {
      /* Barra minimizada persistente en flujo (corrección 2 G4
         p.1/2/3/9/17): la excepción decidida es la guía
         expandida de primera visita; la barra minimizada no
         puede tapar contenido ni foco a 320 px ni al 200 %.
         Vive en su hueco del DOM entre contexto y lienzo, con
         espacio reservado: empuja el lienzo, no lo tapa, y el
         orden de Tab sigue la pantalla. */
      zona.classList.add("guia-minimizada");
      zona.classList.add("guia-minimizada-en-flujo");
      zona.style.position = "static";
      zona.style.transform = "none";
      zona.style.margin = "";
      zona.style.zIndex = "";
      zona.style.left = "";
      zona.style.right = "";
      zona.style.top = "";
      zona.style.bottom = "";
      zona.style.width = "";
      zona.dataset.lado = "flujo";
      zona.dataset.solapeControles = "0";
      zona.dataset.solapeAvisos = "0";
      zona.dataset.areaTapada = "0";
      return;
    }
    zona.classList.remove("guia-minimizada-en-flujo");
    zona.style.position = "fixed";
    zona.style.transform = "none";
    zona.style.margin = "0";
    zona.style.zIndex = "90";
    /* Corrección 4 G1 F3 (parcial 15): los avisos flotantes son
       intocables enteros, texto incluido, como los controles.
       Antes solo contaban sus botones y la guía expandida tapaba
       el texto central de «De la vez anterior» en la recarga con
       combo. Inventario por debajo de la guía (z 90): aviso de
       filtros persistidos, error de rango, banner de mensajes,
       ventana de comparar con su error, panel de categoría, aviso
       de filtro roto y aviso de no encajan. Los desplegables
       (z 92) y demás capas superiores ya pintan sobre la guía. */
    const rectsVisibles = (selector) =>
      [...document.querySelectorAll(selector)]
        .filter((el) => {
          if (zona.contains(el)) return false;
          /* El banner vacío no es un aviso: sin texto no retira
             sitio a la guía. */
          if (el.id === "mensaje-informes" &&
              !(el.textContent || "").trim()) return false;
          const caja = el.getBoundingClientRect();
          if (caja.width <= 4 || caja.height <= 4) return false;
          if (caja.bottom <= 0 || caja.top >= window.innerHeight ||
              caja.right <= 0 || caja.left >= window.innerWidth) {
            return false;
          }
          const estilo = getComputedStyle(el);
          return estilo.display !== "none" &&
            estilo.visibility !== "hidden";
        })
        .map((el) => el.getBoundingClientRect());
    /* Corrección 6 G1 F3 (parcial 15): los avisos FIJOS en flujo
       son intocables igual que los flotantes. La banda «Falta R»
       solo pesaba 2 como tarjeta blanda y en edición, con la
       barra de edición llena de controles, taparla salía barato
       frente a tapar piezas: la guía expandida cubría su texto
       y parte de la ayuda de edición. Inventario fijo bajo la
       guía: banda R (vista y edición), aviso R de cabecera,
       ayuda y estado de sesión de la barra de edición, aviso de
       panel largo, texto de guardado y aviso dentro de pieza
       (espera de R). El texto de contexto no es un aviso: la
       guía vive sobre el contexto por decisión D1 y sus
       controles ya intocan. */
    const avisosFlotantes = rectsVisibles(
      ".aviso-filtros-persistidos, .filtro-rango-error, " +
      "#mensaje-informes, .comparar-ventana, " +
      ".filtro-categoria-panel, .filtro-aviso, .aviso-no-encajan, " +
      "#dashboard-banda-r, .aviso-r-cabecera, " +
      ".dashboard-barra-edicion > .suave, " +
      "#dashboard-estado-sesion, #dashboard-una-pantalla, " +
      "#dashboard-guardado, .pieza-aviso");
    zona.classList.remove("guia-minimizada");
    zona.style.width = "min(560px, 94vw)";
    const rect = destacada ? destacada.getBoundingClientRect() : null;
    /* Corrección 3 G1 F3 (parcial 15): la expandida tampoco tapa
       ningún control. Antes solo puntuaba tarjetas y tapar chip +
       botón-resumen «Comparar» salía barato frente a tapar una
       pieza: el centro del resumen caía sobre «Minimizar» y el
       clic no abría la ventana. Ahora todos los controles
       visibles (cabecera, barra, contexto/filtros, chip, resumen,
       ventana de comparar, panel de categoría, botones de piezas,
       flechas) mandan sobre destacada, piezas y contexto: un
       sitio que tape un control pierde contra cualquier sitio
       libre, y entre sitios libres se mantiene el criterio de
       siempre (no tapar la destacada, tapar lo menos posible de
       piezas no enseñadas/contexto). A 1366×768 las filas de
       cabecera/barra/contexto van llenas de controles, así que el
       sitio libre flota sobre contenido del lienzo sin botones:
       la guía adaptativa decidida por Angel se mueve; su forma
       opaca sin «Saltar» no cambia. */
    const controles = rectsVisibles(
      "button, select, input, a[href], label, .chip-cruce");
    /* Corrección 4 G1 F3: el solape duro suma controles y avisos
       flotantes enteros (texto incluido); un sitio sobre el
       texto de «De la vez anterior» ya no sale libre por evitar
       sus botones. */
    const intocables = controles.concat(avisosFlotantes);
    /* D1 re-QA 0.11.103: tapar la alerta pesa casi como tapar
       la destacada; el detalle es lo menos crítico de tapar.
       Antes la esquina inferior derecha tapaba «¿Algo que
       avisar?» en el paso 1. */
    const pesoTarjeta = (tarjeta) => {
      if (tarjeta.classList.contains("pieza-dashboard")) {
        const pieza = piezaPorId(tarjeta.dataset.pieza);
        const rol = pieza && pieza.opciones && pieza.opciones.arranque
          ? pieza.opciones.arranque.rol : null;
        if (rol === "alertas" || (pieza && pieza.tipo === "alerta")) return 14;
        if (pieza && pieza.tipo === "indicador") return 11;
        if (pieza && pieza.tipo === "grafico") return 11;
        /* Toda pieza no enseñada pesa mucho (D1 re-QA 0.11.107):
           entre sitios sin controles tapados, el contexto sigue
           siendo preferido al lienzo. */
        return 10;
      }
      /* Barra, banda R y contexto no son piezas: ahí vive la
         guía cuando no tapa controles. En el paso 3 los filtros
         se enseñan y el contexto pesa como pieza; en el 1 el
         contexto se nombra. */
      if (tarjeta.id === "dashboard-contexto") {
        return PD.guiaPaso === 2 ? 12 : PD.guiaPaso === 0 ? 5 : 2;
      }
      if (tarjeta.classList.contains("barra-dashboard") ||
          tarjeta.id === "dashboard-banda-r") return 2;
      /* La cabecera de la app no es contexto del panel. */
      if (tarjeta.tagName === "HEADER") return 8;
      return 3;
    };
    const tarjetas = [...document.querySelectorAll(
      "#dashboard-lienzo .pieza-dashboard, header, " +
      ".barra-dashboard, #dashboard-banda-r, #dashboard-contexto")]
      .map((tarjeta) => ({
        caja: tarjeta.getBoundingClientRect(),
        peso: pesoTarjeta(tarjeta),
        esPieza: tarjeta.classList.contains("pieza-dashboard"),
        esDestacada: tarjeta === destacada,
      }))
      .filter(({ caja }) => caja.width && caja.height);
    /* Adopta forma solo si hace falta: primero el ancho de
       siempre (560); si ningún sitio tiene solape duro 0 sobre
       controles y avisos (paso 4 a 1366×768), anchos menores
       hasta encontrar sitio libre. Corrección 6 G1 F3: la
       escalera baja a 300 (en vista paso 4 a 380 tapaba un botón
       de orden del detalle y a 300 hay sitio libre) y sin sitio
       libre en ningún ancho se queda el menor solape duro de
       TODOS los anchos, no el del último probado, declarado en
       dataset.solapeControles/dataset.solapeAvisos. En edición
       con la banda R puesta no hay sitio con solape duro 0 a
       ningún ancho (pantalla llena de controles de pieza):
       queda el menor solape, con los avisos a 0, a la espera de
       la medida que decida Angel. */
    let mejor = null;
    for (const anchoPedido of [560, 500, 440, 380, 340, 300]) {
      const ancho = Math.min(anchoPedido,
        Math.floor(window.innerWidth * 0.94));
      zona.style.width = anchoPedido === 560
        ? "min(560px, 94vw)" : ancho + "px";
      const alto = zona.offsetHeight || 180;
      const acotarX = (x) => Math.max(8,
        Math.min(x, window.innerWidth - ancho - 8));
      const acotarY = (y) => Math.max(8,
        Math.min(y, window.innerHeight - alto - 8));
      const solape = (x, y, caja) => {
        const anchoSolape = Math.min(x + ancho, caja.right) -
          Math.max(x, caja.left);
        const altoSolape = Math.min(y + alto, caja.bottom) -
          Math.max(y, caja.top);
        return anchoSolape > 0 && altoSolape > 0
          ? anchoSolape * altoSolape : 0;
      };
      /* Candidatos: rejilla por toda la pantalla más los bordes
         de cada intocable (un hueco entre filas de controles o
         justo encima del aviso flotante no se pierde por el paso
         de la rejilla). */
      const maxX = Math.max(8, window.innerWidth - ancho - 8);
      const maxY = Math.max(8, window.innerHeight - alto - 8);
      const xs = new Set([8, maxX]);
      const ys = new Set([8, maxY]);
      if (rect) {
        xs.add(Math.round(acotarX(rect.left)));
        xs.add(Math.round(acotarX(rect.right - ancho)));
        ys.add(Math.round(acotarY(rect.top)));
        ys.add(Math.round(acotarY(rect.bottom - alto)));
      }
      for (let x = 8; x <= maxX; x += 32) xs.add(x);
      for (let y = 8; y <= maxY; y += 24) ys.add(y);
      for (const caja of intocables) {
        xs.add(Math.round(acotarX(caja.right + 2)));
        xs.add(Math.round(acotarX(caja.left - ancho - 2)));
        ys.add(Math.round(acotarY(caja.bottom + 2)));
        ys.add(Math.round(acotarY(caja.top - alto - 2)));
      }
      let mejorAncho = null;
      for (const y of ys) {
        for (const x of xs) {
          const solapeControles = controles.reduce(
            (suma, caja) => suma + solape(x, y, caja), 0);
          const solapeAvisos = avisosFlotantes.reduce(
            (suma, caja) => suma + solape(x, y, caja), 0);
          const solapeDuro = solapeControles + solapeAvisos;
          if (mejorAncho &&
              solapeDuro > mejorAncho.solapeDuro) continue;
          let puntos = rect ? solape(x, y, rect) * 50 : 0;
          for (const { caja, peso } of tarjetas) {
            puntos += solape(x, y, caja) * peso;
          }
          if (!mejorAncho ||
              solapeDuro < mejorAncho.solapeDuro ||
              puntos < mejorAncho.puntos) {
            mejorAncho = { x, y, puntos, solapeControles, solapeAvisos,
              solapeDuro, ancho, alto, solape };
          }
        }
      }
      if (mejorAncho && (!mejor ||
          mejorAncho.solapeDuro < mejor.solapeDuro ||
          (mejorAncho.solapeDuro === mejor.solapeDuro &&
           mejorAncho.puntos < mejor.puntos))) {
        mejor = mejorAncho;
      }
      if (mejor && mejor.solapeDuro === 0) break;
    }
    zona.style.width = mejor.ancho >= 560
      ? "min(560px, 94vw)" : mejor.ancho + "px";
    zona.dataset.lado = "rejilla";
    /* Evidencia medible: solape con controles y con avisos
       flotantes (0 y 0 es lo exigido) y cuánto tapa de lo no
       enseñado. */
    zona.dataset.solapeAvisos = String(
      Math.round(mejor.solapeAvisos));
    zona.dataset.solapeControles = String(
      Math.round(mejor.solapeControles));
    zona.dataset.areaTapada = String(Math.round(tarjetas
      .filter(({ esPieza, esDestacada }) => esPieza && !esDestacada)
      .reduce((suma, { caja }) =>
        suma + mejor.solape(mejor.x, mejor.y, caja), 0)));
    zona.style.right = "auto";
    zona.style.bottom = "auto";
    zona.style.left = mejor.x + "px";
    zona.style.top = mejor.y + "px";
  }
  function pintarGuia() {
    const zona = $("dashboard-guia");
    if (!zona) return;
    const pasos = pasosGuia();
    const paso = pasos[PD.guiaPaso];
    const fondo = $("dashboard-guia-fondo");
    if (!paso) {
      zona.hidden = true;
      if (fondo) fondo.hidden = true;
      destacarGuia(null);
      return;
    }
    const ultima = PD.guiaPaso === pasos.length - 1;
    const propuesta = propuestasVisibles()[0];
    zona.hidden = false;
    if (PD.guiaMinimizada) {
      /* Pastilla sobre el contexto (D1): se ve la pantalla entera
         sin salir de la guía ni saltarla; «Mostrar» vuelve al
         mismo paso. */
      zona.innerHTML =
        '<span class="guia-pastilla">Visita guiada · Paso ' +
        (PD.guiaPaso + 1) + " de " + pasos.length + "</span>" +
        '<button type="button" class="boton secundario" ' +
        'data-guia-mostrar="1">Mostrar</button>';
      destacarGuia(paso[2], false);
      posicionarGuia(null);
      const mostrar = zona.querySelector("[data-guia-mostrar]");
      if (mostrar) {
        enfocarVisible(mostrar);
        mostrar.addEventListener("click", () => {
          PD.guiaMinimizada = false;
          pintarGuia();
        });
      }
      return;
    }
    /* Overlay claro, sin fondo atenuado: la pantalla compuesta se
       sigue viendo entera detrás de la tarjeta (puntos 12/T2). */
    if (fondo) fondo.hidden = true;
    zona.innerHTML =
      '<p class="guia-progreso">Primera visita · Paso ' +
      (PD.guiaPaso + 1) + " de " + pasos.length + " " +
      pasos.map((_p, indice) =>
        '<span class="guia-punto' +
        (indice <= PD.guiaPaso ? " hecho" : "") +
        '" aria-hidden="true"></span>').join("") + "</p>" +
      '<h2 tabindex="-1" data-guia-titulo>' + escapar(paso[0]) +
      "</h2><p>" + escapar(paso[1]) + "</p>" +
      '<div class="fila-botones">' +
      (PD.guiaPaso > 0
        ? '<button type="button" class="boton secundario" ' +
          'data-guia-anterior="1">Anterior</button>' : "") +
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
      '<button type="button" class="boton secundario" ' +
      'data-guia-minimizar="1">Minimizar</button>' +
      "</div>";
    const destacadaGuia = destacarGuia(paso[2]);
    /* Al nacer el panel la pieza puede no estar pintada aún:
       se vuelve a destacar y posicionar tras el pintado. */
    requestAnimationFrame(() => posicionarGuia(destacarGuia(paso[2], false)));
    setTimeout(() => posicionarGuia(destacarGuia(paso[2], false)), 350);
    posicionarGuia(destacadaGuia);
    /* El foco entra en la guía en cada paso (T1): antes se quedaba
       en el cuerpo de la página y el teclado no llegaba. */
    const tituloGuia = zona.querySelector("[data-guia-titulo]");
    if (tituloGuia) tituloGuia.focus({ preventScroll: true });
    /* Teclado de la guía (QA entera 0.11.101, F2-10/22): Enter y
       Espacio ejecutan el botón enfocado igual que el ratón, sin
       depender del clic sintético; Enter sobre el título (donde
       entra el foco en cada paso) avanza como «Siguiente». Sin
       «Saltar»: la serie breve se recorre entera. */
    const conTeclado = (boton, accion) => {
      if (!boton) return;
      boton.addEventListener("click", accion);
      boton.addEventListener("keydown", (evento) => {
        if (evento.key === "Enter" || evento.key === " ") {
          evento.preventDefault();
          evento.stopPropagation();
          accion(evento);
        }
      });
    };
    const avanzarGuia = () => { PD.guiaPaso += 1; pintarGuia(); };
    if (tituloGuia) tituloGuia.addEventListener("keydown", (evento) => {
      if (evento.key !== "Enter") return;
      evento.preventDefault();
      const destino = zona.querySelector("[data-guia-siguiente]") ||
        zona.querySelector("[data-guia-fin]");
      if (destino) destino.click();
    });
    conTeclado(zona.querySelector("[data-guia-anterior]"), () => {
      PD.guiaPaso -= 1; pintarGuia();
    });
    conTeclado(zona.querySelector("[data-guia-siguiente]"), avanzarGuia);
    const aceptar = zona.querySelector("[data-guia-aceptar]");
    conTeclado(aceptar, async () => {
      await aceptarPropuesta(aceptar.dataset.guiaAceptar);
      terminarGuia();
    });
    conTeclado(zona.querySelector("[data-guia-editar]"), () => {
      terminarGuia();
      if (!PD.editando) entrarEdicion();
    });
    zona.querySelectorAll("[data-guia-fin]").forEach((boton) =>
      conTeclado(boton, terminarGuia));
    conTeclado(zona.querySelector("[data-guia-minimizar]"),
      minimizarGuia);
  }
  function terminarGuia() {
    const zona = $("dashboard-guia");
    if (zona) zona.hidden = true;
    const destinoFoco = document.querySelector(
      "[data-menu-dashboard=\"editar\"]") ||
      document.querySelector("[data-pieza]");
    if (destinoFoco) enfocarVisible(destinoFoco);
    const fondo = $("dashboard-guia-fondo");
    if (fondo) fondo.hidden = true;
    destacarGuia(null);
    PD.guiaPara = null;
    PD.guiaManual = false;
    PD.guiaMinimizada = false;
    registrarGuiaHecha("terminada");
  }
  function guiaHechaProyecto() {
    /* F8 G5 P4: la primera visita es por proyecto. Manda lo
       registrado en el proyecto (payload), lo hecho en esta sesion
       y, de respaldo, la bandera de cualquier panel del proyecto
       (quien la termino antes de esta version). */
    if (estado.proyectoId &&
        PD.guiaHechaProyectos.has(estado.proyectoId)) return true;
    const declarada = estado.dashboard &&
      estado.dashboard.guia_proyecto;
    if (declarada && declarada.hecha) return true;
    const paneles = (estado.dashboard &&
      estado.dashboard.paneles) || [];
    return paneles.some((panel) => panel.definicion &&
      panel.definicion.arranque &&
      panel.definicion.arranque.primera_visita_hecha);
  }
  function registrarGuiaHecha(resultado) {
    /* Minimizar y terminar se recuerdan por proyecto en silencio:
       sin «Guardando…/Guardado» encubierto (Extra QA). La bandera
       del panel actual queda de respaldo si el registro del
       proyecto no llega; repetirla a peticion no consulta esto. */
    if (estado.proyectoId) {
      PD.guiaHechaProyectos.add(estado.proyectoId);
      if (estado.dashboard) {
        estado.dashboard.guia_proyecto = {
          hecha: true, resultado,
        };
      }
      apiJson("/api/proyectos/" +
        encodeURIComponent(estado.proyectoId) +
        "/dashboard/guia", "POST", { resultado })
        .catch(() => {});
    }
    if (PD.panel && definicion().arranque &&
        !definicion().arranque.primera_visita_hecha) {
      definicion().arranque.primera_visita_hecha = true;
      if (PD.editando) marcarSucioSesion();
      else programarGuardado("Primera visita guiada", true);
    }
  }
  function minimizarGuia() {
    /* La pastilla sigue en esta vista con «Mostrar» al mismo paso;
       lo que se recuerda es no reabrirla en panel nuevo, al volver
       al proyecto ni en sesion nueva (F8 G5 P4). */
    PD.guiaMinimizada = true;
    registrarGuiaHecha("minimizada");
    pintarGuia();
  }
  function claveGuia() {
    return estado.proyectoId + "|" + (PD.panel && PD.panel.id);
  }
  function abrirGuia(manual) {
    PD.guiaPaso = 0;
    PD.guiaPara = claveGuia();
    PD.guiaManual = Boolean(manual);
    PD.guiaMinimizada = false;
    pintarGuia();
  }
  function quizaPrimeraVisita() {
    const arranque = arranqueActual();
    const memoria = definicion().arranque;
    const toca = Boolean(arranque && arranque.hay_datos && memoria &&
      !memoria.primera_visita_hecha && !guiaHechaProyecto() &&
      piezas().length);
    if (!toca) {
      // La guía es de un panel: al cambiar a otro que ya la hizo
      // (o a uno en blanco) se va, no reaparece con texto ajeno.
      // Solo se queda si se pidió repetirla en este mismo panel.
      if (!(PD.guiaManual && PD.guiaPara === claveGuia())) {
        const zona = $("dashboard-guia");
        if (zona) zona.hidden = true;
        const fondo = $("dashboard-guia-fondo");
        if (fondo) fondo.hidden = true;
        destacarGuia(null);
        PD.guiaPara = null;
        PD.guiaManual = false;
      }
      return;
    }
    if (PD.guiaPara === claveGuia()) return;
    abrirGuia(false);
  }
  function cerrarMenus(devolverFoco) {
    const abridor = PD.menuAbiertoPor;
    document.querySelectorAll("[data-menu-dashboard]").forEach((boton) => {
      boton.setAttribute("aria-expanded", "false");
      const menu = $("menu-dashboard-" + boton.dataset.menuDashboard);
      if (menu) menu.hidden = true;
    });
    for (const id of ["dashboard-propuestas-boton",
                      "dashboard-propuestas-edicion"]) {
      const boton = $(id);
      if (boton) boton.setAttribute("aria-expanded", "false");
    }
    PD.menuAbiertoPor = null;
    PD.menuAbiertoId = null;
    /* Esc devuelve el foco a quien abrió (D2 QA ciega 0.11.105):
       propuestas vuelve a «✦ Propuestas», no a body ni a
       Calcular. */
    if (devolverFoco && abridor) {
      devolverFocoSinCaerEnBody(abridor, null);
    }
  }
  function cerrarFiltrosCategoria() {
    if (!PD.filtrosAbiertos.size) return;
    PD.filtrosAbiertos.clear();
    if (PD.panel) pintarFiltros();
  }
  function posicionarMenuDashboard(menu, boton) {
    /* El menú se ancla al botón que lo abre y se acota a la
       ventana (D1 QA ciega 0.11.105): el de propuestas nacía
       en x=-20 porque seguía anclado a Calcular con 500 px. */
    menu.style.position = "fixed";
    menu.style.right = "auto";
    /* D3 re-QA 0.11.107: Traer/Editar son menús de acciones
       (340 px); solo Calcular necesita 500 para propuestas.
       Traer heredaba 500 y nacía ~135 px a la izquierda de su
       botón, bajo Calcular. Ancho fijado antes de medir. */
    const anchoMenu = menu.id === "menu-dashboard-calcular" ? 540 : 340;
    menu.style.width =
      Math.min(anchoMenu, window.innerWidth - 16) + "px";
    menu.style.minWidth = "0";
    menu.style.maxWidth =
      Math.min(anchoMenu, window.innerWidth - 16) + "px";
    const cajaBoton = boton.getBoundingClientRect();
    const ancho = menu.getBoundingClientRect().width ||
      Math.min(anchoMenu, window.innerWidth - 16);
    const izquierda = Math.max(8, Math.min(cajaBoton.left,
      window.innerWidth - ancho - 8));
    const arriba = cajaBoton.bottom + 6;
    menu.style.left = izquierda + "px";
    menu.style.top = arriba + "px";
    menu.style.maxHeight =
      Math.max(180, window.innerHeight - arriba - 12) + "px";
  }
  function abrirMenuDashboard(nombre, boton) {
    const menu = $("menu-dashboard-" + nombre);
    if (!menu || !boton) return false;
    const yaAbierto = !menu.hidden &&
      PD.menuAbiertoId === nombre && PD.menuAbiertoPor === boton;
    cerrarMenus();
    if (yaAbierto) {
      devolverFocoSinCaerEnBody(boton, null);
      return false;
    }
    /* Una sola capa desplegable (D1): el panel de categorías
       del filtro Canal no queda abierto bajo propuestas. */
    cerrarFiltrosCategoria();
    menu.hidden = false;
    PD.menuAbiertoPor = boton;
    PD.menuAbiertoId = nombre;
    posicionarMenuDashboard(menu, boton);
    /* Reanclaje tras el pintado (D8 re-QA 0.11.106): si la barra
       se mueve al abrir (texto de guardado, panel largo), el
       menú fijo quedaba desplazado ~un botón de su botón. */
    requestAnimationFrame(() => {
      if (!menu.hidden && PD.menuAbiertoId === nombre) {
        posicionarMenuDashboard(menu, boton);
      }
    });
    setTimeout(() => {
      if (!menu.hidden && PD.menuAbiertoId === nombre) {
        posicionarMenuDashboard(menu, boton);
      }
    }, 120);
    const botonMenu = document.querySelector(
      '[data-menu-dashboard="' + nombre + '"]');
    if (botonMenu) botonMenu.setAttribute("aria-expanded", "true");
    if (boton.id === "dashboard-propuestas-boton" ||
        boton.id === "dashboard-propuestas-edicion") {
      boton.setAttribute("aria-expanded", "true");
    }
    const alDesplazar = () => {
      if (menu.hidden || PD.menuAbiertoId !== nombre) {
        window.removeEventListener("scroll", alDesplazar, true);
        window.removeEventListener("resize", alDesplazar);
        return;
      }
      posicionarMenuDashboard(menu, boton);
    };
    window.addEventListener("scroll", alDesplazar, true);
    window.addEventListener("resize", alDesplazar);
    return true;
  }

  /* ---------- F8 G2 · Pieza lenta en su hueco (visual A) ----------
     Esqueleto con la forma de la pieza y texto llano con lo que se
     sabe de verdad, sin porcentaje inventado. Primera pintura: el
     esqueleto sale de la definición guardada (endpoint barato, sin
     calcular) y solo si la espera pasa de 400 ms (D3, anti-parpadeo;
     el temporizador vive en cargarInformes). Si el panel ya está
     pintado con cifras verdaderas, nunca se sustituyen por un
     esqueleto: eso es recálculo y conserva su cifra marcada.
     Honestidad: en primera pintura el resto del panel aún no está
     listo (llega en la misma petición), así que el texto dice que
     se puede seguir con el resto de la aplicación; «el resto del
     panel ya está listo» solo se dice en recálculo, donde es verdad. */
  const ESPERA_LARGA_MS = 30000;
  const UMBRAL_ESQUELETO_MS = 400;
  function filasConocidasPanel() {
    const arranque = (typeof arranqueActual === "function"
      ? arranqueActual() : null) || {};
    const perfil = arranque.perfil || {};
    if (Number(perfil.num_filas) > 0) return Number(perfil.num_filas);
    const salidas = (estado.dashboard && estado.dashboard.arranque &&
      estado.dashboard.arranque.salidas) || [];
    const maximo = salidas.reduce((max, salida) =>
      Math.max(max, Number(salida.num_filas) || 0), 0);
    return maximo || null;
  }
  function textoCalculandoFilas(filas) {
    return filas
      ? "Calculando con " + Number(filas).toLocaleString("es-ES") +
        " filas…"
      : "Calculando tu panel…";
  }
  function textoRestoPanel(exceptoId) {
    /* Texto verdadero (corrección 5 G3 p.9): «el resto ya está
       listo» solo si ninguna otra pieza sigue calculando o
       actualizando; en primera pintura de muchas piezas no lo
       está y se dice lo que sí pasa. */
    const quedaOtra = (PD.panel ? piezas() : []).some((otra) =>
      otra.id !== exceptoId &&
      ((otra.datos && otra.datos.calculando) ||
        PD.actualizando.has(otra.id)));
    return quedaOtra
      ? "Cada pieza aparecerá en su hueco en cuanto esté calculada."
      : "El resto del panel ya está listo.";
  }
  function formaEsqueletoHtml(tipo, subtipo, rol) {
    /* Forma de verdad (corrección G2 p.1): mapa como mapa, línea
       como línea, anillo como anillo; nunca barras para todo. */
    const forma = subtipo || (rol === "alertas" ? "alerta" : tipo);
    if (forma === "mapa" || forma === "mapa_puntos" ||
        forma === "mapa_calor" || rol === "geo") {
      return '<div class="esqueleto-forma esqueleto-mapa" ' +
        'aria-hidden="true"><svg viewBox="0 0 100 70" ' +
        'class="esqueleto-svg"><path d="M8 18 L34 8 L62 12 L88 20 ' +
        'L92 44 L74 62 L44 66 L16 56 L6 36 Z" ' +
        'class="esqueleto-siluetas"/><circle cx="34" cy="30" r="4" ' +
        'class="esqueleto-punto"/><circle cx="58" cy="24" r="3" ' +
        'class="esqueleto-punto"/><circle cx="66" cy="44" r="5" ' +
        'class="esqueleto-punto"/><circle cx="42" cy="50" r="3" ' +
        'class="esqueleto-punto"/></svg></div>';
    }
    if (forma === "linea" || rol === "tendencia") {
      return '<div class="esqueleto-forma esqueleto-linea" ' +
        'aria-hidden="true"><svg viewBox="0 0 100 60" ' +
        'class="esqueleto-svg"><polyline points="4,48 22,36 40,42 ' +
        '58,22 76,28 96,12" class="esqueleto-trazo"/></svg></div>';
    }
    if (forma === "anillo" || rol === "proporcion") {
      return '<div class="esqueleto-forma esqueleto-anillo" ' +
        'aria-hidden="true"><svg viewBox="0 0 60 60" ' +
        'class="esqueleto-svg"><circle cx="30" cy="30" r="22" ' +
        'class="esqueleto-anillo-circulo"/></svg></div>';
    }
    if (forma === "dispersion") {
      return '<div class="esqueleto-forma" aria-hidden="true">' +
        '<svg viewBox="0 0 100 60" class="esqueleto-svg">' +
        [[18,44],[34,30],[48,38],[62,20],[78,26],[88,12]].map(
          (pt) => '<circle cx="' + pt[0] + '" cy="' + pt[1] +
            '" r="3.5" class="esqueleto-punto"/>').join("") +
        "</svg></div>";
    }
    if (tipo === "alerta" || forma === "alerta") {
      return '<div class="esqueleto-forma esqueleto-alerta" ' +
        'aria-hidden="true"><span class="esqueleto-semaforo"></span>' +
        '<span class="esqueleto-barra"></span>' +
        '<span class="esqueleto-barra esqueleto-corta"></span></div>';
    }
    if (tipo === "indicador") {
      return '<div class="esqueleto-forma" aria-hidden="true">' +
        '<span class="esqueleto-barra esqueleto-valor"></span>' +
        '<span class="esqueleto-barra esqueleto-corta"></span></div>';
    }
    if (tipo === "tabla") {
      return '<div class="esqueleto-forma" aria-hidden="true">' +
        '<span class="esqueleto-barra"></span>'.repeat(5) + "</div>";
    }
    if (tipo === "grafico") {
      return '<div class="esqueleto-forma esqueleto-grafico" ' +
        'aria-hidden="true">' +
        [45, 70, 55, 90, 65, 80].map((alto) =>
          '<span class="esqueleto-columna" style="height:' + alto +
          '%"></span>').join("") + "</div>";
    }
    return '<div class="esqueleto-forma" aria-hidden="true">' +
      '<span class="esqueleto-barra"></span>' +
      '<span class="esqueleto-barra esqueleto-corta"></span></div>';
  }
  function pintarEsqueleto(datos) {
    const zona = $("dashboard-lienzo");
    if (!zona) return false;
    /* Cifras verdaderas ya pintadas: no se borran por un esqueleto. */
    if (zona.querySelector("[data-pieza]")) return false;
    const paneles = (datos && datos.paneles) || [];
    let recordado = null;
    try {
      recordado = paneles.find((panel) => panel.id ===
        localStorage.getItem(
          "etlmaster-panel-" + estado.proyectoId)) || null;
    } catch (error) { recordado = null; }
    const panel = recordado || paneles[0] || null;
    const filas = ((datos && datos.salidas) || []).reduce(
      (max, salida) => Math.max(max, Number(salida.num_filas) || 0), 0);
    estado.esqueletoLimite = {
      filas: filas || null,
      limites: (datos && datos.limites) || null,
      salida_limite: (panel && panel.salida_limite) || null,
      salida_limite_origen:
        (panel && panel.salida_limite_origen) || null,
    };
    pintarLimitePanel();
    const texto = textoCalculandoFilas(filas || null) +
      " Cada pieza aparecerá en su hueco en cuanto esté calculada; " +
      "puedes seguir usando el resto de la aplicación.";
    const piezasEsqueleto = panel && panel.piezas && panel.piezas.length
      ? panel.piezas
      : [
          { titulo: "Indicador", tipo: "indicador",
            posicion: { x: 0, y: 0, ancho: 4, alto: 2 } },
          { titulo: "Indicador", tipo: "indicador",
            posicion: { x: 4, y: 0, ancho: 4, alto: 2 } },
          { titulo: "Indicador", tipo: "indicador",
            posicion: { x: 8, y: 0, ancho: 4, alto: 2 } },
          { titulo: "Gráfico", tipo: "grafico",
            posicion: { x: 0, y: 2, ancho: 8, alto: 4 } },
          { titulo: "Detalle", tipo: "tabla",
            posicion: { x: 8, y: 2, ancho: 4, alto: 4 } },
        ];
    zona.innerHTML =
      '<p class="esqueleto-texto" role="status">' + escapar(texto) +
      "</p>" +
      (panel ? "" :
        '<p class="suave">Componiendo tu panel desde tus salidas ' +
        "finales…</p>") +
      '<div class="esqueleto-rejilla" aria-busy="true" ' +
      'aria-label="Panel calculando">' +
      piezasEsqueleto.map((pieza) => {
        const pos = pieza.posicion || {};
        const x = Math.min(11, Math.max(0, Number(pos.x) || 0));
        const y = Math.max(0, Number(pos.y) || 0);
        const ancho = Math.min(12 - x, Math.max(1,
          Number(pos.ancho) || 4));
        const alto = Math.max(1, Number(pos.alto) || 2);
        return '<article class="tarjeta pieza-dashboard ' +
          'pieza-esqueleto" data-esqueleto-pieza="' +
          escapar(pieza.id || "") + '" style="grid-column:' +
          (x + 1) + " / span " + ancho + ";grid-row:" + (y + 1) +
          " / span " + alto + '">' +
          "<h3>" + escapar(pieza.titulo || "Pieza") + "</h3>" +
          formaEsqueletoHtml(pieza.tipo, pieza.subtipo, pieza.rol) + "</article>";
      }).join("") + "</div>";
    anunciar(texto);
    return true;
  }
  function marcarEsperaLarga(alReintentar) {
    /* Tiempo límite con salida (matriz p.9): no se aborta en
       silencio ni se mata un cálculo legítimo; se dice qué ha
       pasado y qué puede hacer, y el resto sigue vivo. */
    const zona = $("dashboard-lienzo");
    if (!zona || zona.querySelector("[data-espera-larga]")) return;
    /* Con piezas ya pintadas en su hueco (corrección 2 G2 p.9)
       manda el aviso de cada pieza a los 30 s, con quitar la
       pieza; el aviso de panel solo queda si el armazón aún no
       ha llegado y no hay hueco donde decirlo. Muestra no se
       ofrece: no existe cálculo con muestra de pieza (G3). */
    if (zona.querySelector("[data-pieza]")) return;
    const aviso = document.createElement("div");
    aviso.className = "tarjeta aviso-espera-larga";
    aviso.setAttribute("data-espera-larga", "1");
    aviso.setAttribute("role", "alert");
    aviso.innerHTML =
      "<h3>Está tardando más de lo normal</h3>" +
      "<p>El panel sigue calculando y no se ha perdido nada. " +
      "Puedes seguir esperando, seguir usando el resto de la " +
      "aplicación o reintentar la carga." +
      ((estado.esqueletoLimite && estado.esqueletoLimite.filas >
        (Number((estado.esqueletoLimite.limites || {})
          .filas_prometidas) || 200000))
        ? " Esta salida supera el límite probado: en la banda de " +
          "arriba tienes las salidas (agregar antes de pintar, " +
          "muestra declarada o seguir donde es seguro)."
        : "") + "</p>" +
      '<span class="fila-botones">' +
      '<button type="button" class="boton" ' +
      'data-espera-seguir="1">Seguir esperando</button>' +
      '<button type="button" class="boton secundario" ' +
      'data-espera-reintentar="1">Reintentar</button></span>';
    zona.prepend(aviso);
    aviso.querySelector("[data-espera-seguir]")
      .addEventListener("click", () => {
        aviso.remove();
        anunciar("Sigues esperando: el panel aparecerá en cuanto " +
          "esté calculado.");
      });
    aviso.querySelector("[data-espera-reintentar]")
      .addEventListener("click", () => {
        if (typeof alReintentar === "function") alReintentar();
      });
    anunciar("El panel está tardando más de lo normal. Sigue " +
      "calculando y no se ha perdido nada: puedes seguir " +
      "esperando o reintentar.");
  }
  function pintarErrorEspera(texto, alReintentar) {
    /* Error en su hueco, no pantalla caída (matriz p.10). */
    const zona = $("dashboard-lienzo");
    if (!zona) return;
    zona.innerHTML =
      '<div class="tarjeta aviso-espera-larga" role="alert" ' +
      'data-error-panel="1">' +
      "<h3>No se ha podido cargar el panel</h3><p>" +
      escapar(texto || "La aplicación no ha respondido.") +
      "</p><p>No se ha perdido nada: tus datos siguen guardados. " +
      "Puedes reintentar o seguir con el resto de la aplicación.</p>" +
      '<span class="fila-botones"><button type="button" ' +
      'class="boton" data-espera-reintentar="1">Reintentar</button>' +
      "</span></div>";
    const boton = zona.querySelector("[data-espera-reintentar]");
    if (boton) boton.addEventListener("click", () => {
      if (typeof alReintentar === "function") alReintentar();
    });
  }

  /* ---------- Entrada: pintar desde el dashboard cargado ---------- */
  function limpiarParaProyecto(proyectoId) {
    if (PD.proyectoId === proyectoId && PD.panel) return;
    if (PD.rejilla) { try { PD.rejilla.destroy(false); } catch (e) {} PD.rejilla = null; }
    for (const grafico of PD.graficos) { try { grafico.dispose(); } catch (e) {} }
    PD.graficos = []; PD.panel = null; PD.proyectoId = proyectoId;
    PD.blancoSinGuardar = false; PD.panelAnteriorBlanco = null;
    PD.editando = false; PD.historial = []; PD.sucioSesion = false;
    PD.fotoInicialSesion = null; PD.seleccionada = null;
    PD.detalleEstado.clear(); PD.guiaPara = null; PD.guiaManual = false;
    PD.actualizando.clear(); PD.rangoSinAplicar.clear();
    PD.filtrosAbiertos.clear();
    PD.compararAbierta = false; PD.compararModoPendiente = null;
    PD.objetivoSinAplicar = undefined; PD.categoriaSinAplicar = undefined;
    PD.columnaSinAplicar = undefined; PD.elegidaSinAplicar = undefined;
    PD.compararErrorObjetivo = "";
    cerrarDialogosDashboard(); cerrarMenus();
    for (const id of ["dashboard-lienzo", "dashboard-paneles",
      "dashboard-propuestas", "dashboard-contexto-texto",
      "dashboard-copias-conservadas"]) {
      const zona = $(id); if (zona) zona.innerHTML = "";
    }
    const contexto = $("dashboard-contexto"); if (contexto) contexto.hidden = true;
    const guia = $("dashboard-guia"); if (guia) guia.hidden = true;
    const fondo = $("dashboard-guia-fondo"); if (fondo) fondo.hidden = true;
    destacarGuia(null); limpiarMensajeHeredado();
  }
  function pintar(dashboard) {
    const paneles = dashboard.paneles || [];
    if (dashboard.guia_proyecto && dashboard.guia_proyecto.hecha &&
        estado.proyectoId) {
      PD.guiaHechaProyectos.add(estado.proyectoId);
    }
    // El panel activo pertenece a un proyecto: al cambiar de proyecto
    // nunca se conserva el anterior, aunque ambos tengan panel por
    // defecto con el mismo id «por-defecto» (contaminaría el destino
    // con piezas del origen al editar y guardar allí).
    const cambioProyecto = PD.proyectoId !== estado.proyectoId;
    if (cambioProyecto) {
      PD.blancoSinGuardar = false;
      PD.panelAnteriorBlanco = null;
      /* Ni marcas ni tecleado de rango del proyecto anterior: los id
         de pieza se repiten entre proyectos (punto 14). */
      PD.actualizando.clear();
      PD.rangoSinAplicar.clear();
      PD.filtrosAbiertos.clear();
    }
    /* El blanco local no está en la API: recargar informes en su
       sesión no lo pisa ni cierra la edición (D1 grupo 5). */
    const blancoVivo = PD.blancoSinGuardar && PD.editando && !cambioProyecto;
    if (!blancoVivo && (cambioProyecto || !PD.panel ||
        !paneles.some((p) => p.id === PD.panel.id))) {
      let recordado = null;
      try {
        recordado = paneles.find((p) => p.id ===
          localStorage.getItem(
            "etlmaster-panel-" + estado.proyectoId)) || null;
      } catch (error) { recordado = null; }
      const primero = recordado ||
        (paneles.length ? paneles[0] : null);
      const pendiente = primero
        ? PD.pendientes.get(claveGuardado(estado.proyectoId, primero.id))
        : null;
      PD.panel = pendiente
        ? JSON.parse(JSON.stringify(pendiente.panel))
        : (primero ? JSON.parse(JSON.stringify(primero)) : null);
      PD.historial = [];
      PD.editando = false;
      PD.sucioSesion = false;
      PD.fotoInicialSesion = null;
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
    /* F6 G4: chip de avisos al entrar en el proyecto; si la
       cuenta subió con el panel abierto se anuncia sin mover
       el foco ni tapar controles (G4-13). */
    refrescarChipAvisos(true);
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
        PD.editando = false;
        PD.sucioSesion = false;
        PD.fotoInicialSesion = null;
        limpiarMensajeHeredado();
        // El mensaje empuja el lienzo: nace antes de medirlo.
        mensaje("mensaje-informes",
          "Panel compuesto desde tus salidas: «" + creado.nombre + "».", "exito");
        iniciarUmbralEsqueleto();
        pintarTodo();
      }
    } catch (error) { mensajeFalloLimite(error.message); }
  }
  async function crearPanelEnBlanco() {
    /* F2-11/D1: panel nuevo en blanco a un clic, sin heredar
       piezas, filtros ni memoria de guía, y sin tocar la API: nace
       solo en esta sesión y solo existe en el servidor al pulsar
       «Guardar». Salir sin guardar lo retira. */
    cerrarMenus();
    cerrarDialogosDashboard();
    if (PD.blancoSinGuardar) {
      anunciar("Ya estás en un panel en blanco sin guardar: " +
        "guárdalo o sal sin guardar para retirarlo.");
      return;
    }
    /* G3 p.10: el panel 21 se rechaza al pedirlo en sesión, no al
       guardar; mismo texto en llano que el servidor y sin crear
       nada ni tocar el panel que se mira. */
    const maxPaneles = Number(limitesPanel().paneles_por_proyecto) || 20;
    const guardados = ((estado.dashboard && estado.dashboard.paneles) || [])
      .filter((p) => p.guardado !== false && p.id !== "por-defecto").length;
    if (guardados >= maxPaneles) {
      const texto = "Este proyecto ya tiene " + maxPaneles +
        " paneles, el máximo por proyecto: borra uno antes de " +
        "crear, duplicar o copiar otro. No se ha creado nada. " +
        "El porqué está en «Qué promete ETLMaster», en Ajustes " +
        "y ayuda.";
      mensajeFalloLimite(texto);
      anunciar(texto);
      return;
    }
    if (PD.editando && PD.sucioSesion) {
      if (!await confirmarDashboard("Panel en blanco",
          "Tienes cambios sin guardar en esta sesión. " +
          "¿Guardarlos y crear el panel en blanco?",
          "Guardar y crear", "Seguir aquí")) return;
      if (!await guardarSesion()) return;
    }
    PD.panelAnteriorBlanco = PD.panel
      ? JSON.parse(JSON.stringify(PD.panel)) : null;
    PD.panel = {
      id: "blanco-sin-guardar-" + Date.now(),
      nombre: "Panel en blanco",
      guardado: false,
      definicion: { version: 1, modo_vista: "panel", zoom: 1,
        filtros: [], piezas: [] },
    };
    PD.blancoSinGuardar = true;
    PD.historial = [];
    PD.seleccionada = null;
    limpiarMensajeHeredado();
    entrarEdicion();
    PD.sucioSesion = true;
    pintarEstadoSesion();
    mensaje("mensaje-informes",
      "Panel en blanco en esta sesión, aún sin guardar: añade tu " +
      "primera pieza o compone desde tus salidas en «Calcular». " +
      "No existirá en el servidor hasta que pulses «Guardar».",
      "exito");
    anunciar("Panel en blanco en edición, sin guardar. Nada se " +
      "guarda solo: guarda el panel cuando quieras; salir sin " +
      "guardar lo retira.");
  }
  async function borrarTodoPanel() {
    /* F2-11: borrar todo dentro de la sesión: piezas, filtros y
       memoria del arranque se van juntos y se dice; deshacer en la
       sesión o salir sin guardar lo devuelve, y la API no cambia
       hasta «Guardar». */
    cerrarMenus();
    if (!PD.panel) return;
    if (!piezas().length && !definicion().filtros.length) {
      anunciar("El panel ya está en blanco: no hay nada que borrar.");
      return;
    }
    if (!await confirmarDashboard("Borrar todo",
        "¿Borrar todas las piezas y empezar en blanco? " +
        "También se van los filtros puestos y la memoria de " +
        "propuestas de este panel. Se puede deshacer con Ctrl+Z " +
        "dentro de esta sesión, antes de guardar; nada se guarda " +
        "hasta pulsar «Guardar».",
        "Borrar todo", "Cancelar")) return;
    if (!PD.editando) entrarEdicion();
    cerrarDialogosDashboard();
    cambiar((def) => {
      def.piezas = [];
      def.filtros = [];
      delete def.arranque;
    }, "Borrar todo y empezar en blanco");
    PD.seleccionada = null;
    pintarTodo();
    /* Corrección 8 F8 G4 p.3: aceptado desde el editor, cerrar
       el editor dejaba el foco en BODY; queda en un control
       visible de la edición. */
    if (!document.activeElement ||
        document.activeElement === document.body) {
      devolverFocoSinCaerEnBody($("dashboard-anadir"), null);
    }
    anunciar("Panel en blanco en esta sesión. Deshacer lo devuelve; " +
      "guarda el panel para que quede así.");
  }
  /* ---------- F6 G3 · Editor flotante A «Avisarme cuando…» ----------
     Visual A elegida por Angel: desde el indicador, frase por
     piezas, propuesta desde el histórico explicada, «dentro de
     ETLMaster al entrar» y silencio salvo urgente. El editor solo
     presenta y recoge: frase, propuesta, vista previa y evaluación
     salen del servidor (mismo productor que el panel); aquí no se
     calcula ningún umbral ni episodio. El resultado de guardar
     se dice en este flotante y en la pieza, y queda en el
     centro de avisos B de la barra (G4). Sin correo, sin
     aviso con la app cerrada y sin tocar Programar. */
  const ROLES_ALERTABLES_AVISO = [
    "indicador_medida", "indicador_media", "indicador_maximo",
    "indicador_registros", "indicador_booleana", "indicador_distintos",
  ];
  const editorAviso = {
    pieza: null, receta: null, salidaId: null, recorte: null,
    recorteDeclarado: "", contexto: null, editandoId: null,
    focoPrevio: null, secuencia: 0, secuenciaPropuesta: 0,
    temporizador: null,
    deshacerToken: null, deshacerProyectoId: null,
    confirmandoBorrarId: null, propuestaAplicada: false, propuestaValores: {},
    desdeCentro: false, origenPanelId: undefined,
    origenPiezaId: undefined,
  };
  function recetaPieza(pieza) {
    return (pieza && pieza.opciones && pieza.opciones.arranque) || {};
  }
  function esAlertableAviso(pieza) {
    const receta = recetaPieza(pieza);
    return Boolean(pieza && !pieza.informe_id &&
      ROLES_ALERTABLES_AVISO.includes(receta.rol) &&
      (receta.salida_id || definicion().salida_id));
  }
  function botonAvisoHtml(pieza) {
    /* A un gesto desde la cifra que se mira (matriz G3-1); en la
       pieza no alertable la misma entrada declara qué cifras
       pueden avisar en v1, sin fingir (G3-2). */
    return '<button type="button" class="boton secundario boton-aviso" ' +
      'data-aviso-pieza="' + escapar(pieza.id) + '" aria-haspopup="dialog" ' +
      'aria-label="Avisarme cuando… en «' + escapar(pieza.titulo) +
      '»">' + "Avisarme cuando…</button>";
  }
  function recorteCongeladoDePieza(pieza) {
    /* El recorte que de verdad recorta esta cifra ahora mismo
       (D1 solo fijo): filtros de la barra + cruce aplicable, con
       la misma regla que el productor (pulsar una barra filtra el
       resto; la pieza pulsada sigue enseñando su reparto). El
       periodo que se mira hoy no se congela como mes concreto:
       se vigila cada ventana que se elija en la frase. */
    const filtros = [];
    const declarados = [];
    for (const filtro of definicion().filtros || []) {
      const receta = recetaPieza(filtro);
      const seleccion = (filtro.datos || {}).seleccion;
      if (receta.rol === "filtro_categoria" && seleccion &&
          seleccion.length) {
        filtros.push({ columna: receta.columna,
          valores: [...seleccion] });
        declarados.push(receta.columna);
      } else if (receta.rol === "filtro_rango" && seleccion &&
          (seleccion.desde !== null && seleccion.desde !== undefined ||
           seleccion.hasta !== null && seleccion.hasta !== undefined)) {
        const rango = { columna: receta.columna };
        if (seleccion.desde !== null && seleccion.desde !== undefined) {
          rango.desde = Number(seleccion.desde);
        }
        if (seleccion.hasta !== null && seleccion.hasta !== undefined) {
          rango.hasta = Number(seleccion.hasta);
        }
        filtros.push(rango);
        declarados.push(receta.columna);
      }
    }
    const cruce = interaccionActual().cruce;
    let cruceCongelado = null;
    let cruceNoRecorta = false;
    if (cruce && cruce.columna &&
        (cruce.valor !== null && cruce.valor !== undefined ||
         (cruce.valores || []).length)) {
      const receta = recetaPieza(pieza);
      if (cruce.pieza_id === pieza.id && receta.columna &&
          receta.columna === cruce.columna) {
        cruceNoRecorta = true;
      } else {
        cruceCongelado = {
          columna: cruce.columna,
          valores: [...(cruce.valores || [cruce.valor])],
          ...(cruce.excluir ? { excluir: true } : {}),
          ...(cruce.pieza_id ? { pieza_id: cruce.pieza_id } : {}),
        };
        declarados.push(cruce.columna);
      }
    }
    return {
      recorte: { filtros,
        ...(cruceCongelado ? { cruce: cruceCongelado } : {}) },
      columnas: declarados, cruceNoRecorta,
    };
  }
  function textoRecorteEditor() {
    /* Recorte declarado en llano antes de guardar (G3-4), con los
       valores personales tapados en cuanto el servidor dice qué
       columnas lo son (G3-19): la columna se nombra, el valor no. */
    const personales = new Set(
      (editorAviso.contexto || {}).columnas_personales || []);
    const partes = [];
    const valorTexto = (columna, valores) => personales.has(columna)
      ? "un cliente (dato personal oculto)"
      : valores.map(String).join(", ");
    for (const filtro of editorAviso.recorte.filtros || []) {
      if (filtro.valores) {
        partes.push((filtro.excluir ? "sin " : "con ") + filtro.columna +
          " = " + valorTexto(filtro.columna, filtro.valores) +
          (filtro.excluir ? " (el resto)" : ""));
      } else {
        partes.push("con " + filtro.columna +
          (filtro.desde !== undefined ? " desde " + filtro.desde : "") +
          (filtro.hasta !== undefined ? " hasta " + filtro.hasta : ""));
      }
    }
    const cruce = editorAviso.recorte.cruce;
    if (cruce) {
      partes.push("con el cruce " + (cruce.excluir ? "sin " : "") +
        cruce.columna + " = " + valorTexto(cruce.columna, cruce.valores) +
        (cruce.excluir ? " (el resto)" : ""));
    }
    if (!partes.length) {
      return "Sin filtros ni cruce: se vigila la cifra entera de " +
        "la salida. El recorte queda fijo tal cual al guardar; " +
        "mirar el panel de otra forma después no lo cambia.";
    }
    return "Recorte que quedará fijo al guardar: " + partes.join(", ") +
      ". Mirar el panel de otra forma después no lo cambia; el " +
      "periodo concreto que miras hoy no se congela: se vigila " +
      "periodo a periodo, como elijas abajo (cada día, cada " +
      "semana, cada mes o cada año).";
  }
  function rutaAvisos(sufijo) {
    return "/api/proyectos/" + encodeURIComponent(estado.proyectoId) +
      "/dashboard/avisos" + sufijo;
  }
  function errorEditorAviso(texto, campoId) {
    const caja = $("aviso-editor-error");
    if (caja) {
      caja.textContent = texto || "";
      caja.hidden = !texto;
    }
    if (texto) anunciar(texto);
    if (campoId) {
      const campo = $(campoId);
      if (campo) {
        campo.setAttribute("aria-invalid", "true");
        campo.focus({ preventScroll: true });
      }
    }
  }
  function limpiarErroresEditorAviso() {
    errorEditorAviso("");
    document.querySelectorAll("#dialogo-aviso-editor [aria-invalid]")
      .forEach((campo) => campo.removeAttribute("aria-invalid"));
    document.querySelectorAll("#dialogo-aviso-editor .aviso-campo-error")
      .forEach((nodo) => { nodo.textContent = ""; });
  }
  function errorCampoAviso(campoId, texto) {
    /* Error que enseña junto al campo, sin perder lo escrito y
       con el foco en el problema (matriz G3-8). */
    const campo = $(campoId);
    const zona = $(campoId + "-error");
    if (zona) zona.textContent = texto;
    if (campo) {
      campo.setAttribute("aria-invalid", "true");
      enfocarVisible(campo);
    }
    anunciar(texto);
  }
  function numeroEditorAviso(id) {
    const campo = $(id);
    if (!campo) return null;
    const texto = String(campo.value || "").trim().replace(/\./g, "")
      .replace(",", ".");
    if (!texto) return null;
    const numero = Number(texto);
    return Number.isFinite(numero) ? numero : NaN;
  }
  function familiaEditorAviso() {
    const elegido = document.querySelector(
      'input[name="aviso-familia"]:checked');
    return elegido ? elegido.value : "umbral";
  }
  function reglaDesdeEditorAviso() {
    /* La regla tal cual la enseña la frase por piezas: guardar
       manda esto y nada más (matriz G3-20). */
    const familia = familiaEditorAviso();
    const ventana = ($("aviso-ventana") || {}).value || "dia";
    let condicion;
    if (familia === "fuente") {
      const fuentes = [...document.querySelectorAll(
        'input[name="aviso-fuente"]:checked')].map((c) => c.value);
      condicion = { tipo: "fuente", fuentes };
    } else if (familia === "ausencia") {
      const modo = document.querySelector(
        'input[name="aviso-ausencia-modo"]:checked');
      const concreta = modo && modo.value === "concreta";
      const entidad = concreta
        ? String(($("aviso-entidad-valor") || {}).value || "").trim()
        : "";
      condicion = {
        tipo: "ausencia",
        columna_entidad: ($("aviso-columna-entidad") || {}).value || "",
        entidad_valor: entidad || null,
        umbral_importancia: numeroEditorAviso("aviso-importancia"),
        periodos_ausencia: numeroEditorAviso("aviso-periodos"),
      };
    } else if (familia === "variacion") {
      condicion = {
        tipo: "variacion",
        comparador: ($("aviso-comparador") || {}).value || "menor",
        umbral: numeroEditorAviso("aviso-umbral"),
        unidad: ($("aviso-unidad") || {}).value || "porcentaje",
        persistencia: numeroEditorAviso("aviso-persistencia"),
      };
    } else {
      condicion = {
        tipo: "umbral",
        comparador: ($("aviso-comparador") || {}).value || "menor",
        umbral: numeroEditorAviso("aviso-umbral"),
        persistencia: numeroEditorAviso("aviso-persistencia"),
      };
    }
    const sinSilencio = ($("aviso-sin-silencio") || {}).checked;
    const urgencia = document.querySelector(
      'input[name="aviso-urgencia"]:checked');
    const receta = { ...editorAviso.receta };
    delete receta.comparacion;
    return {
      panel_id: editorAviso.origenPanelId !== undefined
        ? editorAviso.origenPanelId
        : (PD.panel ? PD.panel.id : null),
      pieza_id: editorAviso.origenPiezaId !== undefined
        ? editorAviso.origenPiezaId
        : (editorAviso.pieza ? editorAviso.pieza.id : null),
      salida_id: editorAviso.salidaId,
      titulo_cifra: editorAviso.tituloCifra || null,
      receta: familia === "fuente" ? null : receta,
      recorte: familia === "fuente"
        ? { filtros: [] } : editorAviso.recorte,
      ventana: { granularidad: familia === "fuente" ? "total" : ventana },
      condicion,
      urgencia: urgencia ? urgencia.value : "menor",
      silencio: sinSilencio ? null : {
        desde: ($("aviso-silencio-desde") || {}).value || "22:00",
        hasta: ($("aviso-silencio-hasta") || {}).value || "08:00",
      },
      ...(editorAviso.estadoEditando
        ? { estado: editorAviso.estadoEditando } : {}),
    };
  }
  function validarEditorAviso() {
    /* Lo que se puede decir sin servidor se dice junto al campo;
       el servidor sigue validando en el borde con sus errores. */
    limpiarErroresEditorAviso();
    const familia = familiaEditorAviso();
    if (familia === "umbral" || familia === "variacion") {
      const umbral = numeroEditorAviso("aviso-umbral");
      if (umbral === null || Number.isNaN(umbral)) {
        errorCampoAviso("aviso-umbral",
          "Pon la cifra a partir de la que quieres que avise: " +
          "sin cifra no hay aviso que guardar.");
        return false;
      }
      if (umbral <= 0) {
        errorCampoAviso("aviso-umbral",
          "Esa cifra tiene que ser mayor que cero para vigilar " +
          "una bajada o una subida que importe. Pon la cifra a " +
          "partir de la que quieres que avise.");
        return false;
      }
      const persistencia = numeroEditorAviso("aviso-persistencia");
      if (!Number.isInteger(persistencia) || persistencia < 1 ||
          persistencia > 31) {
        errorCampoAviso("aviso-persistencia",
          "«Durante cuántos seguidos» tiene que ser un número " +
          "entero de 1 a 31.");
        return false;
      }
      if (persistencia > 1 &&
          ($("aviso-ventana") || {}).value === "total") {
        errorCampoAviso("aviso-ventana",
          "«Durante varios seguidos» se mira por periodos: elige " +
          "cada día, cada semana, cada mes o cada año.");
        return false;
      }
      if (familia === "variacion" &&
          ($("aviso-ventana") || {}).value === "total") {
        errorCampoAviso("aviso-ventana",
          "La variación frente al periodo anterior se mira por " +
          "periodos: elige cada día, cada semana, cada mes o cada " +
          "año.");
        return false;
      }
    }
    if (familia === "ausencia") {
      if (!($("aviso-columna-entidad") || {}).value) {
        errorCampoAviso("aviso-columna-entidad",
          "Elige de qué columna sale la entidad: por ejemplo, " +
          "el cliente o el almacén.");
        return false;
      }
      const modo = document.querySelector(
        'input[name="aviso-ausencia-modo"]:checked');
      const concreta = modo && modo.value === "concreta";
      const importancia = numeroEditorAviso("aviso-importancia");
      if (!concreta && (importancia === null ||
          Number.isNaN(importancia))) {
        errorCampoAviso("aviso-importancia",
          "«Importante» lo defines tú con una cifra: pon a partir " +
          "de qué cifra por periodo una entidad cuenta como " +
          "importante.");
        return false;
      }
      if (importancia !== null && (Number.isNaN(importancia) ||
          importancia <= 0)) {
        errorCampoAviso("aviso-importancia",
          "La importancia tiene que ser mayor que cero: es la " +
          "cifra por periodo a partir de la que una entidad " +
          "cuenta como importante.");
        return false;
      }
      if (concreta &&
          !String(($("aviso-entidad-valor") || {}).value || "").trim()) {
        errorCampoAviso("aviso-entidad-valor",
          "Escribe qué entidad concreta quieres vigilar, o elige " +
          "«cualquier entidad importante».");
        return false;
      }
      const periodos = numeroEditorAviso("aviso-periodos");
      if (!Number.isInteger(periodos) || periodos < 1 || periodos > 31) {
        errorCampoAviso("aviso-periodos",
          "«Durante cuántos periodos sin actividad» tiene que " +
          "ser un número entero de 1 a 31.");
        return false;
      }
      if (($("aviso-ventana") || {}).value === "total") {
        errorCampoAviso("aviso-ventana",
          "La ausencia se cuenta por periodos: elige cada día, " +
          "cada semana, cada mes o cada año.");
        return false;
      }
    }
    if (!($("aviso-sin-silencio") || {}).checked) {
      const desde = ($("aviso-silencio-desde") || {}).value || "";
      const hasta = ($("aviso-silencio-hasta") || {}).value || "";
      if (!desde || !hasta) {
        errorCampoAviso(desde ? "aviso-silencio-hasta"
          : "aviso-silencio-desde",
          "Pon las dos horas del silencio, o marca «sin silencio».");
        return false;
      }
      if (desde === hasta) {
        errorCampoAviso("aviso-silencio-hasta",
          "El silencio no puede empezar y terminar a la misma " +
          "hora (" + desde + "): elige dos horas distintas o " +
          "marca «sin silencio».");
        return false;
      }
    }
    return true;
  }
  function pintarFamiliaEditorAviso() {
    const familia = familiaEditorAviso();
    for (const tipo of ["umbral", "variacion", "fuente", "ausencia"]) {
      const zona = $("aviso-familia-" + tipo);
      if (!zona) continue;
      /* La frase de comparación/cifra/seguidos es la misma para
         umbral y variación: nunca queda escondida tras la familia
         elegida. */
      zona.hidden = tipo === "umbral"
        ? !["umbral", "variacion"].includes(familia)
        : tipo !== familia;
    }
    const ventanaZona = $("aviso-ventana-zona");
    if (ventanaZona) ventanaZona.hidden = familia === "fuente";
  }
  function opcionesVentanaAviso(elegida) {
    const opciones = [
      ["dia", "cada día"], ["semana", "cada semana"],
      ["mes", "cada mes"], ["ano", "cada año"],
      ["total", "en total"],
    ];
    return opciones.map(([valor, texto]) =>
      '<option value="' + valor + '"' +
      (valor === elegida ? " selected" : "") + ">" + texto +
      "</option>").join("");
  }
  function htmlEditorAviso() {
    const pieza = editorAviso.pieza;
    const contexto = editorAviso.contexto || {};
    const columnas = contexto.columnas_entidad || [];
    const fuentes = contexto.fuentes || [];
    const receta = editorAviso.receta || {};
    const ausenciaPosible = ["indicador_medida", "indicador_registros"]
      .includes(receta.rol) &&
      ["suma", "conteo", undefined].includes(receta.agregacion);
    return "" +
      '<p>Estás mirando «' + escapar(pieza.titulo) + '». Elige qué ' +
      "quieres que te avise: la frase se lee tal cual se guardará.</p>" +
      (PD.panel && (!PD.panel.guardado ||
          (PD.editando && PD.sucioSesion))
        ? '<p id="aviso-panel-sin-guardar">Este panel aún no está ' +
          "guardado tal cual lo ves. Al " +
          "crear el aviso se guarda primero el panel, para que el " +
          "aviso quede ligado a esta cifra; cancelar no guarda ni " +
          "el panel ni el aviso.</p>"
        : "") +
      '<fieldset class="aviso-fila" style="border:0;padding:0;margin:0">' +
      "<legend><strong>¿Qué quieres vigilar?</strong></legend>" +
      [["umbral", "Que la cifra baje o suba de una cantidad"],
       ["variacion", "Que varíe frente al periodo anterior"],
       ["fuente", "Que la fuente deje de actualizar"],
       ["ausencia", "Que una entidad importante deje de tener actividad"]]
        .map(([valor, texto], indice) =>
          '<label><input type="radio" name="aviso-familia" value="' +
          valor + '"' + (indice === 0 ? " checked" : "") + "> " +
          escapar(texto) + "</label>").join("") +
      "</fieldset>" +
      '<div id="aviso-familia-umbral">' +
      '<p class="aviso-frase">Avísame si esta cifra ' +
      '<label class="solo-lector" for="aviso-comparador">Comparación</label>' +
      '<select id="aviso-comparador">' +
      '<option value="menor">baja de</option>' +
      '<option value="menor_igual">llega a … o menos</option>' +
      '<option value="mayor">sube de</option>' +
      '<option value="mayor_igual">llega a … o más</option>' +
      "</select> " +
      '<label class="solo-lector" for="aviso-umbral">Cifra del aviso</label>' +
      '<input type="text" inputmode="decimal" id="aviso-umbral" ' +
      'aria-describedby="aviso-umbral-error" autocomplete="off"> ' +
      'durante <label class="solo-lector" for="aviso-persistencia">' +
      "Cuántos seguidos</label>" +
      '<input type="number" id="aviso-persistencia" min="1" max="31" ' +
      'step="1" value="1" aria-describedby="aviso-persistencia-error"> ' +
      "seguidos.</p>" +
      '<p class="aviso-campo-error" id="aviso-umbral-error"></p>' +
      '<p class="aviso-campo-error" id="aviso-persistencia-error"></p>' +
      "</div>" +
      '<div id="aviso-familia-variacion" hidden>' +
      '<p class="aviso-frase">…frente al periodo anterior, ' +
      "contado así: " +
      '<label class="solo-lector" for="aviso-unidad">Unidad de la variación</label>' +
      '<select id="aviso-unidad">' +
      '<option value="porcentaje">en porcentaje (%)</option>' +
      '<option value="cifra">en cifra</option></select>.</p>' +
      "<p>Con el periodo en curso se compara el tramo equivalente " +
      "del anterior y se declara la cobertura: un martes flojo no " +
      "es una alarma.</p></div>" +
      '<div id="aviso-familia-fuente" hidden>' +
      '<p class="aviso-frase">Avísame si la fuente deja de ' +
      "actualizar según su cadencia declarada.</p>" +
      (fuentes.length
        ? '<div class="aviso-fila">' + fuentes.map((fuente) =>
            '<label><input type="checkbox" name="aviso-fuente" value="' +
            escapar(fuente.nombre) + '"> «' + escapar(fuente.nombre) +
            "»" + (fuente.cadencia_dias
              ? " (cadencia declarada: cada " + fuente.cadencia_dias +
                (fuente.cadencia_dias === 1 ? " día" : " días") + ")"
              : " (sin cadencia declarada: no se puede saber si va " +
                "tarde; declárala en «De dónde sale»)") +
            "</label>").join("") + "</div>" +
          "<p>Si no marcas ninguna, se vigilan todas las fuentes " +
          "de esta salida. Sin cadencia declarada no se inventa " +
          "«tarde».</p>"
        : "<p>Esta salida no declara fuentes alimentadoras: no " +
          "hay llegada que vigilar.</p>") +
      "</div>" +
      '<div id="aviso-familia-ausencia" hidden>' +
      (ausenciaPosible
        ? '<p class="aviso-frase">Avísame si ' +
          '<label><input type="radio" name="aviso-ausencia-modo" ' +
          'value="importante" checked> cualquier entidad importante' +
          "</label> " +
          '<label><input type="radio" name="aviso-ausencia-modo" ' +
          'value="concreta"> una entidad concreta</label> de ' +
          '<label class="solo-lector" for="aviso-columna-entidad">' +
          "Columna de la entidad</label>" +
          '<select id="aviso-columna-entidad" ' +
          'aria-describedby="aviso-columna-entidad-error">' +
          '<option value="">elige la columna…</option>' +
          columnas.map((columna) =>
            '<option value="' + escapar(columna.nombre) + '">' +
            escapar(nombreLegible(columna.nombre)) +
            (columna.personal ? " (dato personal: se ocultará)" : "") +
            "</option>").join("") +
          "</select> deja de tener actividad durante " +
          '<label class="solo-lector" for="aviso-periodos">' +
          "Periodos sin actividad</label>" +
          '<input type="number" id="aviso-periodos" min="1" max="31" ' +
          'step="1" value="2" aria-describedby="aviso-periodos-error"> ' +
          "periodos seguidos.</p>" +
          '<p class="aviso-campo-error" ' +
          'id="aviso-columna-entidad-error"></p>' +
          '<p class="aviso-campo-error" id="aviso-periodos-error"></p>' +
          '<div class="aviso-fila"><label>Entidad concreta ' +
          '<input type="text" id="aviso-entidad-valor" ' +
          'aria-describedby="aviso-entidad-valor-error" ' +
          'autocomplete="off"></label></div>' +
          '<p class="aviso-campo-error" ' +
          'id="aviso-entidad-valor-error"></p>' +
          '<div class="aviso-fila"><label>Importante es: esta cifra ' +
          'de <input type="text" inputmode="decimal" ' +
          'id="aviso-importancia" ' +
          'aria-describedby="aviso-importancia-error" ' +
          'autocomplete="off"> o más en un periodo</label></div>' +
          '<p class="aviso-campo-error" id="aviso-importancia-error"></p>' +
          "<p>La importancia se juzga en el último periodo con " +
          "actividad: quien fue importante y dejó de serlo antes " +
          "de irse no salta. El periodo en curso no completa una " +
          "ausencia. Si la columna es personal, la frase dirá «un " +
          "cliente (dato personal oculto)» y nunca el nombre.</p>"
        : "<p>Con esta cifra no se puede vigilar la ausencia: la " +
          "actividad de una entidad se mide sumando una medida o " +
          "contando filas. Crea el aviso desde un indicador de " +
          "suma o de número de filas de esta salida.</p>") +
      "</div>" +
      '<div class="aviso-fila" id="aviso-ventana-zona">' +
      '<label>Cada cuánto se mira <select id="aviso-ventana" ' +
      'aria-describedby="aviso-ventana-error">' +
      opcionesVentanaAviso("dia") + "</select></label></div>" +
      '<p class="aviso-campo-error" id="aviso-ventana-error"></p>' +
      '<div class="aviso-editor-caja" id="aviso-recorte"><h3>Qué cifra ' +
      "exactamente</h3><p>" + escapar(textoRecorteEditor()) + "</p>" +
      (editorAviso.cruceNoRecorta
        ? "<p>El cruce que pusiste desde esta misma pieza no " +
          "recorta esta cifra (filtra el resto), así que no entra " +
          "en el recorte fijo.</p>" : "") +
      "</div>" +
      '<div class="aviso-editor-caja" id="aviso-propuesta"><h3>Propuesta ' +
      "desde el histórico</h3><p>Comprobando el histórico…</p></div>" +
      '<div class="aviso-editor-caja" id="aviso-previa"><h3>Con los datos ' +
      "de hoy</h3><p>Escribe la cifra y te digo si saltaría, sin " +
      "guardar nada.</p></div>" +
      "<h3>Dónde y cuándo avisa</h3>" +
      "<p><strong>Dentro de ETLMaster al entrar.</strong> Se " +
      "comprueba cuando llegan datos nuevos o al entrar; con " +
      "ETLMaster cerrado no avisa, y al volver te lo enseña con " +
      "su fecha. Todavía no hay correo ni mensaje.</p>" +
      '<fieldset class="aviso-fila" style="border:0;padding:0;margin:0">' +
      "<legend><strong>Urgencia</strong></legend>" +
      '<label><input type="radio" name="aviso-urgencia" ' +
      'value="menor" checked> Menor: irá al resumen de lo menor ' +
      "(propuesta por defecto)</label>" +
      '<label><input type="radio" name="aviso-urgencia" ' +
      'value="urgente"> Urgente: se verá aunque sea hora de ' +
      "silencio</label></fieldset>" +
      '<div class="aviso-fila"><label><input type="checkbox" ' +
      'id="aviso-sin-silencio"' +
      ((editorAviso.contexto &&
        "silencio_proyecto" in editorAviso.contexto &&
        !editorAviso.contexto.silencio_proyecto)
        ? " checked" : "") +
      '> Sin silencio</label>' +
      '<label>Silencio de <input type="time" ' +
      'id="aviso-silencio-desde" value="' +
      escapar(((editorAviso.contexto || {}).silencio_proyecto ||
        {}).desde || "22:00") + '" ' +
      'aria-describedby="aviso-silencio-desde-error"></label>' +
      '<label>a <input type="time" id="aviso-silencio-hasta" ' +
      'value="' + escapar(((editorAviso.contexto || {})
        .silencio_proyecto || {}).hasta || "08:00") +
      '" aria-describedby="aviso-silencio-hasta-error">' +
      "</label></div>" +
      '<p class="aviso-campo-error" id="aviso-silencio-desde-error"></p>' +
      '<p class="aviso-campo-error" id="aviso-silencio-hasta-error"></p>' +
      "<p>El silencio es del proyecto entero y es el mismo aquí " +
      "y en el centro de avisos. En horas de silencio lo menor " +
      "no subirá al aviso de la barra ni se anunciará al entrar, " +
      "salvo lo urgente, que se verá siempre; irá agrupado en el " +
      "resumen diario. El silencio nunca esconde el aviso a " +
      "quien viene a mirar el centro.</p>" +
      '<div id="aviso-reglas-zona"></div>' +
      "<details><summary>¿Y si quiero otra condición?</summary>" +
      "<p>Todavía no existe: combinar varias cifras, escribir una " +
      "fórmula, anomalía o estacionalidad automática, banda de " +
      "dos cantidades, previsión, comparar con el año anterior o " +
      "con un objetivo con fecha, y avisar por correo o mensaje " +
      "están apuntados como pendientes de valor, sin fecha " +
      "prometida. De momento se puede avisar si una cifra baja o " +
      "sube de una cantidad, si varía frente al periodo anterior, " +
      "si la fuente deja de actualizar o si una entidad " +
      "importante deja de tener actividad.</p></details>";
  }
  function pintarReglasEditorAviso() {
    const zona = $("aviso-reglas-zona");
    if (!zona) return;
    const reglas = (editorAviso.contexto || {}).reglas_de_esta_cifra || [];
    let html = "<h3>Avisos ya creados sobre esta cifra</h3>";
    if (editorAviso.deshacerToken &&
        editorAviso.deshacerProyectoId === estado.proyectoId) {
      html += '<div class="aviso-resultado"><p>Aviso borrado. ' +
        '<button type="button" class="boton secundario" ' +
        'id="aviso-deshacer-borrado">Deshacer el borrado</button>' +
        "</p></div>";
    }
    if (!reglas.length) {
      html += "<p>Todavía no hay ningún aviso sobre esta cifra " +
        "con este recorte fijo.</p>";
    } else {
      html += '<ul class="aviso-reglas">' + reglas.map((regla) => {
        const estado = regla.estado === "pausada"
          ? "Pausada: no se comprueba hasta reactivarla"
          : regla.pasando_ahora
            ? "Activa y pasando ahora"
            : "Activa, hoy no pasa";
        const urgencia = regla.urgencia === "urgente"
          ? "Urgente" : "Menor";
        /* Silencio del proyecto, misma verdad que campos y
           centro (G5-8): la fila no declara el guardado en la
           regla al crearla tras cambiar el del proyecto. */
        const silencioFila = "silencio_proyecto" in regla
          ? (regla.silencio_proyecto
            ? "Silencio de " + regla.silencio_proyecto.desde +
              " a " + regla.silencio_proyecto.hasta +
              " salvo lo urgente."
            : "Sin silencio: lo menor agrupado y lo urgente se " +
              "ven al entrar a cualquier hora.")
          : (regla.silencio_declarado || "");
        const confirmando =
          editorAviso.confirmandoBorrarId === regla.id;
        return "<li><p>" + escapar(regla.frase || "") + "</p>" +
          '<p><span class="aviso-estado">' + escapar(estado) +
          "</span> · " + escapar(urgencia) + ". " +
          escapar(silencioFila) + "</p>" +
          '<div class="fila-botones">' +
          '<button type="button" class="boton secundario" ' +
          'data-aviso-editar="' + escapar(regla.id) + '">Editar</button>' +
          '<button type="button" class="boton secundario" ' +
          'data-aviso-estado="' + escapar(regla.id) + '">' +
          (regla.estado === "pausada" ? "Reactivar" : "Pausar") +
          "</button>" +
          (confirmando
            ? '<button type="button" class="boton peligro" ' +
              'data-aviso-borrar-confirmar="' + escapar(regla.id) +
              '">Sí, borrar este aviso</button>' +
              '<button type="button" class="boton secundario" ' +
              'data-aviso-borrar-cancelar="1">No borrar</button>' +
              "<p>Se borrará solo este aviso, con sus episodios. " +
              "Podrás deshacerlo justo después y volverá tal " +
              "cual estaba, con sus episodios; si no lo " +
              "deshaces, los episodios se borran con él.</p>"
            : '<button type="button" class="boton peligro" ' +
              'data-aviso-borrar="' + escapar(regla.id) +
              '">Borrar</button>') +
          "</div></li>";
      }).join("") + "</ul>";
    }
    zona.innerHTML = html;
    zona.querySelectorAll("[data-aviso-editar]").forEach((boton) =>
      boton.addEventListener("click", () =>
        cargarReglaEnEditorAviso(boton.dataset.avisoEditar)));
    zona.querySelectorAll("[data-aviso-estado]").forEach((boton) =>
      boton.addEventListener("click", () =>
        cambiarEstadoReglaEditorAviso(boton.dataset.avisoEstado)));
    zona.querySelectorAll("[data-aviso-borrar]").forEach((boton) =>
      boton.addEventListener("click", () => {
        editorAviso.confirmandoBorrarId = boton.dataset.avisoBorrar;
        pintarReglasEditorAviso();
        const confirmar = zona.querySelector(
          "[data-aviso-borrar-confirmar]");
        if (confirmar) confirmar.focus({ preventScroll: true });
      }));
    zona.querySelectorAll("[data-aviso-borrar-cancelar]")
      .forEach((boton) => boton.addEventListener("click", () => {
        editorAviso.confirmandoBorrarId = null;
        pintarReglasEditorAviso();
      }));
    zona.querySelectorAll("[data-aviso-borrar-confirmar]")
      .forEach((boton) => boton.addEventListener("click", () =>
        borrarReglaEditorAviso(boton.dataset.avisoBorrarConfirmar)));
    const deshacer = $("aviso-deshacer-borrado");
    if (deshacer) deshacer.addEventListener("click",
      deshacerBorradoEditorAviso);
  }
  async function refrescarContextoEditorAviso() {
    const respuesta = await apiJson(rutaAvisos("/contexto-editor"),
      "POST", { datos: {
        regla_id: editorAviso.editandoId || null,
        salida_id: editorAviso.salidaId,
        panel_id: PD.panel ? PD.panel.id : null,
        pieza_id: editorAviso.pieza.id,
        titulo_cifra: editorAviso.tituloCifra || null,
        receta: editorAviso.receta,
        recorte: editorAviso.recorte,
      } });
    editorAviso.contexto = respuesta;
    const recorte = $("aviso-recorte");
    if (recorte) {
      recorte.innerHTML = "<h3>Qué cifra exactamente</h3><p>" +
        escapar(textoRecorteEditor()) + "</p>" +
        (editorAviso.cruceNoRecorta
          ? "<p>El cruce que pusiste desde esta misma pieza no " +
            "recorta esta cifra (filtra el resto), así que no " +
            "entra en el recorte fijo.</p>" : "");
    }
    pintarReglasEditorAviso();
    return respuesta;
  }
  function direccionPropuestaAviso() {
    const comparador = ($("aviso-comparador") || {}).value || "menor";
    return comparador.startsWith("menor") ? "baja" : "sube";
  }
  async function pedirPropuestaEditorAviso() {
    const zona = $("aviso-propuesta");
    if (!zona) return;
    const familia = familiaEditorAviso();
    if (familia === "fuente") {
      editorAviso.secuenciaPropuesta += 1;
      zona.innerHTML = "<h3>Propuesta desde el histórico</h3><p>" +
        "Para la fuente no hay cifra que proponer: manda la " +
        "cadencia declarada.</p>";
      return;
    }
    if (familia === "variacion") {
      /* La propuesta del histórico es una cifra absoluta (baja de
         243 €): ponerla como variación la leería como 243 % y la
         previa nacería en error (matriz G3-21). Sin propuesta de
         variación se dice en llano y la cifra la pone la persona. */
      editorAviso.secuenciaPropuesta += 1;
      zona.innerHTML = "<h3>Propuesta desde el histórico</h3><p>" +
        "Para la variación frente al periodo anterior no hay " +
        "propuesta automática todavía: pon tú cuánto tiene que " +
        "variar y la vista previa de abajo te dice si con los " +
        "datos de hoy saltaría.</p>";
      return;
    }
    const secuencia = ++editorAviso.secuenciaPropuesta;
    try {
      let datos;
      if (familia === "ausencia") {
        const columna = ($("aviso-columna-entidad") || {}).value;
        if (!columna) {
          zona.innerHTML = "<h3>Propuesta desde el histórico</h3>" +
            "<p>Elige la columna de la entidad y te propongo una " +
            "importancia desde el histórico, con su cuenta.</p>";
          return;
        }
        datos = { ...reglaDesdeEditorAviso(),
          regla_id: editorAviso.editandoId || null,
          condicion: { tipo: "ausencia", columna_entidad: columna,
            entidad_valor: null, umbral_importancia: 1,
            periodos_ausencia:
              numeroEditorAviso("aviso-periodos") || 2 } };
      } else {
        datos = {
          regla_id: editorAviso.editandoId || null,
          salida_id: editorAviso.salidaId,
          panel_id: PD.panel ? PD.panel.id : null,
          pieza_id: editorAviso.pieza.id,
          titulo_cifra: editorAviso.tituloCifra || null,
          receta: editorAviso.receta,
          recorte: editorAviso.recorte,
          ventana: { granularidad:
            ($("aviso-ventana") || {}).value || "dia" },
          direccion: direccionPropuestaAviso(),
          persistencia: numeroEditorAviso("aviso-persistencia") || 1,
        };
      }
      const propuesta = await apiJson(rutaAvisos("/propuesta"),
        "POST", { datos });
      if (secuencia !== editorAviso.secuenciaPropuesta) return;
      if (!propuesta.hay_propuesta) {
        zona.innerHTML = "<h3>Propuesta desde el histórico</h3><p>" +
          escapar(propuesta.motivo || "No hay propuesta.") + "</p>";
        return;
      }
      const cifra = familia === "ausencia"
        ? propuesta.umbral_importancia_propuesto
        : propuesta.umbral_propuesto;
      zona.innerHTML = "<h3>Propuesta desde el histórico</h3><p>" +
        escapar(propuesta.explicacion || "") + "</p><p>" +
        escapar(propuesta.declaracion || "") + "</p>" +
        '<div class="fila-botones"><button type="button" ' +
        'class="boton secundario" id="aviso-usar-propuesta">' +
        "Usar esta propuesta</button></div>";
      const usar = $("aviso-usar-propuesta");
      if (usar) usar.addEventListener("click", () => {
        const campo = $(familia === "ausencia"
          ? "aviso-importancia" : "aviso-umbral");
        if (campo && cifra !== null && cifra !== undefined) {
          campo.value = String(cifra).replace(".", ",");
          editorAviso.propuestaAplicada = true;
          editorAviso.propuestaValores[campo.id] = campo.value;
          anunciar("Propuesta puesta en la frase: sigue siendo " +
            "editable antes de guardar y no se guarda sola.");
          programarPreviaEditorAviso();
        }
      });
      /* En un aviso nuevo, la propuesta nace puesta en la frase
         y declarada como propuesta editable (muestra A); guardar
         explícito es aceptarla, nunca se guarda sola. */
      const campo = $(familia === "ausencia"
        ? "aviso-importancia" : "aviso-umbral");
      if (!editorAviso.editandoId && campo && !campo.value &&
          cifra !== null && cifra !== undefined) {
        campo.value = String(cifra).replace(".", ",");
        editorAviso.propuestaAplicada = true;
        editorAviso.propuestaValores[campo.id] = campo.value;
        programarPreviaEditorAviso();
      }
    } catch (error) {
      if (secuencia !== editorAviso.secuenciaPropuesta) return;
      zona.innerHTML = "<h3>Propuesta desde el histórico</h3><p>" +
        escapar(error.message || "No se ha podido proponer.") +
        "</p>";
    }
  }
  async function pedirPreviaEditorAviso() {
    const zona = $("aviso-previa");
    if (!zona) return;
    const familia = familiaEditorAviso();
    if ((familia === "umbral" || familia === "variacion") &&
        (numeroEditorAviso("aviso-umbral") === null ||
         Number.isNaN(numeroEditorAviso("aviso-umbral")))) {
      /* «abc» no viaja al servidor: NaN se volvía null y la
         previa enseñaba «se ha recibido None» (corrección 2 G4
         p.13). En llano aquí, y el error de campo al guardar. */
      zona.innerHTML = "<h3>Con los datos de hoy</h3><p>Escribe la " +
        "cifra a partir de la que quieres que avise, por ejemplo " +
        "100 o 100,50, y te digo si saltaría, sin guardar nada.</p>";
      return;
    }
    if (familia === "ausencia" &&
        !($("aviso-columna-entidad") || {}).value) {
      zona.innerHTML = "<h3>Con los datos de hoy</h3><p>Elige la " +
        "columna de la entidad y te digo si saltaría, sin " +
        "guardar nada.</p>";
      return;
    }
    const secuencia = ++editorAviso.secuencia;
    try {
      const previa = await apiJson(rutaAvisos("/vista-previa"),
        "POST", { regla: reglaDesdeEditorAviso(),
          regla_id: editorAviso.editandoId || null });
      if (secuencia !== editorAviso.secuencia) return;
      zona.innerHTML = "<h3>Con los datos de hoy</h3>" +
        (previa.frase
          ? '<p class="aviso-frase">' + escapar(previa.frase) + "</p>"
          : "") +
        "<p>" + escapar(previa.declaracion || "") + "</p>" +
        (previa.frescura && previa.frescura.declaracion
          ? "<p>" + escapar(previa.frescura.declaracion) + "</p>" : "") +
        "<p>" + escapar(previa.declaracion_sin_episodio || "") + "</p>";
    } catch (error) {
      if (secuencia !== editorAviso.secuencia) return;
      zona.innerHTML = "<h3>Con los datos de hoy</h3><p>" +
        escapar(error.message ||
          "No se ha podido mirar con los datos de hoy.") + "</p>";
    }
  }
  function programarPreviaEditorAviso() {
    clearTimeout(editorAviso.temporizador);
    editorAviso.temporizador = setTimeout(
      pedirPreviaEditorAviso, 350);
  }
  function cargarReglaEnEditorAviso(reglaId) {
    const payload = ((editorAviso.contexto || {})
      .reglas_de_esta_cifra || []).find((r) => r.id === reglaId);
    if (!payload) return;
    const regla = payload.regla;
    editorAviso.editandoId = reglaId;
    editorAviso.propuestaAplicada = false;
    editorAviso.propuestaValores = {};
    editorAviso.estadoEditando = regla.estado;
    editorAviso.confirmandoBorrarId = null;
    const familia = regla.condicion.tipo;
    document.querySelectorAll('input[name="aviso-familia"]')
      .forEach((radio) => { radio.checked = radio.value === familia; });
    pintarFamiliaEditorAviso();
    const ventana = $("aviso-ventana");
    if (ventana) ventana.value = regla.ventana.granularidad;
    if (familia === "umbral" || familia === "variacion") {
      $("aviso-comparador").value = regla.condicion.comparador;
      $("aviso-umbral").value =
        String(regla.condicion.umbral).replace(".", ",");
      $("aviso-persistencia").value = regla.condicion.persistencia || 1;
      if (familia === "variacion") {
        $("aviso-unidad").value = regla.condicion.unidad || "porcentaje";
      }
    } else if (familia === "fuente") {
      const fuentes = new Set(regla.condicion.fuentes || []);
      document.querySelectorAll('input[name="aviso-fuente"]')
        .forEach((caja) => { caja.checked = fuentes.has(caja.value); });
    } else if (familia === "ausencia") {
      const columna = $("aviso-columna-entidad");
      if (columna) columna.value = regla.condicion.columna_entidad;
      const concreta = regla.condicion.entidad_valor !== null &&
        regla.condicion.entidad_valor !== undefined;
      document.querySelectorAll('input[name="aviso-ausencia-modo"]')
        .forEach((radio) => {
          radio.checked = radio.value ===
            (concreta ? "concreta" : "importante");
        });
      const entidad = $("aviso-entidad-valor");
      if (entidad) {
        /* El valor personal nunca viaja al editor (G3-19): si es
           el marcador, se deja vacío y el servidor conserva el
           guardado al editar. */
        entidad.value = concreta &&
          regla.condicion.entidad_valor !== "(dato personal oculto)"
          ? String(regla.condicion.entidad_valor) : "";
        entidad.placeholder = concreta && !entidad.value
          ? "entidad guardada (dato personal oculto)" : "";
      }
      const importancia = $("aviso-importancia");
      if (importancia) {
        importancia.value = regla.condicion.umbral_importancia
          ? String(regla.condicion.umbral_importancia).replace(".", ",")
          : "";
      }
      const periodos = $("aviso-periodos");
      if (periodos) periodos.value = regla.condicion.periodos_ausencia;
    }
    document.querySelectorAll('input[name="aviso-urgencia"]')
      .forEach((radio) => {
        radio.checked = radio.value === regla.urgencia;
      });
    const sinSilencio = $("aviso-sin-silencio");
    if (sinSilencio) {
      /* G5-8: editor y centro leen el silencio del proyecto. */
      const silencio = "silencio_proyecto" in payload
        ? payload.silencio_proyecto : regla.silencio;
      sinSilencio.checked = !silencio;
      $("aviso-silencio-desde").disabled = !silencio;
      $("aviso-silencio-hasta").disabled = !silencio;
      if (silencio) {
        $("aviso-silencio-desde").value = silencio.desde;
        $("aviso-silencio-hasta").value = silencio.hasta;
      }
    }
    $("aviso-editor-guardar").textContent = "Guardar cambios";
    $("aviso-editor-titulo").textContent =
      "Editar aviso: " + (payload.frase || "");
    limpiarErroresEditorAviso();
    anunciar("Editando el aviso: " + (payload.frase || "") +
      " Guardar reevalúa al momento y declara el resultado.");
    pedirPropuestaEditorAviso();
    programarPreviaEditorAviso();
    $("aviso-editor-titulo").focus({ preventScroll: true });
  }
  async function cambiarEstadoReglaEditorAviso(reglaId) {
    const payload = ((editorAviso.contexto || {})
      .reglas_de_esta_cifra || []).find((r) => r.id === reglaId);
    if (!payload) return;
    const accion = payload.estado === "pausada" ? "reactivar" : "pausar";
    try {
      const respuesta = await apiJson(
        rutaAvisos("/reglas/" + encodeURIComponent(reglaId) + "/" +
          accion), "POST", {});
      await refrescarContextoEditorAviso();
      const texto = respuesta.declaracion ||
        (accion === "pausar" ? "Aviso pausado." : "Aviso reactivado.");
      const resultado = $("aviso-editor-resultado");
      resultado.textContent = texto;
      resultado.hidden = false;
      anunciar(texto);
    } catch (error) {
      errorEditorAviso(error.message ||
        "No se ha podido cambiar el estado del aviso.");
    }
  }
  async function borrarReglaEditorAviso(reglaId) {
    try {
      const respuesta = await api(
        rutaAvisos("/reglas/" + encodeURIComponent(reglaId) +
          "?confirmar=true"), { method: "DELETE" });
      editorAviso.confirmandoBorrarId = null;
      editorAviso.deshacerToken = respuesta.deshacer_token || null;
      editorAviso.deshacerProyectoId = estado.proyectoId;
      if (editorAviso.editandoId === reglaId) {
        editorAviso.editandoId = null;
        editorAviso.estadoEditando = null;
        $("aviso-editor-guardar").textContent = "Crear aviso";
      }
      await refrescarContextoEditorAviso();
      const resultado = $("aviso-editor-resultado");
      resultado.textContent = respuesta.declaracion || "Aviso borrado.";
      resultado.hidden = false;
      anunciar(resultado.textContent);
      /* Como en el centro (QA G4 P14): el foco trae el deshacer
         a la vista, no lo deja enfocado fuera de pantalla. */
      const deshacer = $("aviso-deshacer-borrado");
      if (deshacer) {
        deshacer.scrollIntoView({ block: "nearest" });
        deshacer.focus({ preventScroll: true });
      }
    } catch (error) {
      errorEditorAviso(error.message ||
        "No se ha podido borrar el aviso.");
    }
  }
  async function deshacerBorradoEditorAviso() {
    if (!editorAviso.deshacerToken ||
        editorAviso.deshacerProyectoId !== estado.proyectoId) return;
    try {
      const respuesta = await apiJson(rutaAvisos("/deshacer-borrado"),
        "POST", { datos: { token: editorAviso.deshacerToken } });
      editorAviso.deshacerToken = null;
      editorAviso.deshacerProyectoId = null;
      await refrescarContextoEditorAviso();
      const resultado = $("aviso-editor-resultado");
      resultado.textContent = respuesta.declaracion ||
        "Borrado deshecho.";
      resultado.hidden = false;
      anunciar(resultado.textContent);
    } catch (error) {
      errorEditorAviso(error.message ||
        "Ya no se puede deshacer ese borrado.");
    }
  }
  function notaEnPiezaAviso(texto) {
    /* El resultado también se dice en la pieza (plan G3), no solo
       en el flotante: nota visible en su tarjeta hasta el próximo
       repintado, y el centro B recoge el episodio (G4). */
    if (!editorAviso.pieza) return;
    const tarjeta = document.querySelector(
      '[data-pieza="' + CSS.escape(editorAviso.pieza.id) + '"]');
    if (!tarjeta) return;
    tarjeta.querySelectorAll(".aviso-creado-nota")
      .forEach((nota) => nota.remove());
    const nota = document.createElement("p");
    nota.className = "aviso-creado-nota";
    /* Sin role=status (corrección 4 F8 G4 p.14): el anuncio va
       una sola vez por la región viva #anuncio; la nota es el
       resultado visible en la pieza, no otro anuncio. */
    nota.textContent = texto;
    const cuerpo = tarjeta.querySelector(".pieza-cuerpo");
    (cuerpo || tarjeta).prepend(nota);
  }
  async function guardarEditorAviso() {
    if (!validarEditorAviso()) return;
    const regla = reglaDesdeEditorAviso();
    /* Duplicada avisada en el editor con ir a ella (G3-15): misma
       ventana y condición entre las reglas de esta cifra. El
       servidor sigue rechazando la gemela si algo se escapa. */
    const personales = new Set(
      (editorAviso.contexto || {}).columnas_personales || []);
    const clave = (r) => {
      const condicion = { ...r.condicion };
      if (condicion.tipo === "umbral") delete condicion.unidad;
      if (condicion.umbral !== undefined) {
        condicion.umbral = Number(condicion.umbral);
      }
      if (condicion.umbral_importancia) {
        condicion.umbral_importancia =
          Number(condicion.umbral_importancia);
      }
      if (condicion.fuentes) {
        condicion.fuentes = [...condicion.fuentes].sort();
      }
      /* La entidad personal viaja tapada en la lista y real en la
         frase nueva: sin normalizar, la duplicada personal no se
         detectaba en el editor y no salía «ir a ese aviso»
         (matriz G3-15). */
      if (condicion.entidad_valor !== null &&
          condicion.entidad_valor !== undefined &&
          (personales.has(condicion.columna_entidad) ||
           condicion.entidad_valor === "(dato personal oculto)")) {
        condicion.entidad_valor = "(dato personal oculto)";
      }
      return JSON.stringify({ ventana: r.ventana, condicion });
    };
    const duplicada = ((editorAviso.contexto || {})
      .reglas_de_esta_cifra || []).find((payload) =>
        payload.id !== editorAviso.editandoId &&
        clave(payload.regla) === clave(regla));
    if (duplicada) {
      const caja = $("aviso-editor-error");
      caja.innerHTML = "Ya existe un aviso igual: «" +
        escapar(duplicada.frase || "") + "» No se ha creado una " +
        "gemela. Cambia la cifra o " +
        '<button type="button" class="boton secundario" ' +
        'id="aviso-ir-duplicada">ir a ese aviso</button>';
      caja.hidden = false;
      anunciar("Ya existe un aviso igual; no se ha creado una gemela.");
      const ir = $("aviso-ir-duplicada");
      if (ir) {
        ir.addEventListener("click", () =>
          cargarReglaEnEditorAviso(duplicada.id));
        ir.focus({ preventScroll: true });
      }
      return;
    }
    const boton = $("aviso-editor-guardar");
    /* Corrección 10 F8 G4 p.2/3 (vecino): aria-disabled y no
       disabled; el foco visible se queda en el botón durante la
       espera, no cae a BODY hasta el finally. */
    if (boton.getAttribute("aria-disabled") === "true") return;
    boton.setAttribute("aria-disabled", "true");
    let avisoGuardado = false;
    try {
      /* Primer aviso en panel de arranque sin guardar (G3-11):
         se guarda primero el panel tal cual se ve —declarado en
         el editor— y el aviso nace ligado a su id real; si ese
         guardado falla, no se crea aviso y se dice. */
      if (PD.panel && editorAviso.origenPanelId === undefined &&
          (!PD.panel.guardado ||
          (PD.editando && PD.sucioSesion))) {
        const panelOk = await asegurarPanelGuardado();
        if (!panelOk) {
          errorEditorAviso("No se ha podido guardar primero este " +
            "panel, así que no se ha creado el aviso. Tu frase " +
            "sigue puesta: vuelve a pulsar «Crear aviso» cuando " +
            "el panel se pueda guardar.");
          return;
        }
      }
      const notaPanel = $("aviso-panel-sin-guardar");
      if (notaPanel) notaPanel.remove();
      const reglaGuardada = reglaDesdeEditorAviso();
      const respuesta = editorAviso.editandoId
        ? await apiJson(rutaAvisos("/reglas/" +
            encodeURIComponent(editorAviso.editandoId)), "PUT",
            { regla: reglaGuardada })
        : await apiJson(rutaAvisos("/reglas"), "POST",
            { regla: reglaGuardada });
      const texto = (respuesta.declaracion ||
        respuesta.cambio_declarado || "Aviso guardado.") +
        (respuesta.frase ? " «" + respuesta.frase + "»" : "") +
        " Queda en el centro de avisos de la barra, con su " +
        "cuenta al día.";
      const resultado = $("aviso-editor-resultado");
      resultado.textContent = texto;
      resultado.hidden = false;
      notaEnPiezaAviso(texto);
      editorAviso.editandoId = respuesta.id;
      editorAviso.estadoEditando = respuesta.estado;
      boton.textContent = "Guardar cambios";
      await refrescarContextoEditorAviso();
      refrescarChipAvisos(false);
      /* Anuncio una sola vez por la región viva (corrección 4
         F8 G4 p.14): el resultado visible ya no lleva
         role=status ni recibe el foco, y la nota en la pieza
         tampoco anuncia. El foco va visible a «Guardar
         cambios» en el pie del diálogo, con el resultado
         justo encima (p.2 conservado). */
      avisoGuardado = true;
      anunciar(texto);
    } catch (error) {
      errorEditorAviso(error.message ||
        "No se ha podido guardar el aviso; no se ha guardado nada.");
    } finally {
      boton.removeAttribute("aria-disabled");
      const dialogoAviso = $("dialogo-aviso-editor");
      if (avisoGuardado && dialogoAviso && dialogoAviso.open) {
        enfocarVisible(boton);
      } else if (dialogoAviso && dialogoAviso.open &&
          (!document.activeElement ||
           document.activeElement === document.body)) {
        /* Guarda anti-BODY dentro del diálogo (p.3): vuelve a
           «Guardar cambios». */
        enfocarVisible(boton);
      }
    }
  }
  function htmlNoAlertableAviso(pieza) {
    const alertables = piezas().filter(esAlertableAviso);
    return "<p>«" + escapar(pieza.titulo) + "» todavía no puede " +
      "vigilarse con un aviso: de momento avisan los indicadores " +
      "(una cifra de una salida). Gráficos, tablas, textos, " +
      "filtros y piezas manuales o del banco no avisan en esta " +
      "versión, y no se finge que sí.</p>" +
      (alertables.length
        ? "<p>Crea el aviso desde uno de estos indicadores:</p>" +
          '<div class="fila-botones">' + alertables.map((otra) =>
            '<button type="button" class="boton secundario" ' +
            'data-aviso-desde="' + escapar(otra.id) + '">' +
            escapar(otra.titulo) + "</button>").join("") + "</div>"
        : "<p>Este panel no tiene indicadores de una salida: " +
          "añade uno y crea el aviso desde él.</p>");
  }
  async function abrirEditorAviso(piezaId, boton) {
    const pieza = piezaPorId(piezaId);
    const dialogo = $("dialogo-aviso-editor");
    if (!pieza || !dialogo) return;
    cerrarMenus();
    const procedencia = $("dashboard-procedencia-flotante");
    if (procedencia) procedencia.hidden = true;
    flotanteProcedenciaModo = null;
    editorAviso.focoPrevio = boton || document.activeElement;
    editorAviso.desdeCentro = false;
    editorAviso.origenPanelId = undefined;
    editorAviso.origenPiezaId = undefined;
    editorAviso.pieza = pieza;
    editorAviso.editandoId = null;
    editorAviso.estadoEditando = null;
    editorAviso.deshacerToken = null;
    editorAviso.confirmandoBorrarId = null;
    editorAviso.propuestaAplicada = false;
    editorAviso.propuestaValores = {};
    const resultado = $("aviso-editor-resultado");
    resultado.hidden = true;
    resultado.textContent = "";
    limpiarErroresEditorAviso();
    const guardar = $("aviso-editor-guardar");
    if (!esAlertableAviso(pieza)) {
      editorAviso.receta = null;
      $("aviso-editor-titulo").textContent = "Avisarme cuando…";
      $("aviso-editor-cuerpo").innerHTML = htmlNoAlertableAviso(pieza);
      guardar.hidden = true;
      $("aviso-editor-cuerpo")
        .querySelectorAll("[data-aviso-desde]").forEach((nodo) =>
          nodo.addEventListener("click", () =>
            abrirEditorAviso(nodo.dataset.avisoDesde,
              editorAviso.focoPrevio)));
      if (!dialogo.open) dialogo.showModal();
      $("aviso-editor-titulo").focus({ preventScroll: true });
      anunciar("Esta pieza todavía no puede vigilarse con un aviso; " +
        "se declara qué cifras pueden avisar.");
      return;
    }
    guardar.hidden = false;
    guardar.textContent = "Crear aviso";
    const receta = { ...recetaPieza(pieza) };
    editorAviso.receta = receta;
    editorAviso.salidaId = receta.salida_id || definicion().salida_id;
    const congelado = recorteCongeladoDePieza(pieza);
    editorAviso.recorte = congelado.recorte;
    editorAviso.cruceNoRecorta = congelado.cruceNoRecorta;
    /* Título de cifra solo si es nombre de negocio corto puesto a
       mano; una pregunta no entra en la frase como sujeto. */
    editorAviso.tituloCifra = receta.titulo_manual &&
      pieza.titulo && !pieza.titulo.includes("?")
      ? pieza.titulo : null;
    editorAviso.contexto = null;
    $("aviso-editor-titulo").textContent = "Avisarme cuando…";
    $("aviso-editor-cuerpo").innerHTML = htmlEditorAviso();
    enlazarCamposEditorAviso();
    if (!dialogo.open) dialogo.showModal();
    $("aviso-editor-titulo").focus({ preventScroll: true });
    anunciar("Editor de aviso abierto para «" + pieza.titulo +
      "». Cancelar o Escape no guarda nada.");
    try {
      await refrescarContextoEditorAviso();
      /* Columnas de entidad y fuentes llegan con el contexto: se
         repinta el cuerpo conservando lo ya escrito si la persona
         fue más rápida que la red. */
      const escrito = {
        umbral: ($("aviso-umbral") || {}).value || "",
        familia: familiaEditorAviso(),
      };
      if (!editorAviso.editandoId) {
        $("aviso-editor-cuerpo").innerHTML = htmlEditorAviso();
        enlazarCamposEditorAviso();
        if (escrito.umbral) $("aviso-umbral").value = escrito.umbral;
        document.querySelectorAll('input[name="aviso-familia"]')
          .forEach((radio) => {
            radio.checked = radio.value === escrito.familia;
          });
        pintarFamiliaEditorAviso();
        /* Repintar el cuerpo borra la lista ya pintada: se vuelve
           a pintar desde el contexto recién leído. */
        pintarReglasEditorAviso();
      }
      pedirPropuestaEditorAviso();
      programarPreviaEditorAviso();
    } catch (error) {
      errorEditorAviso(error.message ||
        "No se ha podido preparar el editor de aviso.");
    }
  }
  function enlazarCamposEditorAviso() {
    document.querySelectorAll('input[name="aviso-familia"]')
      .forEach((radio) => radio.addEventListener("change", () => {
        /* La propuesta puesta en la frase es de su familia: al
           cambiar, no se arrastra con otro significado (243 €
           leídos como 243 %, matriz G3-21). Lo escrito a mano se
           conserva tal cual (G3-8). */
        const campo = $("aviso-umbral");
        if (campo && campo.value &&
            campo.value ===
              editorAviso.propuestaValores["aviso-umbral"] &&
            radio.value !== "umbral") {
          campo.value = "";
          delete editorAviso.propuestaValores["aviso-umbral"];
          anunciar("La cifra propuesta era para avisar si la " +
            "cantidad baja o sube de ella; para esta otra " +
            "condición pon tú la cifra.");
        }
        pintarFamiliaEditorAviso();
        pedirPropuestaEditorAviso();
        programarPreviaEditorAviso();
      }));
    for (const id of ["aviso-comparador", "aviso-ventana",
                      "aviso-unidad", "aviso-columna-entidad"]) {
      const campo = $(id);
      if (campo) campo.addEventListener("change", () => {
        /* Cambiar comparación, periodo o columna cambia la
           propuesta: la anterior puesta y no tocada se retira
           para que nazca la nueva; lo escrito a mano se queda. */
        if (id !== "aviso-unidad") {
          for (const campoId of ["aviso-umbral",
                                 "aviso-importancia"]) {
            const cifra = $(campoId);
            if (cifra && cifra.value &&
                cifra.value ===
                  editorAviso.propuestaValores[campoId]) {
              cifra.value = "";
              delete editorAviso.propuestaValores[campoId];
            }
          }
        }
        pedirPropuestaEditorAviso();
        programarPreviaEditorAviso();
      });
    }
    for (const id of ["aviso-umbral", "aviso-persistencia",
                      "aviso-importancia", "aviso-periodos",
                      "aviso-entidad-valor"]) {
      const campo = $(id);
      if (campo) campo.addEventListener("input", () => {
        /* Tocar la cifra la hace tuya: ya no es la propuesta
           arrastrada y cambiar de familia no la borra. */
        if ((id === "aviso-umbral" || id === "aviso-importancia") &&
            campo.value !== editorAviso.propuestaValores[id]) {
          delete editorAviso.propuestaValores[id];
        }
        programarPreviaEditorAviso();
      });
    }
    document.querySelectorAll('input[name="aviso-ausencia-modo"]')
      .forEach((radio) => radio.addEventListener("change",
        programarPreviaEditorAviso));
    const sinSilencio = $("aviso-sin-silencio");
    if (sinSilencio) sinSilencio.addEventListener("change", () => {
      $("aviso-silencio-desde").disabled = sinSilencio.checked;
      $("aviso-silencio-hasta").disabled = sinSilencio.checked;
    });
  }
  function enlazarEditorAviso() {
    const dialogo = $("dialogo-aviso-editor");
    if (!dialogo || dialogo.dataset.enlazado) return;
    dialogo.dataset.enlazado = "1";
    /* Corrección 5 F8 G4 p.2/3: el ciclo nativo del modal
       pasaba por BODY sin contorno cada vuelta. Misma trampa
       que el centro de avisos: Tab/Shift+Tab entre controles
       reales, envolviendo, foco siempre visible. Vive en el
       documento: si el foco ya está en BODY, el keydown no
       llega al diálogo; solo actúa con este diálogo abierto. */
    document.addEventListener("keydown",
      (evento) => tabularSinSaltoEn(dialogo, evento));
    $("aviso-editor-guardar").addEventListener("click",
      guardarEditorAviso);
    $("aviso-editor-cancelar").addEventListener("click", () => {
      dialogo.close();
    });
    dialogo.addEventListener("close", async () => {
      clearTimeout(editorAviso.temporizador);
      editorAviso.secuencia += 1;
      editorAviso.secuenciaPropuesta += 1;
      anunciar("Editor de aviso cerrado; cancelar no guarda nada " +
        "de lo no guardado.");
      if (editorAviso.desdeCentro) {
        editorAviso.desdeCentro = false;
        try { await refrescarCentroAvisos(); } catch (e) { /* declarado */ }
        const centro = $("dialogo-centro-avisos");
        if (centro && centro.open) {
          $("centro-avisos-titulo").focus({ preventScroll: true });
          return;
        }
      }
      devolverFocoSinCaerEnBody(editorAviso.focoPrevio,
        editorAviso.pieza
          ? '[data-aviso-pieza="' +
            CSS.escape(editorAviso.pieza.id) + '"]' : null);
    });
  }


  /* ---------- F6 G4 · Centro de avisos B + chip ----------
     Visual B elegida por Angel: chip en la barra con la cuenta
     verdadera («1 aviso: ticket medio»), centro con tarjetas
     semáforo (qué ha pasado, cuánto vale, umbral, desde cuándo y
     frescura), «Ver en el panel» reaplicando el recorte fijo
     declarado con deshacer, visto/posponer/ajustar desde el
     propio aviso (D7) y «Avisos que vigilas». G5 añade la
     tarjeta de resumen diario de lo menor y el silencio del
     proyecto (D8 A: ordena el chip, nunca esconde el centro).
     El cliente solo presenta: cuenta, resumen, tarjetas y
     estados salen del servidor (mismos episodios de G2); aquí
     no se calcula ningún aviso. G6 añade histórico y registro
     con retención de 13 meses en el propio centro. Sin correo
     y sin tocar Programar. La alerta generada de salud y el
     chip de fuente tarde conviven sin contarse dos veces. */
  const centroAvisos = {
    datos: null, focoPrevio: null, secuencia: 0,
    cuentaAnunciada: null, proyectoId: null,
    confirmandoBorrarId: null, deshacerToken: null,
    deshacerProyectoId: null,
    vistaAnterior: null, temporizadorChip: null,
    historicoFiltro: "todos", historicoDatos: null,
  };
  function pintarChipAvisos(chip) {
    const boton = $("dashboard-avisos-chip");
    if (!boton || !chip) return;
    boton.textContent = chip.texto;
    boton.className = "boton secundario chip-avisos nivel-" +
      (chip.nivel || "verde");
    boton.setAttribute("aria-label", chip.texto +
      ". Abrir el centro de avisos");
  }
  async function refrescarChipAvisos(anunciarSiSube) {
    /* Al entrar y tras cada acción: la cuenta sale del servidor,
       sin robar el foco ni tapar nada si llega un aviso nuevo
       con el panel abierto (G4-13): solo cambia el chip y se
       anuncia. */
    if (!estado.proyectoId) return;
    const proyectoId = estado.proyectoId;
    const secuencia = ++centroAvisos.secuencia;
    try {
      const datos = await api(rutaAvisos("/centro"));
      if (secuencia !== centroAvisos.secuencia ||
          estado.proyectoId !== proyectoId) return;
      centroAvisos.datos = datos;
      centroAvisos.proyectoId = proyectoId;
      pintarChipAvisos(datos.chip);
      /* G5-1/7: lo menor suelto no se anuncia uno a uno; se
         anuncia lo urgente, lo empeorado y el resumen agrupado
         una sola vez (también al terminar el silencio). */
      const cuenta = datos.chip.cuenta_anunciable !== undefined
        ? datos.chip.cuenta_anunciable : datos.chip.cuenta;
      if (anunciarSiSube && centroAvisos.cuentaAnunciada !== null &&
          cuenta > centroAvisos.cuentaAnunciada &&
          datos.chip.anuncio_texto) {
        anunciar(datos.chip.anuncio_texto +
          ". Está en el centro de avisos, en la barra del panel.");
      }
      centroAvisos.cuentaAnunciada = cuenta;
    } catch (error) { /* el chip conserva su última verdad */ }
  }
  function arrancarSondeoChipAvisos() {
    /* Aviso nuevo con el panel abierto (G4-13): el chip se
       actualiza solo cada pocos segundos y se anuncia si la
       cuenta sube, sin mover el foco ni tapar controles. Solo
       repinta el texto del chip; con el centro abierto no se
       toca lo que se está mirando, y con la pestaña oculta no
       se pide nada. La cuenta sigue saliendo del servidor. */
    if (centroAvisos.temporizadorChip) return;
    centroAvisos.temporizadorChip = setInterval(() => {
      if (!estado.proyectoId || document.hidden) return;
      const dialogo = $("dialogo-centro-avisos");
      if (dialogo && dialogo.open) return;
      if (!$("dashboard-avisos-chip")) return;
      refrescarChipAvisos(true);
    }, 5000);
    document.addEventListener("visibilitychange", () => {
      if (!document.hidden && estado.proyectoId) {
        refrescarChipAvisos(true);
      }
    });
    window.addEventListener("focus", () => {
      if (estado.proyectoId) refrescarChipAvisos(true);
    });
  }
  function htmlTarjetaCentro(tarjeta) {
    const esFuente = tarjeta.tipo === "fuente";
    const cifra = tarjeta.cifra_texto
      ? "<p><strong>" + (tarjeta.no_evaluable
          ? "Última cifra conocida " : "Ahora vale ") +
        escapar(tarjeta.cifra_texto) +
        "</strong>" +
        (tarjeta.umbral_texto
          ? " (avisa al pasar de " + escapar(tarjeta.umbral_texto) + ")"
          : "") +
        (tarjeta.periodo
          ? " en " + escapar(tarjeta.periodo) : "") + ".</p>"
      : "";
    const desde = tarjeta.desde_cuando
      ? "<p>Desde cuándo: " + escapar(tarjeta.desde_cuando) +
        " (abierto el " + escapar(tarjeta.abierta_texto || "") + ").</p>"
      : "<p>Abierto el " + escapar(tarjeta.abierta_texto || "") + ".</p>";
    const acciones = [];
    if (esFuente) {
      acciones.push('<button type="button" class="boton secundario" ' +
        'data-centro-fuentes="' + escapar(tarjeta.id) +
        '">Ver fuentes</button>');
    } else if (tarjeta.ver_en_panel) {
      acciones.push('<button type="button" class="boton secundario" ' +
        'data-centro-ver="' + escapar(tarjeta.id) +
        '">Ver en el panel</button>');
    }
    if (tarjeta.no_evaluable) {
      /* No cuenta ni se presenta como aviso de hoy (G4-12/20):
         sin visto/posponer que fingir; ajustar sigue en su fila
         de «Avisos que vigilas» si la regla se puede editar. */
    } else if (tarjeta.estado_presentacion === "visto" ||
        tarjeta.estado_presentacion === "pospuesto") {
      acciones.push('<button type="button" class="boton secundario" ' +
        'data-centro-deshacer="' + escapar(tarjeta.id) +
        '">Deshacer</button>');
    } else {
      acciones.push('<button type="button" class="boton secundario" ' +
        'data-centro-visto="' + escapar(tarjeta.id) +
        '">Visto</button>');
      acciones.push('<button type="button" class="boton secundario" ' +
        'data-centro-posponer="manana" data-centro-episodio="' +
        escapar(tarjeta.id) + '">Posponer hasta mañana</button>');
      acciones.push('<button type="button" class="boton secundario" ' +
        'data-centro-posponer="semana" data-centro-episodio="' +
        escapar(tarjeta.id) + '">Posponer una semana</button>');
    }
    if (!tarjeta.regla_corrupta) {
      acciones.push('<button type="button" class="boton secundario" ' +
        'data-centro-ajustar="' + escapar(tarjeta.regla_id) +
        '">Ajustar aviso</button>');
    }
    return '<article class="centro-aviso-tarjeta nivel-' +
      escapar(tarjeta.nivel) + '" data-centro-tarjeta="' +
      escapar(tarjeta.id) + '">' +
      '<div class="centro-aviso-cabecera">' +
      '<span class="centro-aviso-nivel">' +
      escapar(tarjeta.nivel_texto) + ":</span> <strong>" +
      escapar(tarjeta.titulo_corto) + "</strong></div>" +
      "<p>" + escapar(tarjeta.declaracion || "") + "</p>" +
      cifra + desde +
      (tarjeta.frase
        ? '<p class="suave">«' + escapar(tarjeta.frase) + "»</p>" : "") +
      "<p>Frescura: " + escapar(tarjeta.frescura_texto || "") +
      " Última comprobación: " +
      escapar(tarjeta.ultima_comprobacion_texto || "") + ".</p>" +
      "<p><strong>" + escapar(tarjeta.presentacion_texto || "") +
      "</strong></p>" +
      '<div class="fila-botones">' + acciones.join("") + "</div>" +
      "</article>";
  }
  function htmlVigilasCentro(regla) {
    if (regla.corrupta) {
      const confirmando =
        centroAvisos.confirmandoBorrarId === regla.id;
      return "<li><p><strong>" + escapar(regla.estado_texto || "") +
        "</strong>" +
        (regla.ultima_comprobacion_texto
          ? " Última comprobación: " +
            escapar(regla.ultima_comprobacion_texto) + "."
          : " Todavía sin comprobación registrada.") +
        '</p><div class="fila-botones">' +
        (confirmando
          ? "<span>¿Borrar este aviso? Se borra con sus " +
            "episodios; su historia quedará en el histórico " +
            "declarada como de regla borrada. Podrás " +
            "deshacerlo justo después y " +
            "volverá tal cual estaba. Las demás reglas no se " +
            "tocan.</span>" +
            '<button type="button" class="boton peligro" ' +
            'data-centro-borrar-confirmar="' + escapar(regla.id) +
            '">Confirmar borrado</button>' +
            '<button type="button" class="boton secundario" ' +
            'data-centro-borrar-cancelar>Cancelar</button>'
          : '<button type="button" class="boton secundario" ' +
            'data-centro-borrar="' + escapar(regla.id) +
            '">Borrar</button>') + "</div></li>";
    }
    const confirmando = centroAvisos.confirmandoBorrarId === regla.id;
    const comprobacion = regla.ultima_comprobacion;
    return "<li><p>«" + escapar(regla.frase || "") + "»</p>" +
      "<p><strong>" + escapar(regla.estado_texto || "") + "</strong>" +
      (comprobacion && comprobacion.comprobada_en
        ? " Última comprobación: " +
          escapar(momentoMadridLlano(
            Date.parse(comprobacion.comprobada_en))) + "."
        : "") + "</p>" +
      '<div class="fila-botones">' +
      '<button type="button" class="boton secundario" ' +
      'data-centro-editar="' + escapar(regla.id) + '">Editar</button>' +
      '<button type="button" class="boton secundario" ' +
      'data-centro-estado="' + escapar(regla.id) + '">' +
      (regla.estado === "pausada" ? "Reactivar" : "Pausar") +
      "</button>" +
      (confirmando
        ? '<span>¿Borrar este aviso? Se borra con sus ' +
          'episodios (visto o pospuesto y «desde cuándo» ' +
          'incluidos); su historia quedará en el histórico ' +
          'declarada como de regla borrada. Podrás ' +
          'deshacerlo justo después y ' +
          'volverá tal cual estaba. Las demás reglas no se ' +
          'tocan.</span>' +
          '<button type="button" class="boton peligro" ' +
          'data-centro-borrar-confirmar="' + escapar(regla.id) +
          '">Confirmar borrado</button>' +
          '<button type="button" class="boton secundario" ' +
          'data-centro-borrar-cancelar>Cancelar</button>'
        : '<button type="button" class="boton secundario" ' +
          'data-centro-borrar="' + escapar(regla.id) +
          '">Borrar</button>') +
      "</div></li>";
  }
  function htmlResumenCentro(resumen) {
    /* Tarjeta de resumen B (G5-3/4/5/15/17): vive en el centro,
       no flota ni roba el foco; el lector oye día, cuentas y si
       hay algo urgente en su etiqueta. */
    if (!resumen) return "";
    const lista = (items) => "<ul>" + items.map((item) =>
      "<li><strong>" + escapar(item.titulo_corto || "un aviso") +
      "</strong>" +
      (item.desde_cuando
        ? " · desde " + escapar(item.desde_cuando) : "") +
      (item.resuelta_texto
        ? " · resuelto el " + escapar(item.resuelta_texto) : "") +
      (item.bloqueo_texto
        ? "<br>" + escapar(item.bloqueo_texto) : "") +
      "</li>").join("") + "</ul>";
    let html = '<article class="centro-aviso-tarjeta ' +
      'centro-resumen nivel-' + escapar(resumen.nivel || "verde") +
      '" data-centro-resumen="' + escapar(resumen.id) +
      '" aria-label="' + escapar(resumen.lectura_lector || "") +
      '"><div class="centro-aviso-cabecera">' +
      '<span class="centro-aviso-nivel">' +
      escapar(resumen.nada_urgente ? "Nada urgente:"
        : (resumen.urgentes_sin_comprobar &&
           !resumen.hay_urgente_abierto)
          ? "Urgente sin comprobar:" : "Resumen:") +
      "</span> <strong>" + escapar(resumen.titulo) +
      "</strong></div><p>" + escapar(resumen.declaracion || "") +
      "</p>";
    if (resumen.menores.length) {
      html += "<h4>Avisos menores nuevos</h4>" +
        lista(resumen.menores);
    }
    if (resumen.menores_pendientes.length) {
      html += "<h4>Menores pendientes del resumen anterior</h4>" +
        lista(resumen.menores_pendientes);
    }
    if (resumen.fuente_tarde.length) {
      html += "<h4>Fuentes tarde conocidas</h4>" +
        lista(resumen.fuente_tarde);
    }
    if (resumen.resueltos.length) {
      html += "<h4>Resueltos</h4>" + lista(resumen.resueltos);
    }
    if (resumen.no_evaluables.length) {
      html += "<h4>No se ha podido comprobar</h4><ul>" +
        resumen.no_evaluables.map((fila) => "<li>" +
          escapar(fila.frase || "un aviso") + " — " +
          escapar(fila.motivo || "") +
          (fila.ultima_comprobacion_texto
            ? " Última comprobación: " +
              escapar(fila.ultima_comprobacion_texto) + "." : "") +
          "</li>").join("") + "</ul>";
    }
    if (resumen.urgentes.length) {
      html += "<h4>Urgentes, declarados aparte</h4>" +
        lista(resumen.urgentes);
    }
    html += resumen.visto
      ? "<p><strong>Resumen visto el " +
        escapar(resumen.visto_texto || "") +
        ": no vuelve al aviso de la barra por comprobar lo " +
        "mismo.</strong></p>"
      : '<div class="fila-botones"><button type="button" ' +
        'class="boton secundario" data-centro-resumen-visto="' +
        escapar(resumen.id) +
        '">Marcar resumen como visto</button></div>';
    return html + "</article>";
  }
  function htmlSilencioCentro(datos) {
    /* Silencio del proyecto editable desde el centro con la
       misma verdad que el editor (G5-6/8/18). */
    const silencio = datos.silencio;
    return "<h3>Silencio y resumen</h3><p>" +
      escapar(datos.silencio_declarado || "") + "</p>" +
      (datos.silencio_aviso
        ? '<p class="aviso-campo-error">' +
          escapar(datos.silencio_aviso) + "</p>" : "") +
      '<div class="aviso-fila"><label><input type="checkbox" ' +
      'id="centro-sin-silencio"' + (silencio ? "" : " checked") +
      "> Sin silencio</label>" +
      '<label>Silencio de <input type="time" ' +
      'id="centro-silencio-desde" value="' +
      escapar((silencio || {}).desde || "22:00") + '"' +
      (silencio ? "" : " disabled") + "></label>" +
      '<label>a <input type="time" id="centro-silencio-hasta" ' +
      'value="' + escapar((silencio || {}).hasta || "08:00") +
      '"' + (silencio ? "" : " disabled") + "></label>" +
      '<button type="button" class="boton secundario" ' +
      'id="centro-guardar-silencio">Guardar silencio</button></div>' +
      '<p class="aviso-campo-error" id="centro-silencio-error"></p>';
  }
  function htmlHistoricoCentro() {
    /* Histórico y registro (G6-4/17): filtros llanos con nombre,
       lista recorrible con teclado y lector que oye episodio,
       fechas y estado. El cliente solo presenta lo que el
       servidor declara; al listar se purga lo caducado. */
    const datos = centroAvisos.datos || {};
    const resumen = datos.historico || {};
    const cuentas = resumen.cuentas || {};
    const filtros = [
      ["todos", "Todos"], ["abiertos", "Abiertos"],
      ["resueltos", "Resueltos"], ["fuente", "De fuente"],
    ];
    let html = '<section class="centro-historico" ' +
      'aria-labelledby="centro-historico-titulo">' +
      '<h3 id="centro-historico-titulo">Histórico y registro</h3>' +
      "<p>Qué avisó, cuándo, con qué cifra y umbral, cuándo se " +
      "vio, se pospuso, se ajustó y cuándo se resolvió. " +
      escapar(resumen.retencion_declaracion || "") + "</p>" +
      '<div class="fila-botones" role="group" ' +
      'aria-label="Filtrar el histórico de avisos">' +
      filtros.map(([clave, texto]) =>
        '<button type="button" class="boton secundario" ' +
        'data-centro-historico-filtro="' + clave + '" ' +
        'aria-pressed="' +
        (centroAvisos.historicoFiltro === clave
          ? "true" : "false") + '">' + texto +
        (clave === "abiertos" && cuentas.abiertos !== undefined
          ? " (" + cuentas.abiertos + ")" : "") +
        (clave === "resueltos" && cuentas.resueltos !== undefined
          ? " (" + cuentas.resueltos + ")" : "") +
        (clave === "fuente" && cuentas.fuente !== undefined
          ? " (" + cuentas.fuente + ")" : "") +
        "</button>").join("") + "</div>" +
      '<div data-centro-historico-cuerpo>' +
      (centroAvisos.historicoDatos
        ? htmlHistoricoDatos(centroAvisos.historicoDatos)
        : "<p>Cargando el histórico…</p>") +
      "</div></section>";
    return html;
  }
  function htmlHistoricoDatos(historico) {
    let html = "<p>" + escapar(historico.declaracion || "") +
      "</p><p>" + escapar(historico.orden_declarado || "") +
      "</p><p>" +
      escapar((historico.retencion || {}).declaracion || "") +
      " " + escapar(((historico.retencion || {}).purga || {})
        .declaracion || "") + "</p><p>" +
      escapar((historico.limite || {}).declaracion || "") +
      " " + escapar((historico.limite || {})
        .reglas_declaracion || "") + "</p>";
    if (historico.vacio && historico.vacio.es_vacio) {
      html += '<div class="centro-aviso-vacia"><p>' +
        escapar(historico.vacio.declaracion || "") + "</p></div>";
    } else if (!historico.episodios.length) {
      html += "<p>" +
        escapar((historico.vacio || {}).declaracion ||
          "Sin episodios en este filtro.") + "</p>";
    } else {
      html += '<ul class="centro-historico-lista">' +
        historico.episodios.map((episodio) =>
          '<li class="centro-historico-episodio" tabindex="0" ' +
          'aria-label="' + escapar(episodio.lectura_lector || "") +
          '"><p><strong>' + escapar(episodio.estado_texto) +
          ":</strong> «" +
          escapar(episodio.frase_entonces || "un aviso vigilado") +
          "»</p><p>" +
          (episodio.cifra_texto
            ? "Valía " + escapar(episodio.cifra_texto) +
              (episodio.umbral_texto
                ? " (avisaba al pasar de " +
                  escapar(episodio.umbral_texto) + ")" : "") +
              (episodio.periodo
                ? " en " + escapar(episodio.periodo) : "") + ". "
            : "") +
          (episodio.recorte_texto
            ? "Recorte: " + escapar(episodio.recorte_texto) + ". "
            : "") +
          "Abierto el " + escapar(episodio.abierta_texto || "") +
          (episodio.desde_cuando
            ? ", desde " + escapar(episodio.desde_cuando) : "") +
          (episodio.resuelta_texto
            ? ". Resuelto el " + escapar(episodio.resuelta_texto)
            : episodio.ultima_comprobacion_texto
              ? ". Última comprobación: " +
                escapar(episodio.ultima_comprobacion_texto)
              : "") + ".</p>" +
          (episodio.visto_texto
            ? "<p>Visto el " + escapar(episodio.visto_texto) +
              ".</p>" : "") +
          (episodio.pospuesto_texto
            ? "<p>Pospuesto hasta el " +
              escapar(episodio.pospuesto_texto) + ".</p>" : "") +
          (episodio.antiguedad_texto
            ? "<p>" + escapar(episodio.antiguedad_texto) +
              "</p>" : "") +
          "<p>" + escapar(episodio.conserva_hasta_texto || "") +
          "</p></li>").join("") + "</ul>";
    }
    if (historico.resumenes && historico.resumenes.length) {
      html += "<h4>Resúmenes diarios guardados</h4>" +
        '<ul class="centro-historico-lista">' +
        historico.resumenes.map((resumen) =>
          '<li tabindex="0" aria-label="' +
          escapar(resumen.lectura_lector || "") +
          '"><p><strong>' + escapar(resumen.titulo) +
          "</strong> · compuesto el " +
          escapar(resumen.compuesto_texto || "") + "</p><p>" +
          escapar(resumen.declaracion || "") + "</p>" +
          (resumen.visto_texto
            ? "<p>Visto el " + escapar(resumen.visto_texto) +
              ".</p>" : "") + "</li>").join("") + "</ul>";
    }
    if (historico.eventos && historico.eventos.length) {
      html += "<h4>Registro de hechos</h4>" +
        '<ul class="centro-historico-lista">' +
        historico.eventos.map((evento) =>
          '<li tabindex="0" aria-label="' +
          escapar(evento.lectura_lector || "") + '"><p>' +
          escapar(evento.fecha_texto || "") + " · " +
          escapar(evento.quien || "") +
          (evento.regla_borrada
            ? " · de regla borrada" : "") + "</p><p>" +
          escapar(evento.texto || "") + "</p></li>").join("") +
        "</ul>";
    }
    return html;
  }
  async function cargarHistoricoCentro() {
    const zona = document.querySelector(
      "[data-centro-historico-cuerpo]");
    if (!zona || !estado.proyectoId) return;
    const proyectoId = estado.proyectoId;
    const filtro = centroAvisos.historicoFiltro || "todos";
    try {
      const datos = await api(rutaAvisos(
        "/historico?filtro=" + encodeURIComponent(filtro)));
      if (estado.proyectoId !== proyectoId ||
          centroAvisos.historicoFiltro !== filtro) return;
      centroAvisos.historicoDatos = datos;
      const zonaViva = document.querySelector(
        "[data-centro-historico-cuerpo]");
      if (zonaViva) zonaViva.innerHTML = htmlHistoricoDatos(datos);
    } catch (error) {
      const zonaViva = document.querySelector(
        "[data-centro-historico-cuerpo]");
      if (zonaViva) {
        zonaViva.innerHTML = "<p>" + escapar(error.message ||
          "No se ha podido cargar el histórico: el resto del " +
          "centro sigue vivo.") + "</p>";
      }
    }
  }
  function pintarCentroAvisos() {
    const cuerpo = $("centro-avisos-cuerpo");
    const datos = centroAvisos.datos;
    if (!cuerpo || !datos) return;
    const alertables = piezas().filter(esAlertableAviso);
    let html = "<p>Un aviso por problema, no por cada " +
      "comprobación. Lo menor va agrupado en el resumen diario, " +
      "sin gotear al aviso de la barra; lo urgente se ve al " +
      "momento, también en hora de silencio.</p>" +
      "<p>" + escapar(datos.declaracion || "") + "</p>" +
      htmlResumenCentro(datos.resumen);
    if (datos.tarjetas.length) {
      html += datos.tarjetas.map(htmlTarjetaCentro).join("");
    } else {
      html += '<div class="centro-aviso-vacia"><p>' +
        escapar(datos.vacio.declaracion || "") + "</p></div>";
    }
    for (const fila of datos.no_evaluables || []) {
      html += '<article class="centro-aviso-tarjeta nivel-ambar">' +
        '<div class="centro-aviso-cabecera">' +
        '<span class="centro-aviso-nivel">No se ha podido ' +
        "comprobar:</span> <strong>" +
        escapar(fila.frase || "un aviso") + "</strong></div>" +
        "<p>" + escapar(fila.motivo || "") + "</p>" +
        "<p>" + escapar(fila.declaracion || "") +
        (fila.ultima_comprobacion_texto
          ? " Última comprobación: " +
            escapar(fila.ultima_comprobacion_texto) + "."
          : "") + "</p>" +
        '<div class="fila-botones">' +
        '<button type="button" class="boton secundario" ' +
        'data-centro-editar="' + escapar(fila.regla_id) +
        '">Editar aviso</button></div></article>';
    }
    if (datos.avisos_que_vigilas.length) {
      html += htmlSilencioCentro(datos);
    }
    html += "<h3>Avisos que vigilas</h3>";
    /* «Deshacer borrado» vive en el pie, junto a la caja de
       resultado que lo promete (QA G4 P14): en el cuerpo quedaba
       fuera de vista tras las tarjetas al borrar desde abajo.
       Solo se enseña con token de este proyecto: en otro no se
       ofrece deshacer un borrado ajeno. */
    const botonDeshacerBorrado = $("centro-deshacer-borrado");
    if (botonDeshacerBorrado) {
      botonDeshacerBorrado.hidden = !(
        centroAvisos.deshacerToken &&
        centroAvisos.deshacerProyectoId === estado.proyectoId);
    }
    if (datos.avisos_que_vigilas.length) {
      html += '<ul class="aviso-reglas">' +
        datos.avisos_que_vigilas.map(htmlVigilasCentro).join("") +
        "</ul>";
    } else {
      html += "<p>Todavía no vigilas ninguna cifra en este " +
        "proyecto.</p>";
    }
    html += htmlHistoricoCentro();
    html += "<h3>Nuevo aviso</h3>";
    if (alertables.length) {
      html += '<p><button type="button" class="boton" ' +
        'id="centro-nuevo-aviso">+ Nuevo aviso desde un indicador</button></p>' +
        '<div id="centro-elegir-indicador" hidden>' +
        "<p>Elige la cifra que quieres vigilar:</p>" +
        '<div class="fila-botones">' + alertables.map((pieza) =>
          '<button type="button" class="boton secundario" ' +
          'data-centro-desde="' + escapar(pieza.id) + '">' +
          escapar(pieza.titulo) + "</button>").join("") +
        "</div></div>";
    } else {
      /* Sin cifras alertables se declara qué falta (QA G4 P10):
         un panel en blanco o solo con gráfico, tabla o salud no
         tiene indicador que vigilar; no se finge un botón. */
      html += "<p>Este panel no tiene ninguna cifra que pueda " +
        "avisar todavía: falta un indicador (una cifra de una " +
        "salida, como una media o un total). Añade uno al panel " +
        "desde «Editar panel» o componiendo en «Calcular», y crea " +
        "el aviso desde él con «Avisarme cuando…». Gráficos, " +
        "tablas y la pieza de salud no avisan en esta versión, y " +
        "no se finge un aviso sin cifra.</p>";
    }
    cuerpo.innerHTML = html;
    enlazarAccionesCentro();
    cargarHistoricoCentro();
  }
  function resultadoCentro(texto) {
    const caja = $("centro-avisos-resultado");
    if (caja) {
      caja.textContent = texto || "";
      caja.hidden = !texto;
    }
    if (texto) anunciar(texto);
  }
  function errorCentro(texto) {
    const caja = $("centro-avisos-error");
    if (caja) {
      caja.textContent = texto || "";
      caja.hidden = !texto;
    }
    if (texto) anunciar(texto);
  }
  async function refrescarCentroAvisos() {
    const datos = await api(rutaAvisos("/centro"));
    centroAvisos.datos = datos;
    centroAvisos.cuentaAnunciada =
      datos.chip.cuenta_anunciable !== undefined
        ? datos.chip.cuenta_anunciable : datos.chip.cuenta;
    pintarChipAvisos(datos.chip);
    pintarCentroAvisos();
    return datos;
  }
  async function accionEpisodioCentro(ruta, cuerpoDatos) {
    errorCentro("");
    try {
      const respuesta = await apiJson(ruta, "POST", cuerpoDatos || {});
      await refrescarCentroAvisos();
      resultadoCentro(respuesta.declaracion || "Hecho.");
      return respuesta;
    } catch (error) {
      errorCentro(error.message ||
        "No se ha podido hacer: el aviso sigue como estaba.");
      return null;
    }
  }
  async function abrirCentroAvisos(boton) {
    const dialogo = $("dialogo-centro-avisos");
    if (!dialogo || !estado.proyectoId) return;
    cerrarMenus();
    centroAvisos.focoPrevio = boton || $("dashboard-avisos-chip");
    centroAvisos.confirmandoBorrarId = null;
    errorCentro("");
    resultadoCentro("");
    $("centro-avisos-cuerpo").innerHTML =
      "<p>Comprobando tus avisos con los datos guardados…</p>";
    if (!dialogo.open) dialogo.showModal();
    $("centro-avisos-titulo").focus({ preventScroll: true });
    try {
      /* Momento perezoso D3 declarado: al abrir el centro se
         comprueba con el resultado guardado, sin ejecutar ni
         recargar nada y sin fechar atrás. */
      await apiJson(rutaAvisos("/evaluar"), "POST", {});
      const datos = await refrescarCentroAvisos();
      anunciar("Centro de avisos: " + datos.chip.texto + ". " +
        datos.tarjetas.length +
        (datos.tarjetas.length === 1
          ? " aviso abierto. " : " avisos abiertos. ") +
        (datos.resumen ? datos.resumen.lectura_lector : ""));
    } catch (error) {
      errorCentro(error.message ||
        "No se ha podido abrir el centro de avisos.");
      try { await refrescarCentroAvisos(); } catch (e) { /* declarado */ }
    }
  }
  async function abrirEditorDesdeReglaCentro(reglaId, boton) {
    /* Ajustar/editar reutiliza el editor A con la frase actual
       (G4-6/9): el recorte fijo de la regla manda, no el que se
       esté mirando ahora en el panel, y el origen guardado no se
       reescribe por ajustar desde el centro. */
    const payload = ((centroAvisos.datos || {}).avisos_que_vigilas || [])
      .find((r) => r.id === reglaId);
    if (!payload || payload.corrupta) return;
    const regla = payload.regla;
    const dialogo = $("dialogo-aviso-editor");
    if (!dialogo) return;
    editorAviso.focoPrevio = boton || document.activeElement;
    editorAviso.desdeCentro = true;
    editorAviso.origenPanelId = regla.panel_id || null;
    editorAviso.origenPiezaId = regla.pieza_id || null;
    const piezaViva = regla.pieza_id
      ? piezaPorId(regla.pieza_id) : null;
    editorAviso.pieza = piezaViva || {
      id: regla.pieza_id || ("aviso-" + reglaId),
      titulo: regla.titulo_cifra || "la cifra vigilada",
    };
    editorAviso.receta = regla.receta ? { ...regla.receta } : null;
    editorAviso.salidaId = regla.salida_id;
    editorAviso.recorte = JSON.parse(JSON.stringify(
      regla.recorte || { filtros: [] }));
    editorAviso.cruceNoRecorta = false;
    editorAviso.tituloCifra = regla.titulo_cifra || null;
    editorAviso.editandoId = null;
    editorAviso.estadoEditando = null;
    editorAviso.deshacerToken = null;
    editorAviso.confirmandoBorrarId = null;
    editorAviso.propuestaAplicada = false;
    editorAviso.propuestaValores = {};
    const resultado = $("aviso-editor-resultado");
    resultado.hidden = true;
    resultado.textContent = "";
    limpiarErroresEditorAviso();
    const guardar = $("aviso-editor-guardar");
    guardar.hidden = false;
    guardar.textContent = "Guardar cambios";
    $("aviso-editor-titulo").textContent = "Ajustar aviso";
    editorAviso.contexto = null;
    $("aviso-editor-cuerpo").innerHTML = htmlEditorAviso();
    enlazarCamposEditorAviso();
    if (!dialogo.open) dialogo.showModal();
    $("aviso-editor-titulo").focus({ preventScroll: true });
    try {
      await refrescarContextoEditorAviso();
      if (!editorAviso.contexto.reglas_de_esta_cifra
          .some((r) => r.id === reglaId)) {
        editorAviso.contexto.reglas_de_esta_cifra = [
          payload, ...editorAviso.contexto.reglas_de_esta_cifra];
      }
      $("aviso-editor-cuerpo").innerHTML = htmlEditorAviso();
      enlazarCamposEditorAviso();
      pintarReglasEditorAviso();
      cargarReglaEnEditorAviso(reglaId);
    } catch (error) {
      errorEditorAviso(error.message ||
        "No se ha podido preparar el editor de este aviso.");
    }
  }
  function aplicarRecorteAvisoEnPanel(datos) {
    /* Reaplica el recorte fijo sobre la interacción F3 del panel
       de origen (o el actual si ya no está), declarado y sin
       guardar: deshacer devuelve la vista anterior tal cual. */
    const paneles = (estado.dashboard && estado.dashboard.paneles) || [];
    let panelDestino = datos.panel_id
      ? paneles.find((p) => p.id === datos.panel_id) : null;
    const declaraciones = [];
    if (datos.panel_id && !panelDestino) {
      declaraciones.push("El panel de origen ya no está: se " +
        "reaplica el recorte en el panel que estás mirando.");
    }
    if (panelDestino && PD.panel && panelDestino.id !== PD.panel.id) {
      if (PD.editando) {
        declaraciones.push("Estás editando otro panel: se " +
          "reaplica el recorte en este, sin salir de la edición.");
        panelDestino = null;
      } else {
        PD.panel = JSON.parse(JSON.stringify(panelDestino));
        PD.historial = [];
        PD.seleccionada = null;
        pintarTodo();
        declaraciones.push("Has saltado al panel de origen del aviso.");
      }
    }
    if (!PD.panel) return false;
    centroAvisos.vistaAnterior = {
      panelId: PD.panel.id,
      filtros: JSON.parse(JSON.stringify(definicion().filtros || [])),
      arranque: JSON.parse(JSON.stringify(
        definicion().arranque || null)),
    };
    const def = definicion();
    def.filtros = def.filtros || [];
    def.arranque = def.arranque || {};
    def.arranque.interaccion = def.arranque.interaccion || {};
    const afectadas = afectadasArranque(null);
    /* La vista del aviso es exactamente su recorte fijo y su
       periodo, nada más (QA G4 P3): todo filtro previo que no
       sea del recorte —rango, categoría de otra columna, periodo
       si el aviso es total, cruce, comparación o periodo exacto
       de un salto anterior— se retira mientras se mira el aviso
       y se declara en la banda; si no, sigue recortando en
       silencio y la cifra vista no cuadra con la tarjeta.
       Deshacer devuelve la vista anterior tal cual. No se
       repiten los valores de categoría elegidos («2 elegidas»):
       podrían ser personales. */
    const retirados = [];
    const enRecorte = new Set((datos.recorte.filtros || []).map(
      (f) => (f.valores ? "filtro_categoria" : "filtro_rango") +
        ":" + f.columna));
    for (const filtroPrevio of def.filtros) {
      const recetaPrevia = recetaPieza(filtroPrevio);
      if (enRecorte.has(
          recetaPrevia.rol + ":" + recetaPrevia.columna)) continue;
      const datosPrevios = filtroPrevio.datos || {};
      const nombrePrevio = filtroPrevio.titulo ||
        nombreLegible(recetaPrevia.columna || "");
      if (recetaPrevia.rol === "filtro_categoria" &&
          Array.isArray(datosPrevios.seleccion) &&
          datosPrevios.seleccion.length) {
        retirados.push(nombrePrevio + " (" +
          datosPrevios.seleccion.length +
          (datosPrevios.seleccion.length === 1
            ? " elegida" : " elegidas") + ")");
        datosPrevios.seleccion = [];
        delete datosPrevios.excluir;
      } else if (recetaPrevia.rol === "filtro_rango" &&
          datosPrevios.seleccion &&
          (datosPrevios.seleccion.desde != null ||
           datosPrevios.seleccion.hasta != null)) {
        const desdePrevio = datosPrevios.seleccion.desde;
        const hastaPrevio = datosPrevios.seleccion.hasta;
        retirados.push(nombrePrevio + " (" +
          (desdePrevio != null ? "desde " + desdePrevio : "") +
          (desdePrevio != null && hastaPrevio != null
            ? " y " : "") +
          (hastaPrevio != null ? "hasta " + hastaPrevio : "") +
          ")");
        datosPrevios.seleccion = { desde: null, hasta: null };
      } else if (recetaPrevia.rol === "filtro_periodo" &&
          datosPrevios.seleccion &&
          datosPrevios.seleccion !== "todo" &&
          (datos.periodo_exacto ||
           datos.granularidad === "total")) {
        if (datos.granularidad === "total") {
          retirados.push(nombrePrevio +
            " (el periodo que tenías puesto; la cifra del " +
            "aviso es el total)");
        }
        datosPrevios.seleccion = "todo";
      }
    }
    const interaccion = def.arranque.interaccion;
    const cruceRecorte = datos.recorte.cruce;
    if (interaccion.cruce &&
        (!cruceRecorte || cruceRecorte.personal_oculto ||
         interaccion.cruce.columna !== cruceRecorte.columna ||
         JSON.stringify(interaccion.cruce.valores || []) !==
           JSON.stringify(cruceRecorte.valores || []))) {
      retirados.push("el cruce que tenías puesto (" +
        nombreLegible(interaccion.cruce.columna) + ")");
    }
    if (interaccion.comparacion) {
      retirados.push("la comparación que tenías puesta");
      delete interaccion.comparacion;
    }
    if (interaccion.periodo_exacto && !datos.periodo_exacto) {
      retirados.push("el periodo exacto de un aviso anterior");
    }
    if (!datos.periodo_exacto) delete interaccion.periodo_exacto;
    if (interaccion.aviso_recorte &&
        interaccion.aviso_recorte.episodio_id !== datos.episodio_id) {
      retirados.push("el recorte personal de un aviso anterior");
    }
    if (retirados.length) {
      declaraciones.push("Para que la cifra vista sea la de la " +
        "tarjeta, se ha retirado mientras miras el aviso: " +
        retirados.join("; ") +
        ". Deshacer devuelve tu vista anterior tal cual.");
    }
    let hayPersonal = false;
    const ponerFiltro = (filtro) => {
      if (filtro.personal_oculto) {
        /* El valor personal no viaja ni se guarda (QA G4 P17):
           en la definición solo queda la referencia al episodio
           y el servidor resuelve el recorte por dentro. La barra
           no enseña selección alguna de esa columna. */
        hayPersonal = true;
        const piezaPrevia = def.filtros.find((f) => {
          const receta = recetaPieza(f);
          return receta.rol === "filtro_categoria" &&
            receta.columna === filtro.columna;
        });
        if (piezaPrevia) {
          piezaPrevia.datos = {
            ...piezaPrevia.datos, seleccion: [] };
          delete piezaPrevia.datos.excluir;
        }
        return;
      }
      const rol = filtro.valores ? "filtro_categoria" : "filtro_rango";
      let piezaFiltro = def.filtros.find((f) => {
        const receta = recetaPieza(f);
        return receta.rol === rol &&
          receta.columna === filtro.columna;
      });
      if (!piezaFiltro) {
        piezaFiltro = {
          id: "aviso-filtro-" + filtro.columna,
          tipo: "filtro",
          titulo: nombreLegible(filtro.columna),
          posicion: { x: 0, y: 0, ancho: 3, alto: 2 },
          bloqueada: false, informe_id: null,
          datos: {}, opciones: { arranque: {
            rol, salida_id: datos.salida_id,
            columna: filtro.columna } },
        };
        def.filtros.push(piezaFiltro);
      }
      if (filtro.valores) {
        /* El catálogo de opciones del filtro que ya tenía el
           panel no se pisa con solo las elegidas: la barra sigue
           enseñando todas y se añaden las que falten. «Excluir»
           solo viaja si es «el resto»: ponerlo a false degradaba
           el filtro en el servidor y el recorte no recortaba
           aunque la banda lo prometía (QA G4 P3). */
        const opciones = [...(piezaFiltro.datos.opciones || [])];
        for (const valor of filtro.valores) {
          if (!opciones.some((o) =>
              String(o.valor) === String(valor))) {
            opciones.push({ valor, etiqueta: String(valor) });
          }
        }
        piezaFiltro.datos = {
          ...piezaFiltro.datos,
          avisos: piezaFiltro.datos.avisos || [],
          tipo_filtro: "categoria",
          seleccion: [...filtro.valores],
          opciones, limites: null, afectadas,
        };
        if (filtro.excluir) piezaFiltro.datos.excluir = true;
        else delete piezaFiltro.datos.excluir;
      } else {
        const desde = filtro.desde ?? null;
        const hasta = filtro.hasta ?? null;
        const limitesPrevios = piezaFiltro.datos.limites || {};
        piezaFiltro.datos = {
          ...piezaFiltro.datos,
          avisos: piezaFiltro.datos.avisos || [],
          tipo_filtro: "rango",
          seleccion: { desde, hasta },
          opciones: [],
          limites: {
            minimo: limitesPrevios.minimo ?? desde ?? hasta,
            maximo: limitesPrevios.maximo ?? hasta ?? desde,
            paso: limitesPrevios.paso ?? null },
          afectadas,
        };
        piezaFiltro.datos.constante =
          piezaFiltro.datos.limites.minimo ===
            piezaFiltro.datos.limites.maximo &&
          Boolean(limitesPrevios.minimo !== undefined &&
            limitesPrevios.minimo === limitesPrevios.maximo);
        if (piezaFiltro.datos.constante !==
            (piezaFiltro.datos.limites.minimo ===
             piezaFiltro.datos.limites.maximo)) {
          /* Sin límites previos conocidos, los de la selección
             no declaran constante: se ensancha el informativo
             para que el filtro se enseñe como rango. */
          piezaFiltro.datos.limites.maximo =
            Number(piezaFiltro.datos.limites.maximo) + 1;
        }
        delete piezaFiltro.datos.excluir;
      }
    };
    for (const filtro of datos.recorte.filtros || []) {
      ponerFiltro(filtro);
    }
    const cruce = datos.recorte.cruce;
    if (cruce && cruce.personal_oculto) {
      /* Cruce personal: como el filtro personal, solo la
         referencia al episodio; el valor no viaja (P17). */
      hayPersonal = true;
      delete def.arranque.interaccion.cruce;
    } else if (cruce) {
      def.arranque.interaccion.cruce = {
        columna: cruce.columna,
        valor: cruce.valores[0],
        valores: [...cruce.valores],
        ...(cruce.excluir ? { excluir: true } : {}),
        ...(cruce.pieza_id ? { pieza_id: cruce.pieza_id } : {}),
        etiqueta: cruce.valores.map(String).join(", "),
      };
    } else {
      delete def.arranque.interaccion.cruce;
    }
    if (hayPersonal) {
      def.arranque.interaccion.aviso_recorte = {
        episodio_id: datos.episodio_id };
    } else {
      delete def.arranque.interaccion.aviso_recorte;
    }
    /* Periodo del aviso: solo se pone si el panel lo ofrece con
       esa clave; si no, se declara y no se inventa otro. */
    let periodoPuesto = false;
    if (datos.periodo_exacto) {
      def.arranque.interaccion.periodo_exacto = datos.periodo_exacto;
      const filtroPeriodo = def.filtros.find((f) =>
        recetaPieza(f).rol === "filtro_periodo");
      if (filtroPeriodo) filtroPeriodo.datos.seleccion = "todo";
      periodoPuesto = true;
      declaraciones.push("Periodo del aviso puesto exacto (" +
        (datos.periodo || datos.periodo_exacto.desde) +
        "); el filtro de periodo del panel queda en «Todo» " +
        "mientras tanto, declarado.");
    } else if (datos.periodo_clave && datos.granularidad !== "total") {
      const filtroPeriodo = def.filtros.find((f) =>
        recetaPieza(f).rol === "filtro_periodo");
      const opciones = (filtroPeriodo && filtroPeriodo.datos &&
        filtroPeriodo.datos.opciones) || [];
      if (filtroPeriodo && opciones.some(
          (o) => String(o.valor) === String(datos.periodo_clave))) {
        filtroPeriodo.datos.seleccion = datos.periodo_clave;
        periodoPuesto = true;
      }
    }
    PD.avisoFiltrosSuprimir = true;
    pintarFiltros();
    const texto = datos.declaracion +
      (declaraciones.length ? " " + declaraciones.join(" ") : "") +
      (datos.granularidad !== "total" && !periodoPuesto
        ? " El periodo concreto del aviso (" +
          (datos.periodo || "") + ") no está entre los periodos " +
          "que ofrece este panel: el recorte se ha puesto y el " +
          "periodo queda como lo tenías, declarado."
        : "") +
      " Este recorte no se ha guardado: si guardas el panel, " +
      "quedará puesto.";
    const banda = $("dashboard-ver-aviso");
    if (banda) {
      banda.innerHTML = "<span>" + escapar(texto) + "</span>" +
        '<button type="button" class="boton secundario" ' +
        'id="dashboard-ver-aviso-deshacer">Deshacer y volver a ' +
        "mi vista</button>";
      banda.hidden = false;
      $("dashboard-ver-aviso-deshacer").addEventListener(
        "click", deshacerVerEnPanelAviso);
    }
    anunciar(texto);
    recalcularAfectadas(afectadas,
      "Recorte del aviso reaplicado en el panel");
    const piezaDestino = datos.pieza_id
      ? document.querySelector('[data-pieza="' +
          CSS.escape(datos.pieza_id) + '"]') : null;
    if (piezaDestino) {
      piezaDestino.scrollIntoView({ block: "nearest" });
      piezaDestino.setAttribute("tabindex", "-1");
      piezaDestino.focus({ preventScroll: true });
    }
    return true;
  }
  function deshacerVerEnPanelAviso() {
    const anterior = centroAvisos.vistaAnterior;
    const banda = $("dashboard-ver-aviso");
    if (banda) banda.hidden = true;
    if (!anterior || !PD.panel || anterior.panelId !== PD.panel.id) {
      anunciar("Ya no se puede deshacer ese salto: la vista " +
        "anterior era de otro panel.");
      centroAvisos.vistaAnterior = null;
      return;
    }
    definicion().filtros = anterior.filtros;
    if (anterior.arranque) definicion().arranque = anterior.arranque;
    else delete definicion().arranque;
    centroAvisos.vistaAnterior = null;
    PD.avisoFiltrosSuprimir = true;
    pintarFiltros();
    recalcularAfectadas(afectadasArranque(null),
      "Vista anterior al aviso restaurada");
    anunciar("Vista anterior restaurada: el recorte del aviso " +
      "ya no está puesto y nada se ha guardado por el salto.");
    const chip = $("dashboard-avisos-chip");
    if (chip) chip.focus({ preventScroll: true });
  }
  async function verEnPanelCentro(episodioId) {
    errorCentro("");
    try {
      const datos = await apiJson(
        rutaAvisos("/episodios/" + encodeURIComponent(episodioId) +
          "/ver-en-panel"), "POST", {});
      const dialogo = $("dialogo-centro-avisos");
      if (dialogo && dialogo.open) dialogo.close();
      aplicarRecorteAvisoEnPanel(datos);
    } catch (error) {
      errorCentro(error.message ||
        "No se ha podido ver el aviso en el panel.");
    }
  }
  function enlazarAccionesCentro() {
    const cuerpo = $("centro-avisos-cuerpo");
    if (!cuerpo) return;
    cuerpo.querySelectorAll("[data-centro-historico-filtro]")
      .forEach((boton) => boton.addEventListener("click", () => {
        centroAvisos.historicoFiltro =
          boton.dataset.centroHistoricoFiltro;
        centroAvisos.historicoDatos = null;
        pintarCentroAvisos();
        const activo = cuerpo.querySelector(
          '[data-centro-historico-filtro="' +
          centroAvisos.historicoFiltro + '"]');
        if (activo) activo.focus({ preventScroll: true });
        anunciar("Histórico de avisos: filtro " +
          boton.textContent.trim() + ".");
      }));
    cuerpo.querySelectorAll("[data-centro-visto]").forEach((boton) =>
      boton.addEventListener("click", () => accionEpisodioCentro(
        rutaAvisos("/episodios/" +
          encodeURIComponent(boton.dataset.centroVisto) + "/visto"))));
    cuerpo.querySelectorAll("[data-centro-posponer]").forEach((boton) =>
      boton.addEventListener("click", () => accionEpisodioCentro(
        rutaAvisos("/episodios/" +
          encodeURIComponent(boton.dataset.centroEpisodio) +
          "/posponer"),
        { datos: { hasta: boton.dataset.centroPosponer } })));
    cuerpo.querySelectorAll("[data-centro-deshacer]").forEach((boton) =>
      boton.addEventListener("click", () => accionEpisodioCentro(
        rutaAvisos("/episodios/" +
          encodeURIComponent(boton.dataset.centroDeshacer) +
          "/deshacer-presentacion"))));
    cuerpo.querySelectorAll("[data-centro-ver]").forEach((boton) =>
      boton.addEventListener("click", () =>
        verEnPanelCentro(boton.dataset.centroVer)));
    cuerpo.querySelectorAll("[data-centro-fuentes]").forEach((boton) =>
      boton.addEventListener("click", () => {
        const dialogo = $("dialogo-centro-avisos");
        if (dialogo && dialogo.open) dialogo.close();
        const chipTarde = document.querySelector("[data-chip-tarde]");
        const reloj = document.querySelector("[data-reloj-llegada]");
        abrirDetalleFuentes(chipTarde || reloj ||
          $("dashboard-avisos-chip"));
      }));
    cuerpo.querySelectorAll("[data-centro-ajustar],[data-centro-editar]")
      .forEach((boton) => boton.addEventListener("click", () =>
        abrirEditorDesdeReglaCentro(
          boton.dataset.centroAjustar || boton.dataset.centroEditar,
          boton)));
    cuerpo.querySelectorAll("[data-centro-estado]").forEach((boton) =>
      boton.addEventListener("click", async () => {
        const regla = ((centroAvisos.datos || {})
          .avisos_que_vigilas || [])
          .find((r) => r.id === boton.dataset.centroEstado);
        if (!regla) return;
        const accion = regla.estado === "pausada"
          ? "reactivar" : "pausar";
        errorCentro("");
        try {
          const respuesta = await apiJson(
            rutaAvisos("/reglas/" +
              encodeURIComponent(regla.id) + "/" + accion),
            "POST", {});
          await refrescarCentroAvisos();
          resultadoCentro((respuesta.declaracion ||
            "Estado cambiado.") +
            " Puedes deshacerlo con el botón contrario de su fila.");
        } catch (error) {
          errorCentro(error.message ||
            "No se ha podido cambiar el estado del aviso.");
        }
      }));
    cuerpo.querySelectorAll("[data-centro-borrar]").forEach((boton) =>
      boton.addEventListener("click", () => {
        centroAvisos.confirmandoBorrarId = boton.dataset.centroBorrar;
        pintarCentroAvisos();
        const confirmar = cuerpo.querySelector(
          "[data-centro-borrar-confirmar]");
        if (confirmar) confirmar.focus({ preventScroll: true });
      }));
    cuerpo.querySelectorAll("[data-centro-borrar-cancelar]")
      .forEach((boton) => boton.addEventListener("click", () => {
        centroAvisos.confirmandoBorrarId = null;
        pintarCentroAvisos();
      }));
    cuerpo.querySelectorAll("[data-centro-borrar-confirmar]")
      .forEach((boton) => boton.addEventListener("click", async () => {
        errorCentro("");
        try {
          const respuesta = await api(
            rutaAvisos("/reglas/" +
              encodeURIComponent(boton.dataset.centroBorrarConfirmar) +
              "?confirmar=true"), { method: "DELETE" });
          centroAvisos.confirmandoBorrarId = null;
          centroAvisos.deshacerToken =
            respuesta.deshacer_token || null;
          centroAvisos.deshacerProyectoId = estado.proyectoId;
          await refrescarCentroAvisos();
          resultadoCentro(respuesta.declaracion || "Aviso borrado.");
          /* El foco trae el botón a la vista, junto al resultado
             que lo promete (QA G4 P14): con preventScroll quedaba
             enfocado fuera de vista tras las tarjetas. */
          const deshacer = $("centro-deshacer-borrado");
          if (deshacer && !deshacer.hidden) {
            deshacer.scrollIntoView({ block: "nearest" });
            deshacer.focus({ preventScroll: true });
          }
        } catch (error) {
          errorCentro(error.message ||
            "No se ha podido borrar el aviso.");
        }
      }));
    /* El botón vive en el pie del diálogo, fuera del cuerpo que
       se repinta: se enlaza una sola vez. */
    const deshacerBorrado = $("centro-deshacer-borrado");
    if (deshacerBorrado && !deshacerBorrado.dataset.enlazado) {
      deshacerBorrado.dataset.enlazado = "1";
      deshacerBorrado.addEventListener("click", async () => {
        if (!centroAvisos.deshacerToken ||
            centroAvisos.deshacerProyectoId !== estado.proyectoId) {
          return;
        }
        try {
          const respuesta = await apiJson(
            rutaAvisos("/deshacer-borrado"), "POST",
            { datos: { token: centroAvisos.deshacerToken } });
          centroAvisos.deshacerToken = null;
          centroAvisos.deshacerProyectoId = null;
          await refrescarCentroAvisos();
          resultadoCentro(respuesta.declaracion ||
            "Borrado deshecho.");
          /* El botón se esconde al deshacer: el foco no cae al
             cuerpo de la página, va a «Cerrar» del mismo pie. */
          const cerrar = $("centro-avisos-cerrar");
          if (cerrar) cerrar.focus({ preventScroll: true });
        } catch (error) {
          errorCentro(error.message ||
            "Ya no se puede deshacer ese borrado.");
        }
      });
    }
    cuerpo.querySelectorAll("[data-centro-resumen-visto]")
      .forEach((boton) => boton.addEventListener("click", () =>
        accionEpisodioCentro(rutaAvisos("/resumen/" +
          encodeURIComponent(boton.dataset.centroResumenVisto) +
          "/visto"))));
    const sinSilencioCentro = $("centro-sin-silencio");
    if (sinSilencioCentro) {
      sinSilencioCentro.addEventListener("change", () => {
        $("centro-silencio-desde").disabled =
          sinSilencioCentro.checked;
        $("centro-silencio-hasta").disabled =
          sinSilencioCentro.checked;
      });
    }
    const guardarSilencio = $("centro-guardar-silencio");
    if (guardarSilencio) {
      guardarSilencio.addEventListener("click", async () => {
        const error = $("centro-silencio-error");
        const sin = $("centro-sin-silencio").checked;
        const desde = $("centro-silencio-desde").value || "";
        const hasta = $("centro-silencio-hasta").value || "";
        if (!sin && (!desde || !hasta || desde === hasta)) {
          error.textContent = !desde || !hasta
            ? "Pon las dos horas del silencio, o marca «sin silencio»."
            : "El silencio no puede empezar y terminar a la " +
              "misma hora: elige dos horas distintas o marca " +
              "«sin silencio».";
          (desde ? $("centro-silencio-hasta")
            : $("centro-silencio-desde")).focus();
          return;
        }
        error.textContent = "";
        errorCentro("");
        try {
          const respuesta = await apiJson(
            rutaAvisos("/silencio"), "PUT",
            { datos: { silencio: sin ? null : { desde, hasta } } });
          await refrescarCentroAvisos();
          resultadoCentro(respuesta.declaracion ||
            "Silencio guardado.");
          const guardar = $("centro-guardar-silencio");
          if (guardar) guardar.focus({ preventScroll: true });
        } catch (e) {
          error.textContent = e.message ||
            "No se ha podido guardar el silencio.";
        }
      });
    }
    const nuevo = $("centro-nuevo-aviso");
    if (nuevo) {
      nuevo.addEventListener("click", () => {
        const elegir = $("centro-elegir-indicador");
        if (elegir) {
          elegir.hidden = false;
          const primero = elegir.querySelector("[data-centro-desde]");
          if (primero) primero.focus({ preventScroll: true });
        }
      });
    }
    cuerpo.querySelectorAll("[data-centro-desde]").forEach((boton) =>
      boton.addEventListener("click", () => {
        const dialogo = $("dialogo-centro-avisos");
        if (dialogo && dialogo.open) dialogo.close();
        abrirEditorAviso(boton.dataset.centroDesde,
          $("dashboard-avisos-chip"));
      }));
  }
  function enlazarCentroAvisos() {
    const chip = $("dashboard-avisos-chip");
    const dialogo = $("dialogo-centro-avisos");
    if (!chip || !dialogo || chip.dataset.enlazado) return;
    chip.dataset.enlazado = "1";
    arrancarSondeoChipAvisos();
    chip.addEventListener("click", () => abrirCentroAvisos(chip));
    /* Corrección 6 F8 G4 p.3: la trampa vive en el documento,
       como catálogo/editor: si el foco ya cayó a BODY, el
       keydown no llega al diálogo. Solo actúa abierto. */
    document.addEventListener("keydown",
      (evento) => tabularSinSaltoEn(dialogo, evento));
    $("centro-avisos-cerrar").addEventListener("click", () => {
      dialogo.close();
    });
    dialogo.addEventListener("close", () => {
      anunciar("Centro de avisos cerrado.");
      devolverFocoSinCaerEnBody(
        centroAvisos.focoPrevio, "#dashboard-avisos-chip");
    });
  }

  /* ---------- F5 G2-G6 · Exportar/compartir esta vista ----------
     Ventana flotante A: PDF A4 apaisado + anexo (G2), imagen
     PNG documento en claro (G3, D5 A), HTML congelado autónomo
     sin JavaScript ni red (G4, D6 A) y Datos CSV/Excel con el
     detalle completo filtrado y su límite declarado (G5, D3 A)
     ya construidos. Compartir (G6) es entregar ese archivo
     local a otra persona, que verá exactamente esta vista
     congelada: nadie se conecta, no hay enlace ni cuenta, el
     nombre previsto lleva proyecto, título y fecha, y la
     exportación completada queda registrada en la actividad
     del proyecto (D8 A, sin valores personales). La verdad la
     compone el servidor desde la foto G1 con la definición
     viva tal como se ve; el cliente solo entrega la imagen de
     cada gráfico ECharts (D4 A; para PNG y HTML capturada en
     claro aunque la app esté en oscuro; en datos no viajan
     imágenes) y las confirmaciones D7/personales. */
  function rutaExportarPanel(sufijo) {
    return rutaPaneles() + "/" + encodeURIComponent(PD.panel.id) +
      sufijo;
  }
  function cuerpoExportarPanel(extra) {
    /* Nivel del mapa mirado (corrección 5 F8 G4 p.18): vive
       solo en PD.geoEstado y no viajaba a la foto, así que el
       HTML salía en comunidades mirando provincias. Viajan
       nivel y códigos por pieza mapa; el servidor los valida
       contra los territorios y deriva los nombres. */
    const nivelesMapa = piezas()
      .filter((pieza) => pieza.datos &&
        pieza.datos.tipo_grafico === "mapa" &&
        pieza.datos.extras && pieza.datos.extras.geo &&
        PD.geoEstado.has(pieza.id))
      .map((pieza) => {
        const estadoGeo = PD.geoEstado.get(pieza.id) || {};
        return { pieza_id: pieza.id,
          nivel: estadoGeo.nivel || "comunidad",
          comunidad_codigo: estadoGeo.comunidad || null,
          provincia_codigo: estadoGeo.provincia || null };
      });
    return Object.assign({
      definicion: JSON.parse(JSON.stringify(definicion())),
      foto_comparada_id: comparacionFotoAbierta,
      niveles_mapa: nivelesMapa,
    }, extra || {});
  }
  function errorExportar(texto, enfocar) {
    const caja = $("exportar-error");
    if (!caja) return;
    caja.textContent = texto || "";
    caja.hidden = !texto;
    /* F8 G4 (p.13): el error de preparación se anuncia (role
       alert) y el foco va a él, no se queda en el título como
       si el título fuera lo que hay que corregir. */
    if (texto && enfocar) caja.focus({ preventScroll: false });
  }
  function formatoExportar() {
    const elegido = document.querySelector(
      'input[name="exportar-formato"]:checked');
    return elegido && (elegido.value === "png" ||
      elegido.value === "html" || elegido.value === "datos")
      ? elegido.value : "pdf";
  }
  function formatoDatosExportar() {
    const elegido = document.querySelector(
      'input[name="exportar-datos-formato"]:checked');
    if (elegido && (elegido.value === "csv" ||
        elegido.value === "xlsx")) {
      exportacionPanel.formatoDatos = elegido.value;
    }
    return exportacionPanel.formatoDatos === "xlsx"
      ? "xlsx" : "csv";
  }
  function botonFormatoExportar() {
    const formato = formatoExportar();
    return formato === "png" ? "Exportar imagen PNG"
      : formato === "html" ? "Exportar HTML"
      : formato === "datos"
        ? (formatoDatosExportar() === "xlsx"
          ? "Exportar Excel" : "Exportar CSV")
        : "Exportar PDF";
  }
  function pintarNombrePrevistoExportar() {
    /* Nombre previsto fiel (corrección QA 0.11.155 P2/P3): lo
       compone el servidor con el mismo camino que el nombre
       real —proyecto y título tapados, prefijo de proyecto
       siempre con marcador personal—, sin replicar la regla en
       el cliente. Se pide con pausa al teclear y al cambiar
       formato o incluir personales; la secuencia descarta
       respuestas viejas y mientras tanto se dice que se está
       comprobando, sin inventar un nombre. */
    const nodo = $("exportar-nombre-previsto");
    if (!nodo) return;
    const preparacion = exportacionPanel.preparacion;
    if (!preparacion) {
      nodo.textContent = "";
      return;
    }
    const titulo = (($("exportar-titulo") || {}).value || "")
      .trim();
    if (!titulo) {
      exportacionPanel.nombrePrevistoClave = "";
      nodo.textContent = "Pon un título que se entienda en " +
        "una carpeta de descargas ajena: el nombre del " +
        "archivo llevará el proyecto, ese título y la fecha " +
        "de exportación.";
      return;
    }
    const formato = formatoExportar();
    const extension = formato === "datos"
      ? formatoDatosExportar() : formato;
    const incluir = $("exportar-incluir-personales");
    const incluyendo = Boolean(incluir && incluir.checked);
    const clave = [extension, incluyendo ? "si" : "no", titulo]
      .join("|");
    if (clave === exportacionPanel.nombrePrevistoClave &&
        exportacionPanel.nombrePrevisto) {
      nodo.innerHTML = "Nombre del archivo que recibirá: " +
        "<code>" + escapar(exportacionPanel.nombrePrevisto) +
        "</code>. Es exactamente el nombre real del " +
        "archivo, sin acentos ni símbolos especiales para " +
        "que la descarga conserve el nombre y la extensión. " +
        "Pon un título que se entienda en una carpeta de " +
        "descargas ajena.";
      return;
    }
    nodo.textContent = "Comprobando el nombre del archivo " +
      "que recibirá…";
    const secuencia = ++exportacionPanel.nombrePrevistoSecuencia;
    if (exportacionPanel.nombrePrevistoTemporizador) {
      clearTimeout(exportacionPanel.nombrePrevistoTemporizador);
    }
    exportacionPanel.nombrePrevistoTemporizador = setTimeout(
      async () => {
        try {
          const datos = await apiJson(
            rutaExportarPanel("/nombre-previsto-exportacion"),
            "POST", cuerpoExportarPanel({
              titulo, formato: extension,
              incluir_personales: incluyendo,
            }));
          if (secuencia !==
              exportacionPanel.nombrePrevistoSecuencia) return;
          if (datos.nombre_previsto) {
            exportacionPanel.nombrePrevisto =
              datos.nombre_previsto;
            exportacionPanel.nombrePrevistoClave = clave;
            nodo.innerHTML = "Nombre del archivo que " +
              "recibirá: <code>" +
              escapar(datos.nombre_previsto) +
              "</code>. Es exactamente el nombre real del " +
              "archivo, sin acentos ni símbolos especiales " +
              "para que la descarga conserve el nombre y la " +
              "extensión. Pon un título que se entienda en " +
              "una carpeta de descargas ajena.";
          } else {
            exportacionPanel.nombrePrevisto = "";
            exportacionPanel.nombrePrevistoClave = "";
            nodo.textContent = datos.motivo ||
              "Pon un título que se entienda en una carpeta " +
              "de descargas ajena.";
          }
        } catch (error) {
          if (secuencia !==
              exportacionPanel.nombrePrevistoSecuencia) return;
          exportacionPanel.nombrePrevisto = "";
          exportacionPanel.nombrePrevistoClave = "";
          /* Corrección 11 F8 G4 p.13 (vecino): en llano, sin
             «Failed to fetch» en la ventana de exportar. */
          nodo.textContent = "No se ha podido comprobar el " +
            "nombre del archivo: " + detalleErrorLlano(error);
        }
      }, 350);
  }
  function actualizarBotonExportar() {
    const boton = $("exportar-confirmar");
    if (!boton) return;
    boton.textContent = botonFormatoExportar();
    const preparacion = exportacionPanel.preparacion;
    const titulo = ($("exportar-titulo") || {}).value || "";
    const viejos = $("exportar-confirmar-viejos");
    const incluir = $("exportar-incluir-personales");
    const confirmarPersonales = $("exportar-confirmar-personales");
    boton.disabled = !preparacion || exportacionPanel.trabajando ||
      !titulo.trim() ||
      Boolean(formatoExportar() === "datos" && preparacion &&
        preparacion.detalle_datos &&
        !preparacion.detalle_datos.disponible) ||
      Boolean(preparacion && (preparacion.avisos_datos || []).length &&
        !(viejos && viejos.checked)) ||
      Boolean(incluir && incluir.checked &&
        !(confirmarPersonales && confirmarPersonales.checked));
    pintarNombrePrevistoExportar();
  }
  function abrirQuePrometeDesdeExportar() {
    /* Corrección 6 G3 p.1: la ventana de exportar enlaza la casa
       de los límites, no solo la menciona. La ventana es modal y
       la casa vive en Ajustes y ayuda: se cierra sin exportar y
       se llega a la casa con el foco en su resumen. Formato y
       título quedan para reabrir en el mismo panel; la
       preparación se vuelve a pedir, no se finge la anterior.
       Generando no se cierra ni se aborta nada. */
    if (exportacionPanel.trabajando) {
      anunciar("La exportación se está generando: espera a que " +
        "termine o cancélala antes de ir a «Qué promete " +
        "ETLMaster».");
      return;
    }
    const dialogo = $("dialogo-exportar-panel");
    exportacionPanel.retornoCasa = {
      panelId: PD.panel ? PD.panel.id : null,
      formato: formatoExportar(),
      titulo: ($("exportar-titulo") || {}).value || "",
    };
    formatoDatosExportar();
    exportacionPanel.cierreAnunciado = true;
    if (dialogo && dialogo.open) dialogo.close();
    abrirQuePromete();
    anunciar("Ventana de exportar cerrada sin exportar: estás en " +
      "«Qué promete ETLMaster». Al volver al Dashboard, " +
      "«Exportar» conserva el formato y el título que tenías.");
  }
  function pintarPreparacionExportar(datos, conservar) {
    exportacionPanel.preparacion = datos;
    const formato = formatoExportar();
    const antes = conservar ? {
      titulo: $("exportar-titulo").value,
      viejos: Boolean($("exportar-confirmar-viejos") &&
        $("exportar-confirmar-viejos").checked),
      incluir: Boolean($("exportar-incluir-personales") &&
        $("exportar-incluir-personales").checked),
      confirmar: Boolean($("exportar-confirmar-personales") &&
        $("exportar-confirmar-personales").checked),
      formatoDatos: formatoDatosExportar(),
    } : null;
    const cuerpo = $("exportar-incluye-cuerpo");
    const lineas = [];
    if (datos.compartir && datos.compartir.que_vera) {
      lineas.push("<li>" + escapar(datos.compartir.que_vera) +
        "</li>");
    }
    for (const linea of datos.recorte_declarado || []) {
      lineas.push("<li>" + escapar(linea) + "</li>");
    }
    for (const salida of datos.salidas || []) {
      const fuentes = (salida.fuentes || []).map((fuente) =>
        "«" + escapar(fuente.nombre || "Fuente") + "»" +
        (fuente.sin_cargar ? " aún sin cargar"
          : fuente.llegada_texto
            ? " llegó el " + escapar(fuente.llegada_texto) : "") +
        (fuente.tarde ? " (llega tarde)" : "")).join("; ");
      lineas.push("<li>Fuente y frescura: salida «" +
        escapar(salida.salida || "") + "»" +
        (fuentes ? ": " + fuentes : "") +
        (salida.ejecutado_texto
          ? " · ejecutado el " + escapar(salida.ejecutado_texto)
          : salida.estado_codigo === "sin_ejecutar"
            ? " · sin ejecutar" : "") + ".</li>");
      if (salida.frescura) {
        lineas.push("<li>Frescura: " + escapar(salida.frescura) +
          "</li>");
      }
    }
    if (datos.alcance && datos.alcance.tipo_panel !== "arranque") {
      lineas.push("<li>" + escapar(datos.alcance.declaracion || "") +
        "</li>");
    }
    const botonCasaExportar =
      ' <button type="button" class="boton secundario" ' +
      'data-que-promete-exportar="1">Qué promete ETLMaster' +
      "</button>";
    if (formato === "datos" && datos.detalle_datos) {
      lineas.push("<li>Datos del detalle completo filtrado: " +
        escapar(datos.detalle_datos.declaracion || "") +
        " El porqué del límite está en «Qué promete ETLMaster», " +
        "en Ajustes y ayuda." + botonCasaExportar + "</li>");
    } else if (datos.detalle && datos.detalle.declaracion) {
      lineas.push("<li>" + (formato === "png"
        ? "Detalle declarado en la imagen, sin filas: "
        : formato === "html"
          ? "Detalle como tabla de la muestra declarada, " +
            "con su total: "
          : "Detalle en el anexo: ") +
        escapar(datos.detalle.declaracion) + botonCasaExportar +
        "</li>");
    }
    if (datos.comparacion_foto) {
      lineas.push("<li>" +
        escapar(datos.comparacion_foto.declaracion || "") + "</li>");
    }
    lineas.push(formato === "png"
      ? "<li>La imagen es el panel entero como documento en " +
        "claro, con todas las piezas aunque en pantalla haya " +
        "scroll; los gráficos van capturados en claro aunque la " +
        "app esté en oscuro, con sus cifras exactas escritas " +
        "desde los datos en la leyenda.</li>"
      : formato === "html"
        ? "<li>El HTML es un solo archivo estático, sin " +
          "JavaScript y sin red: se abre en cualquier navegador " +
          "sin ETLMaster, con todas las piezas y el detalle como " +
          "tabla; los gráficos van capturados en claro aunque " +
          "la app esté en oscuro, con sus cifras exactas " +
          "escritas desde los datos en la leyenda.</li>"
        : formato === "datos"
          ? "<li>En CSV la declaración de recorte, procedencia " +
            "y total va en líneas que empiezan por # antes de " +
            "la cabecera (se pueden borrar si tu herramienta " +
            "no entiende comentarios); en Excel va en la hoja " +
            "«Procedencia», junto a la hoja «Datos» lista para " +
            "trabajar. Columnas tipadas: números y fechas se " +
            "pueden operar.</li>"
          : "<li>Los gráficos van como imagen tal como se ven, " +
            "con sus cifras exactas escritas desde los datos " +
            "en la leyenda y en el anexo.</li>");
    const ocultadas = (datos.personales &&
      datos.personales.ocultadas) || [];
    /* Lo preparado respeta el sí ya pedido (corrección QA
       0.11.182 P6): si viene con incluidas, se declaran como
       incluidas y la casilla nace marcada, nunca «sin
       personales detectadas». */
    const incluidas = (datos.personales &&
      datos.personales.incluidas) || [];
    const personales = ocultadas.concat(incluidas);
    if (incluidas.length) {
      lineas.push("<li>Personales incluidos porque se pidió " +
        "expresamente: " + escapar(incluidas.join(", ")) +
        ". Quien reciba el archivo los verá.</li>");
    } else if (ocultadas.length) {
      lineas.push("<li>Personales ocultos por defecto: " +
        escapar(ocultadas.join(", ")) +
        (formato === "datos"
          ? ". Esas columnas no salen en los datos y sus " +
            "valores tampoco aparecen dentro de otras columnas."
          : ". Un gráfico que agrupe una de esas columnas irá " +
            "sin imagen, con sus cifras exactas, para que la " +
            "imagen no enseñe lo oculto.") + "</li>");
    } else if (!((datos.personales &&
        datos.personales.candidatas) || []).length) {
      lineas.push("<li>Sin columnas personales detectadas por " +
        "nombre conocido; un nombre raro podría no caer en la " +
        "detección: revísalo antes de entregar el documento.</li>");
    }
    if (datos.compartir && datos.compartir.grafico_cruce &&
        formato !== "datos") {
      lineas.push("<li>" + escapar(datos.compartir.grafico_cruce) +
        "</li>");
    }
    const candidatas = (datos.personales &&
      datos.personales.candidatas) || [];
    for (const candidata of candidatas) {
      lineas.push("<li>" + escapar(
        candidata.declaracion || candidata) + "</li>");
    }
    if (datos.compartir && datos.compartir.registro) {
      lineas.push("<li>" + escapar(datos.compartir.registro) +
        "</li>");
    }
    const formatoDatos = antes && antes.formatoDatos
      ? antes.formatoDatos : formatoDatosExportar();
    exportacionPanel.formatoDatos = formatoDatos;
    const selectorDatos = formato === "datos"
      ? '<fieldset class="exportar-opciones">' +
        "<legend>Formato de los datos</legend>" +
        '<label class="exportar-opcion">' +
        '<input type="radio" name="exportar-datos-formato" ' +
        'value="csv"' + (formatoDatos === "csv" ? " checked" : "") +
        "><span><b>CSV</b><span>Para abrir en Excel en español " +
        "o cargar en otra herramienta; declaración en líneas " +
        "#.</span></span></label>" +
        '<label class="exportar-opcion">' +
        '<input type="radio" name="exportar-datos-formato" ' +
        'value="xlsx"' +
        (formatoDatos === "xlsx" ? " checked" : "") +
        "><span><b>Excel</b><span>Hoja «Datos» lista para " +
        "trabajar y hoja «Procedencia» con la declaración." +
        "</span></span></label></fieldset>"
      : "";
    cuerpo.innerHTML = selectorDatos +
      "<ul>" + lineas.join("") + "</ul>" +
      (formato === "png"
        ? "<p>Procedencia, frescura y recorte van impresos en " +
          "el pie de la imagen.</p>"
        : formato === "html"
          ? "<p>Procedencia, frescura y recorte van escritos " +
            "en el pie del archivo.</p>"
          : formato === "datos"
            ? "<p>Procedencia, frescura, recorte y total van " +
              "escritos en el propio archivo de datos.</p>"
            : "<p>Procedencia, frescura y recorte van impresos " +
              "en el pie de cada página.</p>");
    for (const radioDatos of cuerpo.querySelectorAll(
        'input[name="exportar-datos-formato"]')) {
      radioDatos.addEventListener("change", () => {
        exportacionPanel.formatoDatos = radioDatos.value;
        pintarPreparacionExportar(datos, true);
      });
    }
    cuerpo.querySelectorAll("[data-que-promete-exportar]")
      .forEach((boton) => boton.addEventListener(
        "click", abrirQuePrometeDesdeExportar));
    const avisos = datos.avisos_datos || [];
    $("exportar-avisos").innerHTML = avisos.length
      ? '<div class="exportar-aviso"><strong>Antes de exportar, ' +
        "ten en cuenta:</strong><ul>" +
        avisos.map((aviso) => "<li>" + escapar(aviso) + "</li>")
          .join("") + "</ul>" +
        '<label class="exportar-confirmar">' +
        '<input type="checkbox" id="exportar-confirmar-viejos">' +
        "<span>Confirmo que quiero exportar con estos datos; " +
        "quien reciba el archivo verá el aviso y la fecha de " +
        "los datos escritos en el documento.</span></label></div>"
      : "";
    $("exportar-personales").innerHTML = personales.length
      ? '<label class="exportar-confirmar">' +
        '<input type="checkbox" id="exportar-incluir-personales">' +
        "<span>Incluir también las columnas personales (" +
        escapar(personales.join(", ")) +
        ") en el documento que se enviará.</span></label>" +
        '<div class="exportar-aviso" id="exportar-confirmar-' +
        'personales-caja" hidden>' +
        '<label class="exportar-confirmar">' +
        '<input type="checkbox" id="exportar-confirmar-personales">' +
        "<span>Confirmo que quiero que salgan estos datos " +
        "personales en el documento: " +
        escapar(personales.join(", ")) +
        ". Quien reciba el archivo los verá, y quedará " +
        "registrado que van incluidos, sin sus valores en " +
        "el registro.</span></label></div>"
      : "";
    const viejos = $("exportar-confirmar-viejos");
    if (viejos) viejos.addEventListener("change",
      actualizarBotonExportar);
    const incluir = $("exportar-incluir-personales");
    if (incluir) incluir.addEventListener("change", () => {
      const caja = $("exportar-confirmar-personales-caja");
      if (caja) caja.hidden = !incluir.checked;
      const confirmar = $("exportar-confirmar-personales");
      if (confirmar && !incluir.checked) confirmar.checked = false;
      actualizarBotonExportar();
    });
    const confirmarPersonales = $("exportar-confirmar-personales");
    if (confirmarPersonales) confirmarPersonales.addEventListener(
      "change", actualizarBotonExportar);
    const titulo = $("exportar-titulo");
    if (!antes && incluidas.length) {
      const incluirCaja = $("exportar-incluir-personales");
      if (incluirCaja) {
        incluirCaja.checked = true;
        const caja = $("exportar-confirmar-personales-caja");
        if (caja) caja.hidden = false;
      }
    }
    if (antes) {
      titulo.value = antes.titulo;
      const viejosCaja = $("exportar-confirmar-viejos");
      if (viejosCaja) viejosCaja.checked = antes.viejos;
      const incluirCaja = $("exportar-incluir-personales");
      if (incluirCaja) {
        incluirCaja.checked = antes.incluir;
        const caja = $("exportar-confirmar-personales-caja");
        if (caja) caja.hidden = !antes.incluir;
        const confirmarCaja = $("exportar-confirmar-personales");
        if (confirmarCaja) confirmarCaja.checked = antes.confirmar;
      }
    } else if (titulo && datos.titulo_sugerido) {
      titulo.value = datos.titulo_sugerido;
    }
    $("exportar-estado").textContent = "";
    actualizarBotonExportar();
  }
  async function abrirExportarPanel() {
    const dialogo = $("dialogo-exportar-panel");
    if (!dialogo) return;
    exportacionPanel.preparacion = null;
    exportacionPanel.nombrePrevisto = "";
    exportacionPanel.nombrePrevistoClave = "";
    exportacionPanel.nombrePrevistoSecuencia += 1;
    exportacionPanel.trabajando = false;
    exportacionPanel.cierreAnunciado = false;
    errorExportar("");
    const nombrePrevisto = $("exportar-nombre-previsto");
    if (nombrePrevisto) nombrePrevisto.textContent = "";
    $("exportar-avisos").innerHTML = "";
    $("exportar-personales").innerHTML = "";
    /* Retorno de la casa (corrección 6 G3 p.1): si se fue a «Qué
       promete ETLMaster» desde esta ventana y se reabre en el
       mismo panel, formato y título son los que se tenían; en
       otro panel el retorno se descarta y nace como siempre. */
    const retorno = exportacionPanel.retornoCasa;
    exportacionPanel.retornoCasa = null;
    const conservarRetorno = Boolean(retorno && PD.panel &&
      retorno.panelId === PD.panel.id);
    const formatoRetorno = conservarRetorno
      ? retorno.formato : "pdf";
    $("exportar-titulo").value = conservarRetorno
      ? retorno.titulo : (PD.panel && PD.panel.nombre) || "";
    for (const radio of dialogo.querySelectorAll(
        'input[name="exportar-formato"]')) {
      radio.checked = radio.value === formatoRetorno;
    }
    /* Tras una exportación el diálogo se cierra generando y los
       inputs quedan deshabilitados: al reabrir se rehabilitan
       (título y formatos), o no se podría cambiar
       ni el título ni el formato en la segunda exportación. */
    for (const nodo of dialogo.querySelectorAll("input")) {
      nodo.disabled = false;
    }
    actualizarBotonExportar();
    $("exportar-confirmar").disabled = true;
    $("exportar-cancelar").textContent = "Cancelar";
    abrirDialogoDashboard(dialogo);
    /* Primera parada útil y visible (p.2): el formato elegido,
       con el diálogo arriba; antes el foco iba al título del
       documento fuera del viewport. */
    dialogo.scrollTop = 0;
    const formatoElegido = dialogo.querySelector(
      'input[name="exportar-formato"]:checked') ||
      dialogo.querySelector('input[name="exportar-formato"]');
    if (formatoElegido) {
      formatoElegido.focus({ preventScroll: true });
      formatoElegido.scrollIntoView({ block: "nearest" });
    }
    if (PD.panel && PD.proyectoId !== estado.proyectoId) {
      /* F8 G4 (vecino QA G3): cambiar de proyecto y abrir
         Exportar antes de que cargue su panel pedía la foto del
         panel anterior contra el proyecto nuevo («Ese panel no
         existe en este proyecto»). Se dice en llano y no se
         prepara nada con el panel viejo. */
      $("exportar-incluye-cuerpo").innerHTML =
        "<p>El panel de este proyecto aún se está cargando.</p>";
      errorExportar("Espera a que el panel termine de cargar y " +
        "vuelve a abrir «Exportar»: no se ha generado nada.", true);
      anunciar("El panel de este proyecto aún se está cargando: " +
        "espera a que termine y vuelve a abrir «Exportar».");
      return;
    }
    if (!PD.panel || PD.blancoSinGuardar) {
      $("exportar-incluye-cuerpo").innerHTML =
        "<p>Este panel aún no está guardado.</p>";
      errorExportar("Guarda primero el panel (Guardar y salir) y " +
        "después expórtalo: no se ha generado nada.", true);
      return;
    }
    if (!piezas().length) {
      $("exportar-incluye-cuerpo").innerHTML =
        "<p>Este panel no tiene piezas.</p>";
      errorExportar("Este panel no tiene piezas: añade alguna " +
        "antes de exportar su vista. No se ha generado nada.", true);
      return;
    }
    const secuencia = ++exportacionPanel.secuencia;
    $("exportar-incluye-cuerpo").innerHTML =
      "<p>Comprobando qué incluye…</p>";
    $("exportar-estado").textContent =
      "Comprobando qué incluye la exportación…";
    try {
      const datos = await apiJson(
        rutaExportarPanel("/preparar-exportacion"), "POST",
        cuerpoExportarPanel());
      if (secuencia !== exportacionPanel.secuencia || !dialogo.open) {
        return;
      }
      pintarPreparacionExportar(datos, conservarRetorno);
      anunciar("Exportar esta vista como documento: revisa qué " +
        "incluye y pulsa «" + botonFormatoExportar() + "».");
    } catch (error) {
      if (secuencia !== exportacionPanel.secuencia || !dialogo.open) {
        return;
      }
      $("exportar-incluye-cuerpo").innerHTML =
        "<p>No se ha podido comprobar qué incluye.</p>";
      $("exportar-estado").textContent = "";
      /* Corrección 11 F8 G4 p.13 (vecino): mismo llano que
         el fallo de generación, sin texto técnico crudo. */
      errorExportar("No se ha podido comprobar qué incluye: " +
        detalleErrorLlano(error) +
        " Vuelve a abrir «Exportar»; tu vista queda como estaba.",
        true);
    }
  }
  function capturarGraficoEnClaro(grafico) {
    /* D5: el documento PNG va en claro aunque la app esté en
       oscuro; la captura oscura sobre papel sería ilegible. Se
       repinta la opción en una instancia temporal sin tema
       oscuro, fondo blanco, paleta clara y textos oscuros. Si
       algo falla, la pieza va sin imagen declarada con su
       leyenda exacta: nunca imagen oscura en el documento. */
    if (!window.echarts) return null;
    /* Clon que conserva las funciones: el clon JSON las borraba
       y la captura perdía las etiquetas cortas de pantalla
       («semana del 09/02» volvía entera y rotada se salía por
       el borde, QA entera2 F5 G3-16/G4-6), el reparto de
       etiquetas de la tendencia y el formato de cifra con
       €/% de los ejes y las barras. Solo se copian objetos
       planos y arrays; las funciones (formatter/interval de
       pantalla, que solo leen datos ya pintados) viajan por
       referencia y la opción viva no se toca. */
    const clonar = (valor, vistos = new WeakMap()) => {
      if (!valor || typeof valor !== "object") return valor;
      if (vistos.has(valor)) return vistos.get(valor);
      if (Array.isArray(valor)) {
        const copia = [];
        vistos.set(valor, copia);
        for (const elemento of valor) {
          copia.push(clonar(elemento, vistos));
        }
        return copia;
      }
      const prototipo = Object.getPrototypeOf(valor);
      if (prototipo !== Object.prototype && prototipo !== null) {
        return valor;
      }
      const copia = {};
      vistos.set(valor, copia);
      for (const clave of Object.keys(valor)) {
        copia[clave] = clonar(valor[clave], vistos);
      }
      return copia;
    };
    const opcion = clonar(grafico.getOption() || {});
    opcion.animation = false;
    opcion.backgroundColor = "#ffffff";
    const paletaClara = ["#155e75", "#c2410c", "#166534",
      "#6d28d9", "#9d174d", "#92400e"];
    opcion.color = paletaClara;
    /* Tamaños de documento: la instancia temporal es más grande
       que la tarjeta de pantalla y la imagen se lee en un correo
       a mitad de ancho; con los tamaños de pantalla las
       etiquetas salían diminutas (mirado en el PNG de G3). */
    opcion.textStyle = Object.assign({}, opcion.textStyle,
      { color: "#1c2b33", fontSize: 22 });
    /* Margen de documento de verdad: getOption() devuelve el
       grid como array y el margen anterior solo se ponía si no
       lo era, así que nunca se aplicaba y la captura heredaba
       el grid de pantalla (top 6, left 2) con letra de 20 px:
       primera etiqueta rotada y marca superior cortadas en el
       borde (QA entera2 F5). Aire según orientación: arriba
       para la marca superior (y la leyenda si la hay), a los
       lados para la primera y última etiqueta —en barras
       horizontales la cifra va a la derecha— y abajo para las
       rotadas y, en el mapa de calor, su escala. */
    const ejesX = [].concat(opcion.xAxis || []);
    const ejesY = [].concat(opcion.yAxis || []);
    const categoriaX = ejesX.some(
      (eje) => eje && eje.type === "category");
    const categoriaY = ejesY.some(
      (eje) => eje && eje.type === "category");
    const hayLeyenda = [].concat(opcion.legend || []).some(
      (parte) => parte && parte.show !== false);
    const hayEscala = [].concat(opcion.visualMap || []).length > 0 &&
      ![].concat(opcion.series || []).some(
        (serie) => serie && serie.type === "map");
    for (const rejilla of [].concat(opcion.grid || [])) {
      if (!rejilla || typeof rejilla !== "object") continue;
      Object.assign(rejilla, {
        left: categoriaY && !categoriaX ? 20 : 64,
        right: categoriaY && !categoriaX ? 72 : 44,
        top: hayLeyenda ? 64 : 44,
        bottom: hayEscala ? 124 : categoriaX ? 64 : 56,
        containLabel: true,
      });
    }
    const ejes = ejesX.map((eje) => [eje, true])
      .concat(ejesY.map((eje) => [eje, false]));
    for (const [eje, esX] of ejes) {
      if (!eje || typeof eje !== "object") continue;
      eje.axisLabel = Object.assign({}, eje.axisLabel,
        { color: "#334155", fontSize: 20, hideOverlap: true });
      if (eje.type === "category") {
        /* Rotada solo la categoría horizontal sin salto de
           línea (tendencia, mapa de calor): las barras ya
           envuelven su nombre entero y la categoría vertical
           de las horizontales se lee sin rotar. El interval
           de pantalla se conserva: la captura enseña las
           mismas etiquetas cortas que la pantalla y la
           leyenda exacta del servidor lleva todas. */
        eje.axisLabel.rotate = esX && !eje.axisLabel.width ? 25 : 0;
        if (eje.axisLabel.width) {
          /* Nombre envuelto a letra de documento: el ancho y el
             alto de línea de pantalla dejaban las líneas
             pisándose en la captura (mirado en barras
             horizontales y verticales). */
          eje.axisLabel.width = Math.min(460,
            Math.round(eje.axisLabel.width * 1.8));
          eje.axisLabel.lineHeight = 24;
        }
      }
      if (eje.name) {
        /* Nombre del eje centrado: al final se cortaba contra
           el borde («Longitud» en mapa de puntos). */
        eje.nameLocation = "middle";
        eje.nameGap = esX ? 40 : 64;
      }
      eje.nameTextStyle = Object.assign({}, eje.nameTextStyle,
        { color: "#334155", fontSize: 20 });
      eje.axisLine = Object.assign({}, eje.axisLine, {
        lineStyle: Object.assign(
          {}, eje.axisLine && eje.axisLine.lineStyle,
          { color: "#94a3b8" }) });
      eje.splitLine = Object.assign({}, eje.splitLine, {
        lineStyle: Object.assign(
          {}, eje.splitLine && eje.splitLine.lineStyle,
          { color: "#e2e8f0" }) });
    }
    for (const grupo of [opcion.legend, opcion.title,
                         opcion.visualMap]) {
      for (const parte of [].concat(grupo || [])) {
        if (parte && typeof parte === "object") {
          parte.textStyle = Object.assign({}, parte.textStyle,
            { color: "#1c2b33", fontSize: 20 });
        }
      }
    }
    const series = [].concat(opcion.series || []);
    if (series.some((s) => s && s.type === "map")) {
      /* El visualMap heredado trae la escala del tema oscuro y
         no se deja pisar de forma fiable en el repintado: se
         quita y cada territorio lleva su color de la escala
         clara calculado desde su valor. La leyenda escrita con
         valores manda; la escala Más/Menos no se enseñaba en
         la tarjeta. */
      delete opcion.visualMap;
      const mezclar = (desde, hasta, fraccion) => {
        const canal = (a, b) => Math.round(
          a + (b - a) * fraccion).toString(16).padStart(2, "0");
        return "#" + canal(desde[0], hasta[0]) +
          canal(desde[1], hasta[1]) + canal(desde[2], hasta[2]);
      };
      for (const serie of series) {
        if (!serie || serie.type !== "map") continue;
        const valores = [].concat(serie.data || [])
          .map((d) => d && Number(d.value))
          .filter((v) => Number.isFinite(v));
        const minimo = Math.min(0, ...valores);
        const maximo = Math.max(1, ...valores);
        for (const dato of [].concat(serie.data || [])) {
          if (!dato || typeof dato !== "object" ||
              !Number.isFinite(Number(dato.value))) continue;
          const fraccion = maximo > minimo
            ? (Number(dato.value) - minimo) / (maximo - minimo)
            : 1;
          dato.itemStyle = Object.assign({}, dato.itemStyle, {
            areaColor: mezclar([226, 232, 240], [21, 94, 117],
                               Math.min(Math.max(fraccion, 0), 1)),
            borderColor: "#94a3b8",
          });
        }
      }
    }
    series.forEach((serie, indice) => {
      if (!serie || typeof serie !== "object") return;
      const color = paletaClara[indice % paletaClara.length];
      if (serie.label) {
        serie.label = Object.assign({}, serie.label,
          { color: "#1c2b33", fontSize: 20 });
      }
      if (serie.type === "line" || serie.type === "bar" ||
          serie.type === "scatter") {
        serie.itemStyle = Object.assign({}, serie.itemStyle,
          { color });
        serie.lineStyle = Object.assign({}, serie.lineStyle,
          { color, width: 4, opacity: 1 });
        if (serie.type === "line") serie.symbolSize = 11;
      }
      if (serie.type === "map") {
        serie.itemStyle = Object.assign({}, serie.itemStyle,
          { areaColor: "#f1f5f9", borderColor: "#94a3b8" });
        if (serie.label) serie.label.fontSize = 16;
      }
      /* Atenuados de pantalla (cruce/periodo no elegido) a
         opacidad legible en papel: el elegido sigue marcado en
         ámbar y la leyenda escrita manda en las cifras. */
      for (const dato of [].concat(serie.data || [])) {
        if (dato && typeof dato === "object" && dato.itemStyle &&
            typeof dato.itemStyle.opacity === "number" &&
            dato.itemStyle.opacity < 0.85) {
          dato.itemStyle.opacity = 0.85;
        }
        if (dato && typeof dato === "object" &&
            typeof dato.symbolSize === "number") {
          dato.symbolSize = Math.max(dato.symbolSize * 2, 11);
        }
      }
    });
    /* Tamaño temporal según el aspecto de la tarjeta: un lienzo
       fijo 1000x600 dejaba el mapa diminuto en su caja y las
       etiquetas de la tendencia a mitad de tamaño relativo. */
    const anchoTemp = Math.round(Math.min(Math.max(
      (grafico.getWidth() || 500) * 2.2, 700), 1200));
    const altoTemp = Math.round(Math.min(Math.max(
      (grafico.getHeight() || 300) * 2.2, 420), 700));
    const nodo = document.createElement("div");
    nodo.style.cssText = "position:fixed;left:-10000px;top:0;" +
      "width:" + anchoTemp + "px;height:" + altoTemp +
      "px;background:#ffffff";
    document.body.appendChild(nodo);
    let temporal = null;
    try {
      temporal = window.echarts.init(nodo, null,
        { renderer: "canvas", width: anchoTemp, height: altoTemp });
      temporal.setOption(opcion);
      return temporal.getDataURL({
        type: "png", pixelRatio: 1.5, backgroundColor: "#ffffff",
      });
    } finally {
      if (temporal) temporal.dispose();
      nodo.remove();
    }
  }
  function capturarImagenesGraficos(formato) {
    const preparacion = exportacionPanel.preparacion || {};
    const ocultadas = new Set((preparacion.personales &&
      preparacion.personales.ocultadas) || []);
    const incluir = $("exportar-incluir-personales");
    const incluyendo = Boolean(incluir && incluir.checked);
    const oscuro = document.documentElement.dataset.temaEfectivo ===
      "oscuro";
    const imagenes = [];
    for (const grafico of PD.graficos || []) {
      const pieza = piezaPorId(grafico.__piezaId);
      if (!pieza || pieza.tipo !== "grafico") continue;
      const receta = (pieza.opciones &&
        pieza.opciones.arranque) || {};
      const columnaX = pieza.datos && pieza.datos.columna_x;
      if (!incluyendo && (ocultadas.has(receta.columna) ||
          ocultadas.has(columnaX))) {
        continue;
      }
      try {
        let url = null;
        if (formato === "png" || formato === "html") {
          try {
            url = capturarGraficoEnClaro(grafico);
          } catch (e) {
            /* En claro, la captura de pantalla sigue valiendo;
               en oscuro no: iría ilegible sobre papel y la
               pieza va sin imagen declarada. */
            if (oscuro) throw e;
          }
        }
        if (!url) {
          url = grafico.getDataURL({
            type: "png", pixelRatio: 2,
            backgroundColor: formato !== "pdf" || !oscuro
              ? "#ffffff" : "#242a32",
          });
        }
        if (url && url.length <= 3400000) {
          imagenes.push({ pieza_id: pieza.id, png_base64: url });
        }
      } catch (e) { /* sin imagen: cifras exactas declaradas */ }
    }
    return imagenes;
  }
  async function exportarDocumentoPanel() {
    const dialogo = $("dialogo-exportar-panel");
    if (exportacionPanel.trabajando ||
        !exportacionPanel.preparacion) return;
    const formato = formatoExportar();
    const formatoDatos = formatoDatosExportar();
    const nombreFormato = formato === "png"
      ? "la imagen PNG" : formato === "html" ? "el HTML"
      : formato === "datos"
        ? (formatoDatos === "xlsx" ? "el Excel" : "el CSV")
        : "el PDF";
    const titulo = $("exportar-titulo").value.trim();
    if (!titulo) {
      errorExportar("Pon un título al documento antes de " +
        "exportar " + nombreFormato + ": no se ha generado nada.");
      $("exportar-titulo").focus({ preventScroll: true });
      return;
    }
    errorExportar("");
    exportacionPanel.trabajando = true;
    const control = new AbortController();
    exportacionPanel.control = control;
    dialogo.setAttribute("aria-busy", "true");
    $("exportar-cancelar").textContent = "Cancelar la exportación";
    /* Corrección 10 F8 G4 p.2/3: el foco va visible a «Cancelar
       la exportación» ANTES de deshabilitar inputs y confirmar.
       Deshabilitar el botón enfocado («Exportar HTML» y demás
       formatos) echaba el foco a BODY durante «Generando…», sin
       foco visible y fuera de la trampa; Escape cancelaba y el
       foco seguía en BODY hasta pulsar Tab. */
    enfocarVisible($("exportar-cancelar"));
    for (const nodo of dialogo.querySelectorAll(
        "input, #exportar-confirmar")) {
      nodo.disabled = true;
    }
    $("exportar-estado").textContent = formato === "png"
      ? "Generando la imagen PNG… Puedes cancelar; no se " +
        "descargará nada hasta que termine."
      : formato === "html"
        ? "Generando el HTML… Puedes cancelar; no se " +
          "descargará nada hasta que termine."
        : formato === "datos"
          ? (formatoDatos === "xlsx"
            ? "Generando el Excel… Puedes cancelar; no se " +
              "descargará nada hasta que termine."
            : "Generando el CSV… Puedes cancelar; no se " +
              "descargará nada hasta que termine.")
          : "Generando el PDF… Puedes cancelar; no se " +
            "descargará nada hasta que termine.";
    anunciar(formato === "png"
      ? "Generando la imagen PNG de esta vista…"
      : formato === "html"
        ? "Generando el HTML de esta vista…"
        : formato === "datos"
          ? (formatoDatos === "xlsx"
            ? "Generando el Excel del detalle visible…"
            : "Generando el CSV del detalle visible…")
          : "Generando el PDF de esta vista…");
    const viejos = $("exportar-confirmar-viejos");
    const incluir = $("exportar-incluir-personales");
    try {
      const respuesta = await fetch(
        rutaExportarPanel(formato === "png"
          ? "/exportar-png" : formato === "html"
            ? "/exportar-html" : formato === "datos"
              ? "/exportar-datos" : "/exportar-pdf"), {
          method: "POST",
          headers: Object.assign(
            { "Content-Type": "application/json" },
            csrfServidor ? { "X-CSRF-Token": csrfServidor } : {}),
          body: JSON.stringify(cuerpoExportarPanel({
            titulo,
            confirmar_datos_viejos: Boolean(viejos && viejos.checked),
            incluir_personales: Boolean(incluir && incluir.checked),
            formato_datos: formatoDatos,
            imagenes: formato === "datos" ? []
              : capturarImagenesGraficos(formato),
          })),
          signal: control.signal,
        });
      if (!respuesta.ok) {
        const datos = await respuesta.json().catch(() => null);
        const texto = datos && (datos.detalle || datos.detail);
        /* Corrección 11 F8 G4 p.13: el estado viaja con el
           error para enseñar solo el detalle llano de un
           rechazo del servidor (4xx); un 5xx no enseña su
           texto técnico. */
        const fallo = new Error(texto && typeof texto === "string"
          ? texto
          : "Algo ha fallado y no se ha generado " +
            nombreFormato + ". Inténtalo de nuevo.");
        fallo.estadoHttp = respuesta.status;
        throw fallo;
      }
      const cabecera = respuesta.headers.get(
        "Content-Disposition") || "";
      const coincidencia = cabecera.match(
        /filename\*=UTF-8''([^;]+)/) ||
        cabecera.match(/filename="([^"]+)"/);
      const nombre = coincidencia
        ? decodeURIComponent(coincidencia[1])
        : (formato === "png" ? "panel.png"
          : formato === "html" ? "panel.html"
          : formato === "datos"
            ? (formatoDatos === "xlsx" ? "panel.xlsx"
              : "panel.csv")
            : "panel.pdf");
      /* Progreso B solo medido (corrección G2 p.8): bytes de
         verdad recibidos y porcentaje solo si el total viaja en
         Content-Length; nada estimado durante la generación. */
      let blob;
      const totalBytes = Number(
        respuesta.headers.get("Content-Length")) || 0;
      if (respuesta.body && respuesta.body.getReader) {
        const lector = respuesta.body.getReader();
        const trozos = [];
        let recibidos = 0;
        for (;;) {
          const { done, value } = await lector.read();
          if (done) break;
          trozos.push(value);
          recibidos += value.length;
          $("exportar-estado").textContent =
            "Recibiendo el archivo: " +
            recibidos.toLocaleString("es-ES") + " bytes" +
            (totalBytes
              ? " de " + totalBytes.toLocaleString("es-ES") +
                " (" + Math.floor(recibidos * 100 / totalBytes) +
                " % medido)"
              : "") + ". Puedes cancelar; no se descargará " +
            "nada hasta que termine.";
        }
        blob = new Blob(trozos, {
          type: respuesta.headers.get("Content-Type") || "" });
      } else {
        blob = await respuesta.blob();
      }
      const enlace = document.createElement("a");
      enlace.href = URL.createObjectURL(blob);
      enlace.download = nombre;
      document.body.appendChild(enlace);
      enlace.click();
      enlace.remove();
      URL.revokeObjectURL(enlace.href);
      exportacionPanel.cierreAnunciado = true;
      if (dialogo.open) dialogo.close();
      mensaje("mensaje-informes",
        (formato === "png" ? "Imagen PNG exportada: «"
          : formato === "html" ? "HTML exportado: «"
          : formato === "datos"
            ? (formatoDatos === "xlsx" ? "Excel exportado: «"
              : "CSV exportado: «")
            : "PDF exportado: «") + nombre +
        (formato === "datos"
          ? "», con el detalle completo filtrado y su " +
            "declaración de recorte, procedencia, frescura y " +
            "total en el propio archivo. Es un archivo local " +
            "para trabajar los datos o enviar a otra persona: " +
            "verá exactamente esta vista congelada."
          : "», con el recorte, la procedencia y la frescura " +
            "impresos. Es un archivo local para enviar a otra " +
            "persona, que verá exactamente esta vista " +
            "congelada" +
            (formato === "png" ? ", o pegar en un correo."
              : formato === "html"
                ? " y abrir en cualquier navegador, sin red."
                : " o imprimir.")) +
        " Queda registrado en la actividad del proyecto.",
        "exito");
      anunciar((formato === "png" ? "Imagen PNG exportada: "
        : formato === "html" ? "HTML exportado: "
        : formato === "datos"
          ? (formatoDatos === "xlsx" ? "Excel exportado: "
            : "CSV exportado: ")
          : "PDF exportado: ") + nombre +
        ". Queda registrado en la actividad del proyecto.");
    } catch (error) {
      if (error && error.name === "AbortError") {
        $("exportar-estado").textContent =
          "Exportación cancelada: no se ha descargado nada y tu " +
          "vista queda como estaba. Si cancelaste justo cuando " +
          "terminaba de generarse, revisa la actividad del " +
          "proyecto por si quedó registrada.";
        anunciar("Exportación cancelada: no se ha descargado " +
          "nada.");
      } else {
        $("exportar-estado").textContent = "";
        /* Corrección 10 F8 G4 p.2/3/13: el error de generación
           recibe el foco visible, como el de preparación.
           Corrección 11 p.13: en llano español con qué hacer,
           sin «Failed to fetch» ni texto técnico: sin
           respuesta o con fallo del servidor se dice qué
           comprobar; el detalle llano de un rechazo (4xx) se
           enseña tal cual, que ya dice qué corregir. */
        const textoError = "No se ha podido generar " +
          nombreFormato + ": " + detalleErrorLlano(error) +
          " No se ha descargado nada y tu vista queda como estaba.";
        errorExportar(textoError, true);
        anunciar(textoError);
      }
    } finally {
      exportacionPanel.trabajando = false;
      exportacionPanel.control = null;
      dialogo.removeAttribute("aria-busy");
      for (const nodo of dialogo.querySelectorAll("input")) {
        nodo.disabled = false;
      }
      $("exportar-cancelar").textContent = "Cancelar";
      if (dialogo.open) actualizarBotonExportar();
      /* Corrección 10 F8 G4 p.2/3: guarda anti-BODY. Cancelado
         o hecho el foco ya está visible (Cancelar o «Exportar»
         al cerrar); si por cualquier vía quedó en BODY con el
         diálogo abierto, vuelve visible a «Cancelar» sin
         necesitar Tab para recuperarlo. */
      if (dialogo.open &&
          (!document.activeElement ||
           document.activeElement === document.body)) {
        enfocarVisible($("exportar-cancelar"));
      }
    }
  }
  function enlazarExportarPanel() {
    const boton = $("dashboard-exportar");
    const dialogo = $("dialogo-exportar-panel");
    if (!boton || !dialogo || boton.dataset.enlazadoExportar) return;
    boton.dataset.enlazadoExportar = "1";
    boton.addEventListener("click", abrirExportarPanel);
    $("exportar-confirmar").addEventListener("click",
      exportarDocumentoPanel);
    for (const radio of dialogo.querySelectorAll(
        'input[name="exportar-formato"]')) {
      radio.addEventListener("change", () => {
        if (exportacionPanel.preparacion) {
          pintarPreparacionExportar(
            exportacionPanel.preparacion, true);
        } else {
          actualizarBotonExportar();
        }
      });
    }
    $("exportar-cancelar").addEventListener("click", () => {
      if (exportacionPanel.trabajando &&
          exportacionPanel.control) {
        exportacionPanel.control.abort();
        return;
      }
      if (dialogo.open) dialogo.close();
    });
    $("exportar-titulo").addEventListener("input",
      actualizarBotonExportar);
    dialogo.addEventListener("cancel", (evento) => {
      /* Escape generando: cancela la generación, no cierra a
         medias; el siguiente Escape ya cierra sin exportar. */
      if (exportacionPanel.trabajando &&
          exportacionPanel.control) {
        evento.preventDefault();
        exportacionPanel.control.abort();
      }
    });
    dialogo.addEventListener("close", () => {
      exportacionPanel.secuencia += 1;
      exportacionPanel.nombrePrevistoSecuencia += 1;
      if (exportacionPanel.control) {
        exportacionPanel.control.abort();
      }
      const destino = $("dashboard-exportar");
      if (destino && document.body.contains(destino)) {
        destino.focus({ preventScroll: true });
      }
      if (!exportacionPanel.cierreAnunciado) {
        anunciar("Ventana de exportar cerrada sin exportar; tu " +
          "vista queda como estaba.");
      }
      exportacionPanel.cierreAnunciado = false;
    });
  }
  function enlazar() {
    const editar = $("dashboard-editar");
    if (!editar || editar.dataset.enlazado) return;
    editar.dataset.enlazado = "1";
    /* Corrección 2 G6 F3 (parcial 6): la pastilla minimizada se
       aparta del foco al tabular (focusin) y cuando el
       desplazamiento que trae el foco a la vista lo mete bajo
       ella (scroll, también el de ratón con foco puesto). */
    document.addEventListener("focusin",
      apartarGuiaMinimizadaDelFoco);
    window.addEventListener("scroll",
      apartarGuiaMinimizadaDelFoco,
      { capture: true, passive: true });
    editar.addEventListener("click", () => {
      // Salir de editar guarda y cierra la sesión (sin autosave
      // mientras se edita y sin sesión abierta en la vista normal).
      if (PD.editando) salirEdicion(true);
      else entrarEdicion();
    });
    $("dashboard-guardar-sesion").addEventListener("click", async () => {
      if (await guardarSesion()) {
        pintarTodo();
        anunciar("Guardado. Deshacer de esta sesión se ha cerrado: " +
          "para volver atrás, restaura una versión pasada.");
      }
    });
    $("dashboard-guardar-salir").addEventListener("click", () =>
      salirEdicion(true));
    $("dashboard-salir-sin-guardar").addEventListener("click", () =>
      salirEdicion(false));
    $("dashboard-restaurar-version").addEventListener("click", () =>
      accionPanel("historial"));
    $("dashboard-anadir").addEventListener("click", abrirCatalogo);
    document.querySelectorAll("[data-menu-dashboard]").forEach((boton) =>
      boton.addEventListener("click", (evento) => {
        evento.stopPropagation();
        abrirMenuDashboard(boton.dataset.menuDashboard, boton);
      }));
    document.addEventListener("click", (evento) => {
      if (!evento.target.closest(".menu-flotante")) cerrarMenus();
    });
    /* F8 G4 (2.4.11): tabular fuera de un menú abierto lo cierra,
       para que el foco nunca quede tapado bajo el flotante
       (propuestas tapaba «Comprobar R» y «De dónde sale»). El
       foco sigue su camino; no se devuelve ni se atrapa. */
    document.addEventListener("focusin", (evento) => {
      if (PD.menuAbiertoId) {
        const menu = $("menu-dashboard-" + PD.menuAbiertoId);
        const dentro = menu && menu.contains(evento.target);
        const enAbridor = PD.menuAbiertoPor &&
          (PD.menuAbiertoPor === evento.target ||
           PD.menuAbiertoPor.contains(evento.target));
        if (!dentro && !enAbridor) cerrarMenus();
      }
      if (PD.filtrosAbiertos.size &&
          !evento.target.closest(".filtro-categoria")) {
        cerrarFiltrosCategoria();
      }
    });
    /* Foco dentro de viewport en diálogos con scroll propio
       (corrección 3 F8 G4 p.2/3): al ciclar Tab en Exportar o
       en el editor/centro de avisos, el enfocado se trae a la
       vista dentro de su diálogo, sin mover la página. */
    document.addEventListener("focusin", (evento) => {
      const destino = evento.target;
      if (!destino || !destino.closest ||
          !destino.closest("#dialogo-exportar-panel, " +
            "#dialogo-aviso-editor, #dialogo-centro-avisos")) return;
      const caja = destino.getBoundingClientRect();
      if (caja.bottom < 0 || caja.top > window.innerHeight ||
          caja.right < 0 || caja.left > window.innerWidth) {
        destino.scrollIntoView({ block: "center",
          inline: "nearest", behavior: "instant" });
      }
    });
    $("dashboard-arranque").addEventListener("click", () =>
      componerDesdeSalida(null));
    const botonConfirmarAct = $("actualizar-ahora-confirmar");
    if (botonConfirmarAct) botonConfirmarAct.addEventListener(
      "click", () => {
        /* La acción lee las contraseñas de los campos del diálogo:
           tiene que correr ANTES de cerrar, porque cerrar los
           borra. Cerrar va en finally para que los campos queden
           borrados en el mismo tick también si la acción lanza;
           el secreto no se guarda en ningún sitio, solo viaja en
           el cuerpo de la petición que lanza la acción. */
        const accion = confirmarActualizacionPendiente;
        try {
          if (accion) accion();
        } finally {
          cerrarDialogoActualizar();
        }
      });
    const botonCancelarAct = $("actualizar-ahora-cancelar");
    if (botonCancelarAct) botonCancelarAct.addEventListener(
      "click", () => {
        cerrarDialogoActualizar();
        anunciar("Actualización cancelada: no se ha traído ni " +
          "recalculado nada.");
        const boton = document.querySelector("[data-actualizar-ahora]");
        if (boton) enfocarVisible(boton);
      });
    /* Corrección 9 F8 G4 p.3: Escape en «Actualizar ahora» hace
       lo mismo que su botón Cancelar (limpia las contraseñas,
       anuncia y devuelve el foco); cerrar por el cancel nativo
       sin más dejaba las contraseñas en los campos. */
    $("dialogo-actualizar-ahora").addEventListener("cancel",
      (evento) => {
        evento.preventDefault();
        cerrarDialogoActualizar();
        anunciar("Actualización cancelada: no se ha traído ni " +
          "recalculado nada.");
        const boton = document.querySelector("[data-actualizar-ahora]");
        if (boton) enfocarVisible(boton);
      });
    const botonLlegadaAct = $("actualizar-ahora-llegada");
    if (botonLlegadaAct) botonLlegadaAct.addEventListener(
      "click", () => {
        cerrarDialogoActualizar();
        if (typeof mostrarEtapa === "function") mostrarEtapa("llegada");
      });
    const botonEjecutar = $("dashboard-ejecutar");
    if (botonEjecutar) botonEjecutar.addEventListener("click", () => {
      /* Corrección 10 F8 G4 p.2/3 (vecino): con aria-disabled el
         clic en curso se rechaza en llano, sin reejecutar. */
      if (botonEjecutar.getAttribute("aria-disabled") === "true") {
        anunciar("Ya se está ejecutando o actualizando: espera " +
          "a que termine.");
        return;
      }
      if (typeof ejecutarTransformacion === "function") {
        ejecutarTransformacion();
      }
    });
    for (const id of ["dashboard-propuestas-boton",
                      "dashboard-propuestas-edicion"]) {
      $(id).addEventListener("click", (evento) => {
        evento.stopPropagation();
        const menu = $("menu-dashboard-calcular");
        if (abrirMenuDashboard("calcular", $(id))) {
          const primera = menu.querySelector(
            "[data-aceptar-propuesta],[data-componer-salida]");
          if (primera) primera.focus();
        }
      });
    }
    $("dashboard-traer-catalogo").addEventListener("click", () => {
      cerrarMenus();
      if (!PD.editando) $("dashboard-editar").click();
      abrirCatalogo();
    });
    $("dashboard-repetir-visita").addEventListener("click", () => {
      cerrarMenus();
      abrirGuia(true);
    });
    document.querySelectorAll("[data-historico-panel]").forEach((boton) =>
      boton.addEventListener("click", () => abrirHistoricoPanel(boton)));
    $("dashboard-borrar-todo").addEventListener("click", borrarTodoPanel);
    $("dashboard-panel-blanco").addEventListener("click", crearPanelEnBlanco);
    $("modificar-panel-blanco").addEventListener("click", crearPanelEnBlanco);
    $("modificar-borrar-todo").addEventListener("click", borrarTodoPanel);
    $("procedencia-flotante-cerrar").addEventListener("click",
      cerrarProcedencia);
    /* Procedencia/fuentes y menús atrapan en el manejador
       común de abajo (corrección 7 F8 G4 p.3), con prioridad
       por capas y cediendo ante un modal abierto encima. */
    $("dialogo-exportar-panel").addEventListener("keydown",
      (evento) => atraparTabEn($("dialogo-exportar-panel"), evento));
    /* Corrección 5 F8 G4 p.2/3: «Añadir una pieza» sin parada
       BODY invisible en el ciclo Tab (misma trampa que el
       centro de avisos; Escape y retorno exactos intactos). */
    document.addEventListener("keydown",
      (evento) => tabularSinSaltoEn(
        $("dialogo-catalogo-dashboard"), evento));
    /* Corrección 6 F8 G4 p.3: «Salir sin guardar» pasaba por
       BODY entre «Descartar y salir» y «Seguir editando» en Tab
       y Mayús+Tab. Auditoría de la misma pieza: confirmar,
       historial, plantillas y actualizar-ahora tampoco tenían
       trampa y el ciclo nativo les dejaba la misma parada
       invisible. Misma trampa del centro: Tab/Mayús+Tab entre
       controles reales envolviendo, sin BODY, entrada, Escape
       y retorno exactos intactos. Exportar, detalle-cifra y
       protección ya tenían la suya y cumplen: no se tocan. */
    for (const idDialogo of ["dialogo-salir-sin-guardar",
                             "dialogo-confirmar-dashboard",
                             "dialogo-historial-panel",
                             "dialogo-plantillas-panel",
                             "dialogo-actualizar-ahora"]) {
      document.addEventListener("keydown",
        (evento) => tabularSinSaltoEn($(idDialogo), evento));
    }
    /* Corrección 7 F8 G4 p.3/19: inventario entero de
       flotantes sin <dialog> modal, una trampa común con
       prioridad por capas. Con un modal abierto manda su
       trampa (confirmar sobre el editor, detalle sobre la
       ampliada) y aquí no se toca nada; si no, Tab envuelve
       dentro de la capa abierta sin pasar por BODY ni por la
       página de detrás: vista ampliada/pantalla completa,
       editor «Modificar pieza», procedencia/fuentes/histórico,
       comparar, guía expandida (minimizada va en flujo, sin
       trampa), menú abierto y filtro de categoría. Escape y
       retorno exacto de cada capa, como ya estaban. */
    document.addEventListener("keydown", (evento) => {
      if (evento.key !== "Tab" || evento.defaultPrevented) return;
      if (document.querySelector("dialog:modal")) return;
      const ampliada = document.querySelector(
        ".pieza-dashboard.vista-ampliada") ||
        (document.fullscreenElement &&
         document.fullscreenElement.classList &&
         document.fullscreenElement.classList.contains(
           "pieza-dashboard")
          ? document.fullscreenElement : null);
      if (ampliada) { tabularSinSaltoEn(ampliada, evento); return; }
      const inspector = $("dialogo-modificar-pieza");
      if (inspector && inspector.open) {
        tabularSinSaltoEn(inspector, evento); return;
      }
      const procedencia = $("dashboard-procedencia-flotante");
      if (procedencia && !procedencia.hidden) {
        tabularSinSaltoEn(procedencia, evento); return;
      }
      if (PD.compararAbierta) {
        const ventana = document.querySelector(
          "[data-comparar-ventana]:not([hidden])");
        if (ventana) { tabularSinSaltoEn(ventana, evento); return; }
      }
      const guia = $("dashboard-guia");
      if (guia && !guia.hidden && !PD.guiaMinimizada) {
        tabularSinSaltoEn(guia, evento); return;
      }
      if (PD.menuAbiertoId) {
        const menu = $("menu-dashboard-" + PD.menuAbiertoId);
        if (menu && !menu.hidden) {
          tabularSinSaltoEn(menu, evento); return;
        }
      }
      if (PD.filtrosAbiertos.size) {
        const panel = document.querySelector(
          ".filtro-categoria-panel:not([hidden])");
        const zonaFiltro = panel &&
          panel.closest(".filtro-categoria");
        if (zonaFiltro) tabularSinSaltoEn(zonaFiltro, evento);
      }
    });
    $("dashboard-deshacer").addEventListener("click", deshacer);
    const botonAccesibilidad = $("dashboard-accesibilidad");
    if (botonAccesibilidad) {
      botonAccesibilidad.addEventListener("click",
        abrirDeclaracionAccesibilidad);
    }
    enlazarExportarPanel();
    enlazarEditorAviso();
    enlazarCentroAvisos();
    $("dashboard-nombre-panel").addEventListener("change", (evento) => {
      const nombre = evento.target.value.trim();
      if (!nombre) return;
      PD.panel.nombre = nombre;
      // En edición queda sin guardar hasta «Guardar»; fuera, como antes.
      programarGuardado("Renombrar panel");
      pintarPestanas();
      pintarEstadoSesion();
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
    $("modificar-pieza-cerrar").addEventListener("click", cerrarInspector);
    $("modificar-pieza-guardar-panel").addEventListener("click", async () => {
      if (!await guardarModificar()) return;
      if (await guardarSesion()) {
        pintarTodo();
        anunciar("Panel guardado. Deshacer de esta sesión se ha " +
          "cerrado: para volver atrás, restaura una versión pasada.");
      }
    });
    $("modificar-pieza-deshacer").addEventListener("click", () => {
      cerrarInspector();
      deshacer();
    });
    document.addEventListener("keydown", (evento) => {
      if (evento.key === "Escape") {
        const dialogoAbierto = document.querySelector(
          "#dialogo-catalogo-dashboard[open], " +
          "#dialogo-plantillas-panel[open], " +
          "#dialogo-historial-panel[open], " +
          "#dialogo-detalle-cifra[open]");
        if (dialogoAbierto) {
          /* Esc cierra el catálogo (y demás diálogos del panel)
             siempre, sin depender del cancel nativo.
             Corrección 7 F8 G4 p.3: el retorno es a quien lo
             abrió (historial volvía a «Añadir una pieza» en vez
             de a «Restaurar una versión…»); «Añadir» solo como
             respaldo del catálogo en edición. */
          evento.preventDefault();
          const abridor = dialogoAbierto._focoAbridor;
          dialogoAbierto.close();
          const destino = destinoRetornoDialogo(abridor) ||
            (PD.editando ? $("dashboard-anadir") : null);
          if (destino) enfocarVisible(destino);
          else devolverFocoSinCaerEnBody(abridor, null);
          return;
        }
        /* Corrección 7 F8 G4 p.3: con un modal abierto encima
           (confirmar «Borrar todo» sobre el editor, salir sin
           guardar, aviso, exportar…), Escape es suyo y no cierra
           las capas de debajo: antes cerraba también el editor y
           el foco caía a BODY. Corrección 9: el Escape del modal
           lo despacha el manejador central de interfaz.html en
           captura (su cancel, igual que Cancelar, con retorno
           exacto) y no llega aquí; esta guarda queda de respaldo. */
        if (document.querySelector("dialog:modal")) return;
        const procedencia = $("dashboard-procedencia-flotante");
        if (procedencia && !procedencia.hidden) {
          /* Corrección 10 F8 G4 p.3 (vecino QA): con la
             comparación contra foto abierta dentro de la
             procedencia, Escape cierra solo esa capa superior y
             la procedencia sigue; el siguiente Escape ya la
             cierra con su retorno de siempre. */
          if (salirComparacionFoto(procedencia)) return;
          cerrarProcedencia();
          return;
        }
        /* Corrección 9 F8 G4 p.3: comparar cierra con Escape en
           la cadena común, no solo con el foco dentro de su
           ventana; retorno a su botón-resumen, igual que
           Cancelar. */
        if (PD.compararAbierta && PD.cerrarComparar) {
          PD.cerrarComparar();
          return;
        }
        const inspector = $("dialogo-modificar-pieza");
        if (inspector && inspector.open) {
          cerrarInspector();
          return;
        }
        /* Salir de la vista ampliada va antes que la guía
           (parcial vecino re-QA2 0.11.125): la guía de primera
           visita nace visible y consumía Escape, así que la
           ampliada no salía pese a prometer «(Esc)». La guía
           puede tapar un momento; no atrapar la salida. */
        if (document.querySelector(".pieza-dashboard.vista-ampliada")) {
          salirPantallaCompleta();
          anunciar("Has salido de la vista ampliada.");
          return;
        }
        /* F8 G4: la guía no se salta con Escape, pero tampoco
           consume el Escape de las capas abiertas encima: con la
           guía minimizada (pastilla visible) los menús no se
           cerraban ni devolvían el foco. Menú y filtro van antes. */
        if (PD.menuAbiertoId) {
          cerrarMenus(true);
          return;
        }
        if (PD.filtrosAbiertos.size) {
          const columna = [...PD.filtrosAbiertos][0];
          cerrarFiltrosCategoria();
          devolverFocoSinCaerEnBody(document.querySelector(
            '[data-filtro-categoria-boton="' +
            CSS.escape(columna) + '"]'), null);
          return;
        }
        /* Corrección 9 F8 G4 p.3/15: la guía expandida es la
           capa que queda y Escape la minimiza, igual que su
           botón Minimizar (no la salta: «Mostrar» vuelve al
           mismo paso y recibe el foco). Las capas de encima ya
           consumieron su Escape antes en esta cadena. */
        const guia = $("dashboard-guia");
        if (guia && !guia.hidden && !PD.guiaMinimizada) {
          minimizarGuia();
          return;
        }
        cerrarMenus();
        return;
      }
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
      if ((evento.ctrlKey || evento.metaKey) && evento.key.toLowerCase() === "s") {
        evento.preventDefault();
        if (PD.editando) {
          guardarSesion().then((ok) => {
            if (ok) anunciar("Guardado. Deshacer de esta sesión cerrado.");
          });
        }
        return;
      }
      if (document.querySelector("dialog[open]")) return;
      if (evento.key.toLowerCase() === "e" && !evento.ctrlKey &&
          !evento.altKey && !evento.metaKey) {
        /* E editando sale guardando (retorno a «Editar ▾»);
           sin editar entra con foco en la barra de edición. */
        if (PD.editando) editar.click();
        else entrarEdicion(true);
      }
      else if (evento.key === "+" && PD.editando) { abrirCatalogo(); }
      else if (evento.key === "Delete" && PD.editando &&
          piezaDelAtajo()) {
        /* Sobre la enfocada, no la elegida (parcial 4 QA Grupo 6
           F3): con el foco en el asa de la medida, Supr quitaba
           el desglose elegido y encima sin anuncio. Anuncia igual
           que el botón «Quitar» de la pieza. */
        const pieza = piezaPorId(piezaDelAtajo());
        if (!pieza) return;
        if (pieza.bloqueada) {
          const textoBloqueada = "«" + pieza.titulo +
            "» está bloqueada: desbloquéala primero para quitarla.";
          mensaje("mensaje-informes", textoBloqueada, "fallo");
          anunciar(textoBloqueada);
          return;
        }
        PD.seleccionada = pieza.id;
        quitarPieza(pieza.id);
        anunciar("«" + pieza.titulo +
          "» quitada. Puedes deshacerlo con «Deshacer» o Ctrl+Z " +
          "en esta sesión de edición.");
      } else if ((evento.ctrlKey || evento.metaKey) &&
          evento.key.toLowerCase() === "d" && PD.editando &&
          piezaDelAtajo()) {
        evento.preventDefault();
        const idPieza = piezaDelAtajo();
        PD.seleccionada = idPieza;
        const boton = document.querySelector(
          '[data-duplicar-pieza="' + CSS.escape(idPieza) + '"]');
        if (boton) boton.click();
        else duplicarPieza(idPieza);
      }
    });
    /* D6 QA ciega 0.11.105: si la barra del dashboard envuelve
       a dos filas (guardado automático, aviso) o la banda R
       aparece, el lienzo baja y el detalle quedaba cortado al
       fondo de 1366×768. Al cambiar el alto de lo que hay
       encima, la celda se recalcula y el armazón vuelve a
       caber entero en una pantalla. */
    if (window.ResizeObserver) {
      const altosPrevios = new Map();
      let temporizadorAlto = null;
      const observadorAlto = new ResizeObserver((entradas) => {
        let cambia = false;
        for (const entrada of entradas) {
          const alto = entrada.contentRect.height;
          const previo = altosPrevios.get(entrada.target);
          altosPrevios.set(entrada.target, alto);
          if (previo !== undefined && Math.abs(alto - previo) >= 4) {
            cambia = true;
          }
        }
        if (!cambia) return;
        clearTimeout(temporizadorAlto);
        temporizadorAlto = setTimeout(() => {
          const etapa = $("etapa-informes");
          if (PD.panel && !PD.editando && etapa &&
              etapa.classList.contains("visible") &&
              !document.querySelector(".pieza-dashboard.vista-ampliada")) {
            ajustarCeldaLienzo($("dashboard-lienzo"));
          }
        }, 120);
      });
      for (const selector of [".barra-dashboard",
                              "#dashboard-contexto",
                              "#dashboard-banda-r"]) {
        const nodo = document.querySelector(selector);
        if (nodo) observadorAlto.observe(nodo);
      }
    }
    let temporizadorResize = null;
    window.addEventListener("resize", () => {
      for (const grafico of PD.graficos) { try { grafico.resize(); } catch (e) { /* fuera */ } }
      requestAnimationFrame(ajustarTotalesVisibles);
      /* La celda de lectura depende del alto de la ventana: sin
         repintar, pasar de 1366×768 a una pantalla mayor dejaba
         los gráficos diminutos de la ventana pequeña (F2-20). */
      clearTimeout(temporizadorResize);
      temporizadorResize = setTimeout(() => {
        const etapa = $("etapa-informes");
        /* Con vista ampliada/pantalla completa no se repinta el
           lienzo: duplicaba la pieza y el icono dejaba de salir. */
        if (document.querySelector(".pieza-dashboard.vista-ampliada") ||
            document.fullscreenElement) return;
        if (PD.panel && !PD.editando && etapa &&
            etapa.classList.contains("visible")) {
          pintarLienzo();
        }
      }, 250);
    });
    document.addEventListener("fullscreenchange", () => {
      /* T5: salir con el icono, el botón o Esc devuelve la pieza a
         su hueco y el foco al icono que la amplió. */
      if (!document.fullscreenElement && tarjetaPantallaCompleta) {
        ultimaSalidaCompleta = Date.now();
        const icono = tarjetaPantallaCompleta.querySelector("[data-completa]");
        tarjetaPantallaCompleta = null;
        /* Corrección 6 F8 G4 p.3: el icono que amplió vuelve
           enfocado y dentro de viewport (quedaba en y=3979). */
        if (icono) enfocarVisible(icono);
      }
      requestAnimationFrame(() => {
        for (const grafico of PD.graficos) {
          try { grafico.resize(); } catch (e) { /* fuera */ }
        }
      });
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
    /* Corrección 4 G1 F3 (parcial 15): el banner de mensajes
       flota abajo y puede aparecer sin repintar la barra (éxito
       o fallo ajenos al recálculo); si la guía está visible se
       recoloca para no tapar su texto, igual que pintarFiltros
       hace con el aviso de la vez anterior y el error de rango. */
    const cajaMensajes = $("mensaje-informes");
    if (cajaMensajes) {
      new MutationObserver(() => {
        const guia = $("dashboard-guia");
        if (!guia || guia.hidden) return;
        if (!(cajaMensajes.textContent || "").trim()) return;
        requestAnimationFrame(() => {
          if (guia.hidden) return;
          if (PD.guiaMinimizada) {
            posicionarGuia(null);
            return;
          }
          const paso = pasosGuia()[PD.guiaPaso];
          posicionarGuia(paso ? destacarGuia(paso[2], false) : null);
        });
      }).observe(cajaMensajes, {
        attributes: true, attributeFilter: ["class"],
        childList: true, characterData: true, subtree: true,
      });
    }
  }
  document.addEventListener("DOMContentLoaded", enlazar);
  if (document.readyState !== "loading") enlazar();
  function alEntrarDashboard() {
    /* Volver a Dashboard re-anuncia lo que sigue puesto (T4):
       dentro de la visita Entendido/aplicar lo suprime, pero al
       salir a otra etapa y volver el chip vuelve a salir. */
    PD.avisoFiltrosVisto = null;
    PD.avisoFiltrosAnunciado = null;
    /* Fuente tarde: una vez por entrada (corrección 8 p.14),
       en su región viva propia: el recálculo y la foto
       automática que compiten al entrar escriben en la general
       y no la pisan. Si el dato aún no ha llegado, el recálculo
       o la cabecera lo completan una sola vez. */
    tardeAnunciadaEnVisita = null;
    const zonaTarde = $("anuncio-fuente-tarde");
    if (zonaTarde) zonaTarde.textContent = "";
    if (PD.panel) pintarFiltros();
    if (PD.panel) anunciarFuenteTardePendiente();
    reanudarActualizacionSiEnCurso();
  }
  function iniciarUmbralEsqueleto() {
    /* Umbral D3 de la primera pintura (corrección 2 G2 p.3):
       400 ms desde el inicio de la carga sin enseñar esqueleto;
       al cumplirse, las piezas que sigan calculando enseñan su
       forma y su texto en su hueco (antes de 1 s del clic). El
       token impide que un temporizador de una carga anterior
       repinte el panel nuevo (p.14). */
    const secuencia = ++PD.umbralEsqueletoSeq;
    PD.umbralEsqueletoHasta = Date.now() + UMBRAL_ESQUELETO_MS;
    setTimeout(() => {
      if (secuencia !== PD.umbralEsqueletoSeq || !PD.panel) return;
      piezas().filter((pieza) => pieza.datos &&
        pieza.datos.calculando).forEach((pieza) =>
        repintarPieza(pieza));
    }, UMBRAL_ESQUELETO_MS);
  }
  function cargarPiezasCalculando() {
    /* Primera pintura por pieza (corrección G2 p.4/p.13): el
       armazón ya está pintado con cada pieza calculando en su
       hueco; cada cifra llega por su propia petición.
       Corrección 5 G3 p.9: el armazón marca calculando las
       piezas de TODOS los paneles y solo se pedían las del
       activo al abrir; al cambiar de pestaña nadie pedía las
       del panel nuevo y quedaban en esqueleto sin petición, sin
       aviso de espera y sin cifra. Ahora todo panel que se
       pinta calculando pide sus cifras (pintarTodo), con guardia
       por panel para no duplicar la carga ni superarse la
       secuencia entre repintados. */
    if (!PD.panel) return Promise.resolve(false);
    const ids = piezas().filter((pieza) =>
      pieza.datos && pieza.datos.calculando).map((pieza) => pieza.id);
    if (!ids.length) return Promise.resolve(true);
    const enCurso = PD.cargaPiezasEnCurso;
    if (enCurso && enCurso.panelId === PD.panel.id) {
      return enCurso.promesa;
    }
    const carga = { panelId: PD.panel.id, promesa: null };
    carga.promesa = recalcularAfectadas(ids, "Dashboard listo",
      { abortarAnterior: true })
      .finally(() => {
        if (PD.cargaPiezasEnCurso === carga) {
          PD.cargaPiezasEnCurso = null;
        }
      });
    PD.cargaPiezasEnCurso = carga;
    return carga.promesa;
  }
  function hayPiezasCalculando() {
    return Boolean(PD.panel && piezas().some((pieza) =>
      (pieza.datos && pieza.datos.calculando) ||
      PD.actualizando.has(pieza.id)));
  }
  return { pintar, cargarCalidad, limpiarParaProyecto, MODOS,
    pintarBandaR, alEntrarDashboard, pintarEsqueleto,
    marcarEsperaLarga, pintarErrorEspera, ESPERA_LARGA_MS,
    cargarPiezasCalculando, hayPiezasCalculando,
    iniciarUmbralEsqueleto, UMBRAL_ESQUELETO_MS,
    abrirQuePromete };
})();
window.PanelDashboard = PanelDashboard;
