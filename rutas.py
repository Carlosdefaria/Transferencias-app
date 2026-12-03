"""Rutas HTTP: leen la petición, llaman a la lógica y a la BD y responden JSON."""

import hmac
from functools import wraps

from flask import (Blueprint, current_app, jsonify, render_template, request,
                   session)

import cambio
import db
from seguridad import limitador_login
from logica import (DOLAR, INGRESO, RETIRADA, Conflicto, DatosInvalidos, NoEncontrada,
                    calcular_resumen, convertir_resumen, validar_descripcion,
                    validar_fecha, validar_desglose, validar_mes, validar_mes_cuenta,
                    validar_moneda, validar_monto, validar_nombre, validar_tipo)

bp = Blueprint("rutas", __name__)


# ------------------------
# UTILIDADES
# ------------------------

def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if not session.get("auth"):
            return jsonify({"error": "No autorizado"}), 401
        return f(*args, **kwargs)
    return decorated_function


def leer_json():
    """Cuerpo JSON de la petición como dict. Si no es JSON válido, error 400."""
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        raise DatosInvalidos("Cuerpo JSON inválido")
    return data


def objetivo_de(conn, persona, mes):
    """Objetivo y desglose de la persona para el mes; si no existe, error 400."""
    if not persona:
        raise DatosInvalidos("Falta la persona")
    objetivo = db.obtener_objetivo(conn, persona, mes)
    if objetivo is None:
        raise DatosInvalidos("Persona desconocida")
    return objetivo


def importe(valor):
    # Los importes viajan como texto con 2 decimales ("1070.00") para no
    # perder precisión en el JSON; el navegador los convierte para mostrarlos.
    return f"{valor:.2f}"


# ------------------------
# PÁGINA Y SESIÓN
# ------------------------

@bp.route("/")
def home():
    return render_template("index.html")


@bp.route("/login", methods=["POST"])
def login():
    ip = request.remote_addr or "desconocida"

    # El intento se anota antes de comprobar el PIN: cuenta como fallo
    # salvo que el PIN sea correcto (entonces reiniciar() lo borra).
    espera = limitador_login.registrar_intento(ip)
    if espera:
        minutos = (espera + 59) // 60
        respuesta = jsonify({"ok": False,
                             "error": f"Demasiados intentos. Prueba en {minutos} min."})
        respuesta.headers["Retry-After"] = str(espera)
        return respuesta, 429

    data = request.get_json(silent=True)
    pin = str(data.get("pin", "")) if isinstance(data, dict) else ""

    # compare_digest tarda lo mismo acierte o falle, así el tiempo de
    # respuesta no da pistas sobre cuántas cifras son correctas.
    if hmac.compare_digest(pin.encode(), current_app.config["APP_PIN"].encode()):
        limitador_login.reiniciar(ip)
        session.clear()  # sesión nueva al entrar
        session["auth"] = True
        session.permanent = True
        return jsonify({"ok": True})

    return jsonify({"ok": False, "error": "PIN incorrecto"}), 401


@bp.route("/check-auth", methods=["GET"])
def check_auth():
    if session.get("auth"):
        return jsonify({"auth": True})
    return jsonify({"auth": False}), 401


@bp.route("/logout", methods=["POST"])
def logout():
    session.clear()
    return jsonify({"ok": True})


# ------------------------
# TRANSFERENCIAS
# ------------------------

@bp.route("/transferencias", methods=["GET"])
@login_required
def obtener_transferencias():
    persona = request.args.get("persona")
    mes = validar_mes(request.args.get("mes"))

    with db.conexion() as conn:
        objetivo_de(conn, persona, mes)
        transferencias = db.listar_transferencias(conn, persona, mes)

    for t in transferencias:
        t["monto"] = importe(t["monto"])

    return jsonify({"mes": mes, "transferencias": transferencias})


