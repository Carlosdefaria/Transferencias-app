"use strict";

// =====================================================
// Control de Transferencias — interfaz
// Todo el comportamiento está aquí (no hay onclick en el HTML): los
// botones se conectan con addEventListener al cargar la página.
// =====================================================

const $ = (id) => document.getElementById(id);

// Las mismas medidas que la rejilla de styles.css: por debajo, una sola columna.
const PANTALLA_ESTRECHA = window.matchMedia("(max-width: 899px)");
const PANTALLA_TACTIL = window.matchMedia("(pointer: coarse)");

const estado = {
    persona: null,   // se elige al cargar la lista de personas
    personas: [],
    mes: mesActual(),
    // Mes que se está llenando: el actual o, si ya tiene el objetivo
    // cumplido, el siguiente. Se calcula al abrir la app (calcularMesPote).
    mesPote: mesActual(),
    // Desglose de la persona en el mes que se ve: cada mes puede tener el suyo.
    // Lo trae /resumen y lo pintan la tarjeta y el formulario de Ajustes.
    desglose: null,
    // Moneda en la que se ven lo que falta, el objetivo y el desglose ("EUR" o
    // "USD"). Se recuerda en este dispositivo: así un móvil puede verlo en
    // dólares y otro en euros. Todo lo demás (historial, formularios) va en euros.
    moneda: leerPreferencia("moneda") === "USD" ? "USD" : "EUR",
    // Cifras en dólares que trae /resumen (con el tipo del BCE) cuando se piden;
    // null en euros o si el BCE no ha respondido.
    conversion: null,
    // Cada recarga incrementa este número. Si llega una respuesta de una
    // recarga antigua (por ejemplo, tras cambiar rápido de persona), se ignora.
    version: 0,
    anunciar: false, // al cambiar de mes o persona, se lee el nuevo resumen
};


// -----------------------------------------------------
// UTILIDADES
// -----------------------------------------------------

function mesActual() {
    const hoy = new Date();
    return `${hoy.getFullYear()}-${String(hoy.getMonth() + 1).padStart(2, "0")}`;
}

function hoyISO() {
    const hoy = new Date();
    return `${mesActual()}-${String(hoy.getDate()).padStart(2, "0")}`;
}

function sumarMeses(mes, cantidad) {
    const [anio, numero] = mes.split("-").map(Number);
    const fecha = new Date(anio, numero - 1 + cantidad, 1);
    return `${fecha.getFullYear()}-${String(fecha.getMonth() + 1).padStart(2, "0")}`;
}

function nombreMes(mes) {
    const [anio, numero] = mes.split("-").map(Number);
    const texto = new Date(anio, numero - 1, 1)
        .toLocaleDateString("es-ES", { month: "long", year: "numeric" });
    return texto.charAt(0).toUpperCase() + texto.slice(1);
}

// "2026-11" → "noviembre" (con el año solo si no es el actual: "enero de 2027").
function nombreMesCorto(mes) {
    const nombre = nombreMes(mes).toLowerCase();
    return mes.startsWith(mesActual().slice(0, 4)) ? nombre.replace(/ de \d{4}$/, "") : nombre;
}

// "2026-10-28" → "28/10/2026"
function formatearFechaNumerica(iso) {
    const [anio, mes, dia] = iso.split("-");
    return `${dia}/${mes}/${anio}`;
}

// Muestra la fecha del campo nativo en DD/MM/AAAA en su caja (.caja-fecha).
function pintarFecha(input) {
    input.closest(".caja-fecha").querySelector(".texto-fecha").textContent =
        input.value ? formatearFechaNumerica(input.value) : "";
}

// El campo nativo es invisible. Al usar el teclado se muestra (.con-teclado)
// para ver qué parte de la fecha se está escribiendo; al salir se vuelve a ocultar.
function prepararTeclado(input) {
    const caja = input.parentElement;
    input.addEventListener("keyup", () => caja.classList.add("con-teclado"));
    input.addEventListener("blur", () => caja.classList.remove("con-teclado"));
}

function prepararCampoFecha(input) {
    prepararTeclado(input);
    input.addEventListener("change", () => pintarFecha(input));
    input.addEventListener("input", () => pintarFecha(input));
    // En ordenador, un clic no abre el calendario por sí solo: se pide.
    input.addEventListener("click", () => {
        try { input.showPicker(); } catch { /* navegador sin showPicker */ }
    });
    pintarFecha(input);
}

// Los importes llegan del servidor como texto ("1070.00") para no perder
// precisión; aquí solo se convierten a número para mostrarlos.
// En dólares llevan "≈": son una conversión con el tipo del BCE, no lo que
// cobrará el banco.
function formatearDinero(valor, moneda = "EUR") {
    const numero = new Intl.NumberFormat("es-ES", {
        minimumFractionDigits: 2,
        maximumFractionDigits: 2,
    }).format(Number(valor) || 0);
    return moneda === "USD" ? `≈ ${numero} $` : `${numero} €`;
}

// "transferencia" o "retirada", para los textos de avisos y preguntas.
function nombreTipo(tipo) {
    return tipo === "retirada" ? "retirada" : "transferencia";
}

// Con mayúscula inicial, para empezar una frase ("Retirada añadida…").
function nombreTipoFrase(tipo) {
    const nombre = nombreTipo(tipo);
    return nombre[0].toUpperCase() + nombre.slice(1);
}

function formatearPorcentaje(valor) {
    return `${new Intl.NumberFormat("es-ES", { maximumFractionDigits: 1 }).format(valor)} %`;
}

// Convierte lo escrito en un importe para la API: acepta "1070,50", "1070.50" y
// "1.070,50" y devuelve "1070.50". Devuelve null si no es válido o no es mayor
// que 0 (con permitirCero, 0 también vale: un gasto del desglose que no se tiene).
// "1.070" sin coma no se acepta: no se sabe si son 1070 € o 1,07 €.
function leerImporte(texto, { permitirCero = false } = {}) {
    let limpio = texto.replace(/[\s€]/g, "");
    if (limpio.includes(",")) limpio = limpio.replace(/\./g, "").replace(",", ".");
    const minimoOk = permitirCero ? Number(limpio) >= 0 : Number(limpio) > 0;
    return /^\d+(\.\d{1,2})?$/.test(limpio) && minimoOk ? limpio : null;
}

function guardarPreferencia(clave, valor) {
    try { localStorage.setItem(clave, valor); } catch { /* modo privado: no pasa nada */ }
}

function leerPreferencia(clave) {
    try { return localStorage.getItem(clave); } catch { return null; }
}

// Muestra un aviso temporal. Usa textContent, nunca innerHTML, para que
// ningún texto se interprete como HTML.
function avisar(texto, tipo = "exito") {
    const aviso = document.createElement("div");
    aviso.className = `aviso-flotante ${tipo}`;
    aviso.textContent = texto;
    // Los errores se anuncian enseguida (role="alert") y duran más en pantalla,
    // para que dé tiempo a leerlos.
    const esError = tipo === "error";
    if (esError) aviso.setAttribute("role", "alert");
    // Con la ventana de ajustes abierta, el aviso se muestra dentro de ella.
    const contenedor = document.querySelector("dialog[open] .avisos") || $("avisos");
    contenedor.append(aviso);
    // Como mucho 3 avisos a la vez: se quitan los más antiguos.
    while (contenedor.children.length > 3) contenedor.firstElementChild.remove();
    setTimeout(() => aviso.remove(), esError ? 8000 : 4000);
}

// Pone un botón en estado "cargando" y devuelve una función para restaurarlo.
function ocupar(boton, texto) {
    const original = boton.textContent;
    boton.disabled = true;
    boton.setAttribute("aria-busy", "true");
    boton.textContent = texto;
    return () => {
        boton.disabled = false;
        boton.removeAttribute("aria-busy");
        boton.textContent = original;
    };
}

function mostrarErrorCampo(input, idError, mensaje) {
    $(idError).textContent = mensaje;
    input.setAttribute("aria-invalid", "true");
    input.focus();
}

function limpiarErrorCampo(input, idError) {
    $(idError).textContent = "";
    input.removeAttribute("aria-invalid");
}


// -----------------------------------------------------
// LLAMADAS A LA API
// -----------------------------------------------------

class ErrorApi extends Error {
    constructor(mensaje, codigo) {
        super(mensaje);
        this.codigo = codigo;
    }
}

