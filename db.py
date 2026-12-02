"""Acceso a datos: conexión, creación de tablas y consultas SQL.

Las consultas se escriben con %s (estilo PostgreSQL) y ejecutar() las adapta
a ? cuando el motor es SQLite. Todo el SQL debe funcionar en los dos motores.
"""

import logging
import os
import sqlite3
from contextlib import contextmanager
from datetime import date
from decimal import Decimal

import psycopg

from logica import GASTOS, INGRESO, TIPOS, a_decimal, rango_mes

log = logging.getLogger(__name__)

# sqlite3 no sabe guardar Decimal: se lo pasamos como texto y SQLite lo
# convierte a número porque la columna es numérica.
sqlite3.register_adapter(Decimal, str)

# Columnas del desglose de gastos en config, una por partida de GASTOS
# (gasto_universidad, gasto_alquiler). Salen de una constante del código,
# nunca de lo que envía el usuario, así que se pueden poner en el SQL.
COLUMNAS_GASTO = [f"gasto_{clave}" for clave in GASTOS]


def conectar():
    database_url = os.environ.get("DATABASE_URL")

    if database_url:
        if database_url.startswith("postgres://"):
            database_url = database_url.replace("postgres://", "postgresql://", 1)
        return psycopg.connect(database_url)

    return sqlite3.connect(os.environ.get("SQLITE_PATH", "database.db"))


@contextmanager
def conexion():
    """Abre una conexión y garantiza que se cierra pase lo que pase.

    Si el bloque 'with' termina bien, guarda los cambios (commit); si lanza
    una excepción, los deshace (rollback). Antes, cualquier 'return'
    temprano dejaba la conexión abierta.
    """
    conn = conectar()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def es_sqlite(conn):
    return isinstance(conn, sqlite3.Connection)


def ejecutar(conn, query, params=()):
    if es_sqlite(conn):
        query = query.replace("%s", "?")
    cursor = conn.cursor()
    cursor.execute(query, params)
    return cursor


def crear_tablas():
    with conexion() as conn:
        if es_sqlite(conn):
            log.warning("Usando SQLite en local (%s)",
                        os.environ.get("SQLITE_PATH", "database.db"))
            id_columna = "INTEGER PRIMARY KEY AUTOINCREMENT"
            tipo_fecha = "TEXT"
            falso = "0"
        else:
            id_columna = "SERIAL PRIMARY KEY"
            tipo_fecha = "DATE"
            falso = "FALSE"

        # NUMERIC(12,2) guarda los importes exactos, con 2 decimales.
        # Las tablas que ya existan en producción no cambian: para ellas está
        # el script migraciones/m001_numeric.py.
        ejecutar(conn, f"""
            CREATE TABLE IF NOT EXISTS transferencias (
                id {id_columna},
                monto NUMERIC(12,2) NOT NULL,
                fecha {tipo_fecha} NOT NULL,
                descripcion TEXT,
                persona TEXT NOT NULL,
                confirmada BOOLEAN DEFAULT {falso},
                mes_cuenta TEXT,
                tipo TEXT NOT NULL DEFAULT 'ingreso'
                    CHECK (tipo IN ('ingreso', 'retirada'))
            )
        """)
        ejecutar(conn, f"""
            CREATE TABLE IF NOT EXISTS config (
                id {id_columna},
                persona TEXT NOT NULL,
                objetivo_total NUMERIC(12,2),
                {" ".join(f"{columna} NUMERIC(12,2)," for columna in COLUMNAS_GASTO)}
                CONSTRAINT config_persona_unica UNIQUE (persona)
            )
        """)
        # PIN incorrectos recientes, para el límite de intentos de login
        # (seguridad.LimitadorIntentos). Se guardan en la BD y no en memoria
        # para que el límite sobreviva a reinicios y funcione aunque haya
        # varios procesos (o funciones serverless) atendiendo peticiones.
        # 'momento' son segundos desde 1970 (time.time()).
        ejecutar(conn, f"""
            CREATE TABLE IF NOT EXISTS intentos_login (
                id {id_columna},
                ip TEXT NOT NULL,
                momento BIGINT NOT NULL
            )
        """)
        ejecutar(conn, "CREATE INDEX IF NOT EXISTS intentos_login_ip ON intentos_login (ip)")
        # No se crean personas iniciales: con la BD vacía, la app pide la primera.


# ------------------------
# CONSULTAS
# ------------------------

def _fecha_a_texto(valor):
    # PostgreSQL devuelve un objeto date y SQLite un texto. Se unifica a
    # 'YYYY-MM-DD'; si no, Flask convertiría el date a "Wed, 28 Oct 2026 ...".
    if isinstance(valor, date):
        return valor.isoformat()
    return str(valor)[:10]


