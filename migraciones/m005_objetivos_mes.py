"""Migración 005: objetivos distintos por mes (tabla objetivos).

Crea la tabla objetivos. Cada fila es un cambio del desglose de una persona
que vale desde un mes (columna desde, 'AAAA-MM') hasta el siguiente cambio;
su total (objetivo) es el objetivo de esos meses. Los meses anteriores al
primer cambio siguen usando el desglose y el objetivo de config, así que
nada cambia hasta que se guarde un desglose. No modifica datos existentes.

Solo para PostgreSQL. Ejecutar desde la raíz del proyecto:

    python -m migraciones.m005_objetivos_mes comprobar   # solo lee
    python -m migraciones.m005_objetivos_mes aplicar     # crea la tabla
    python -m migraciones.m005_objetivos_mes revertir    # la borra

También se puede hacer pegando el SQL de migraciones/README.md en el
editor SQL de Neon. Hay que aplicarla ANTES de desplegar el código que la usa.
"""

import argparse
import os
import sys

import psycopg
from dotenv import load_dotenv

from migraciones.m001_numeric import confirmar_destino

# Escrito a mano (no desde db.COLUMNAS_GASTO): una migración describe un
# cambio concreto y no debe cambiar si mañana cambia el código.
SQL_APLICAR = """
    CREATE TABLE objetivos (
        id SERIAL PRIMARY KEY,
        persona TEXT NOT NULL,
        desde TEXT NOT NULL,
        objetivo NUMERIC(12,2) NOT NULL,
        gasto_universidad NUMERIC(12,2) NOT NULL,
        gasto_alquiler NUMERIC(12,2) NOT NULL,
        CONSTRAINT objetivos_persona_desde UNIQUE (persona, desde)
    )
"""
SQL_REVERTIR = "DROP TABLE objetivos"


def tabla_existe(conn):
    fila = conn.execute("SELECT to_regclass('objetivos')").fetchone()
    return fila[0] is not None


def contar_cambios(conn):
    """Cuántos cambios de objetivo hay guardados (al revertir se perderían)."""
    return conn.execute("SELECT COUNT(*) FROM objetivos").fetchone()[0]


def comprobar(conn):
    """Devuelve True si la tabla existe."""
    existe = tabla_existe(conn)
    print("Tabla objetivos:", "ya existe" if existe else "no existe")
    if existe:
        print(f"Cambios de objetivo guardados: {contar_cambios(conn)}")
    return existe


def aplicar(conn):
    """Crea la tabla dentro de la transacción de 'conn' (sin commit)."""
    conn.execute(SQL_APLICAR)


def revertir(conn):
    """Borra la tabla dentro de la transacción de 'conn' (sin commit)."""
    conn.execute(SQL_REVERTIR)


def main(argv=None):
    load_dotenv()
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("accion", choices=["comprobar", "aplicar", "revertir"])
    parser.add_argument("--url", help="URL de PostgreSQL (por defecto DATABASE_URL)")
    args = parser.parse_args(argv)

    url = args.url or os.environ.get("DATABASE_URL")
    if not url:
        print("Falta la URL: usa --url o define DATABASE_URL")
        return 1
    url = url.replace("postgres://", "postgresql://", 1)

    with psycopg.connect(url) as conn:
        existe = comprobar(conn)

        if args.accion == "comprobar":
            conn.rollback()
            return 0
        if args.accion == "aplicar" and existe:
            print("La migración ya está aplicada.")
            return 1
        if args.accion == "revertir":
            if not existe:
                print("No hay nada que revertir.")
                return 1
            cambios = contar_cambios(conn)
            if cambios:
                print(f"AVISO: se perderán {cambios} cambios de objetivo. Todos los "
                      "meses volverán a usar el desglose de cada persona en config.")

        if not confirmar_destino(conn):
            print("Cancelado.")
            return 1

        aplicar(conn) if args.accion == "aplicar" else revertir(conn)
        conn.commit()
        print("Hecho.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