async function api(url, { metodo = "GET", datos } = {}) {
    const opciones = { method: metodo, credentials: "same-origin", headers: {} };
    if (datos !== undefined) {
        opciones.headers["Content-Type"] = "application/json";
        opciones.body = JSON.stringify(datos);
    }

    let respuesta;
    try {
        respuesta = await fetch(url, opciones);
    } catch {
        throw new ErrorApi("Sin conexión con el servidor", 0);
    }

    let cuerpo = null;
    try { cuerpo = await respuesta.json(); } catch { /* respuesta sin JSON */ }

    // Si la sesión caduca en mitad del uso, se vuelve al login.
    if (respuesta.status === 401 && url !== "/login" && url !== "/check-auth") {
        mostrarLogin("Tu sesión ha caducado. Vuelve a entrar.");
    }

    if (!respuesta.ok) {
        throw new ErrorApi(cuerpo?.error || "Error en la petición", respuesta.status);
    }
    return cuerpo;
}

function consulta(ruta, parametros) {
    return `${ruta}?${new URLSearchParams(parametros)}`;
}


// -----------------------------------------------------
// VISTAS (carga, login, app)
// -----------------------------------------------------

function mostrarVista(id) {
    for (const vista of ["vista-carga", "vista-login", "vista-bienvenida", "vista-app"]) {
        $(vista).hidden = vista !== id;
    }
}

function mostrarLogin(mensaje = "") {
    // Una ventana modal abierta dejaría el login sin poder usarse.
    document.querySelector("dialog[open]")?.close();
    mostrarVista("vista-login");
    $("error-login").textContent = mensaje;
    $("pin").value = "";
    $("pin").focus();
}

async function mostrarApp() {
    mostrarVista("vista-app");
    // Sin la lista de personas no se sabe qué datos pedir, así que va primero.
    try {
        await cargarPersonas();
    } catch (error) {
        proponerFecha();
        mostrarEstadoLista("error", `No se pudieron cargar las personas: ${error.message}`, mostrarApp);
        return;
    }
    // Con la BD vacía no hay personas: antes de nada se pide la primera.
    if (!estado.personas.length) {
        mostrarBienvenida();
        return;
    }
    $("lista-personas").after($("form-persona"));   // vuelve a Ajustes si estaba en la bienvenida
    // Se abre en el mes que se está llenando, no siempre en el del calendario.
    estado.mesPote = await calcularMesPote();
    estado.mes = estado.mesPote;
    pintarMes();
    proponerFecha();
    recargar();
}

// Pantalla de la primera persona: usa el mismo formulario de "Ajustes"
// (se mueve el nodo, como en colocarSegunPantalla()). Al añadirla,
// agregarPersona() vuelve a llamar a mostrarApp().
function mostrarBienvenida() {
    $("bienvenida-tarjeta").append($("form-persona"));
    mostrarVista("vista-bienvenida");
    $("nombre-persona").focus();
}

async function iniciar() {
    pintarMes();

    try {
        await api("/check-auth");
        mostrarApp();
    } catch {
        mostrarLogin();
    }
}

async function entrar(evento) {
    evento.preventDefault();
    const pin = $("pin").value.trim();
    $("pin").removeAttribute("aria-invalid");
    if (!pin) {
        $("error-login").textContent = "Introduce el PIN";
        $("pin").setAttribute("aria-invalid", "true");
        $("pin").focus();
        return;
    }

    const restaurar = ocupar(evento.submitter || evento.target.querySelector("button"), "Entrando…");
    try {
        await api("/login", { metodo: "POST", datos: { pin } });
        $("error-login").textContent = "";
        mostrarApp();
        $("principal").focus();   // el botón de entrar ya no se ve: el foco no se pierde
    } catch (error) {
        $("error-login").textContent = error.codigo === 401 ? "PIN incorrecto" : error.message;
        $("pin").setAttribute("aria-invalid", "true");
        $("pin").select();
    } finally {
        restaurar();
    }
}

async function salir() {
    try { await api("/logout", { metodo: "POST" }); } catch { /* da igual: se sale igualmente */ }
    mostrarLogin();
}


// -----------------------------------------------------
// RESUMEN
// -----------------------------------------------------

async function cargarResumen(version) {
    const tarjeta = $("resumen");
    tarjeta.setAttribute("aria-busy", "true");
    tarjeta.classList.add("cargando");

    try {
        const datos = await api(consulta("/resumen", {
            persona: estado.persona, mes: estado.mes, moneda: estado.moneda,
        }));
        if (version !== estado.version) return;
        estado.conversion = datos.conversion;
        pintarResumen(datos);
        estado.desglose = datos.desglose;
        pintarDesglose();
    } catch (error) {
        if (version !== estado.version) return;
        pintarResumenConError(error.message);
    } finally {
        if (version === estado.version) {
            tarjeta.setAttribute("aria-busy", "false");
            tarjeta.classList.remove("cargando");
        }
    }
}

// Debajo de lo que falta: con qué tipo se ha convertido a dólares (es el del
// BCE, la referencia oficial y sin margen de ningún banco) o, si el BCE no ha
// respondido, que las cifras siguen en euros. En euros no se muestra.
function pintarNotaCambio() {
    const nota = $("nota-cambio");
    const c = estado.conversion;
    nota.hidden = estado.moneda !== "USD";
    if (nota.hidden) return;
    if (c) {
        const tasa = new Intl.NumberFormat("es-ES", { maximumFractionDigits: 4 }).format(Number(c.tasa));
        nota.textContent = `1 € = ${tasa} $ · cambio oficial del BCE del ${formatearFechaNumerica(c.fecha)}`;
    } else {
        nota.textContent = "No se ha podido obtener el cambio del BCE: las cifras están en euros.";
    }
}

// El logo de la cabecera muestra el símbolo de la moneda elegida.
function pintarMoneda() {
    $("logo-moneda").textContent = estado.moneda === "USD" ? "$" : "€";
    $("selector-moneda").value = estado.moneda;
}

function cambiarMoneda(moneda) {
    estado.moneda = moneda === "USD" ? "USD" : "EUR";
    guardarPreferencia("moneda", estado.moneda);
    pintarMoneda();
    recargar({ silenciosa: true });   // /resumen trae las cifras en la moneda nueva
}

// Tramos de la barra de progreso, del más alto al más bajo.
const TRAMOS = [
    { desde: 66, clase: "tramo-casi", texto: "Ya casi está" },
    { desde: 33, clase: "tramo-mitad", texto: "A mitad de camino" },
    { desde: 0, clase: "tramo-lejos", texto: "Lejos del objetivo" },
];
const TRAMO_CUMPLIDO = { clase: "tramo-cumplido", texto: "¡Objetivo cumplido!" };

function tramoProgreso(porcentaje, cumplido) {
    // "cumplido" viene de restante <= 0: así el verde coincide exactamente
    // con el mensaje "Objetivo cumplido", aunque el % esté redondeado.
    if (cumplido) return TRAMO_CUMPLIDO;
    // Con retiradas el % puede ser negativo: entonces, el tramo más bajo.
    return TRAMOS.find((tramo) => porcentaje >= tramo.desde) ?? TRAMOS[TRAMOS.length - 1];
}

// Si el resumen no se puede cargar, no debe quedar ningún dato anterior a la
// vista: podría ser de otra persona o de otro mes y parecer el actual.
function pintarResumenConError(mensaje) {
    $("titulo-resumen").textContent = `${nombreMes(estado.mes)} · ${estado.persona}`;

    const tarjeta = $("resumen");
    tarjeta.classList.remove("cumplido");
    for (const { clase } of [...TRAMOS, TRAMO_CUMPLIDO]) tarjeta.classList.remove(clase);

    $("restante-etiqueta").textContent = "Falta por recibir";
    $("restante").textContent = "–";
    $("restante-detalle").textContent = `No se pudo cargar el resumen: ${mensaje}`;
    $("nota-cambio").hidden = true;
    estado.anunciar = false;
    $("btn-reintentar-resumen").hidden = false;

    $("barra-confirmado").style.width = "0%";
    $("barra-pendiente").style.width = "0%";
    $("barra").setAttribute("aria-valuenow", "0");
    $("barra").setAttribute("aria-valuetext", "Sin datos");
    $("estado-progreso").textContent = "";
    $("texto-progreso").textContent = "–";

    for (const id of ["confirmado", "pendiente", "objetivo", "retirado"]) $(id).textContent = "–";
}

