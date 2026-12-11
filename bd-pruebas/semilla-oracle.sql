-- Semilla de pruebas para Oracle XE (se ejecuta como SYSDBA).
-- La base de datos en la app es XEPDB1 (el servicio, no el SID).
ALTER SESSION SET CURRENT_SCHEMA = demo;
BEGIN
  EXECUTE IMMEDIATE 'DROP TABLE clientes';
EXCEPTION WHEN OTHERS THEN NULL;
END;
/
CREATE TABLE clientes (
  id NUMBER PRIMARY KEY,
  nombre VARCHAR2(100) NOT NULL,
  email VARCHAR2(100) NOT NULL
);
INSERT INTO clientes (id, nombre, email) VALUES (1, 'Ana Ruiz', 'ana@ejemplo.es');
INSERT INTO clientes (id, nombre, email) VALUES (2, 'Bruno Gil', 'bruno@ejemplo.es');
INSERT INTO clientes (id, nombre, email) VALUES (3, 'Carmen Paz', 'carmen@ejemplo.es');
COMMIT;

-- Tabla destino vacía para probar la exportación desde la Salida
-- (Añadir filas y después Actualizar por clave email). Si ya existe
-- no se toca, para no borrar lo exportado al repetir la semilla.
BEGIN
  EXECUTE IMMEDIATE 'CREATE TABLE clientes_destino (
    id NUMBER PRIMARY KEY,
    nombre VARCHAR2(100) NOT NULL,
    email VARCHAR2(100) NOT NULL UNIQUE
  )';
EXCEPTION WHEN OTHERS THEN NULL;
END;
/
COMMIT;