@bp.route("/transferencias", methods=["POST"])
@login_required
def crear_transferencia():
    data = leer_json()
    monto = validar_monto(data.get("monto"))
    fecha = validar_fecha(data.get("fecha"))
    descripcion = validar_descripcion(data.get("descripcion"))
    mes_cuenta = validar_mes_cuenta(data.get("mes_cuenta"), fecha)
    tipo = validar_tipo(data.get("tipo"))
    persona = data.get("persona")

    with db.conexion() as conn:
        objetivo_de(conn, persona, fecha[:7])   # solo comprueba que la persona existe
        nuevo_id = db.insertar_transferencia(conn, monto, fecha, descripcion, persona,
                                             mes_cuenta, tipo)

    return jsonify({"mensaje": "Transferencia creada", "id": nuevo_id}), 201


@bp.route("/transferencias/<int:id>", methods=["PUT"])
@login_required
def editar_transferencia(id):
    data = leer_json()
    monto = validar_monto(data.get("monto"))
    fecha = validar_fecha(data.get("fecha"))
    descripcion = validar_descripcion(data.get("descripcion"))
    mes_cuenta = validar_mes_cuenta(data.get("mes_cuenta"), fecha)
    tipo = validar_tipo(data.get("tipo"))

    with db.conexion() as conn:
        transferencia = db.obtener_transferencia(conn, id)
        if transferencia is None:
            raise NoEncontrada("No existe")
        if transferencia["confirmada"]:
            raise Conflicto("No se puede editar una transferencia confirmada")
        db.actualizar_transferencia(conn, id, monto, fecha, descripcion, mes_cuenta, tipo)

    return jsonify({"ok": True})


@bp.route("/transferencias/<int:id>/confirmar", methods=["PATCH"])
@login_required
def confirmar_transferencia(id):
    with db.conexion() as conn:
        confirmada = db.alternar_confirmacion(conn, id)

    if confirmada is None:
        raise NoEncontrada("No encontrada")
    return jsonify({"confirmada": confirmada})


@bp.route("/transferencias/<int:id>", methods=["DELETE"])
@login_required
def eliminar_transferencia(id):
    with db.conexion() as conn:
        transferencia = db.obtener_transferencia(conn, id)
        if transferencia is None:
            raise NoEncontrada("No existe")
        if transferencia["confirmada"]:
            raise Conflicto("No se puede eliminar una transferencia confirmada")
        db.eliminar_transferencia(conn, id)

    return jsonify({"mensaje": "ok"})


# ------------------------
# RESUMEN Y DESGLOSE
# ------------------------

@bp.route("/resumen", methods=["GET"])
@login_required
def obtener_resumen():
    persona = request.args.get("persona")
    mes = validar_mes(request.args.get("mes"))
    moneda = validar_moneda(request.args.get("moneda"))

    with db.conexion() as conn:
        objetivo = objetivo_de(conn, persona, mes)
        totales = db.sumar_por_estado(conn, persona, mes)

    resumen = calcular_resumen(
        recibido=totales[(INGRESO, True)],
        pendiente=totales[(INGRESO, False)],
        objetivo=objetivo["objetivo"],
        retirado=totales[(RETIRADA, True)],
        retirado_pendiente=totales[(RETIRADA, False)],
    )

    respuesta = {
        clave: importe(resumen[clave])
        for clave in ("total_confirmado", "pendiente", "retirado", "objetivo", "restante",
                      "restante_tras_pendiente")
    }
    respuesta.update({
        "porcentaje": float(resumen["porcentaje"]),
        "porcentaje_pendiente": float(resumen["porcentaje_pendiente"]),
        "mes": mes,
        # El desglose de este mes (su total es el objetivo); None si no tiene.
        "desglose": desglose_a_json(objetivo["desglose"]),
        # Solo si se pide en dólares; None si el BCE no responde (se ve en euros).
        "conversion": conversion_a_json(resumen, objetivo["desglose"]) if moneda == DOLAR else None,
    })
    return jsonify(respuesta)