function pintarResumen(datos) {
    const restante = Number(datos.restante);
    const cumplido = restante <= 0;
    // Lo que mira al objetivo se ve en la moneda elegida: con dólares, la
    // cifra convertida que trae /resumen; si no, la de euros.
    const c = estado.conversion;
    const enMoneda = (clave, signo = 1) => c
        ? formatearDinero(signo * Number(c[clave]), "USD")
        : formatearDinero(signo * Number(datos[clave]));

    $("titulo-resumen").textContent = `${nombreMes(datos.mes)} · ${estado.persona}`;
    $("btn-reintentar-resumen").hidden = true;

    $("resumen").classList.toggle("cumplido", cumplido);
    $("restante-etiqueta").textContent = cumplido ? "Objetivo cumplido · recibido" : "Falta por recibir";

    if (cumplido) {
        // Con el objetivo cumplido se muestra lo recibido y cuánto se ha superado.
        $("restante").textContent = enMoneda("total_confirmado");
        $("restante-detalle").textContent = restante < 0
            ? `Superado en ${enMoneda("restante", -1)}`
            : "Justo el objetivo";
    } else {
        $("restante").textContent = enMoneda("restante");
        const trasPendiente = Number(datos.restante_tras_pendiente);
        $("restante-detalle").textContent = Number(datos.pendiente) > 0
            ? (trasPendiente <= 0
                ? "Con lo pendiente se alcanzaría el objetivo"
                : `Con lo pendiente faltarían ${enMoneda("restante_tras_pendiente")}`)
            : "";
    }
    pintarNotaCambio();

    // Barra: la parte sólida es lo confirmado y la rayada lo pendiente.
    // Se recorta a 0–100: con retiradas, lo confirmado o lo pendiente pueden ser negativos.
    const confirmadoPct = Math.max(0, Math.min(datos.porcentaje, 100));
    const pendientePct = Math.max(0, Math.min(datos.porcentaje_pendiente, 100 - confirmadoPct));
    $("barra-confirmado").style.width = `${confirmadoPct}%`;
    $("barra-pendiente").style.width = `${pendientePct}%`;
    $("barra").setAttribute("aria-valuenow", String(Math.round(confirmadoPct)));

    const tramo = tramoProgreso(datos.porcentaje, cumplido);
    const tarjeta = $("resumen");
    for (const { clase } of [...TRAMOS, TRAMO_CUMPLIDO]) tarjeta.classList.remove(clase);
    tarjeta.classList.add(tramo.clase);
    $("estado-progreso").textContent = tramo.texto;

    $("texto-progreso").textContent = `${formatearPorcentaje(datos.porcentaje)} confirmado`;
    // Lo que lee un lector de pantalla al llegar a la barra
    $("barra").setAttribute("aria-valuetext",
        `${formatearPorcentaje(datos.porcentaje)} confirmado. ${tramo.texto}`);

    $("confirmado").textContent = formatearDinero(datos.total_confirmado);
    $("pendiente").textContent = formatearDinero(datos.pendiente);
    $("objetivo").textContent = enMoneda("objetivo");
    // "Retirado" solo aparece si este mes se ha cogido dinero del pote.
    const hayRetiradas = Number(datos.retirado) > 0;
    $("retirado").textContent = formatearDinero(datos.retirado);
    $("cifra-retirado").hidden = !hayRetiradas;
    $("cifra-retirado").parentElement.classList.toggle("con-retirado", hayRetiradas);

    if (estado.anunciar) {
        estado.anunciar = false;
        $("anuncios").textContent = `${$("titulo-resumen").textContent}. ` +
            `${$("restante-etiqueta").textContent}: ${$("restante").textContent}`;
    }
}


// -----------------------------------------------------
// MES PARA EL QUE CUENTA UNA TRANSFERENCIA
// -----------------------------------------------------
// Normalmente una transferencia cuenta para el mes de su fecha, pero puede
// ser un adelanto (recibida en octubre para noviembre) o un atraso.

// Diferencia en meses entre dos "AAAA-MM" (ej.: de 2026-10 a 2026-11 → 1).
function mesesEntre(desde, hasta) {
    const [a1, m1] = desde.split("-").map(Number);
    const [a2, m2] = hasta.split("-").map(Number);
    return (a2 - a1) * 12 + (m2 - m1);
}

// Rellena el <select> con el mes de la fecha y el siguiente (un adelanto).
// No se ofrece el mes anterior: no tiene sentido contar para un mes pasado.
// "desplazamiento" indica cuál queda elegido (0 o 1).
function pintarOpcionesMes(select, fecha, desplazamiento = 0) {
    if (!fecha) return;
    const base = fecha.slice(0, 7);

    select.replaceChildren(...[0, 1].map((d) => {
        const mes = sumarMeses(base, d);
        // El mes de la fecha va sin coletilla: "(mes actual)" era falso si la
        // fecha es de otro mes. Solo se marca la opción del adelanto.
        const texto = nombreMes(mes) + (d === 0 ? "" : " (adelantada)");
        const opcion = new Option(texto, mes);
        opcion.dataset.desplazamiento = d;
        opcion.dataset.texto = texto;   // marcarMesesCompletos() le añade "completo"
        return opcion;
    }));
    select.value = sumarMeses(base, desplazamiento === 1 ? 1 : 0);
    delete select.dataset.autoElegido;
}

// Propone en el formulario una fecha que cuente para el mes que se está viendo,
// para que lo añadido no acabe en otro mes por descuido:
// - mes actual: hoy;
// - mes siguiente: hoy como adelanto (una fecha futura no tendría sentido);
// - cualquier otro: el día 1.
function proponerFecha() {
    const siguiente = estado.mes === sumarMeses(mesActual(), 1);
    $("fecha").value = estado.mes === mesActual() || siguiente ? hoyISO() : `${estado.mes}-01`;
    pintarFecha($("fecha"));
    pintarOpcionesMes($("mes-cuenta"), $("fecha").value, siguiente ? 1 : 0);
    pintarValoresNueva();
}

// Si cambia la fecha, se mantiene la elección relativa ("el mes siguiente"),
// salvo que el adelanto lo eligiera la app por estar completo el mes.
function alCambiarFecha(inputFecha, select) {
    const elegida = select.selectedOptions[0];
    const desplazamiento = select.dataset.autoElegido ? 0 : Number(elegida?.dataset.desplazamiento || 0);
    pintarOpcionesMes(select, inputFecha.value, desplazamiento);
}

// Un mes está completo si lo confirmado llega al objetivo (como la barra verde).
async function mesCompleto(mes) {
    const datos = await api(consulta("/resumen", { persona: estado.persona, mes }));
    return Number(datos.restante) <= 0;
}

// El mes que se está llenando: el actual o, si ya está completo, el siguiente
// (no se va más allá, igual que los adelantos). Si falla, el mes actual.
async function calcularMesPote() {
    const actual = mesActual();
    try {
        return await mesCompleto(actual) ? sumarMeses(actual, 1) : actual;
    } catch {
        return actual;
    }
}

// Cada comprobación incrementa este número; si llega una respuesta antigua
// (por ejemplo, tras cambiar rápido la fecha o la persona), se ignora.
let versionCompletos = 0;

// En el formulario de nueva transferencia, desactiva el mes que ya tiene el
// objetivo cumplido (lo confirmado llega al objetivo, igual que la barra
// verde) y elige el otro. Es solo una ayuda de la interfaz: la API no lo
// impide. Si los dos meses están completos, se dejan ambos con un aviso para
// no quedarse nunca sin poder guardar.
async function marcarMesesCompletos() {
    const select = $("mes-cuenta");
    const ayuda = $("ayuda-mes-cuenta");
    if (!$("fecha").value || !estado.persona) return;

    const version = ++versionCompletos;
    const meses = [...select.options].map((opcion) => opcion.value);
    let completos;
    try {
        completos = await Promise.all(meses.map(mesCompleto));
    } catch {
        return;   // sin datos, el selector se queda como estaba
    }
    if (version !== versionCompletos) return;

    const todos = completos.every(Boolean);
    [...select.options].forEach((opcion, i) => {
        opcion.disabled = completos[i] && !todos;
        opcion.textContent = opcion.dataset.texto + (completos[i] ? " · completo" : "");
    });

    // Si lo elegido quedó desactivado, se pasa al otro mes. Y si fue la app
    // quien eligió el adelanto y el mes vuelve a tener hueco, se deshace.
    const [delMes, siguiente] = select.options;
    if (select.selectedOptions[0]?.disabled) {
        select.value = siguiente.disabled ? delMes.value : siguiente.value;
        select.dataset.autoElegido = "1";
    } else if (select.dataset.autoElegido && !delMes.disabled) {
        select.value = delMes.value;
        delete select.dataset.autoElegido;
    }

    ayuda.dataset.normal ??= ayuda.textContent;
    if (todos) {
        ayuda.textContent = "Los dos meses ya tienen el objetivo cumplido.";
    } else if (delMes.disabled) {
        ayuda.textContent = `${nombreMes(delMes.value)} ya tiene el objetivo cumplido, ` +
            `así que cuenta para ${nombreMes(siguiente.value).toLowerCase()}.`;
    } else {
        ayuda.textContent = ayuda.dataset.normal;
    }
    pintarValoresNueva();
}


