"""Tests de las rutas principales con un cliente HTTP de prueba."""

import pytest

from conftest import PIN, crear


# ------------------------
# SESIÓN
# ------------------------

def test_login_correcto_e_incorrecto(cliente):
    assert cliente.post("/login", json={"pin": "0000"}).status_code == 401
    assert cliente.get("/check-auth").status_code == 401
    assert cliente.post("/login", json={"pin": PIN}).status_code == 200
    assert cliente.get("/check-auth").get_json() == {"auth": True}


def test_login_sin_json_no_rompe(cliente):
    respuesta = cliente.post("/login", data="esto no es json")
    assert respuesta.status_code == 401


def test_logout(sesion):
    sesion.post("/logout")
    assert sesion.get("/check-auth").status_code == 401


@pytest.mark.parametrize("metodo, url", [
    ("get", "/transferencias?persona=Marta"),
    ("post", "/transferencias"),
    ("put", "/transferencias/1"),
    ("delete", "/transferencias/1"),
    ("patch", "/transferencias/1/confirmar"),
    ("get", "/resumen?persona=Marta"),
    ("post", "/desglose"),
])
def test_rutas_protegidas(cliente, metodo, url):
    assert getattr(cliente, metodo)(url).status_code == 401


# ------------------------
# CREAR Y LISTAR
# ------------------------

def test_crear_y_listar(sesion):
    crear(sesion, monto="150.5", fecha="2026-10-05", descripcion="alquiler")
    datos = sesion.get("/transferencias?persona=Marta&mes=2026-10").get_json()

    assert datos["mes"] == "2026-10"
    [t] = datos["transferencias"]
    assert t["monto"] == "150.50"
    assert t["fecha"] == "2026-10-05"  # siempre AAAA-MM-DD, también en PostgreSQL
    assert t["descripcion"] == "alquiler"
    assert t["confirmada"] is False


def test_lista_y_resumen_usan_el_mismo_mes(sesion):
    crear(sesion, monto="100", fecha="2026-09-30")
    crear(sesion, monto="200", fecha="2026-10-01")
    crear(sesion, monto="300", fecha="2026-10-31")
    crear(sesion, monto="400", fecha="2026-11-01")

    lista = sesion.get("/transferencias?persona=Marta&mes=2026-10").get_json()
    resumen = sesion.get("/resumen?persona=Marta&mes=2026-10").get_json()

    assert [t["monto"] for t in lista["transferencias"]] == ["300.00", "200.00"]
    assert resumen["pendiente"] == "500.00"


def test_sin_mes_se_usa_el_mes_actual(sesion):
    from datetime import date
    hoy = date.today().isoformat()
    crear(sesion, fecha=hoy)
    crear(sesion, fecha="2001-01-01")

    lista = sesion.get("/transferencias?persona=Marta").get_json()
    assert [t["fecha"] for t in lista["transferencias"]] == [hoy]


def test_personas_separadas(sesion):
    crear(sesion, persona="Marta")
    crear(sesion, persona="Juan", monto="7")
    lista = sesion.get("/transferencias?persona=Juan&mes=2026-10").get_json()
    assert [t["monto"] for t in lista["transferencias"]] == ["7.00"]


@pytest.mark.parametrize("cuerpo, mensaje", [
    ({"monto": "-1", "fecha": "2026-10-01", "persona": "Marta"}, "Monto"),
    ({"monto": "10", "fecha": "01/10/2026", "persona": "Marta"}, "Fecha"),
    ({"monto": "10", "fecha": "2026-10-01"}, "persona"),
    ({"monto": "10", "fecha": "2026-10-01", "persona": "Nadie"}, "Persona"),
])
def test_crear_valida_los_datos(sesion, cuerpo, mensaje):
    respuesta = sesion.post("/transferencias", json=cuerpo)
    assert respuesta.status_code == 400
    assert mensaje in respuesta.get_json()["error"]


def test_parametros_invalidos(sesion):
    assert sesion.get("/transferencias?persona=Marta&mes=octubre").status_code == 400
    assert sesion.get("/resumen").status_code == 400


# ------------------------
# EDITAR, CONFIRMAR, ELIMINAR
# ------------------------

def test_editar(sesion):
    id = crear(sesion)
    respuesta = sesion.put(f"/transferencias/{id}", json={
        "monto": "99.90", "fecha": "2026-10-20", "descripcion": "nuevo"})
    assert respuesta.status_code == 200

    [t] = sesion.get("/transferencias?persona=Marta&mes=2026-10").get_json()["transferencias"]
    assert (t["monto"], t["fecha"], t["descripcion"]) == ("99.90", "2026-10-20", "nuevo")


def test_editar_valida_y_comprueba_que_existe(sesion):
    id = crear(sesion)
    assert sesion.put(f"/transferencias/{id}", json={
        "monto": "10", "fecha": "mal"}).status_code == 400
    assert sesion.put("/transferencias/9999", json={
        "monto": "10", "fecha": "2026-10-01"}).status_code == 404