def conversion_a_json(resumen, desglose):
    """Cifras del resumen en dólares con el tipo del BCE, o None si no hay tipo."""
    tipo = cambio.tipo_dolar()
    if tipo is None:
        return None
    convertido = convertir_resumen(resumen, desglose, tipo["tasa"])
    return {
        "moneda": DOLAR,
        "tasa": str(tipo["tasa"]),
        "fecha": tipo["fecha"],
        **{clave: importe(convertido[clave])
           for clave in ("total_confirmado", "restante", "restante_tras_pendiente", "objetivo")},
        "desglose": desglose_a_json(convertido["desglose"]),
    }


@bp.route("/desglose", methods=["POST"])
@login_required
def guardar_desglose():
    """Guarda el desglose de gastos de una persona desde un mes.

    Su total es el objetivo de ese mes y de los siguientes, hasta el próximo
    cambio guardado. Los meses anteriores conservan su objetivo.
    """
    data = leer_json()
    desglose, objetivo = validar_desglose(data.get("desglose"))
    mes = validar_mes(data.get("mes"))

    with db.conexion() as conn:
        objetivo_de(conn, data.get("persona"), mes)
        db.guardar_desglose(conn, data.get("persona"), mes, desglose, objetivo)

    return jsonify({"mensaje": "ok", "mes": mes, "objetivo": importe(objetivo),
                    "desglose": desglose_a_json(desglose)})


# ------------------------
# PERSONAS
# ------------------------

def desglose_a_json(desglose):
    return None if desglose is None else {clave: importe(v) for clave, v in desglose.items()}


def persona_a_json(conn, persona):
    """Persona con el objetivo y el desglose del mes actual."""
    actual = db.obtener_objetivo(conn, persona["nombre"], validar_mes())
    return {**persona, "objetivo": importe(actual["objetivo"]),
            "desglose": desglose_a_json(actual["desglose"])}


@bp.route("/personas", methods=["GET"])
@login_required
def obtener_personas():
    with db.conexion() as conn:
        personas = [persona_a_json(conn, p) for p in db.listar_personas(conn)]
    return jsonify(personas)


@bp.route("/personas", methods=["POST"])
@login_required
def crear_persona():
    data = leer_json()
    nombre = validar_nombre(data.get("nombre"))
    # El objetivo no se envía: es el total del desglose.
    desglose, objetivo = validar_desglose(data.get("desglose"))

    with db.conexion() as conn:
        if db.existe_persona(conn, nombre):
            raise Conflicto("Ya existe una persona con ese nombre")
        nuevo_id = db.insertar_persona(conn, nombre, desglose, objetivo)
        persona = persona_a_json(conn, db.obtener_persona(conn, nuevo_id))

    return jsonify(persona), 201


@bp.route("/personas/<int:id>", methods=["PUT"])
@login_required
def renombrar_persona(id):
    nombre = validar_nombre(leer_json().get("nombre"))

    with db.conexion() as conn:
        persona = db.obtener_persona(conn, id)
        if persona is None:
            raise NoEncontrada("No existe")
        if db.existe_persona(conn, nombre, excepto_id=id):
            raise Conflicto("Ya existe una persona con ese nombre")
        db.renombrar_persona(conn, id, persona["nombre"], nombre)
        persona = persona_a_json(conn, db.obtener_persona(conn, id))

    return jsonify(persona)


@bp.route("/personas/<int:id>", methods=["DELETE"])
@login_required
def eliminar_persona(id):
    with db.conexion() as conn:
        persona = db.obtener_persona(conn, id)
        if persona is None:
            raise NoEncontrada("No existe")
        # Nunca se borra historial: solo se elimina a quien no tiene transferencias.
        if persona["transferencias"]:
            raise Conflicto(f"{persona['nombre']} tiene transferencias guardadas "
                            "y no se puede eliminar")
        if db.contar_personas(conn) <= 1:
            raise Conflicto("Tiene que quedar al menos una persona")
        db.eliminar_persona(conn, id, persona["nombre"])

    return jsonify({"mensaje": "ok"})