// -----------------------------------------------------
// HISTORIAL
// -----------------------------------------------------

function mostrarEstadoLista(tipo, texto, alPulsar = null, textoBoton = "Reintentar") {
    const caja = $("estado-lista");
    caja.replaceChildren();
    caja.className = `estado-lista ${tipo}`;
    if (!tipo) return;

    const parrafo = document.createElement("p");
    parrafo.textContent = texto;
    caja.append(parrafo);

    if (alPulsar) {
        const boton = document.createElement("button");
        boton.type = "button";
        boton.className = "boton secundario pequeno";
        boton.textContent = textoBoton;
        boton.addEventListener("click", alPulsar);
        caja.append(boton);
    }
}

function pintarEsqueleto() {
    const lista = $("lista-transferencias");
    lista.replaceChildren();
    for (let i = 0; i < 3; i++) {
        const fila = document.createElement("li");
        fila.className = "movimiento esqueleto";
        fila.setAttribute("aria-hidden", "true");
        lista.append(fila);
    }
}

// "silenciosa": sin esqueleto, para las recargas tras una acción. La lista sigue
// a la vista hasta que llegan los datos, sin parpadeo ni saltos de scroll.
async function cargarTransferencias(version, silenciosa) {
    const lista = $("lista-transferencias");
    lista.setAttribute("aria-busy", "true");
    mostrarEstadoLista("", "");
    if (!silenciosa) pintarEsqueleto();

    try {
        const datos = await api(consulta("/transferencias", {
            persona: estado.persona, mes: estado.mes,
        }));
        if (version !== estado.version) return;
        pintarTransferencias(datos);
    } catch (error) {
        if (version !== estado.version) return;
        lista.replaceChildren();
        $("contador").textContent = "";
        $("leyenda-historial").hidden = true;
        $("btn-ver-todos").hidden = true;
        mostrarEstadoLista("error", `No se pudo cargar el historial: ${error.message}`, recargar);
    } finally {
        if (version === estado.version) lista.setAttribute("aria-busy", "false");
    }
}

function pintarTransferencias(datos) {
    const lista = $("lista-transferencias");
    const transferencias = datos.transferencias;

    lista.replaceChildren(...transferencias.map((t) => crearElemento(t)));

    const n = transferencias.length;
    $("contador").textContent = n === 1 ? "1 transferencia" : `${n} transferencias`;
    $("leyenda-historial").hidden = n === 0;
    if (n === 0) {
        mostrarEstadoLista("vacio", `No hay transferencias en ${nombreMes(datos.mes).toLowerCase()}.`,
            abrirFormularioNueva, "Añadir transferencia");
    }
    $("btn-ver-todos").hidden = n <= MOVIMIENTOS_MOVIL;
    pintarVerTodos();
}

// Móvil: cuántos movimientos se ven sin pulsar "Ver los N movimientos".
// El mismo número está en styles.css (nth-child(n + 6)).
const MOVIMIENTOS_MOVIL = 5;

// Muestra u oculta los movimientos más antiguos (solo en móvil: en ordenador
// styles.css nunca los oculta y el enlace no se ve).
function mostrarTodos(todos) {
    $("lista-transferencias").classList.toggle("ver-todos", todos);
    pintarVerTodos();
}

function pintarVerTodos() {
    const todos = $("lista-transferencias").classList.contains("ver-todos");
    const n = $("lista-transferencias").children.length;
    const boton = $("btn-ver-todos");
    boton.setAttribute("aria-expanded", String(todos));
    boton.textContent = todos ? `Ver solo los ${MOVIMIENTOS_MOVIL} últimos` : `Ver los ${n} movimientos`;
}

function crearElemento(t) {
    const elemento = $("plantilla-transferencia").content.firstElementChild.cloneNode(true);
    elemento.dataset.id = t.id;
    // Se guardan los datos originales para poder editar sin depender del
    // texto mostrado, que lleva formato español ("1.070,00 €").
    elemento.dataset.monto = t.monto;
    elemento.dataset.fecha = t.fecha;
    elemento.dataset.descripcion = t.descripcion;
    elemento.dataset.mesCuenta = t.mes_cuenta;
    elemento.dataset.tipo = t.tipo;
    elemento.classList.toggle("confirmada", t.confirmada);
    const retirada = t.tipo === "retirada";
    elemento.classList.toggle("movimiento-retirada", retirada);
    elemento.querySelector(".etiqueta-retirada").hidden = !retirada;
    // Una adelantada no lleva etiqueta: su fecha (de otro mes) ya lo indica.

    // Las retiradas restan del pote: se muestran con un "−" delante.
    elemento.querySelector(".movimiento-monto").textContent =
        (retirada ? "−" : "") + formatearDinero(t.monto);
    // Solo se etiquetan las pendientes (lo que falta por confirmar).
    elemento.querySelector(".estado").hidden = t.confirmada;

    const fecha = elemento.querySelector(".movimiento-fecha");
    fecha.dateTime = t.fecha;
    fecha.textContent = formatearFechaNumerica(t.fecha);
    elemento.querySelector(".movimiento-desc").textContent = t.descripcion || "Sin descripción";

    const descripcion = t.descripcion || formatearFechaNumerica(t.fecha);
    const confirmar = elemento.querySelector("[data-accion=confirmar]");
    confirmar.textContent = t.confirmada ? "Marcar pendiente" : "Confirmar";
    confirmar.classList.add(t.confirmada ? "suave" : "exito");
    confirmar.setAttribute("aria-label", `${confirmar.textContent}: ${descripcion}`);

    // Las confirmadas no se pueden editar ni eliminar (el servidor también lo
    // impide). La ayuda que lo explica sale una vez, encima de la lista.
    for (const accion of ["editar", "eliminar"]) {
        const boton = elemento.querySelector(`[data-accion=${accion}]`);
        if (t.confirmada) boton.remove();
        else boton.setAttribute("aria-label", `${boton.textContent}: ${descripcion}`);
    }

    // Móvil: la fila entera abre la hoja de acciones. El lector de pantalla lee
    // lo mismo que se ve en la fila.
    elemento.querySelector("[data-accion=abrir]").setAttribute("aria-label", [
        t.descripcion || "Sin descripción",
        elemento.querySelector(".movimiento-monto").textContent,
        fecha.textContent,
        retirada && "retirada del pote",
        t.confirmada ? "confirmada" : "pendiente",
    ].filter(Boolean).join(", "));
    return elemento;
}

// Móvil: hoja inferior con las acciones de un movimiento (al tocar su fila).
// Los datos salen de la propia fila (data-*), como en la edición.
function abrirHojaMovimiento(elemento) {
    const { id, descripcion, fecha, tipo, mesCuenta } = elemento.dataset;
    const confirmada = elemento.classList.contains("confirmada");
    const acciones = $("plantilla-acciones").content.firstElementChild.cloneNode(true);

    const importe = acciones.querySelector(".hoja-importe");
    importe.textContent = elemento.querySelector(".movimiento-monto").textContent;
    importe.classList.toggle("retirada", tipo === "retirada");
    acciones.querySelector(".hoja-detalle").textContent = [
        formatearFechaNumerica(fecha),
        confirmada ? "Confirmada" : "Pendiente",
        tipo === "retirada" && "Retirada del pote",
        // Un adelanto: aquí sí se dice para qué pote cuenta
        mesCuenta !== fecha.slice(0, 7) && `Pote de ${nombreMesCorto(mesCuenta)}`,
    ].filter(Boolean).join(" · ");

    // Pendiente: confirmar es lo principal. Confirmada: solo se puede volver a
    // pendiente (editar y eliminar se ocultan y la ayuda explica por qué).
    const confirmar = acciones.querySelector("[data-accion=confirmar]");
    confirmar.textContent = confirmada ? "Marcar como pendiente" : "Confirmar";
    confirmar.classList.add(confirmada ? "secundario" : "primario");
    acciones.querySelector(".hoja-secundarias").hidden = confirmada;
    acciones.querySelector(".hoja-ayuda").hidden = !confirmada;

    $("titulo-movimiento").textContent = descripcion || "Sin descripción";
    $("contenido-movimiento").replaceChildren(acciones);
    const dialogo = $("dialogo-movimiento");
    dialogo.dataset.id = id;
    dialogo.showModal();
}

// Botones de la hoja del movimiento. Reutilizan las mismas funciones que los
// enlaces de la fila en ordenador.
async function accionHoja(evento) {
    const boton = evento.target.closest("[data-accion]");
    if (!boton) return;
    const dialogo = $("dialogo-movimiento");
    const elemento = $("lista-transferencias").querySelector(`.movimiento[data-id="${dialogo.dataset.id}"]`);
    const accion = boton.dataset.accion;

    if (!elemento || accion === "cancelar") return dialogo.close();
    if (accion === "editar") return abrirEdicion(elemento);
    // Confirmar y eliminar: la hoja se cierra antes, para que el aviso salga en la página.
    dialogo.close();
    if (accion === "confirmar") await alternarConfirmacion(elemento, boton);
    if (accion === "eliminar") await eliminar(elemento, boton);
}

