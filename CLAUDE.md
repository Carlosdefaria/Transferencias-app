# Control de Transferencias

App web Flask para controlar las transferencias mensuales que me envía mi padre y compararlas con un objetivo mensual por persona, que es el total de su desglose de gastos (se indica al crearla y se cambia desde la app; cada mes puede tener uno distinto).

## Funcionalidades actuales
- CRUD de transferencias (monto, fecha, descripción); confirmar/desconfirmar. Las confirmadas no se pueden eliminar. El historial es una lista continua (filas separadas por una línea, sin tarjeta por movimiento): descripción en negrita a la izquierda, importe a la derecha y, debajo, la fecha y las acciones como enlaces de texto (`.enlace`). Un punto de color marca el estado (verde confirmada, naranja pendiente, rojo retirada confirmada) y solo las pendientes llevan además la etiqueta "Pendiente". La leyenda de los puntos sale una sola vez encima de la lista, en una línea (`#leyenda-historial`, oculta si está vacía); la ayuda "márcala antes como pendiente" va plegada tras un botón "i" a su derecha (`<details class="info">`, sin JS).
- Alta de transferencias como "entrada rápida" (lo que más destaca de la app): a la vista solo el importe grande (`.importe-grande`) y unos botones (`.valor`) que resumen la fecha, el pote y el tipo que se usarán (`pintarValoresNueva()`); al pulsarlos se abre "Más opciones" (`#mas-opciones`, con tipo, fecha, mes del pote y descripción), que se vuelve a plegar tras añadir. En ordenador es la primera tarjeta de la columna izquierda (`#tarjeta-nueva`, encima del Resumen). En móvil y tablet (menos de 900 px) va en una hoja inferior (`<dialog id="dialogo-nueva">`) que se abre con el botón flotante "+" (`#btn-nueva`) y se cierra al añadir: `colocarFormularioNueva()` mueve el mismo nodo (`#contenido-nueva`) entre la tarjeta y la hoja según el ancho.
- Una transferencia cuenta para el mes de su fecha salvo que tenga `mes_cuenta` (columna opcional, `AAAA-MM`): así se registran adelantos (recibida en octubre para noviembre). Solo puede ser el mes de la fecha o el siguiente, nunca uno pasado, y solo se guarda si es el siguiente (`logica.validar_mes_cuenta`); la API siempre devuelve el mes efectivo en `mes_cuenta`. En la interfaz se elige entre el mes de la fecha y el siguiente. En el historial no lleva etiqueta: su fecha, de otro mes, ya lo indica. Al añadir (no al editar), si uno de esos dos meses ya tiene el objetivo cumplido (lo confirmado llega al objetivo), su opción sale desactivada ("· completo") y se elige el otro (`marcarMesesCompletos()` en `static/app.js`, consulta `/resumen`); si los dos están completos, se dejan ambos con un aviso. Es solo una ayuda de la interfaz: la API no lo impide.
- Retiradas del pote: columna `tipo` (`ingreso` por defecto o `retirada`, `logica.validar_tipo`). Una retirada es dinero que se coge de lo recaudado (p. ej. un regalo): el monto se guarda positivo y resta del mes. Sigue el mismo flujo que una transferencia (pendiente → confirmada) y usa el mismo selector de mes, ahora "Del pote de" (así resta del pote que se está llenando). En el formulario de alta se elige "Recibida / Retirada del pote" (vuelve a "Recibida" tras añadir); en la edición, con un `<select>`. En el historial se muestra con "−" y el importe en rojo (`--retirada`, mismo tono que `--peligro`), con el texto "Retirada del pote" solo para lectores de pantalla; si está confirmada, su punto es rojo en vez de verde. `/resumen` devuelve `total_confirmado` y `pendiente` netos (ingresos − retiradas, pueden ser negativos) y `retirado` (retiradas confirmadas); la cifra "Retirado" solo aparece si es mayor que 0.
- Filtro por mes: la app se abre en el mes que se está llenando (`estado.mesPote`, `calcularMesPote()`): el actual o, si lo confirmado ya llega al objetivo (`mesCompleto()`, mismo criterio que la barra verde), el siguiente. Se calcula solo al abrir, con la persona inicial; cambiar de persona no mueve el mes. La lista y el resumen usan siempre el mismo mes. Si se ve otro mes, aparece el enlace "Volver a <mes que se está llenando>" (`#btn-mes-actual`, clase `.enlace`); en ese mes está oculto. El formulario de alta propone una fecha que cuente para el mes que se ve (hoy; en el mes siguiente, hoy como adelanto; en otro mes, el día 1) y su título nombra a la persona. Tras una acción, la lista se actualiza sin esqueleto (`recargar({ silenciosa: true })`). Totales del mes: confirmado, pendiente, objetivo, restante y barra de progreso. La barra cambia de color por tramos fijos del % confirmado (rojo <33 %, naranja 33–66 %, azul 66–99 %, verde cumplido) con una etiqueta de texto; los tramos están en `TRAMOS` de `static/app.js` y los colores en las variables `--tramo-*` de `styles.css`.
- Desglose de gastos por persona: partidas fijas (Universidad y Alquiler y manutención, `logica.GASTOS`), de las que solo se editan los importes. Cada una tiene su columna `gasto_<clave>` en `config` (`db.COLUMNAS_GASTO`). Cada importe puede ser 0, pero el total tiene que ser mayor que 0 (`logica.validar_desglose`). **El objetivo mensual es siempre el total del desglose**: no se edita aparte.
- **Objetivos por mes**: cada mes puede tener un desglose (y objetivo) distinto. El de `config` es el que se puso al crear la persona; cada cambio se guarda en la tabla `objetivos` (`persona`, `desde` `AAAA-MM`, `objetivo`, `gasto_*`; única por persona y mes) y vale desde ese mes hasta el siguiente cambio: los meses anteriores no cambian. `db.obtener_objetivo(conn, persona, mes)` devuelve el último cambio con `desde <= mes` o, si no hay, el de `config`. `POST /desglose` recibe `mes` (por defecto el actual) y guarda (o sustituye) el cambio de ese mes. `/resumen` devuelve el objetivo y el `desglose` de su mes; `GET /personas`, los del mes actual. Renombrar o eliminar una persona también cambia o borra sus filas de `objetivos`.
- Se edita en la ventana "Ajustes" (`#form-desglose`, con el nombre de la persona elegida en el título: `pintarNombrePersona()`) y se guarda desde el mes que se está viendo (`#mes-desglose` lo nombra en la ayuda); el formulario muestra el total mientras se escribe (`pintarTotalFormulario()`). Las personas anteriores a la migración 004 tienen el desglose vacío (`desglose: null` en `GET /personas`): conservan su objetivo y la tarjeta dice "Sin desglose" hasta que se rellene.
- Login con un único PIN compartido (`APP_PIN`, obligatorio en producción) y sesión de Flask (30 días). Máximo 5 PIN incorrectos cada 15 minutos por IP (`seguridad.limitador_login`, en memoria). Las personas no son usuarios con login propio: se eligen en un selector y filtran los datos.
- Gestión de personas desde la app (botón "Ajustes" de la cabecera, que abre una ventana modal `<dialog id="dialogo-ajustes">` con el desglose de gastos y las personas): añadir, renombrar (también cambia el nombre en sus transferencias) y eliminar. Solo se elimina a quien no tiene transferencias y nunca a la última. Al añadir una persona se piden su nombre y su desglose (obligatorio: no hay objetivo por defecto). El selector se construye con `GET /personas`. Una BD nueva empieza sin personas: la app muestra la pantalla "Añade la primera persona" (`#vista-bienvenida`, `mostrarBienvenida()`), que usa el mismo formulario de Ajustes (`#form-persona`, se mueve el nodo) y, al añadirla, abre la app.
- Tarjeta "Desglose de gastos" (debajo del historial, plegada por defecto): importes y total (= objetivo) de la persona elegida en el mes que se ve, pintados por `pintarDesglose()` con `estado.desglose` (lo trae `/resumen`).
- Todo se guarda, se muestra y se edita en euros. No hay conversión de divisas ni selector de moneda.

