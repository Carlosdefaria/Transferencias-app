"""Tipo de cambio euro → dólar del Banco Central Europeo (BCE).

El BCE publica cada día laborable, hacia las 16:00 (hora de España), un tipo
de referencia: el precio medio del dólar, sin margen de ningún banco. Es
gratuito y no necesita clave. Solo se usa para MOSTRAR cifras en dólares:
en la base de datos todo sigue en euros.

Para no consultar al BCE en cada visita, el último tipo se guarda en memoria
una hora. Si el BCE no responde, se sigue usando el último que se obtuvo y,
si no hay ninguno, se devuelve None (la app se queda en euros).
"""

import time
import urllib.request
import xml.etree.ElementTree as ET
from datetime import date
from decimal import Decimal, InvalidOperation

URL_BCE = "https://www.ecb.europa.eu/stats/eurofxref/eurofxref-daily.xml"
ESPACIO_BCE = "{http://www.ecb.int/vocabulary/2002-08-01/eurofxref}"
SEGUNDOS_ESPERA = 4         # si el BCE tarda más, se abandona
SEGUNDOS_VALIDO = 60 * 60   # cada cuánto se vuelve a consultar
SEGUNDOS_TRAS_FALLO = 5 * 60  # tras un fallo, no se reintenta hasta pasado este tiempo

_cache = {"tipo": None, "consultado": None, "fallo": None}


def _descargar():
    """XML del BCE como bytes. Aparte para que los tests lo sustituyan."""
    with urllib.request.urlopen(URL_BCE, timeout=SEGUNDOS_ESPERA) as respuesta:
        return respuesta.read()


def leer_xml(contenido):
    """Del XML del BCE saca {"tasa": Decimal, "fecha": "AAAA-MM-DD"} del dólar.

    Lanza ValueError si el XML no tiene el formato esperado.
    """
    try:
        raiz = ET.fromstring(contenido)
    except ET.ParseError as error:
        raise ValueError("XML del BCE ilegible") from error

    for dia in raiz.iter(f"{ESPACIO_BCE}Cube"):
        if "time" not in dia.attrib:
            continue
        for moneda in dia:
            if moneda.get("currency") == "USD":
                try:
                    tasa = Decimal(moneda.get("rate", ""))
                    fecha = date.fromisoformat(dia.get("time")).isoformat()
                except (InvalidOperation, ValueError) as error:
                    raise ValueError("Tipo del dólar con formato inesperado") from error
                if not tasa.is_finite() or tasa <= 0:
                    raise ValueError("Tipo del dólar no válido")
                return {"tasa": tasa, "fecha": fecha}
    raise ValueError("El XML del BCE no trae el dólar")


def tipo_dolar(reloj=time.monotonic):
    """Último tipo euro → dólar del BCE, o None si no se ha podido obtener."""
    ahora = reloj()
    if _cache["tipo"] and ahora - _cache["consultado"] < SEGUNDOS_VALIDO:
        return _cache["tipo"]
    if _cache["fallo"] is not None and ahora - _cache["fallo"] < SEGUNDOS_TRAS_FALLO:
        return _cache["tipo"]   # el último bueno (puede ser None)

    try:
        _cache["tipo"] = leer_xml(_descargar())
        _cache["consultado"] = ahora
        _cache["fallo"] = None
    except Exception:  # noqa: BLE001 — sin red, timeout, XML raro: la app sigue en euros
        _cache["fallo"] = ahora
    return _cache["tipo"]


def vaciar_cache():
    """Olvida el tipo guardado (lo usan los tests)."""
    _cache.update(tipo=None, consultado=None, fallo=None)