// En móvil el formulario está en la hoja (se abre); en ordenador, en la página.
function abrirFormularioNueva() {
    if (PANTALLA_ESTRECHA.matches) $("dialogo-nueva").showModal();
    $("monto").focus();
}

// Un solo "escuchador" para todos los botones de la lista (delegación de
// eventos): funciona aunque la lista se vuelva a pintar.
async function accionLista(evento) {
    const boton = evento.target.closest("[data-accion]");
    if (!boton) return;
    const elemento = boton.closest(".movimiento");

    if (boton.dataset.accion === "abrir") abrirHojaMovimiento(elemento);
    if (boton.dataset.accion === "confirmar") await alternarConfirmacion(elemento, boton);
    if (boton.dataset.accion === "editar") abrirEdicion(elemento);
    if (boton.dataset.accion === "eliminar") await eliminar(elemento, boton);
    if (boton.dataset.accion === "cancelar") cancelarEdicion(elemento);
}

// Tras repintar la lista, devuelve el foco a la misma transferencia para que
// quien usa el teclado o un lector de pantalla no vuelva al principio de la
// página. Si la fila ya no está (se eliminó o pasó a otro mes), va al título.
// Solo valen botones visibles (offsetParent es null con display: none): en
// móvil los enlaces de la fila están ocultos y el foco va a la fila (abrir).
function devolverFoco(id, accion) {
    const fila = $("lista-transferencias").querySelector(`.movimiento[data-id="${id}"]`);
    const candidatos = fila ? [fila.querySelector(`[data-accion=${accion}]`), ...fila.querySelectorAll("[data-accion]")] : [];
    const destino = candidatos.find((boton) => boton?.offsetParent) || $("titulo-historial");
    destino.focus();
}

async function alternarConfirmacion(elemento, boton) {
    const id = elemento.dataset.id;
    const nombre = nombreTipoFrase(elemento.dataset.tipo);
    const restaurar = ocupar(boton, "Procesando…");
    try {
        const { confirmada } = await api(`/transferencias/${id}/confirmar`, { metodo: "PATCH" });
        avisar(confirmada ? `${nombre} confirmada` : `${nombre} marcada como pendiente`);
        await recargar({ silenciosa: true });
        devolverFoco(id, "confirmar");
    } catch (error) {
        avisar(error.message, "error");
        restaurar();
    }
}

async function eliminar(elemento, boton) {
    const { id, monto, fecha, tipo } = elemento.dataset;
    const pregunta = `¿Eliminar la ${nombreTipo(tipo)} de ${formatearDinero(monto)} del ` +
        `${formatearFechaNumerica(fecha)}? No se puede deshacer.`;
    if (!confirm(pregunta)) return;
    const restaurar = ocupar(boton, "Eliminando…");
    try {
        await api(`/transferencias/${id}`, { metodo: "DELETE" });
        avisar(`${nombreTipoFrase(tipo)} eliminada`);
        await recargar({ silenciosa: true });
        devolverFoco(id, "eliminar");
    } catch (error) {
        avisar(error.message, "error");
        restaurar();
    }
}

function abrirEdicion(elemento) {
    const id = elemento.dataset.id;
    const formulario = $("plantilla-edicion").content.firstElementChild.cloneNode(true);

    // Ids únicos para que cada etiqueta quede asociada a su campo.
    for (const etiqueta of formulario.querySelectorAll("label[data-para]")) {
        const campo = formulario.elements[etiqueta.dataset.para];
        campo.id = `editar-${etiqueta.dataset.para}-${id}`;
        etiqueta.htmlFor = campo.id;
    }
    // El mensaje de error queda asociado a los campos que valida, como en el alta.
    const error = formulario.querySelector(".error-campo");
    error.id = `error-editar-${id}`;
    for (const nombre of ["monto", "fecha"]) {
        formulario.elements[nombre].setAttribute("aria-describedby", error.id);
    }
    formulario.elements.monto.value = elemento.dataset.monto.replace(".", ",");
    formulario.elements.fecha.value = elemento.dataset.fecha;
    formulario.elements.descripcion.value = elemento.dataset.descripcion;
    formulario.elements.tipo.value = elemento.dataset.tipo;

    const { fecha, mes_cuenta: mesCuenta } = formulario.elements;
    pintarOpcionesMes(mesCuenta, elemento.dataset.fecha,
        mesesEntre(elemento.dataset.fecha.slice(0, 7), elemento.dataset.mesCuenta));
    fecha.addEventListener("change", () => alCambiarFecha(fecha, mesCuenta));
    prepararCampoFecha(fecha);

    formulario.addEventListener("submit", (evento) => guardarEdicion(evento, id));

    // Móvil: en la hoja del movimiento (si se llega desde ella ya está abierta).
    // Ordenador: en la propia fila, recuadrada.
    if (PANTALLA_ESTRECHA.matches) {
        $("titulo-movimiento").textContent = `Editar ${nombreTipo(elemento.dataset.tipo)}`;
        $("contenido-movimiento").replaceChildren(formulario);
        const dialogo = $("dialogo-movimiento");
        dialogo.dataset.id = id;
        if (!dialogo.open) dialogo.showModal();
        // En táctil no se enfoca un campo: abriría el teclado, que tapa el
        // formulario, antes de saber qué se quiere cambiar.
        // El foco va al título (tabindex="-1"), para no perderlo al cambiar el contenido.
        (PANTALLA_TACTIL.matches ? $("titulo-movimiento") : formulario.elements.monto).focus();
    } else {
        elemento.classList.add("editando");
        elemento.replaceChildren(formulario);
        formulario.elements.monto.focus();
    }
}

// Cancelar solo vuelve a pintar esta fila con sus datos originales (guardados
// en data-*), sin recargar toda la lista. Solo se editan las pendientes.
function cancelarEdicion(elemento) {
    const fila = crearElemento({
        id: elemento.dataset.id,
        monto: elemento.dataset.monto,
        fecha: elemento.dataset.fecha,
        descripcion: elemento.dataset.descripcion,
        mes_cuenta: elemento.dataset.mesCuenta,
        tipo: elemento.dataset.tipo,
        confirmada: false,
    });
    elemento.replaceWith(fila);
    fila.querySelector("[data-accion=editar]").focus();
}

async function guardarEdicion(evento, id) {
    evento.preventDefault();
    const formulario = evento.target;
    const { monto, fecha, descripcion, tipo, mes_cuenta: mesCuenta } = formulario.elements;
    const error = formulario.querySelector(".error-campo");
    limpiarErrorCampo(monto, error.id);
    limpiarErrorCampo(fecha, error.id);

    const importe = leerImporte(monto.value);
    if (!importe) {
        return mostrarErrorCampo(monto, error.id, "Introduce un importe mayor que 0, como 250,50");
    }
    if (!fecha.value) {
        return mostrarErrorCampo(fecha, error.id, "Elige una fecha");
    }

    const restaurar = ocupar(evento.submitter || formulario.querySelector("[type=submit]"), "Guardando…");
    try {
        await api(`/transferencias/${id}`, {
            metodo: "PUT",
            datos: {
                monto: importe,
                fecha: fecha.value,
                descripcion: descripcion.value,
                mes_cuenta: mesCuenta.value,
                tipo: tipo.value,
            },
        });
        const nombre = nombreTipoFrase(tipo.value);
        // En móvil se editaba en la hoja: se cierra antes del aviso, para que salga en la página.
        if ($("dialogo-movimiento").open) $("dialogo-movimiento").close();
        avisar(mesCuenta.value === estado.mes
            ? `${nombre} actualizada`
            : `${nombre} actualizada y movida a ${nombreMes(mesCuenta.value).toLowerCase()}`);
        await cambiarMes(mesCuenta.value);
        devolverFoco(id, "editar");
    } catch (e) {
        error.textContent = e.message;
        restaurar();
    }
}


// -----------------------------------------------------
// FORMULARIOS
// -----------------------------------------------------

