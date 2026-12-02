"""Test de la migración FLOAT -> NUMERIC. Solo con PostgreSQL de pruebas.

Se ejecuta con:  TEST_DATABASE_URL=postgresql://.../algo_test python -m pytest
Sin TEST_DATABASE_URL, se salta.
"""

import os
from decimal import Decimal

import psycopg
import pytest

from conftest import crear
from migraciones import (m001_numeric, m002_mes_cuenta, m003_tipo, m004_desglose,
                         m005_objetivos_mes)

pytestmark = pytest.mark.skipif(not os.environ.get("TEST_DATABASE_URL"),
                                reason="Necesita TEST_DATABASE_URL (PostgreSQL)")

ESQUEMA_ANTIGUO = [
    "DROP TABLE IF EXISTS transferencias",
    "DROP TABLE IF EXISTS config",
    "DROP TABLE IF EXISTS objetivos",
    """CREATE TABLE transferencias (
        id SERIAL PRIMARY KEY, monto FLOAT NOT NULL, fecha DATE NOT NULL,
        descripcion TEXT, persona TEXT NOT NULL, confirmada BOOLEAN DEFAULT FALSE)""",
    """CREATE TABLE config (
        id SERIAL PRIMARY KEY, persona TEXT NOT NULL, objetivo_total FLOAT)""",
    "INSERT INTO config (persona, objetivo_total) VALUES ('Marta', 1070), ('Juan', 1070)",
    """INSERT INTO transferencias (monto, fecha, persona, confirmada) VALUES
        (0.1, '2026-10-01', 'Marta', TRUE), (0.2, '2026-10-02', 'Marta', TRUE),
        (535.555, '2026-10-03', 'Juan', FALSE)""",
]


@pytest.fixture
def conn_antigua():
    with psycopg.connect(os.environ["TEST_DATABASE_URL"]) as conn:
        for sql in ESQUEMA_ANTIGUO:
            conn.execute(sql)
        conn.commit()
        yield conn


def test_aplicar_y_revertir(conn_antigua):
    assert m001_numeric.comprobar(conn_antigua) == []

    m001_numeric.aplicar(conn_antigua)
    conn_antigua.commit()
    assert m001_numeric.tipos_actuales(conn_antigua) == {
        "transferencias.monto": "numeric", "config.objetivo_total": "numeric"}
    montos = [m for (m,) in conn_antigua.execute("SELECT monto FROM transferencias ORDER BY id")]
    assert montos == [Decimal("0.10"), Decimal("0.20"), Decimal("535.56")]

    # Aplicarla dos veces no está permitido
    assert m001_numeric.comprobar(conn_antigua) == ["La migración ya está aplicada"]

    m001_numeric.revertir(conn_antigua)
    conn_antigua.commit()
    assert m001_numeric.tipos_actuales(conn_antigua) == {
        "transferencias.monto": "double precision", "config.objetivo_total": "double precision"}


def test_no_se_aplica_con_personas_repetidas(conn_antigua):
    conn_antigua.execute("INSERT INTO config (persona, objetivo_total) VALUES ('Juan', 900)")
    problemas = m001_numeric.comprobar(conn_antigua)
    assert any("repetidas" in p for p in problemas)


def test_si_falla_no_cambia_nada(conn_antigua):
    conn_antigua.execute("INSERT INTO config (persona, objetivo_total) VALUES ('Juan', 900)")
    conn_antigua.commit()
    with pytest.raises(psycopg.errors.UniqueViolation):
        m001_numeric.aplicar(conn_antigua)
    conn_antigua.rollback()
    assert m001_numeric.tipos_actuales(conn_antigua)["transferencias.monto"] == "double precision"


def test_la_app_funciona_antes_y_despues_de_migrar(conn_antigua, sesion):
    # 'sesion' ha creado tablas nuevas; se vuelve al esquema antiguo. El código
    # actual necesita los cambios de las migraciones 002 a 005, que se
    # aplican antes de desplegarlo.
    for sql in ESQUEMA_ANTIGUO:
        conn_antigua.execute(sql)
    m002_mes_cuenta.aplicar(conn_antigua)
    m003_tipo.aplicar(conn_antigua)
    m004_desglose.aplicar(conn_antigua)
    m005_objetivos_mes.aplicar(conn_antigua)
    conn_antigua.commit()
    # Las personas de antes de la 004 conservan su objetivo y no tienen desglose
    marta = next(p for p in sesion.get("/personas").get_json() if p["nombre"] == "Marta")
    assert (marta["objetivo"], marta["desglose"]) == ("1070.00", None)

    def resumen():
        return sesion.get("/resumen?persona=Marta&mes=2026-10").get_json()

    assert resumen()["total_confirmado"] == "0.30"
    crear(sesion, monto="10.05", fecha="2026-10-04")

    m001_numeric.aplicar(conn_antigua)
    conn_antigua.commit()
    assert resumen()["total_confirmado"] == "0.30"
    assert resumen()["pendiente"] == "10.05"
    crear(sesion, monto="1.01", fecha="2026-10-05")
    assert resumen()["pendiente"] == "11.06"


def test_m002_aplicar_y_revertir(conn_antigua):
    assert m002_mes_cuenta.comprobar(conn_antigua) is False
    m002_mes_cuenta.aplicar(conn_antigua)
    conn_antigua.commit()
    assert m002_mes_cuenta.columna_existe(conn_antigua)
    # Las transferencias que ya había siguen contando por su fecha
    assert m002_mes_cuenta.con_mes_distinto(conn_antigua) == 0

    m002_mes_cuenta.revertir(conn_antigua)
    conn_antigua.commit()
    assert not m002_mes_cuenta.columna_existe(conn_antigua)


def test_m003_aplicar_y_revertir(conn_antigua):
    assert m003_tipo.comprobar(conn_antigua) is False
    m003_tipo.aplicar(conn_antigua)
    conn_antigua.commit()
    assert m003_tipo.columna_existe(conn_antigua)
    # Las transferencias que ya había quedan como ingresos
    assert m003_tipo.contar_retiradas(conn_antigua) == 0

    m003_tipo.revertir(conn_antigua)
    conn_antigua.commit()
    assert not m003_tipo.columna_existe(conn_antigua)


def test_m005_aplicar_y_revertir(conn_antigua):
    assert m005_objetivos_mes.comprobar(conn_antigua) is False
    m005_objetivos_mes.aplicar(conn_antigua)
    conn_antigua.commit()
    assert m005_objetivos_mes.tabla_existe(conn_antigua)
    # Empieza vacía: todos los meses siguen usando el objetivo de config
    assert m005_objetivos_mes.contar_cambios(conn_antigua) == 0

    m005_objetivos_mes.revertir(conn_antigua)
    conn_antigua.commit()
    assert not m005_objetivos_mes.tabla_existe(conn_antigua)