_COLUMNAS_TRANSFERENCIA = "id, monto, fecha, descripcion, persona, confirmada, mes_cuenta, tipo"

# Una transferencia cuenta para el mes de "mes_cuenta" si lo tiene; si está
# vacío (lo normal), para el mes de su fecha. Funciona igual en los dos motores.
_FILTRO_MES = """
    persona = %s
    AND (mes_cuenta = %s OR (mes_cuenta IS NULL AND fecha >= %s AND fecha < %s))
"""


def _parametros_mes(persona, mes):
    desde, hasta = rango_mes(mes)
    return (persona, mes, desde, hasta)


def _fila_a_transferencia(fila):
    fecha = _fecha_a_texto(fila[2])
    return {
        "id": fila[0],
        "monto": a_decimal(fila[1]),
        "fecha": fecha,
        "descripcion": fila[3] or "",
        "persona": fila[4],
        "confirmada": bool(fila[5]),
        # Siempre se devuelve el mes para el que cuenta, aunque sea el de la fecha
        "mes_cuenta": fila[6] or fecha[:7],
        "tipo": fila[7],
    }


def obtener_objetivo(conn, persona):
    """Objetivo de la persona en Decimal, o None si la persona no existe."""
    fila = ejecutar(conn,
                    "SELECT objetivo_total FROM config WHERE persona = %s ORDER BY id LIMIT 1",
                    (persona,)).fetchone()
    if fila is None:
        return None
    return a_decimal(fila[0] or 0)


# El objetivo se guarda junto al desglose porque siempre es su suma: se
# cambian a la vez y el resumen sigue leyendo solo objetivo_total.
_SET_DESGLOSE = ", ".join(f"{columna} = %s" for columna in COLUMNAS_GASTO)


def _importes(desglose):
    """Importes del desglose en el mismo orden que COLUMNAS_GASTO."""
    return [desglose[clave] for clave in GASTOS]


def guardar_desglose(conn, persona, desglose, objetivo):
    ejecutar(conn,
             f"UPDATE config SET {_SET_DESGLOSE}, objetivo_total = %s WHERE persona = %s",
             (*_importes(desglose), objetivo, persona))


# Las transferencias guardan el nombre de la persona (no su id), así que
# para saber cuántas tiene cada una se cruzan las tablas por el nombre.
_COLUMNAS_PERSONA = ", ".join(
    ["c.id", "c.persona", "c.objetivo_total"] + [f"c.{columna}" for columna in COLUMNAS_GASTO])
_SELECT_PERSONAS = f"""
    SELECT {_COLUMNAS_PERSONA}, COUNT(t.id)
    FROM config c
    LEFT JOIN transferencias t ON t.persona = c.persona
"""


def _fila_a_persona(fila):
    gastos = fila[3:-1]   # una columna por partida, en el orden de GASTOS
    return {
        "id": fila[0],
        "nombre": fila[1],
        "objetivo": a_decimal(fila[2] or 0),
        # None si la persona aún no tiene desglose (personas de antes de la
        # migración 004): conserva su objetivo hasta que se rellene.
        "desglose": None if all(v is None for v in gastos)
                    else {clave: a_decimal(v or 0) for clave, v in zip(GASTOS, gastos)},
        "transferencias": fila[-1],
    }


def listar_personas(conn):
    filas = ejecutar(conn, _SELECT_PERSONAS + f"""
        GROUP BY {_COLUMNAS_PERSONA}
        ORDER BY c.id
    """).fetchall()
    return [_fila_a_persona(fila) for fila in filas]


def obtener_persona(conn, id):
    fila = ejecutar(conn, _SELECT_PERSONAS + f"""
        WHERE c.id = %s
        GROUP BY {_COLUMNAS_PERSONA}
    """, (id,)).fetchone()
    return _fila_a_persona(fila) if fila else None


def existe_persona(conn, nombre, excepto_id=None):
    """True si ya hay otra persona con ese nombre (sin distinguir mayúsculas)."""
    fila = ejecutar(conn,
                    "SELECT id FROM config WHERE LOWER(persona) = LOWER(%s) AND id <> %s",
                    (nombre, excepto_id or 0)).fetchone()
    return fila is not None


def contar_personas(conn):
    return ejecutar(conn, "SELECT COUNT(*) FROM config").fetchone()[0]


def insertar_persona(conn, nombre, desglose, objetivo):
    columnas = ", ".join(COLUMNAS_GASTO)
    huecos = ", ".join(["%s"] * len(COLUMNAS_GASTO))
    return ejecutar(conn,
                    f"INSERT INTO config (persona, objetivo_total, {columnas}) "
                    f"VALUES (%s, %s, {huecos}) RETURNING id",
                    (nombre, objetivo, *_importes(desglose))).fetchone()[0]