async function agregarTransferencia(evento) {
    evento.preventDefault();
    const monto = $("monto");
    const fecha = $("fecha");
    limpiarErrorCampo(monto, "error-monto");
    limpiarErrorCampo(fecha, "error-fecha");
    $("error-nueva").textContent = "";

    const importe = leerImporte(monto.value);
    if (!importe) {
        return mostrarErrorCampo(monto, "error-monto", "Introduce un importe mayor que 0, como 250,50");
    }
    if (!fecha.value) {
        $("mas-opciones").open = true;   // la fecha está dentro de "Más opciones"
        return mostrarErrorCampo(fecha, "error-fecha", "Elige una fecha");
    }

    const mesCuenta = $("mes-cuenta").value;
    const tipo = tipoNuevo();
    const restaurar = ocupar($("btn-agregar"), "Guardando…");
    try {
        const { id } = await api("/transferencias", {
            metodo: "POST",
            datos: {
                monto: importe,
                fecha: fecha.value,
                descripcion: $("descripcion").value,
                persona: estado.persona,
                mes_cuenta: mesCuenta,
                tipo,
            },
        });
        // Móvil con "Ya la he recibido": se confirma enseguida con la ruta de
        // siempre. Si eso falla, la transferencia ya existe (queda pendiente):
        // se avisa y se sigue, sin dejar el formulario con datos ya guardados.
        let confirmada = false;
        let errorConfirmar = null;
        if (PANTALLA_ESTRECHA.matches && $("confirmar-al-anadir").checked) {
            try {
                ({ confirmada } = await api(`/transferencias/${id}/confirmar`, { metodo: "PATCH" }));
            } catch (error) {
                errorConfirmar = error;
            }
        }
        // En móvil se cierra la hoja antes del aviso, para que salga en la página.
        if (PANTALLA_ESTRECHA.matches) $("dialogo-nueva").close();
        avisar(`${nombreTipoFrase(tipo)} añadida${confirmada ? " y confirmada" : ""} ` +
               `a ${nombreMes(mesCuenta).toLowerCase()}`);
        if (errorConfirmar) avisar(`No se pudo confirmar: ${errorConfirmar.message}. Queda pendiente.`, "error");
        monto.value = "";
        $("descripcion").value = "";
        // Lo habitual es apuntar transferencias recibidas: se vuelve a ese tipo.
        $("tipo-ingreso").checked = true;
        // La próxima vuelve a contar por defecto para el mes de su fecha.
        pintarOpcionesMes($("mes-cuenta"), fecha.value);
        // Vuelve a la entrada rápida: solo el importe a la vista.
        $("mas-opciones").open = false;
        // Se muestra el mes para el que cuenta la transferencia recién creada.
        await cambiarMes(mesCuenta);
        $("lista-transferencias").querySelector(`.movimiento[data-id="${id}"]`)?.classList.add("recien");
        // Con teclado físico se sigue añadiendo; en táctil, enfocar el campo
        // reabriría el teclado en pantalla, que tapa la lista y los avisos.
        if (PANTALLA_ESTRECHA.matches || PANTALLA_TACTIL.matches) devolverFoco(id, "confirmar");
        else monto.focus();
    } catch (error) {
        // Junto al formulario y sin desaparecer: lo escrito sigue ahí para corregirlo.
        $("error-nueva").textContent = error.message;
    } finally {
        restaurar();
        pintarTipoNuevo();   // después de restaurar(), que repone el texto anterior del botón
    }
}

// -----------------------------------------------------
// DESGLOSE DE GASTOS
// -----------------------------------------------------
// Cada persona tiene un importe por partida (campos con data-gasto) y su
// objetivo mensual es el total. Lo usan el formulario de Ajustes
// (#form-desglose) y el de añadir persona (#form-persona). Cada mes puede
// tener su desglose: el que se guarda en Ajustes vale desde el mes que se
// ve hasta el siguiente cambio.

// Suma en céntimos para no arrastrar errores de float (0,1 + 0,2). Solo es
// para mostrarla: el total que vale es el que calcula el servidor.
function totalDesglose(importes) {
    return importes.reduce((suma, valor) => suma + Math.round(Number(valor) * 100), 0) / 100;
}

// Lee los importes de un formulario. Devuelve { desglose } si son válidos o
// { campo, error } para mostrar el error en ese campo.
function leerDesglose(form) {
    const campos = [...form.querySelectorAll("input[data-gasto]")];
    const desglose = {};
    for (const campo of campos) {
        const valor = leerImporte(campo.value, { permitirCero: true });
        if (valor === null) {
            return { campo, error: "Introduce cada gasto, como 250,50 (pon 0 si no lo tiene)" };
        }
        desglose[campo.dataset.gasto] = valor;
    }
    if (totalDesglose(Object.values(desglose)) <= 0) {
        return { campo: campos[0], error: "El total del desglose tiene que ser mayor que 0" };
    }
    return { desglose };
}

// Mientras se escribe, el formulario muestra el objetivo que saldrá.
function pintarTotalFormulario(form) {
    const valores = [...form.querySelectorAll("input[data-gasto]")]
        .map((campo) => leerImporte(campo.value, { permitirCero: true }));
    form.querySelector(".total-desglose").textContent =
        valores.includes(null) ? "–" : formatearDinero(totalDesglose(valores));
}

function limpiarErroresDesglose(form, idError) {
    for (const campo of form.querySelectorAll("input")) limpiarErrorCampo(campo, idError);
}

// La tarjeta "Desglose de gastos" y el formulario de Ajustes, con los
// importes de la persona elegida en el mes que se ve.
function pintarDesglose() {
    const desglose = estado.desglose;
    $("titulo-gastos").textContent = `Desglose de gastos · ${nombreMes(estado.mes)}`;
    $("mes-desglose").textContent = nombreMesCorto(estado.mes);
    $("con-desglose").hidden = !desglose;
    $("sin-desglose").hidden = Boolean(desglose);
    if (desglose) {
        // La tarjeta, en la moneda elegida; el formulario de Ajustes, siempre en euros.
        const c = estado.conversion;
        const mostrado = c ? c.desglose : desglose;
        const moneda = c ? "USD" : "EUR";
        for (const dd of document.querySelectorAll("#con-desglose [data-gasto]")) {
            dd.textContent = formatearDinero(mostrado[dd.dataset.gasto], moneda);
        }
        // En dólares, el objetivo convertido es justo la suma de las partidas convertidas.
        $("total-gastos").textContent = c
            ? formatearDinero(c.objetivo, "USD")
            : formatearDinero(totalDesglose(Object.values(desglose)));
    }

    const form = $("form-desglose");
    limpiarErroresDesglose(form, "error-desglose");
    for (const campo of form.querySelectorAll("input[data-gasto]")) {
        // En los campos, con coma como se escribe en español ("1200,50")
        campo.value = desglose ? desglose[campo.dataset.gasto].replace(".", ",") : "";
    }
    pintarTotalFormulario(form);
}

async function guardarDesglose(evento) {
    evento.preventDefault();
    const form = evento.target;
    limpiarErroresDesglose(form, "error-desglose");

    const { desglose, campo, error } = leerDesglose(form);
    if (error) return mostrarErrorCampo(campo, "error-desglose", error);

    const restaurar = ocupar(evento.submitter || form.querySelector("button"), "Guardando…");
    try {
        const respuesta = await api("/desglose", {
            metodo: "POST",
            datos: { desglose, persona: estado.persona, mes: estado.mes },
        });
        avisar(`Desglose guardado · objetivo ${formatearDinero(respuesta.objetivo)} ` +
               `desde ${nombreMesCorto(respuesta.mes)}`);
        estado.desglose = respuesta.desglose;
        // Las cifras en dólares eran del desglose anterior: hasta que llegue
        // el resumen nuevo, la tarjeta se ve en euros.
        estado.conversion = null;
        pintarDesglose();
        await cargarPersonas();          // la lista de Ajustes muestra el objetivo de este mes
        recargar({ silenciosa: true });  // el resumen usa el objetivo nuevo
    } catch (error) {
        mostrarErrorCampo(form.querySelector("input"), "error-desglose", error.message);
    } finally {
        restaurar();
    }
}


// -----------------------------------------------------
// PERSONAS
// -----------------------------------------------------

// Pide las personas al servidor y repinta el selector y la lista de personas de "Ajustes".
async function cargarPersonas() {
    estado.personas = await api("/personas");
    const nombres = estado.personas.map((p) => p.nombre);

    // Si la persona elegida ya no existe (se eliminó), se usa la guardada o la primera.
    if (!nombres.includes(estado.persona)) {
        const guardada = leerPreferencia("persona");
        estado.persona = nombres.includes(guardada) ? guardada : nombres[0];
    }
    pintarSelectorPersonas();
    pintarListaPersonas();
}

