"""Objetivos distintos por mes.

Guardar un desglose desde un mes cambia el objetivo de ese mes y de los
siguientes, hasta el próximo cambio. Los meses anteriores no cambian.
"""

from conftest import DESGLOSE_TEST


def guardar(sesion, mes, universidad, alquiler, persona="Marta"):
    respuesta = sesion.post("/desglose", json={
        "persona": persona, "mes": mes,
        "desglose": {"universidad": universidad, "alquiler": alquiler}})
    assert respuesta.status_code == 200, respuesta.get_json()
    return respuesta.get_json()


def resumen(sesion, mes, persona="Marta"):
    return sesion.get(f"/resumen?persona={persona}&mes={mes}").get_json()


def objetivo(sesion, mes, persona="Marta"):
    return resumen(sesion, mes, persona)["objetivo"]


def test_sin_cambios_todos_los_meses_usan_el_de_la_persona(sesion):
    for mes in ("2020-01", "2026-10", "2030-12"):
        assert objetivo(sesion, mes) == "1070.00"
    assert resumen(sesion, "2026-10")["desglose"] == {"universidad": "570.00", "alquiler": "500.00"}


def test_un_cambio_vale_para_ese_mes_y_los_siguientes(sesion):
    assert guardar(sesion, "2027-02", "1000", "1000")["mes"] == "2027-02"

    assert objetivo(sesion, "2027-01") == "1070.00"   # el anterior no cambia
    assert objetivo(sesion, "2027-02") == "2000.00"
    assert objetivo(sesion, "2027-03") == "2000.00"
    assert objetivo(sesion, "2028-06") == "2000.00"
    assert resumen(sesion, "2027-05")["desglose"] == {"universidad": "1000.00", "alquiler": "1000.00"}


def test_cada_mes_usa_el_ultimo_cambio_anterior(sesion):
    guardar(sesion, "2027-02", "1000", "1000")   # 2000 desde febrero
    guardar(sesion, "2027-05", "200", "1000")    # 1200 desde mayo
    guardar(sesion, "2027-03", "0", "1500")      # 1500 desde marzo (entre los dos)

    esperados = {"2027-01": "1070.00", "2027-02": "2000.00", "2027-03": "1500.00",
                 "2027-04": "1500.00", "2027-05": "1200.00", "2027-09": "1200.00"}
    for mes, esperado in esperados.items():
        assert objetivo(sesion, mes) == esperado, mes


def test_guardar_otra_vez_el_mismo_mes_lo_sustituye(sesion):
    guardar(sesion, "2027-02", "1000", "1000")
    guardar(sesion, "2027-02", "100", "100")
    assert objetivo(sesion, "2027-02") == "200.00"
    assert objetivo(sesion, "2027-08") == "200.00"


def test_el_cambio_es_solo_de_esa_persona(sesion):
    guardar(sesion, "2027-02", "1000", "1000", persona="Juan")
    assert objetivo(sesion, "2027-02", persona="Juan") == "2000.00"
    assert objetivo(sesion, "2027-02", persona="Marta") == "1070.00"


def test_el_resumen_usa_el_objetivo_de_su_mes(sesion):
    guardar(sesion, "2027-02", "1000", "1000")
    sesion.post("/transferencias", json={"monto": "1070", "fecha": "2027-01-10", "persona": "Marta"})
    sesion.post("/transferencias", json={"monto": "1070", "fecha": "2027-02-10", "persona": "Marta"})

    assert resumen(sesion, "2027-01")["restante_tras_pendiente"] == "0.00"
    assert resumen(sesion, "2027-02")["restante_tras_pendiente"] == "930.00"


def test_sin_mes_se_guarda_desde_el_actual(sesion):
    from logica import validar_mes
    actual = validar_mes()
    respuesta = sesion.post("/desglose", json={
        "persona": "Marta", "desglose": {"universidad": "1", "alquiler": "1"}})
    assert respuesta.get_json()["mes"] == actual
    assert objetivo(sesion, actual) == "2.00"


def test_renombrar_conserva_sus_objetivos(sesion):
    guardar(sesion, "2027-02", "1000", "1000")
    marta = next(p for p in sesion.get("/personas").get_json() if p["nombre"] == "Marta")
    assert sesion.put(f"/personas/{marta['id']}", json={"nombre": "Martina"}).status_code == 200
    assert objetivo(sesion, "2027-02", persona="Martina") == "2000.00"


def test_eliminar_borra_sus_objetivos(sesion):
    guardar(sesion, "2027-02", "1000", "1000", persona="Juan")
    juan = next(p for p in sesion.get("/personas").get_json() if p["nombre"] == "Juan")
    assert sesion.delete(f"/personas/{juan['id']}").status_code == 200
    # Una persona nueva con el mismo nombre empieza sin los cambios de la anterior
    sesion.post("/personas", json={"nombre": "Juan", "desglose": DESGLOSE_TEST})
    assert objetivo(sesion, "2027-02", persona="Juan") == "1070.00"