def renombrar_persona(conn, id, nombre_actual, nombre_nuevo):
    """Cambia el nombre en config y en todas sus transferencias.

    Las dos consultas van en la misma transacción (la de conexion()): o se
    cambian las dos o ninguna, y nunca quedan transferencias "huérfanas".
    """
    ejecutar(conn, "UPDATE transferencias SET persona = %s WHERE persona = %s",
             (nombre_nuevo, nombre_actual))
    ejecutar(conn, "UPDATE config SET persona = %s WHERE id = %s", (nombre_nuevo, id))


def eliminar_persona(conn, id):
    ejecutar(conn, "DELETE FROM config WHERE id = %s", (id,))


def listar_transferencias(conn, persona, mes):
    """Transferencias que cuentan para el mes 'YYYY-MM' (por fecha o por mes_cuenta)."""
    filas = ejecutar(conn, f"""
        SELECT {_COLUMNAS_TRANSFERENCIA}
        FROM transferencias
        WHERE {_FILTRO_MES}
        ORDER BY fecha DESC, id DESC
    """, _parametros_mes(persona, mes)).fetchall()
    return [_fila_a_transferencia(fila) for fila in filas]


def sumar_por_estado(conn, persona, mes):
    """Totales del mes en Decimal, por tipo y estado.

    Devuelve un dict {(tipo, confirmada): total}, por ejemplo
    {("ingreso", True): 1070.00, ("retirada", True): 50.00, ...}, con todas
    las combinaciones (0.00 si no hay ninguna).
    """
    filas = ejecutar(conn, f"""
        SELECT tipo, confirmada, COALESCE(SUM(monto), 0)
        FROM transferencias
        WHERE {_FILTRO_MES}
        GROUP BY tipo, confirmada
    """, _parametros_mes(persona, mes)).fetchall()

    totales = {(tipo, estado): Decimal("0.00") for tipo in TIPOS for estado in (True, False)}
    for tipo, confirmada, total in filas:
        totales[(tipo, bool(confirmada))] = a_decimal(total)
    return totales


def obtener_transferencia(conn, id):
    fila = ejecutar(conn, f"""
        SELECT {_COLUMNAS_TRANSFERENCIA}
        FROM transferencias WHERE id = %s
    """, (id,)).fetchone()
    return _fila_a_transferencia(fila) if fila else None


def insertar_transferencia(conn, monto, fecha, descripcion, persona, mes_cuenta=None,
                           tipo=INGRESO):
    return ejecutar(conn, """
        INSERT INTO transferencias (monto, fecha, descripcion, persona, confirmada, mes_cuenta, tipo)
        VALUES (%s, %s, %s, %s, %s, %s, %s)
        RETURNING id
    """, (monto, fecha, descripcion, persona, False, mes_cuenta, tipo)).fetchone()[0]


def actualizar_transferencia(conn, id, monto, fecha, descripcion, mes_cuenta=None,
                             tipo=INGRESO):
    ejecutar(conn, """
        UPDATE transferencias
        SET monto = %s, fecha = %s, descripcion = %s, mes_cuenta = %s, tipo = %s
        WHERE id = %s
    """, (monto, fecha, descripcion, mes_cuenta, tipo, id))


def alternar_confirmacion(conn, id):
    """Invierte 'confirmada' en una sola consulta y devuelve el nuevo valor (o None)."""
    fila = ejecutar(conn,
                    "UPDATE transferencias SET confirmada = NOT confirmada WHERE id = %s RETURNING confirmada",
                    (id,)).fetchone()
    return bool(fila[0]) if fila else None


def eliminar_transferencia(conn, id):
    ejecutar(conn, "DELETE FROM transferencias WHERE id = %s", (id,))


# ------------------------
# INTENTOS DE LOGIN
# ------------------------

def borrar_intentos_antiguos(conn, hasta):
    """Borra los intentos de todas las IP anteriores a 'hasta' (ya no cuentan)."""
    ejecutar(conn, "DELETE FROM intentos_login WHERE momento <= %s", (hasta,))


def insertar_intento(conn, ip, momento):
    return ejecutar(conn,
                    "INSERT INTO intentos_login (ip, momento) VALUES (%s, %s) RETURNING id",
                    (ip, momento)).fetchone()[0]


def contar_intentos(conn, ip, desde):
    """(número de intentos de la IP posteriores a 'desde', momento del más antiguo)."""
    fila = ejecutar(conn,
                    "SELECT COUNT(*), MIN(momento) FROM intentos_login "
                    "WHERE ip = %s AND momento > %s",
                    (ip, desde)).fetchone()
    return fila[0], fila[1]


def borrar_intento(conn, id):
    ejecutar(conn, "DELETE FROM intentos_login WHERE id = %s", (id,))


def borrar_intentos_ip(conn, ip):
    ejecutar(conn, "DELETE FROM intentos_login WHERE ip = %s", (ip,))