function pintarSelectorPersonas() {
    const selector = $("selector-personas");
    const leyenda = selector.querySelector("legend");
    const opciones = estado.personas.flatMap((p) => {
        const radio = document.createElement("input");
        radio.type = "radio";
        radio.name = "persona";
        radio.id = `persona-${p.id}`;
        radio.value = p.nombre;
        radio.checked = p.nombre === estado.persona;
        radio.addEventListener("change", () => elegirPersona(p.nombre));

        const etiqueta = document.createElement("label");
        etiqueta.htmlFor = radio.id;
        etiqueta.textContent = p.nombre;
        return [radio, etiqueta];
    });
    selector.replaceChildren(leyenda, ...opciones);
    // Con una sola persona el selector no aporta nada: su nombre ya sale en el resumen.
    selector.hidden = estado.personas.length < 2;
    pintarNombrePersona();
}

// Tipo elegido en el formulario de alta: "ingreso" o "retirada".
function tipoNuevo() {
    return $("tipo-retirada").checked ? "retirada" : "ingreso";
}

// El formulario dice siempre a quién se le apunta y si es una transferencia
// recibida o una retirada del pote.
function pintarTituloNueva() {
    $("titulo-nueva").textContent = `Nueva ${nombreTipo(tipoNuevo())} · ${estado.persona}`;
}

// Textos que nombran a la persona elegida: el formulario de alta y el
// desglose (tarjeta y "Ajustes", que se guarda para esa persona).
function pintarNombrePersona() {
    pintarTituloNueva();
    $("titulo-desglose").textContent = `Desglose de gastos de ${estado.persona}`;
    pintarDesglose();
}

// Al cambiar el tipo cambian el título, el botón, la etiqueta del mes y la casilla.
function pintarTipoNuevo() {
    const retirada = tipoNuevo() === "retirada";
    pintarTituloNueva();
    $("btn-agregar").textContent = retirada ? "Añadir retirada" : "Añadir transferencia";
    $("etiqueta-mes-cuenta").textContent = retirada ? "Del pote de" : "Para el pote de";
    $("texto-confirmar-al-anadir").textContent = retirada ? "Ya la he retirado" : "Ya la he recibido";
    pintarValoresNueva();
}

// Entrada rápida: los botones .valor resumen lo que se usará si no se abre
// "Más opciones" (fecha y mes del pote), con los mismos datos del formulario.
// El tipo no necesita resumen: su selector está siempre a la vista.
function pintarValoresNueva() {
    const fecha = $("fecha").value;
    const mes = $("mes-cuenta").value;
    const retirada = tipoNuevo() === "retirada";
    const textos = {
        "fecha": fecha ? (fecha === hoyISO() ? "Hoy, " : "") + formatearFechaNumerica(fecha) : "Elige una fecha",
        "mes-cuenta": mes ? `${retirada ? "Del pote de" : "Pote de"} ${nombreMesCorto(mes)}` : "",
    };
    for (const boton of document.querySelectorAll("#form-nueva .valor")) {
        boton.querySelector(".valor-texto").textContent = textos[boton.dataset.campo];
    }
}

// Al pulsar un valor se abre "Más opciones" con el foco en ese campo.
function abrirOpcion(evento) {
    const boton = evento.target.closest(".valor");
    if (!boton) return;
    $("mas-opciones").open = true;
    const campo = $(boton.dataset.campo);
    campo.focus();
    campo.scrollIntoView({ block: "nearest" });
}

// Coloca las piezas que cambian de sitio entre móvil y ordenador. Se mueve el
// mismo nodo, así que no se pierde lo escrito ni los "escuchadores".
// - Formulario de alta: en móvil, en la hoja (#dialogo-nueva); en ordenador, en su tarjeta.
// - Desglose de gastos: en móvil, dentro de "Ver detalles" del resumen (una
//   tarjeta menos); en ordenador, en su tarjeta.
// - "Ver detalles": plegado en móvil; en ordenador siempre abierto.
function colocarSegunPantalla() {
    const movil = PANTALLA_ESTRECHA.matches;
    const dialogo = $("dialogo-nueva");
    if (!movil && dialogo.open) dialogo.close();
    // La hoja de un movimiento solo existe en móvil (en ordenador, la fila tiene sus enlaces)
    if (!movil && $("dialogo-movimiento").open) $("dialogo-movimiento").close();
    (movil ? dialogo : $("tarjeta-nueva")).append($("contenido-nueva"));
    $("tarjeta-nueva").hidden = movil;

    (movil ? $("detalles-resumen") : $("plegable-desglose")).append($("contenido-desglose"));
    $("tarjeta-desglose").hidden = movil;
    $("detalles-resumen").open = !movil;
}

function elegirPersona(nombre) {
    estado.persona = nombre;
    estado.anunciar = true;
    guardarPreferencia("persona", nombre);
    pintarNombrePersona();
    recargar();
}

function pintarListaPersonas() {
    const unica = estado.personas.length === 1;

    $("lista-personas").replaceChildren(...estado.personas.map((p) => {
        const fila = $("plantilla-persona").content.firstElementChild.cloneNode(true);
        fila.dataset.id = p.id;
        fila.dataset.nombre = p.nombre;
        fila.querySelector(".fila-persona-nombre").textContent = p.nombre;

        const n = p.transferencias;
        // /personas da el objetivo del mes actual (cada mes puede tener otro)
        let detalle = `Objetivo de ${nombreMesCorto(mesActual())} ${formatearDinero(p.objetivo)} · ${n === 1 ? "1 transferencia" : `${n} transferencias`}`;

        // Mismas reglas que el servidor: no se elimina a quien tiene
        // transferencias ni a la última persona.
        const eliminar = fila.querySelector("[data-accion=eliminar-persona]");
        if (n > 0 || unica) {
            eliminar.disabled = true;
            detalle += n > 0 ? " · tiene transferencias, no se puede eliminar" : " · es la única persona";
        }
        eliminar.setAttribute("aria-label", `Eliminar a ${p.nombre}`);
        fila.querySelector("[data-accion=renombrar]").setAttribute("aria-label", `Renombrar a ${p.nombre}`);
        fila.querySelector(".fila-persona-detalle").textContent = detalle;
        return fila;
    }));
}

async function accionPersonas(evento) {
    const boton = evento.target.closest("[data-accion]");
    if (!boton) return;
    const fila = boton.closest(".fila-persona");

    if (boton.dataset.accion === "renombrar") abrirRenombrar(fila);
    if (boton.dataset.accion === "cancelar-persona") pintarListaPersonas();
    if (boton.dataset.accion === "eliminar-persona") await eliminarPersona(fila, boton);
}

function abrirRenombrar(fila) {
    const formulario = $("plantilla-renombrar").content.firstElementChild.cloneNode(true);
    const campo = formulario.elements.nombre;
    campo.id = `renombrar-${fila.dataset.id}`;
    formulario.querySelector("label").htmlFor = campo.id;
    campo.value = fila.dataset.nombre;
    // El mensaje de error queda asociado al campo, como en el alta.
    const error = formulario.querySelector(".error-campo");
    error.id = `error-renombrar-${fila.dataset.id}`;
    campo.setAttribute("aria-describedby", error.id);

    formulario.addEventListener("submit", (evento) => guardarNombre(evento, fila.dataset.id, fila.dataset.nombre));
    fila.replaceChildren(formulario);
    campo.select();
}

async function guardarNombre(evento, id, nombreAnterior) {
    evento.preventDefault();
    const formulario = evento.target;
    const campo = formulario.elements.nombre;
    const nombre = campo.value.trim();
    const error = formulario.querySelector(".error-campo");
    limpiarErrorCampo(campo, error.id);

    if (!nombre) {
        return mostrarErrorCampo(campo, error.id, "Escribe un nombre");
    }

    const restaurar = ocupar(evento.submitter || formulario.querySelector("[type=submit]"), "Guardando…");
    try {
        const persona = await api(`/personas/${id}`, { metodo: "PUT", datos: { nombre } });
        if (estado.persona === nombreAnterior) {
            estado.persona = persona.nombre;
            guardarPreferencia("persona", persona.nombre);
        }
        avisar("Nombre actualizado");
        await cargarPersonas();
        recargar();
    } catch (e) {
        mostrarErrorCampo(campo, error.id, e.message);
        restaurar();
    }
}

async function eliminarPersona(fila, boton) {
    if (!confirm(`¿Eliminar a ${fila.dataset.nombre}? No se puede deshacer.`)) return;

    const restaurar = ocupar(boton, "Eliminando…");
    try {
        await api(`/personas/${fila.dataset.id}`, { metodo: "DELETE" });
        avisar(`Persona eliminada: ${fila.dataset.nombre}`);
        await cargarPersonas();   // si era la persona elegida, pasa a la primera
        recargar();
    } catch (error) {
        avisar(error.message, "error");
        restaurar();
    }
}

