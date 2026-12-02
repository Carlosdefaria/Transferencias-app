"""Medidas de seguridad: entorno, límite de intentos de login y cabeceras HTTP."""

import os
import time

import db

# Render define RENDER=true y Vercel VERCEL=1 en todos sus despliegues.
# APP_ENV=produccion permite activar el modo producción en otro sitio.
def es_produccion():
    return (os.environ.get("RENDER") == "true"
            or os.environ.get("VERCEL") == "1"
            or os.environ.get("APP_ENV") == "produccion")


def pin_configurado():
    """PIN de acceso. En producción es obligatorio definir APP_PIN."""
    pin = os.environ.get("APP_PIN")
    if pin:
        return pin
    if es_produccion():
        raise RuntimeError("APP_PIN no configurado: es obligatorio en producción")
    return "1234"  # solo para desarrollo local


class LimitadorIntentos:
    """Bloquea una IP tras demasiados PIN incorrectos seguidos.

    Con un PIN de 4 cifras solo hay 10.000 combinaciones: sin límite, un
    programa las prueba todas en minutos. Con 5 intentos cada 15 minutos
    tardaría semanas.

    Los intentos se guardan en la BD (tabla intentos_login), no en memoria:
    así el límite no se pierde al reiniciar el servidor y es el mismo para
    todos los procesos que atiendan peticiones.

    Uso: registrar_intento(ip) ANTES de comprobar el PIN. Si devuelve 0,
    se puede comprobar; el intento ya cuenta como fallo y, si el PIN es
    correcto, reiniciar(ip) borra los fallos de esa IP.
    """

    def __init__(self, maximo=5, ventana=15 * 60, reloj=time.time):
        self.maximo = maximo
        self.ventana = ventana
        self.reloj = reloj  # time.time: a diferencia de time.monotonic, vale entre procesos

    def registrar_intento(self, ip):
        """Anota un intento y devuelve 0 si se permite o los segundos de espera."""
        ahora = int(self.reloj())
        limite = ahora - self.ventana

        # Primero se guarda el intento (commit) y después se cuenta. Si se
        # contara antes, muchas peticiones lanzadas a la vez verían todas
        # el contador a 0 y pasarían. Así, cada una ve al menos los intentos
        # guardados antes que el suyo: como mucho 'maximo' consiguen pasar.
        with db.conexion() as conn:
            db.borrar_intentos_antiguos(conn, limite)
            id_intento = db.insertar_intento(conn, ip, ahora)
            conn.commit()
            total, mas_antiguo = db.contar_intentos(conn, ip, limite)
            if total <= self.maximo:
                return 0
            # Bloqueado: este intento no se llega a hacer, así que no cuenta
            # (si contara, insistir alargaría el bloqueo sin fin).
            db.borrar_intento(conn, id_intento)
        return max(1, mas_antiguo + self.ventana - ahora + 1)

    def reiniciar(self, ip):
        with db.conexion() as conn:
            db.borrar_intentos_ip(conn, ip)


limitador_login = LimitadorIntentos()


# Content-Security-Policy: el navegador solo ejecuta scripts y estilos
# servidos por esta misma web. Si alguien consiguiera inyectar HTML, su
# <script> no se ejecutaría.
CSP = "; ".join([
    "default-src 'self'",
    "script-src 'self'",
    "style-src 'self'",
    "img-src 'self' data:",
    "connect-src 'self'",
    "base-uri 'none'",
    "form-action 'self'",
    "frame-ancestors 'none'",
])


def anadir_cabeceras(respuesta):
    respuesta.headers.setdefault("Content-Security-Policy", CSP)
    respuesta.headers.setdefault("X-Content-Type-Options", "nosniff")
    respuesta.headers.setdefault("X-Frame-Options", "DENY")
    respuesta.headers.setdefault("Referrer-Policy", "same-origin")
    if respuesta.mimetype == "application/json":
        # Los datos no se guardan en la caché del navegador (útil en
        # ordenadores compartidos).
        respuesta.headers.setdefault("Cache-Control", "no-store")
    if es_produccion():
        # Obliga al navegador a usar siempre HTTPS con esta web.
        respuesta.headers.setdefault("Strict-Transport-Security", "max-age=31536000")
    return respuesta
