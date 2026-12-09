"""Constructor de informes genérico y exportación a CSV.

El usuario define el informe: tabla, agrupar por 0-2 campos, medir
(recuento, suma, media, mínimo o máximo de un campo numérico) y
filtrar por campo. Todo se calcula en Python sobre las filas de la
tabla destino real (nunca se concatena SQL con lo que escribe el
usuario: los campos y operadores se validan contra la definición de
la tabla). La salida es una tabla de resultados y su CSV.
"""

from __future__ import annotations

import csv
import io
from datetime import date
from decimal import Decimal
from pathlib import Path

from .dominio import InformeGuardado, TablaDestino
from .persistencia import RepositorioSql, serializar_valor

OPERADORES_FILTRO = ("igual", "distinto", "mayor_que", "menor_que", "entre", "contiene")


def _etiqueta_grupo(tabla: TablaDestino, campo: str, valor: object) -> str:
    """Etiqueta de un grupo: las fechas se agrupan por mes (AAAA-MM)."""
    if valor is None:
        return "sin valor"
    if tabla.campo(campo).tipo == "fecha" and isinstance(valor, date):
        return valor.strftime("%Y-%m")
    return str(serializar_valor(valor))


def _pasa_filtro(tabla: TablaDestino, registro: dict, filtro: dict) -> bool:
    """¿Pasa el registro este filtro? Operador y valor ya validados."""
    campo = filtro["campo"]
    operador = filtro["operador"]
    valor = registro.get(campo)
    if valor is None:
        return False
    objetivo = filtro["valor"]
    if operador == "contiene":
        return str(objetivo).lower() in str(valor).lower()
    if operador == "entre":
        return objetivo <= valor <= filtro["valor_hasta"]
    if operador == "igual":
        return valor == objetivo
    if operador == "distinto":
        return valor != objetivo
    if operador == "mayor_que":
        return valor > objetivo
    return valor < objetivo


def _convertir_filtro(tabla: TablaDestino, filtro: dict) -> dict:
    """Valida un filtro y convierte sus valores al tipo del campo.

    `filtro` es {"campo", "operador", "valor", "valor_hasta"?}. Devuelve
    el filtro con los valores ya convertidos (Decimal, date o texto).
    Lanza ValueError si el campo no existe, el operador no es válido o
    el valor no se puede convertir.
    """
    campo = tabla.campo(filtro.get("campo"))
    operador = filtro.get("operador")
    if operador not in OPERADORES_FILTRO:
        raise ValueError(f"filtro: operador desconocido {operador!r} (usa {OPERADORES_FILTRO})")
    if "valor" not in filtro:
        raise ValueError("filtro: falta el valor con el que comparar")
    bruto = {"campo": campo.nombre, "operador": operador}
    if campo.tipo == "numero":
        from . import validaciones as v

        bruto["valor"] = v.validar_decimal(filtro["valor"], campo.nombre)
        if operador == "entre":
            bruto["valor_hasta"] = v.validar_decimal(filtro.get("valor_hasta"), campo.nombre)
    elif campo.tipo == "fecha":
        from . import validaciones as v

        bruto["valor"] = v.validar_fecha(filtro["valor"], campo.nombre)
        if operador == "entre":
            bruto["valor_hasta"] = v.validar_fecha(filtro.get("valor_hasta"), campo.nombre)
    elif campo.tipo == "booleano":
        from . import validaciones as v

        bruto["valor"] = v.validar_booleano(filtro["valor"], campo.nombre)
        if operador == "entre":
            raise ValueError("filtro entre: no tiene sentido para un campo sí/no")
    else:
        bruto["valor"] = str(filtro["valor"])
        if operador == "entre":
            bruto["valor_hasta"] = str(filtro.get("valor_hasta"))
    if operador in ("mayor_que", "menor_que", "entre") and campo.tipo == "texto":
        raise ValueError(
            f"filtro {operador}: no tiene sentido para el campo de texto {campo.nombre!r}"
        )
    return bruto


def _medir(medida: str, valores: list[Decimal | None]) -> object:
    """Aplica la medida a los valores numéricos (None se ignora)."""
    numeros = [v for v in valores if v is not None]
    if medida == "recuento":
        return len(valores)
    if not numeros:
        return "0.00" if medida in ("suma", "media") else ""
    if medida == "suma":
        return f"{sum(numeros):.2f}"
    if medida == "media":
        return f"{sum(numeros) / len(numeros):.2f}"
    if medida == "min":
        return f"{min(numeros):.2f}"
    return f"{max(numeros):.2f}"


def ejecutar_informe(
    repositorio: RepositorioSql,
    proyecto_id: int,
    tabla: TablaDestino,
    informe: InformeGuardado,
) -> dict:
    """Ejecuta un informe guardado (o ad hoc) y devuelve columnas y filas.

    `filas` es una lista de diccionarios con una clave por columna de
    agrupación y una última columna con la medida. Las fechas se
    agrupan por mes; los registros sin valor en un campo de agrupación
    caen en el grupo "sin valor".
    """
    for campo in informe.agrupar_por:
        tabla.campo(campo)
    if informe.campo_medida is not None:
        campo_medida = tabla.campo(informe.campo_medida)
        if campo_medida.tipo != "numero":
            raise ValueError(
                f"medida: el campo {informe.campo_medida!r} no es numérico, "
                "no se puede sumar ni promediar"
            )
    filtros = [_convertir_filtro(tabla, f) for f in informe.filtros]
    registros = repositorio.listar_registros(proyecto_id, tabla)
    grupos: dict[tuple, list[dict]] = {}
    for registro in registros:
        if not all(_pasa_filtro(tabla, registro, f) for f in filtros):
            continue
        clave = tuple(
            _etiqueta_grupo(tabla, campo, registro.get(campo)) for campo in informe.agrupar_por
        )
        grupos.setdefault(clave, []).append(registro)
    columnas = list(informe.agrupar_por) + [informe.medida]
    filas: list[dict] = []
    for clave in sorted(grupos):
        grupo = grupos[clave]
        if informe.medida == "recuento":
            valor = _medir("recuento", [None] * len(grupo))
        else:
            valor = _medir(
                informe.medida,
                [r.get(informe.campo_medida) for r in grupo],
            )
        fila = dict(zip(informe.agrupar_por, clave))
        fila[informe.medida] = valor
        filas.append(fila)
    return {"columnas": columnas, "filas": filas}


def informe_a_csv(resultado: dict) -> str:
    """El resultado de ejecutar_informe como texto CSV."""
    salida = io.StringIO()
    escritor = csv.DictWriter(salida, fieldnames=resultado["columnas"])
    escritor.writeheader()
    escritor.writerows(resultado["filas"])
    return salida.getvalue()


def exportar_tabla_csv(
    repositorio: RepositorioSql, proyecto_id: int, tabla: TablaDestino, ruta: str | Path
) -> Path:
    """Exporta todos los registros de una tabla destino a un CSV."""
    destino = Path(ruta)
    campos = [campo.nombre for campo in tabla.campos]
    with destino.open("w", newline="", encoding="utf-8") as fichero:
        escritor = csv.DictWriter(fichero, fieldnames=campos)
        escritor.writeheader()
        for registro in repositorio.listar_registros(proyecto_id, tabla):
            escritor.writerow(
                {
                    campo: ""
                    if registro.get(campo) is None
                    else serializar_valor(registro.get(campo))
                    for campo in campos
                }
            )
    return destino
