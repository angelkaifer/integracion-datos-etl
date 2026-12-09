"""Pruebas del ETL genérico: dominio, mapeo, tipos, deduplicación por
clave (simple y compuesta), fusión en ambas reglas, conflictos,
errores por fila, idempotencia y constructor de informes.
"""

from __future__ import annotations

import io
from decimal import Decimal
from pathlib import Path

import pytest
from openpyxl import Workbook

from integracion_etl import validaciones as v
from integracion_etl.dominio import Campo, InformeGuardado, Proyecto, RutaFuente, TablaDestino
from integracion_etl.fuentes import columnas_y_vista_previa, leer_registros
from integracion_etl.informes import ejecutar_informe
from integracion_etl.persistencia import RepositorioSql, crear_engine
from integracion_etl.servicios import Sincronizador, sembrar_ejemplo


@pytest.fixture
def repo(tmp_path: Path) -> RepositorioSql:
    return RepositorioSql(crear_engine(f"sqlite:///{tmp_path}/prueba.db"))


def _proyecto_inventario(repo: RepositorioSql) -> Proyecto:
    """Proyecto de inventario con clave compuesta (tienda + código)."""
    proyecto = Proyecto(
        nombre="Inventario",
        tablas=[
            TablaDestino(
                nombre="productos",
                campos=[
                    Campo(nombre="tienda", tipo="texto", obligatorio=True),
                    Campo(nombre="codigo", tipo="texto", obligatorio=True),
                    Campo(nombre="nombre", tipo="texto"),
                    Campo(nombre="precio", tipo="numero", minimo="0"),
                    Campo(nombre="stock", tipo="numero"),
                    Campo(nombre="disponible", tipo="booleano"),
                ],
                clave=["tienda", "codigo"],
                regla_fusion="rellenar_huecos",
            )
        ],
    )
    repo.crear_proyecto(proyecto)
    return proyecto


def _ejecutar(
    repo: RepositorioSql,
    proyecto: Proyecto,
    registros: list[dict],
    tabla_nombre: str = "productos",
    mapeo: dict[str, str] | None = None,
) -> object:
    """Ejecuta registros en memoria contra una tabla del proyecto."""
    from integracion_etl.dominio import Fuente

    tabla = proyecto.tabla_por_nombre(tabla_nombre)
    columnas = sorted({c for r in registros for c in r})
    fuente = repo.guardar_fuente(
        Fuente(
            proyecto_id=proyecto.id,
            nombre="memoria",
            formato="json",
            nombre_archivo="memoria.json",
        ),
        b"[]",
        rutas=[RutaFuente(tabla_id=tabla.id, mapeo=mapeo or {c: c for c in columnas})],
    )
    sincronizador = Sincronizador(repo)
    ejecucion = sincronizador.ejecutar_fuente(proyecto, fuente)
    # Los registros se inyectan directamente: la fuente guardada está
    # vacía; se procesan aquí para probar el motor sin ficheros.
    for registro in registros:
        sincronizador._procesar_registro(proyecto, fuente, registro, ejecucion)
    ejecucion.cerrar()
    return repo.guardar_ejecucion(ejecucion)


def test_campo_rechaza_nombre_con_espacios_y_tipo_desconocido() -> None:
    with pytest.raises(ValueError):
        Campo(nombre="mi campo", tipo="texto")
    with pytest.raises(ValueError):
        Campo(nombre="precio", tipo="dinero")
    with pytest.raises(ValueError):
        Campo(nombre="email", tipo="numero", formato="email")
    assert Campo(nombre="email", tipo="texto", formato="email").formato == "email"


def test_tabla_destino_exige_clave_con_campos_existentes() -> None:
    with pytest.raises(ValueError):
        TablaDestino(nombre="t", campos=[Campo(nombre="a")], clave=["b"])
    with pytest.raises(ValueError):
        TablaDestino(nombre="t", campos=[Campo(nombre="a")], clave=[])
    tabla = TablaDestino(nombre="t", campos=[Campo(nombre="a")], clave=["a"])
    assert tabla.clave == ["a"]


def test_validar_registro_convierte_tipos_y_rechaza_obligatorios() -> None:
    tabla = TablaDestino(
        nombre="productos",
        campos=[
            Campo(nombre="codigo", tipo="texto", obligatorio=True),
            Campo(nombre="precio", tipo="numero", minimo="0"),
            Campo(nombre="fecha", tipo="fecha"),
            Campo(nombre="disponible", tipo="booleano"),
            Campo(nombre="email", tipo="texto", formato="email"),
        ],
        clave=["codigo"],
    )
    registro = tabla.validar_registro(
        {
            "codigo": "  A-1 ",
            "precio": "12,50",
            "fecha": "05/02/2026",
            "disponible": "sí",
            "email": "  Tienda@Example.COM ",
        }
    )
    assert registro == {
        "codigo": "A-1",
        "precio": Decimal("12.50"),
        "fecha": v.validar_fecha("2026-02-05"),
        "disponible": True,
        "email": "tienda@example.com",
    }
    with pytest.raises(ValueError):
        tabla.validar_registro({"precio": "10"})
    with pytest.raises(ValueError):
        tabla.validar_registro({"codigo": "A-1", "precio": "-5"})
    with pytest.raises(ValueError):
        tabla.validar_registro({"codigo": "A-1", "email": "sin-arroba"})