## Estructura
- `app.py`: crea la app (`crear_app()`), registra las rutas y convierte los errores en JSON. Gunicorn usa `app:app`.
- `rutas.py`: Blueprint con las rutas; solo leen la petición, llaman a `logica`/`db` y responden.
- `logica.py`: validaciones y cálculos (`calcular_resumen`). Sin Flask ni BD. Errores de negocio (`DatosInvalidos` 400, `NoEncontrada` 404, `Conflicto` 409).
- `seguridad.py`: detección de producción (`RENDER=true` o `APP_ENV=produccion`), PIN, límite de intentos y cabeceras (CSP, HSTS, nosniff…). `app.py` además rechaza peticiones que modifican datos desde otro `Origin` y en producción usa `ProxyFix` para ver la IP real.
- `db.py`: conexión (`conexion()` hace commit/rollback y siempre cierra), creación de tablas y todas las consultas SQL.
- `migraciones/`: scripts de cambio de esquema para PostgreSQL, que se ejecutan a mano (`comprobar`/`aplicar`/`revertir`). Nunca se ejecutan al desplegar.
- `tests/`: pytest (`python -m pytest`). Usan SQLite temporal y nunca `DATABASE_URL`; con `TEST_DATABASE_URL` (nombre de BD con "test") se prueban contra PostgreSQL.
- `templates/index.html`: estructura de la interfaz (sin JS en línea ni `onclick`; usa `<template>` para las filas del historial y el formulario de edición).
- `static/app.js`: comportamiento de la interfaz (`api()` centraliza las llamadas `fetch` y vuelve al login si la sesión caduca). Los textos se insertan con `textContent`, nunca con `innerHTML`.
- `static/manifest.json` e `static/iconos/`: hacen la app instalable en el móvil (icono y pantalla completa). Sin service worker: no funciona sin conexión.
- Fechas en DD/MM/AAAA: los campos `type="date"` van dentro de `.caja-fecha`, con el texto pintado por `pintarFecha()` y el campo nativo invisible encima (el formato nativo depende del idioma del dispositivo). El selector de mes usa la misma técnica (`.caja-mes`).
- `static/styles.css`: estilos mobile first, variables en `:root` (colores, escala de texto `--texto-*`, iconos `--ico-*`), espaciado en múltiplos de .25rem y modo oscuro con `prefers-color-scheme`.
- `backup.py`: copia de seguridad local con `pg_dump` (rutas de Windows por defecto, configurables con `BACKUP_DIR`/`PG_DUMP_PATH`), conserva `BACKUP_DIAS` días y no borra nada si el backup falla.
- `Procfile` (`web: gunicorn app:app`), `runtime.txt` (python-3.11.9), `requirements.txt` (producción, UTF-8), `requirements-dev.txt` (añade pytest), `.env.example`.