async function agregarPersona(evento) {
    evento.preventDefault();
    const form = evento.target;
    const nombre = $("nombre-persona");
    limpiarErroresDesglose(form, "error-persona");

    if (!nombre.value.trim()) {
        return mostrarErrorCampo(nombre, "error-persona", "Escribe un nombre");
    }
    // Obligatorio: no hay objetivo por defecto, sale del total del desglose.
    const { desglose, campo, error } = leerDesglose(form);
    if (error) return mostrarErrorCampo(campo, "error-persona", error);

    const restaurar = ocupar($("btn-persona"), "Guardando…");
    try {
        const persona = await api("/personas", {
            metodo: "POST",
            datos: { nombre: nombre.value, desglose },
        });
        avisar(`Persona añadida: ${persona.nombre}`);
        form.reset();
        pintarTotalFormulario(form);
        // Si era la primera persona, ya se puede abrir la app.
        if (!$("vista-bienvenida").hidden) {
            await mostrarApp();
            $("principal").focus();   // el formulario ya no se ve: el foco no se pierde
            return;
        }
        await cargarPersonas();
    } catch (error) {
        mostrarErrorCampo(nombre, "error-persona", error.message);
    } finally {
        restaurar();
    }
}


// -----------------------------------------------------
// FILTROS
// -----------------------------------------------------

// El resumen y el historial se cargan siempre juntos y con el mismo mes.
// Devuelve una promesa que termina cuando los dos están pintados (las dos
// cargas gestionan sus propios errores, así que nunca falla).
function recargar({ silenciosa = false } = {}) {
    estado.version += 1;
    // Otro mes u otra persona: la lista vuelve a mostrar solo los últimos.
    // Tras una acción (silenciosa) se deja como estaba.
    if (!silenciosa) mostrarTodos(false);
    marcarMesesCompletos();
    return Promise.all([cargarResumen(estado.version), cargarTransferencias(estado.version, silenciosa)]);
}

function pintarMes() {
    $("filtro-mes").value = estado.mes;
    $("texto-mes").textContent = nombreMes(estado.mes);
    // El enlace lleva al mes que se está llenando; solo sale si se ve otro.
    const boton = $("btn-mes-actual");
    boton.hidden = estado.mes === estado.mesPote;
    boton.textContent = `Volver a ${nombreMes(estado.mesPote).toLowerCase()}`;
}

function cambiarMes(mes) {
    if (!/^\d{4}-\d{2}$/.test(mes)) return Promise.resolve();
    const mismoMes = mes === estado.mes;
    if (!mismoMes) {
        estado.mes = mes;
        estado.anunciar = true;
        proponerFecha();
    }
    pintarMes();
    return recargar({ silenciosa: mismoMes });
}


// iPhone: el teclado no encoge la página, se pone encima, así que una hoja
// pegada abajo quedaría detrás. visualViewport es la parte que se ve de verdad:
// lo que falta hasta el alto de la ventana es lo que tapa el teclado, y la hoja
// se sube eso (--teclado en styles.css). Con zoom (scale ≠ 1) la parte visible
// también encoge sin que haya teclado, así que entonces no se sube nada.
function ajustarTeclado() {
    const visible = window.visualViewport;
    const tapado = Math.abs(visible.scale - 1) < 0.01
        ? Math.max(0, window.innerHeight - visible.height - visible.offsetTop)
        : 0;
    document.documentElement.style.setProperty("--teclado", `${Math.round(tapado)}px`);
}

// Plegables cuyo texto dice lo que pasará al pulsarlos: "Más opciones" cerrado
// y "Menos opciones" abierto. El <summary> lleva los dos textos (data-cerrado y
// data-abierto) y se repinta con el evento "toggle", que el navegador lanza
// tanto al pulsarlo como cuando app.js cambia .open (por ejemplo, tras añadir).
// La flecha es un ::after del CSS, así que no se pierde al cambiar el texto.
function prepararTextoPlegable(summary) {
    const plegable = summary.parentElement;
    const pintar = () => {
        summary.textContent = plegable.open ? summary.dataset.abierto : summary.dataset.cerrado;
    };
    plegable.addEventListener("toggle", pintar);
    pintar();
}

// Ventanas modales: se cierran con su botón ✕, con Escape (lo hace el
// navegador) o con un clic en el fondo oscuro, fuera del contenido.
function prepararDialogo(dialogo, botonCerrar) {
    botonCerrar.addEventListener("click", () => dialogo.close());
    dialogo.addEventListener("click", (evento) => {
        // El relleno de la ventana también es el propio <dialog>: se mira si
        // el clic cayó fuera de su recuadro para no cerrarla por error.
        const caja = dialogo.getBoundingClientRect();
        const fuera = evento.clientX < caja.left || evento.clientX > caja.right
            || evento.clientY < caja.top || evento.clientY > caja.bottom;
        if (evento.target === dialogo && fuera) dialogo.close();
    });
}


// -----------------------------------------------------
// ARRANQUE
// -----------------------------------------------------

document.addEventListener("DOMContentLoaded", () => {
    $("form-login").addEventListener("submit", entrar);
    // Dos botones: en la cabecera (ordenador) y dentro de Ajustes (móvil)
    for (const boton of document.querySelectorAll(".btn-salir")) boton.addEventListener("click", salir);
    for (const summary of document.querySelectorAll("summary[data-abierto]")) prepararTextoPlegable(summary);

    // Firefox y Safari de escritorio no tienen selector de mes: sería un texto
    // invisible. Sin él se queda el nombre del mes y se cambia con las flechas.
    if ($("filtro-mes").type === "month") {
        prepararTeclado($("filtro-mes"));
    } else {
        $("filtro-mes").hidden = true;
        $("texto-mes").removeAttribute("aria-hidden");
    }
    $("filtro-mes").addEventListener("change", (evento) => cambiarMes(evento.target.value));
    // En ordenador, un clic en la caja no abre el calendario por sí solo: se pide.
    $("filtro-mes").addEventListener("click", (evento) => {
        try { evento.target.showPicker(); } catch { /* navegador sin showPicker */ }
    });
    $("mes-anterior").addEventListener("click", () => cambiarMes(sumarMeses(estado.mes, -1)));
    $("mes-siguiente").addEventListener("click", () => cambiarMes(sumarMeses(estado.mes, 1)));
    $("btn-mes-actual").addEventListener("click", () => {
        cambiarMes(estado.mesPote);
        // El enlace se oculta al pulsarlo: el foco pasa a las flechas
        // para no perderlo si se usa el teclado.
        $("mes-anterior").focus();
    });

    $("btn-reintentar-resumen").addEventListener("click", recargar);
    pintarMoneda();
    $("selector-moneda").addEventListener("change", (evento) => cambiarMoneda(evento.target.value));
    colocarSegunPantalla();
    PANTALLA_ESTRECHA.addEventListener("change", colocarSegunPantalla);
    if (window.visualViewport) {
        window.visualViewport.addEventListener("resize", ajustarTeclado);
        window.visualViewport.addEventListener("scroll", ajustarTeclado);
    }
    $("form-nueva").addEventListener("submit", agregarTransferencia);
    $("form-nueva").addEventListener("click", abrirOpcion);
    $("mes-cuenta").addEventListener("change", pintarValoresNueva);
    prepararDialogo($("dialogo-nueva"), $("btn-cerrar-nueva"));
    $("btn-nueva").addEventListener("click", abrirFormularioNueva);
    for (const radio of document.querySelectorAll("#form-nueva input[name=tipo]")) {
        radio.addEventListener("change", pintarTipoNuevo);
    }
    $("fecha").addEventListener("change", () => {
        alCambiarFecha($("fecha"), $("mes-cuenta"));
        pintarValoresNueva();
        marcarMesesCompletos();
    });
    prepararCampoFecha($("fecha"));
    $("form-desglose").addEventListener("submit", guardarDesglose);
    for (const form of [$("form-desglose"), $("form-persona")]) {
        form.addEventListener("input", () => pintarTotalFormulario(form));
    }
    $("lista-transferencias").addEventListener("click", accionLista);
    prepararDialogo($("dialogo-movimiento"), $("btn-cerrar-movimiento"));
    $("contenido-movimiento").addEventListener("click", accionHoja);
    $("btn-ver-todos").addEventListener("click", () =>
        mostrarTodos(!$("lista-transferencias").classList.contains("ver-todos")));
    $("form-persona").addEventListener("submit", agregarPersona);

    const dialogo = $("dialogo-ajustes");
    $("btn-ajustes").addEventListener("click", () => dialogo.showModal());
    prepararDialogo(dialogo, $("btn-cerrar-ajustes"));
    // Al cerrarla se descarta cualquier renombrado o desglose a medias.
    dialogo.addEventListener("close", () => {
        pintarListaPersonas();
        pintarDesglose();
    });
    $("lista-personas").addEventListener("click", accionPersonas);

    iniciar();
});