def test_deduplicacion_por_clave_compuesta(repo: RepositorioSql) -> None:
    proyecto = _proyecto_inventario(repo)
    ejecucion = _ejecutar(
        repo,
        proyecto,
        [
            {"tienda": "Sevilla", "codigo": "A1", "nombre": "Tornillo", "precio": "1.50"},
            {"tienda": "Madrid", "codigo": "A1", "nombre": "Tornillo", "precio": "1.50"},
            {"tienda": "Sevilla", "codigo": "A1", "nombre": "Tornillo", "precio": "1.50"},
        ],
    )
    tabla = proyecto.tabla_por_nombre("productos")
    assert repo.contar_registros(proyecto.id, tabla) == 2
    assert ejecucion.insertados == 2
    assert ejecucion.duplicados == 1


def test_fusion_rellenar_huecos_solo_completa_vacios(repo: RepositorioSql) -> None:
    proyecto = _proyecto_inventario(repo)
    _ejecutar(
        repo,
        proyecto,
        [{"tienda": "Sevilla", "codigo": "A1", "nombre": "Tornillo"}],
    )
    ejecucion = _ejecutar(
        repo,
        proyecto,
        [{"tienda": "Sevilla", "codigo": "A1", "nombre": "Tornillo", "precio": "2.00"}],
    )
    assert ejecucion.actualizados == 1
    tabla = proyecto.tabla_por_nombre("productos")
    fila = repo.listar_registros(proyecto.id, tabla)[0]
    assert fila["precio"] == Decimal("2.00")
    assert fila["nombre"] == "Tornillo"


def test_fusion_ultimo_manda_sobrescribe(repo: RepositorioSql) -> None:
    proyecto = Proyecto(
        nombre="Precios",
        tablas=[
            TablaDestino(
                nombre="productos",
                campos=[
                    Campo(nombre="codigo", tipo="texto", obligatorio=True),
                    Campo(nombre="precio", tipo="numero"),
                ],
                clave=["codigo"],
                regla_fusion="ultimo_manda",
            )
        ],
    )
    repo.crear_proyecto(proyecto)
    _ejecutar(repo, proyecto, [{"codigo": "A1", "precio": "1.50"}])
    ejecucion = _ejecutar(repo, proyecto, [{"codigo": "A1", "precio": "2.00"}])
    assert ejecucion.actualizados == 1
    assert ejecucion.conflictos == 0
    tabla = proyecto.tabla_por_nombre("productos")
    assert repo.listar_registros(proyecto.id, tabla)[0]["precio"] == Decimal("2.00")


def test_conflicto_misma_clave_con_datos_distintos(repo: RepositorioSql) -> None:
    proyecto = _proyecto_inventario(repo)
    _ejecutar(
        repo,
        proyecto,
        [{"tienda": "Sevilla", "codigo": "A1", "nombre": "Tornillo", "precio": "1.50"}],
    )
    ejecucion = _ejecutar(
        repo,
        proyecto,
        [{"tienda": "Sevilla", "codigo": "A1", "nombre": "Tornillo", "precio": "9.99"}],
    )
    assert ejecucion.conflictos == 1
    assert len(repo.listar_conflictos(proyecto.id)) == 1
    tabla = proyecto.tabla_por_nombre("productos")
    assert repo.listar_registros(proyecto.id, tabla)[0]["precio"] == Decimal("1.50")


def test_error_en_una_fila_no_bloquea_el_resto(repo: RepositorioSql) -> None:
    proyecto = _proyecto_inventario(repo)
    ejecucion = _ejecutar(
        repo,
        proyecto,
        [
            {"tienda": "Sevilla", "codigo": "A1", "nombre": "Bien", "precio": "1.50"},
            {"tienda": "Sevilla", "codigo": "A2", "nombre": "Mal", "precio": "-5"},
            {"tienda": "Sevilla", "nombre": "Sin clave", "precio": "1.00"},
        ],
    )
    assert ejecucion.errores == 2
    assert ejecucion.insertados == 1
    assert len(repo.listar_errores(proyecto.id)) == 2


def test_mapeo_ignora_columnas_no_mapeadas_y_las_avisa(repo: RepositorioSql) -> None:
    proyecto = _proyecto_inventario(repo)
    ejecucion = _ejecutar(
        repo,
        proyecto,
        [{"tienda": "Sevilla", "codigo": "A1", "extra": "sobra", "precio": "1.00"}],
        mapeo={"tienda": "tienda", "codigo": "codigo", "precio": "precio"},
    )
    assert ejecucion.insertados == 1
    assert "extra" in ejecucion.columnas_ignoradas