Rutas: `/`, `/login`, `/check-auth`, `/logout`, `/transferencias` (GET con `persona` y `mes` / POST), `/transferencias/<id>` (PUT/DELETE; no se permiten sobre confirmadas → 409), `/transferencias/<id>/confirmar` (PATCH), `/resumen` (incluye `retirado` y el `desglose` del mes), `/desglose` (POST con `persona`, `mes` y `desglose`), `/personas` (GET con el `objetivo` y el `desglose` del mes actual / POST con `nombre` y `desglose`), `/personas/<id>` (PUT renombra / DELETE; 409 si tiene transferencias o es la última). Todas las de datos usan `@login_required`. En la interfaz los importes se escriben en campos de texto (`inputmode="decimal"`) y `leerImporte()` acepta coma o punto. Los importes viajan en JSON como texto con 2 decimales (`"250.00"`) y las fechas como `YYYY-MM-DD`.

## Stack
Python 3.11 + Flask, HTML/CSS/JS básico (sin React), SQLite (`database.db`) en desarrollo y PostgreSQL (psycopg 3) en producción, Render + Gunicorn, Git/GitHub.

Variables en `.env` (python-dotenv): `SECRET_KEY` (obligatoria), `DATABASE_URL` (si falta, se usa SQLite), `APP_PIN` (obligatoria en producción; en local, `1234` por defecto), `RENDER` (la pone Render: activa cookies `Secure`, HSTS y `ProxyFix`), `PROXY_SALTOS` (proxies delante de la app, 1 por defecto), `DB_PASSWORD`, `BACKUP_DIR`, `PG_DUMP_PATH`, `BACKUP_DIAS` (solo `backup.py`). Plantilla en `.env.example`.

