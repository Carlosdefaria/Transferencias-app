"""Tests de la vista en dólares: tipo del BCE y conversión del resumen.

Nunca se conecta al BCE de verdad: cambio._descargar se sustituye por un XML
de ejemplo (o por un error, para simular que el BCE no responde).
"""

from decimal import Decimal

import pytest

import cambio
from conftest import crear
from logica import (DatosInvalidos, calcular_resumen, convertir, convertir_resumen,
                    validar_moneda)

XML_BCE = b"""<?xml version="1.0" encoding="UTF-8"?>
<gesmes:Envelope xmlns:gesmes="http://www.gesmes.org/xml/2002-08-01"
                 xmlns="http://www.ecb.int/vocabulary/2002-08-01/eurofxref">
    <gesmes:subject>Reference rates</gesmes:subject>
    <Cube>
        <Cube time="2026-12-02">
            <Cube currency="USD" rate="1.1650"/>
            <Cube currency="JPY" rate="180.10"/>
        </Cube>
    </Cube>
</gesmes:Envelope>"""


@pytest.fixture(autouse=True)
def bce(monkeypatch):
    """Cada test empieza sin tipo guardado y con un BCE simulado que responde."""
    cambio.vaciar_cache()
    llamadas = []

    def descargar():
        llamadas.append(1)
        return XML_BCE

    monkeypatch.setattr(cambio, "_descargar", descargar)
    yield llamadas
    cambio.vaciar_cache()


def bce_caido(monkeypatch):
    def descargar():
        raise OSError("sin conexión")
    monkeypatch.setattr(cambio, "_descargar", descargar)


# ------------------------
# LÓGICA
# ------------------------

def test_validar_moneda():
    assert validar_moneda(None) == "EUR"
    assert validar_moneda("") == "EUR"
    assert validar_moneda("EUR") == "EUR"
    assert validar_moneda("USD") == "USD"
    for malo in ("usd", "GBP", 1):
        with pytest.raises(DatosInvalidos):
            validar_moneda(malo)


def test_convertir_redondea_al_centimo():
    assert convertir(Decimal("100.00"), Decimal("1.1650")) == Decimal("116.50")
    # 0,01 € × 1,1650 = 0,01165 $ → 0,01 $; 0,03 € → 0,03495 → 0,03
    assert convertir(Decimal("0.01"), Decimal("1.1650")) == Decimal("0.01")
    assert convertir(Decimal("0.30"), Decimal("1.1650")) == Decimal("0.35")   # 0,3495 → 0,35
    assert convertir(Decimal("-50.00"), Decimal("1.1650")) == Decimal("-58.25")


def test_convertir_resumen_objetivo_igual_a_suma_del_desglose():
    tasa = Decimal("1.1653")
    desglose = {"universidad": Decimal("570.01"), "alquiler": Decimal("500.01")}
    resumen = calcular_resumen(Decimal("500.00"), Decimal("0.00"), Decimal("1070.02"))
    r = convertir_resumen(resumen, desglose, tasa)
    assert r["desglose"] == {"universidad": Decimal("664.23"), "alquiler": Decimal("582.66")}
    assert r["objetivo"] == Decimal("1246.89")      # 664,23 + 582,66
    assert r["restante"] == convertir(Decimal("570.02"), tasa)


def test_convertir_resumen_sin_desglose():
    resumen = calcular_resumen(Decimal("0.00"), Decimal("0.00"), Decimal("1000.00"))
    r = convertir_resumen(resumen, None, Decimal("1.1650"))
    assert r["desglose"] is None
    assert r["objetivo"] == Decimal("1165.00")


# ------------------------
# TIPO DEL BCE
# ------------------------

def test_leer_xml_del_bce():
    assert cambio.leer_xml(XML_BCE) == {"tasa": Decimal("1.1650"), "fecha": "2026-12-02"}


@pytest.mark.parametrize("malo", [
    b"no es xml",
    XML_BCE.replace(b'currency="USD"', b'currency="GBP"'),
    XML_BCE.replace(b'rate="1.1650"', b'rate="abc"'),
    XML_BCE.replace(b'rate="1.1650"', b'rate="0"'),
    XML_BCE.replace(b'time="2026-12-02"', b'time="ayer"'),
])
def test_leer_xml_rechaza_formatos_raros(malo):
    with pytest.raises(ValueError):
        cambio.leer_xml(malo)


def test_el_tipo_se_guarda_una_hora(bce):
    reloj = iter([0, 10, cambio.SEGUNDOS_VALIDO + 1])
    assert cambio.tipo_dolar(lambda: next(reloj))["tasa"] == Decimal("1.1650")
    cambio.tipo_dolar(lambda: next(reloj))
    assert len(bce) == 1            # la segunda vez no consulta al BCE
    cambio.tipo_dolar(lambda: next(reloj))
    assert len(bce) == 2            # pasada la hora, vuelve a consultar


def test_si_el_bce_falla_se_usa_el_ultimo_tipo(monkeypatch):
    assert cambio.tipo_dolar(lambda: 0)["tasa"] == Decimal("1.1650")
    bce_caido(monkeypatch)
    assert cambio.tipo_dolar(lambda: cambio.SEGUNDOS_VALIDO + 1)["tasa"] == Decimal("1.1650")


def test_si_el_bce_falla_sin_tipo_previo_devuelve_none_y_espera(monkeypatch):
    llamadas = []

    def descargar():
        llamadas.append(1)
        raise OSError("sin conexión")

    monkeypatch.setattr(cambio, "_descargar", descargar)
    assert cambio.tipo_dolar(lambda: 0) is None
    assert cambio.tipo_dolar(lambda: 60) is None
    assert len(llamadas) == 1       # no se reintenta enseguida
    cambio.tipo_dolar(lambda: cambio.SEGUNDOS_TRAS_FALLO + 1)
    assert len(llamadas) == 2


# ------------------------
# RUTA /resumen
# ------------------------

def resumen(sesion, moneda=None):
    url = "/resumen?persona=Marta&mes=2026-10"
    return sesion.get(url + (f"&moneda={moneda}" if moneda else ""))


def test_en_euros_no_consulta_al_bce(sesion, bce):
    datos = resumen(sesion).get_json()
    assert datos["conversion"] is None
    assert resumen(sesion, "EUR").get_json()["conversion"] is None
    assert bce == []


def test_resumen_en_dolares(sesion):
    id = crear(sesion, monto="500", fecha="2026-10-05")
    assert sesion.patch(f"/transferencias/{id}/confirmar").status_code == 200

    datos = resumen(sesion, "USD").get_json()
    # Las cifras en euros no cambian
    assert datos["restante"] == "570.00"
    assert datos["objetivo"] == "1070.00"
    assert datos["desglose"] == {"universidad": "570.00", "alquiler": "500.00"}
    assert datos["conversion"] == {
        "moneda": "USD",
        "tasa": "1.1650",
        "fecha": "2026-12-02",
        "total_confirmado": "582.50",
        "restante": "664.05",
        "restante_tras_pendiente": "664.05",
        "objetivo": "1246.55",
        "desglose": {"universidad": "664.05", "alquiler": "582.50"},
    }


def test_resumen_en_dolares_con_el_bce_caido_sigue_en_euros(sesion, monkeypatch):
    bce_caido(monkeypatch)
    respuesta = resumen(sesion, "USD")
    assert respuesta.status_code == 200
    datos = respuesta.get_json()
    assert datos["conversion"] is None
    assert datos["restante"] == "1070.00"


def test_moneda_invalida_da_400(sesion):
    assert resumen(sesion, "GBP").status_code == 400