def test_idempotencia_segunda_pasada_no_inserta(repo: RepositorioSql) -> None:
    proyecto = _proyecto_inventario(repo)
    registros = [{"tienda": "Sevilla", "codigo": "A1", "precio": "1.50"}]
    primera = _ejecutar(repo, proyecto, registros)
    segunda = _ejecutar(repo, proyecto, registros)
    assert primera.insertados == 1
    assert segunda.insertados == 0
    assert segunda.duplicados == 1
    tabla = proyecto.tabla_por_nombre("productos")
    assert repo.contar_registros(proyecto.id, tabla) == 1


def test_lectores_csv_json_excel_y_api() -> None:
    assert len(leer_registros(b"a,b\n1,2\n3,4\n", "csv")) == 2
    assert leer_registros(b'[{"a": 1}]', "json") == [{"a": 1}]
    libro = Workbook()
    hoja = libro.active
    hoja.append(["codigo", "precio"])
    hoja.append(["A1", 1.5])
    hoja.append(["A2", 2])
    buffer = io.BytesIO()
    libro.save(buffer)
    filas = leer_registros(buffer.getvalue(), "excel")
    assert filas[0] == {"codigo": "A1", "precio": 1.5}
    assert len(filas) == 2
    api = leer_registros(
        b'{"clientes": [{"email": "a@example.com"}], "pedidos": [{"id_externo": "P1"}]}',
        "api",
    )
    assert [r["tipo"] for r in api] == ["cliente", "pedido"]
    columnas, vista = columnas_y_vista_previa(b"a,b\n1,2\n", "csv")
    assert columnas == ["a", "b"]
    assert vista == [{"a": "1", "b": "2"}]


def test_informe_agrupa_mide_y_filtra(repo: RepositorioSql) -> None:
    proyecto = _proyecto_inventario(repo)
    _ejecutar(
        repo,
        proyecto,
        [
            {"tienda": "Sevilla", "codigo": "A1", "precio": "10", "stock": "5"},
            {"tienda": "Sevilla", "codigo": "A2", "precio": "20", "stock": "3"},
            {"tienda": "Madrid", "codigo": "A1", "precio": "30", "stock": "2"},
        ],
    )
    tabla = proyecto.tabla_por_nombre("productos")
    informe = InformeGuardado(
        proyecto_id=proyecto.id,
        nombre="Precio medio por tienda",
        tabla_id=tabla.id,
        agrupar_por=["tienda"],
        medida="media",
        campo_medida="precio",
    )
    resultado = ejecutar_informe(repo, proyecto.id, tabla, informe)
    assert resultado["columnas"] == ["tienda", "media"]
    assert resultado["filas"] == [
        {"tienda": "Madrid", "media": "30.00"},
        {"tienda": "Sevilla", "media": "15.00"},
    ]
    informe_filtrado = InformeGuardado(
        proyecto_id=proyecto.id,
        nombre="Solo Sevilla",
        tabla_id=tabla.id,
        agrupar_por=["tienda"],
        medida="suma",
        campo_medida="stock",
        filtros=[{"campo": "tienda", "operador": "igual", "valor": "Sevilla"}],
    )
    resultado = ejecutar_informe(repo, proyecto.id, tabla, informe_filtrado)
    assert resultado["filas"] == [{"tienda": "Sevilla", "suma": "8.00"}]
    with pytest.raises(ValueError):
        ejecutar_informe(
            repo,
            proyecto.id,
            tabla,
            InformeGuardado(
                proyecto_id=proyecto.id,
                nombre="Mal",
                tabla_id=tabla.id,
                agrupar_por=["tienda"],
                medida="suma",
                campo_medida="nombre",
            ),
        )


def test_sembrar_ejemplo_reproduce_los_resultados_de_antes(
    repo: RepositorioSql,
) -> None:
    proyecto = sembrar_ejemplo(repo)
    assert proyecto is not None
    assert sembrar_ejemplo(repo) is None  # segunda vez no siembra
    ejecuciones = Sincronizador(repo).ejecutar_proyecto(proyecto)
    assert [e.fuente for e in ejecuciones] == ["CSV de clientes", "JSON de pedidos", "API simulada"]
    assert [e.insertados for e in ejecuciones] == [4, 5, 3]
    clientes = proyecto.tabla_por_nombre("clientes")
    pedidos = proyecto.tabla_por_nombre("pedidos")
    assert repo.contar_registros(proyecto.id, clientes) == 6
    assert repo.contar_registros(proyecto.id, pedidos) == 6
    assert len(repo.listar_conflictos(proyecto.id)) == 1
    assert len(repo.listar_errores(proyecto.id)) == 2
    informes = repo.listar_informes(proyecto.id)
    ventas = ejecutar_informe(
        repo, proyecto.id, pedidos, [i for i in informes if "Ventas" in i.nombre][0]
    )
    assert len(ventas["filas"]) == 6
    total = sum(Decimal(f["suma"]) for f in ventas["filas"])
    assert total == Decimal("621.39")
    segunda = Sincronizador(repo).ejecutar_proyecto(proyecto)
    assert sum(e.insertados for e in segunda) == 0
    assert repo.contar_registros(proyecto.id, clientes) == 6
    assert repo.contar_registros(proyecto.id, pedidos) == 6
