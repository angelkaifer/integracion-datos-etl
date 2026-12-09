"""Fuentes de datos: CSV, JSON y API.

Las tres devuelven registros brutos (diccionarios); la normalización y
la validación las hace el servicio, no la fuente. La API real es un
puerto aparte (`ApiHttpFuente`): sin `ETL_API_BASE_URL` y token no se
usa nunca, y en las pruebas y los ejemplos se usa la simulada, que lee
un fixture JSON local.
"""

from __future__ import annotations

import asyncio
import csv
import json
from pathlib import Path

import httpx


class FuenteCsv:
    """Lee clientes o pedidos desde un fichero CSV con cabecera."""

    nombre = "csv"

    def __init__(self, ruta: str | Path) -> None:
        self.ruta = Path(ruta)

    def leer(self) -> list[dict]:
        with self.ruta.open(newline="", encoding="utf-8") as fichero:
            return [dict(fila) for fila in csv.DictReader(fichero)]


class FuenteJson:
    """Lee una lista de registros desde un fichero JSON."""

    nombre = "json"

    def __init__(self, ruta: str | Path) -> None:
        self.ruta = Path(ruta)

    def leer(self) -> list[dict]:
        datos = json.loads(self.ruta.read_text(encoding="utf-8"))
        if not isinstance(datos, list):
            raise ValueError(f"{self.ruta}: se esperaba una lista JSON, no un objeto")
        return [dict(registro) for registro in datos]


class FuenteApiSimulada:
    """API simulada: lee el fixture local como si viniera de una API.

    Sirve para desarrollar y probar sin credenciales ni red. El formato
    del fixture es el mismo que devolvería la API real: un objeto con
    las claves "clientes" y "pedidos".
    """

    nombre = "api"

    def __init__(self, ruta: str | Path) -> None:
        self.ruta = Path(ruta)

    def leer(self) -> list[dict]:
        datos = json.loads(self.ruta.read_text(encoding="utf-8"))
        registros: list[dict] = []
        for cliente in datos.get("clientes", []):
            registros.append({"tipo": "cliente", **cliente})
        for pedido in datos.get("pedidos", []):
            registros.append({"tipo": "pedido", **pedido})
        return registros

    def obtener_clientes(self) -> list[dict]:
        datos = json.loads(self.ruta.read_text(encoding="utf-8"))
        return list(datos.get("clientes", []))

    def obtener_pedidos(self) -> list[dict]:
        datos = json.loads(self.ruta.read_text(encoding="utf-8"))
        return list(datos.get("pedidos", []))


class ApiHttpFuente:
    """Adaptador para una API real (puerto ApiExterna).

    No se llama nunca sin configuración explícita: exige base_url y
    token, usa Authorization Bearer y un timeout corto. Las claves se
    pasan por entorno (ETL_API_BASE_URL / ETL_API_TOKEN), nunca en código.
    """

    nombre = "api"

    def __init__(self, base_url: str, token: str, timeout: float = 10.0) -> None:
        if not base_url or not token:
            raise ValueError("ApiHttpFuente: faltan base_url o token (ver .env.example)")
        self._base_url = base_url.rstrip("/")
        self._token = token
        self._timeout = timeout

    def _cliente(self) -> httpx.Client:
        return httpx.Client(
            base_url=self._base_url,
            headers={"Authorization": f"Bearer {self._token}"},
            timeout=self._timeout,
        )

    def obtener_clientes(self) -> list[dict]:
        with self._cliente() as cliente:
            respuesta = cliente.get("/clientes")
            respuesta.raise_for_status()
            return list(respuesta.json())

    def obtener_pedidos(self) -> list[dict]:
        with self._cliente() as cliente:
            respuesta = cliente.get("/pedidos")
            respuesta.raise_for_status()
            return list(respuesta.json())

    def leer(self) -> list[dict]:
        registros = [{"tipo": "cliente", **c} for c in self.obtener_clientes()]
        registros += [{"tipo": "pedido", **p} for p in self.obtener_pedidos()]
        return registros


def fuente_desde_nombre(
    nombre: str, ruta: str | Path
) -> FuenteCsv | FuenteJson | FuenteApiSimulada:
    """Crea la fuente adecuada a partir de su nombre ('csv', 'json', 'api')."""
    match nombre:
        case "csv":
            return FuenteCsv(ruta)
        case "json":
            return FuenteJson(ruta)
        case "api":
            return FuenteApiSimulada(ruta)
        case _:
            raise ValueError(f"Fuente desconocida: {nombre!r} (csv, json o api)")


class ApiHttpFuenteAsync:
    """Adaptador asíncrono para una API real (puerto ApiExterna).

    Igual que `ApiHttpFuente` pero con `httpx.AsyncClient`: las dos
    lecturas (`/clientes` y `/pedidos`) se pueden lanzar en paralelo
    con `asyncio.gather`. Reintenta hasta 3 intentos ante errores 5xx
    o de red, con espera creciente (0,5 s, 1 s, 2 s); los errores 4xx
    no se reintentan. Las claves se pasan por entorno, nunca en código.
    """

    nombre = "api"

    def __init__(
        self,
        base_url: str,
        token: str,
        timeout: float = 5.0,
        esperas: tuple[float, ...] = (0.5, 1.0, 2.0),
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        if not base_url or not token:
            raise ValueError("ApiHttpFuenteAsync: faltan base_url o token (ver .env.example)")
        self._base_url = base_url.rstrip("/")
        self._token = token
        self._timeout = timeout
        self._esperas = esperas
        self._transport = transport

    def _cliente(self) -> httpx.AsyncClient:
        return httpx.AsyncClient(
            base_url=self._base_url,
            headers={"Authorization": f"Bearer {self._token}"},
            timeout=self._timeout,
            transport=self._transport,
        )

    async def _get_json(self, ruta: str) -> list[dict]:
        """GET con reintentos ante 5xx o errores de red (máximo 3 intentos)."""
        ultimo_error: Exception | None = None
        for intento in range(3):
            try:
                async with self._cliente() as cliente:
                    respuesta = await cliente.get(ruta)
                    if respuesta.status_code >= 500:
                        raise httpx.HTTPStatusError(
                            f"Error {respuesta.status_code} en {ruta}",
                            request=respuesta.request,
                            response=respuesta,
                        )
                    respuesta.raise_for_status()
                    return list(respuesta.json())
            except (httpx.HTTPStatusError, httpx.TransportError) as error:
                ultimo_error = error
                es_5xx = isinstance(error, httpx.HTTPStatusError) and (
                    error.response is not None and error.response.status_code >= 500
                )
                es_red = isinstance(error, httpx.TransportError)
                if (es_5xx or es_red) and intento < 2:
                    await asyncio.sleep(self._esperas[intento])
                    continue
                raise
        raise ultimo_error  # pragma: no cover - inalcanzable, el bucle siempre termina

    async def obtener_clientes(self) -> list[dict]:
        return await self._get_json("/clientes")

    async def obtener_pedidos(self) -> list[dict]:
        return await self._get_json("/pedidos")

    async def leer(self) -> list[dict]:
        clientes, pedidos = await asyncio.gather(self.obtener_clientes(), self.obtener_pedidos())
        registros = [{"tipo": "cliente", **c} for c in clientes]
        registros += [{"tipo": "pedido", **p} for p in pedidos]
        return registros