Las consultas se escriben con `%s` y se ejecutan con `db.ejecutar(conn, query, params)`, que las adapta a `?` en SQLite. Cualquier SQL nuevo debe funcionar en ambos motores (los meses se filtran con `db._FILTRO_MES`: `mes_cuenta` si existe y, si no, `fecha >= inicio AND fecha < fin`). `SQLITE_PATH` cambia la ruta de la BD local.

## Prioridades técnicas
- Arquitectura simple, sin dependencias ni abstracciones innecesarias.
- Sin nombres de personas ni importes fijos en el código: personas y objetivos se crean y se editan desde la app. Los tests crean sus propias personas de prueba (`PERSONAS_TEST` en `tests/conftest.py`).
- Código legible; lógica de negocio separada de la presentación; sin duplicación.
- Validar datos en el backend, gestionar errores, consultas parametrizadas.
- Nunca exponer claves ni credenciales.
- La CSP solo permite scripts y estilos propios: nada de JS/CSS en línea ni `onclick` en el HTML, y nada de `innerHTML` con datos.
- Importes con Decimal, nunca float. El código usa Decimal y las tablas nuevas se crean con `NUMERIC(12,2)` y `config.persona` única. Las tablas ya existentes en producción se migran a mano con `migraciones/m001_numeric.py` (ver `migraciones/README.md`); el código funciona con ambos esquemas. Las columnas `mes_cuenta` (`m002_mes_cuenta.py`), `tipo` (`m003_tipo.py`) y `gasto_*` (`m004_desglose.py`) y la tabla `objetivos` (`m005_objetivos_mes.py`) sí son obligatorias: hay que añadirlas en producción antes de desplegar el código que las usa.
- Preservar funcionalidades existentes y compatibilidad con Render.

## Cómo trabajar conmigo
- Soy estudiante de Ingeniería Informática (Python, HTML/CSS, JS básico) y quiero aprender, no solo copiar código.
- Analiza antes de proponer; explica brevemente qué cambia y por qué.
- Cambios incrementales, una mejora por rama, sin funcionalidades que no pida.
- No inventes nombres de funciones, rutas o variables que no hayas comprobado.
- No elimines funcionalidades sin consultarme; si falta información, pregunta.
- No propongas reescribir desde cero; mejoras graduales y probadas.
- Estilo profesional, directo y sin tecnicismos sin explicar.

## Conectores MCP (`.mcp.json`)
- `.mcp.json` define dos conectores de proyecto: Neon (base de datos PostgreSQL) y Render (despliegue).
- Neon se autoriza con OAuth desde `/mcp`. Solo tiene acceso al proyecto `app-transferencias` (`holy-bird-16822427`), cuya única rama es `production`.
- Render necesita la variable de entorno `RENDER_API_KEY`. Solo está en el ordenador local y nunca se guarda en el repo.
- El servidor MCP de Render a veces falla de forma temporal (503 o timeout). Si pasa, reconectar desde `/mcp` más tarde antes de pensar que la clave está mal.

### Tipos de sesión
- **Sesión local ("This computer")**: para infraestructura. Logs y estado de los despliegues en Render; esquema y consultas en Neon.
- **Sesión en la nube conectada al repo de GitHub**: para código, con ramas y pull requests. No tiene acceso a Render ni a Neon.

### Reglas
- En sesiones locales, los conectores se usan sobre todo para leer. Antes de cualquier cambio (variables de entorno, despliegues, migraciones, SQL que modifique datos), explicar qué se hará y esperar mi confirmación.
- No cambiar código del proyecto en sesiones locales: mi carpeta puede ir por detrás de GitHub. El código se cambia en sesiones con el repo.
- Nunca ejecutar SQL que modifique datos en `production` sin mi confirmación. Para pruebas, proponer una rama de desarrollo en Neon.
- Nunca mostrar, copiar ni guardar claves ni credenciales.
- Si una tarea de código necesita información de Render o Neon, decirme qué consultar; yo la paso desde una sesión local.
