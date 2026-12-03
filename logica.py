"""Lógica de negocio: validaciones y cálculos.

Este módulo no sabe nada de Flask ni de la base de datos: recibe valores y
devuelve valores. Por eso se puede probar con tests sencillos.

Todos los importes se manejan como Decimal (nunca float) para no perder
céntimos: en float, 0.1 + 0.2 da 0.30000000000000004.
"""

from datetime import datetime
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

CENTIMOS = Decimal("0.01")
MONTO_MAXIMO = Decimal("1000000")
MAX_DESCRIPCION = 200
MAX_NOMBRE = 40

# Tipos de movimiento: un "ingreso" (transferencia recibida) suma al pote del
# mes y una "retirada" (dinero que se coge del pote) resta. El monto siempre
# se guarda positivo; el signo lo da el tipo.
INGRESO = "ingreso"
RETIRADA = "retirada"
TIPOS = (INGRESO, RETIRADA)

# Monedas en las que se pueden MOSTRAR las cifras del resumen. Todo se guarda
# en euros; en dólares se convierte con el tipo del BCE del día (cambio.py).
EURO = "EUR"
DOLAR = "USD"
MONEDAS = (EURO, DOLAR)

# Partidas del desglose de gastos de cada persona: clave -> nombre para los
# errores. Las partidas son fijas (solo se editan sus importes) y cada clave
# tiene su columna gasto_<clave> en la tabla config. El objetivo mensual de
# la persona es siempre la suma de sus importes.
GASTOS = {
    "universidad": "Universidad",
    "alquiler": "Alquiler y manutención",
}


# ------------------------
# ERRORES DE NEGOCIO
# ------------------------
# Las rutas lanzan estos errores y app.py los convierte en una respuesta
# JSON con su código HTTP. Así no hay que repetir jsonify(...) en cada ruta.

class ErrorNegocio(Exception):
    codigo = 400


class DatosInvalidos(ErrorNegocio):
    codigo = 400


class NoEncontrada(ErrorNegocio):
    codigo = 404


class Conflicto(ErrorNegocio):
    codigo = 409


# ------------------------
# VALIDACIONES
# ------------------------

def a_decimal(valor):
    """Convierte un número leído de la BD (float, int o Decimal) a Decimal con 2 decimales."""
    # str() primero: Decimal(0.1) daría 0.1000000000000000055511151231257827...
    return Decimal(str(valor)).quantize(CENTIMOS, rounding=ROUND_HALF_UP)


def validar_monto(valor, campo="Monto", permitir_cero=False):
    """Devuelve el importe como Decimal positivo con como mucho 2 decimales.

    Con permitir_cero=True también acepta 0 (una partida del desglose que no
    se usa).
    """
    if valor is None or isinstance(valor, bool):
        raise DatosInvalidos(f"{campo} obligatorio")

    try:
        monto = Decimal(str(valor).strip().replace(",", "."))
    except InvalidOperation:
        raise DatosInvalidos(f"{campo} inválido")

    if not monto.is_finite():
        raise DatosInvalidos(f"{campo} inválido")
    if monto < 0 or (monto == 0 and not permitir_cero):
        raise DatosInvalidos(f"{campo} debe ser mayor {'o igual ' if permitir_cero else ''}que 0")
    if monto > MONTO_MAXIMO:
        raise DatosInvalidos(f"{campo} demasiado grande")
    if monto != monto.quantize(CENTIMOS):
        raise DatosInvalidos(f"{campo}: como máximo 2 decimales")

    return monto.quantize(CENTIMOS)


def validar_fecha(valor):
    """Devuelve la fecha como texto 'YYYY-MM-DD' si es válida."""
    try:
        return datetime.strptime(str(valor), "%Y-%m-%d").strftime("%Y-%m-%d")
    except (TypeError, ValueError):
        raise DatosInvalidos("Fecha inválida (formato AAAA-MM-DD)")


def validar_tipo(valor):
    """Tipo de movimiento. Si no se indica, es un ingreso (como hasta ahora)."""
    if valor in (None, ""):
        return INGRESO
    if valor not in TIPOS:
        raise DatosInvalidos("Tipo inválido (ingreso o retirada)")
    return valor


def validar_moneda(valor):
    """Moneda en la que se muestra el resumen. Si no se indica, euros."""
    if valor in (None, ""):
        return EURO
    if valor not in MONEDAS:
        raise DatosInvalidos("Moneda inválida (EUR o USD)")
    return valor


def validar_mes(valor=None):
    """Devuelve el mes 'YYYY-MM'. Si no se indica, el mes actual."""
    if not valor:
        return datetime.now().strftime("%Y-%m")
    try:
        return datetime.strptime(str(valor), "%Y-%m").strftime("%Y-%m")
    except ValueError:
        raise DatosInvalidos("Mes inválido (formato AAAA-MM)")


def validar_mes_cuenta(valor, fecha):
    """Mes para el que cuenta una transferencia, o None si es el de su fecha.

    Solo puede ser el mes de la fecha o el siguiente (un adelanto): no tiene
    sentido que cuente para un mes que ya ha pasado. Solo se guarda cuando
    es el siguiente; lo normal es que quede vacío y cuente por su fecha.
    """
    if not valor:
        return None
    try:
        mes = datetime.strptime(str(valor), "%Y-%m").strftime("%Y-%m")
    except ValueError:
        raise DatosInvalidos("Mes de cuenta inválido (formato AAAA-MM)")

    mes_fecha = fecha[:7]
    if mes == mes_fecha:
        return None
    if mes != rango_mes(mes_fecha)[1][:7]:   # primer día del mes siguiente → "AAAA-MM"
        raise DatosInvalidos("Solo puede contar para el mes de su fecha o el siguiente")
    return mes