def test_no_se_edita_ni_elimina_una_confirmada(sesion):
    id = crear(sesion)
    assert sesion.patch(f"/transferencias/{id}/confirmar").get_json() == {"confirmada": True}

    assert sesion.put(f"/transferencias/{id}", json={
        "monto": "1", "fecha": "2026-10-01"}).status_code == 409
    assert sesion.delete(f"/transferencias/{id}").status_code == 409


def test_confirmar_y_desconfirmar(sesion):
    id = crear(sesion)
    assert sesion.patch(f"/transferencias/{id}/confirmar").get_json()["confirmada"] is True
    assert sesion.patch(f"/transferencias/{id}/confirmar").get_json()["confirmada"] is False
    assert sesion.patch("/transferencias/9999/confirmar").status_code == 404


def test_eliminar(sesion):
    id = crear(sesion)
    assert sesion.delete(f"/transferencias/{id}").status_code == 200
    assert sesion.delete(f"/transferencias/{id}").status_code == 404


# ------------------------
# RESUMEN Y OBJETIVO
# ------------------------

def test_resumen_totales(sesion):
    a = crear(sesion, monto="500")
    crear(sesion, monto="200")
    sesion.patch(f"/transferencias/{a}/confirmar")

    r = sesion.get("/resumen?persona=Marta&mes=2026-10").get_json()
    assert r["total_confirmado"] == "500.00"
    assert r["pendiente"] == "200.00"
    assert r["objetivo"] == "1070.00"
    assert r["restante"] == "570.00"
    assert r["restante_tras_pendiente"] == "370.00"
    assert r["porcentaje"] == 46.7


def test_resumen_suma_centimos_sin_errores(sesion):
    for _ in range(3):
        id = crear(sesion, monto="0.1")
        sesion.patch(f"/transferencias/{id}/confirmar")
    r = sesion.get("/resumen?persona=Marta&mes=2026-10").get_json()
    assert r["total_confirmado"] == "0.30"


def guardar_desglose(sesion, persona, universidad, alquiler, mes="2026-10"):
    return sesion.post("/desglose", json={
        "persona": persona, "mes": mes,
        "desglose": {"universidad": universidad, "alquiler": alquiler}})


def test_desglose_cambia_el_objetivo(sesion):
    respuesta = guardar_desglose(sesion, "Juan", "300", "500,50")
    assert respuesta.status_code == 200
    assert respuesta.get_json()["objetivo"] == "800.50"
    # El objetivo del resumen es el total del desglose
    assert sesion.get("/resumen?persona=Juan&mes=2026-10").get_json()["objetivo"] == "800.50"
    # /personas da el del mes actual, que hereda el cambio de octubre de 2026
    juan = next(p for p in sesion.get("/personas").get_json() if p["nombre"] == "Juan")
    assert juan["desglose"] == {"universidad": "300.00", "alquiler": "500.50"}
    # El de Marta no cambia
    assert sesion.get("/resumen?persona=Marta&mes=2026-10").get_json()["objetivo"] == "1070.00"

    assert guardar_desglose(sesion, "Juan", "0", "0").status_code == 400
    assert guardar_desglose(sesion, "Juan", "abc", "5").status_code == 400
    assert guardar_desglose(sesion, "Nadie", "5", "5").status_code == 400
    assert guardar_desglose(sesion, "Juan", "5", "5", mes="2026-13").status_code == 400
    # Una partida a 0 sí vale
    assert guardar_desglose(sesion, "Juan", "0", "900").get_json()["objetivo"] == "900.00"


def test_errores_http_son_json(sesion):
    respuesta = sesion.get("/no-existe")
    assert respuesta.status_code == 404
    assert "error" in respuesta.get_json()


def test_app_instalable(cliente):
    html = cliente.get("/").get_data(as_text=True)
    assert 'rel="manifest"' in html and 'rel="apple-touch-icon"' in html

    manifiesto = cliente.get("/static/manifest.json").get_json()
    assert manifiesto["display"] == "standalone"
    for icono in manifiesto["icons"]:
        assert cliente.get(icono["src"]).status_code == 200


def test_estaticos_se_sirven_desde_public(cliente):
    # Vercel sirve /static/x desde public/static/x (sin pasar por Flask), así
    # que cada archivo que pide la página tiene que estar en esa ruta exacta.
    import os
    import re
    raiz = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    html = cliente.get("/").get_data(as_text=True)
    rutas = re.findall(r'(?:href|src)="(/static/[^"]+)"', html)
    assert any(r.endswith("app.js") for r in rutas) and any(r.endswith("styles.css") for r in rutas)
    for ruta in rutas:
        assert os.path.isfile(os.path.join(raiz, "public", ruta.lstrip("/")))
        assert cliente.get(ruta).status_code == 200