def rango_mes(mes):
    """Devuelve (primer día del mes, primer día del mes siguiente) como texto.

    Filtrar con 'fecha >= inicio AND fecha < fin' funciona igual en SQLite
    (fechas como texto) y en PostgreSQL (tipo DATE), sin funciones propias
    de cada motor.
    """
    año, numero = (int(parte) for parte in mes.split("-"))
    siguiente = (año + 1, 1) if numero == 12 else (año, numero + 1)
    return f"{año:04d}-{numero:02d}-01", f"{siguiente[0]:04d}-{siguiente[1]:02d}-01"


def validar_descripcion(valor):
    if valor is None:
        return ""
    if not isinstance(valor, str):
        raise DatosInvalidos("Descripción inválida")
    valor = valor.strip()
    if len(valor) > MAX_DESCRIPCION:
        raise DatosInvalidos(
            f"Descripción demasiado larga (máximo {MAX_DESCRIPCION} caracteres)")
    return valor


def validar_nombre(valor):
    """Nombre de persona sin espacios sobrantes, entre 1 y MAX_NOMBRE caracteres."""
    if not isinstance(valor, str):
        raise DatosInvalidos("Nombre obligatorio")
    # split() + join() quita espacios del principio y del final y deja uno
    # solo entre palabras ("  Ana   María " -> "Ana María").
    nombre = " ".join(valor.split())
    if not nombre:
        raise DatosInvalidos("Nombre obligatorio")
    if len(nombre) > MAX_NOMBRE:
        raise DatosInvalidos(f"Nombre demasiado largo (máximo {MAX_NOMBRE} caracteres)")
    return nombre


def validar_desglose(valor):
    """Importes del desglose de gastos y su total, que será el objetivo.

    Recibe un dict con un importe por cada clave de GASTOS. Cada importe puede
    ser 0, pero el total tiene que ser mayor que 0 (un objetivo de 0 no tiene
    sentido). Devuelve ({clave: Decimal}, total).
    """
    if not isinstance(valor, dict):
        raise DatosInvalidos("Desglose obligatorio")
    desglose = {clave: validar_monto(valor.get(clave), campo=nombre, permitir_cero=True)
                for clave, nombre in GASTOS.items()}
    total = sum(desglose.values())
    if total <= 0:
        raise DatosInvalidos("El total del desglose debe ser mayor que 0")
    return desglose, total


# ------------------------
# CÁLCULOS
# ------------------------

def calcular_resumen(recibido, pendiente, objetivo,
                     retirado=Decimal("0.00"), retirado_pendiente=Decimal("0.00")):
    """Calcula el resumen del mes. Todos los importes en Decimal.

    recibido y pendiente son los ingresos (confirmados y pendientes);
    retirado y retirado_pendiente, las retiradas del pote. Lo que cuenta es
    el neto: lo que hay en el pote es lo recibido menos lo retirado.

    - total_confirmado: neto confirmado (puede ser negativo si se retira más
      de lo recibido).
    - pendiente: neto pendiente (ingresos pendientes menos retiradas pendientes).
    - retirado: total de retiradas confirmadas.
    - restante: lo que falta por recibir (negativo si se superó el objetivo).
    - restante_tras_pendiente: lo que faltaría si se confirmara lo pendiente.
    - porcentaje: progreso confirmado respecto al objetivo (puede pasar de 100).
    - porcentaje_pendiente: lo que aportaría lo pendiente si se confirma.
    """
    confirmado = recibido - retirado
    pendiente = pendiente - retirado_pendiente
    restante = objetivo - confirmado

    if objetivo > 0:
        porcentaje = confirmado / objetivo * 100
        porcentaje_pendiente = pendiente / objetivo * 100
    else:
        porcentaje = porcentaje_pendiente = Decimal(0)

    una_cifra = Decimal("0.1")
    return {
        "total_confirmado": confirmado,
        "pendiente": pendiente,
        "retirado": retirado,
        "objetivo": objetivo,
        "restante": restante,
        "restante_tras_pendiente": restante - pendiente,
        "porcentaje": porcentaje.quantize(una_cifra, rounding=ROUND_HALF_UP),
        "porcentaje_pendiente": porcentaje_pendiente.quantize(una_cifra, rounding=ROUND_HALF_UP),
    }


def convertir(monto, tasa):
    """Importe en euros convertido con la tasa (1 € = tasa), redondeado al céntimo."""
    return (monto * tasa).quantize(CENTIMOS, rounding=ROUND_HALF_UP)


def convertir_resumen(resumen, desglose, tasa):
    """Cifras del resumen que se pueden ver en otra moneda, ya convertidas.

    Solo se convierten las que miran al objetivo: lo que falta (o lo
    recibido, que ocupa su sitio cuando se cumple), el objetivo y el
    desglose. Si hay desglose, el objetivo convertido es la suma de sus
    partidas convertidas, para que el total y el objetivo coincidan al
    céntimo (convertir por separado podría diferir en 1 céntimo).
    """
    convertido = {clave: convertir(resumen[clave], tasa)
                  for clave in ("total_confirmado", "restante", "restante_tras_pendiente")}
    if desglose is None:
        convertido["desglose"] = None
        convertido["objetivo"] = convertir(resumen["objetivo"], tasa)
    else:
        convertido["desglose"] = {clave: convertir(v, tasa) for clave, v in desglose.items()}
        convertido["objetivo"] = sum(convertido["desglose"].values())
    return convertido
