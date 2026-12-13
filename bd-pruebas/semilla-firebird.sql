-- Semilla de pruebas para Firebird (isql).
-- Se aplica como SYSDBA (el dueño de la base): solo el dueño puede
-- crear tablas. Después se le da permiso al usuario demo.
-- docker compose -f docker-compose.yml -f docker-compose.bd.yml exec firebird /usr/local/firebird/bin/isql -user sysdba -password masterkey localhost:/firebird/data/demo.fdb -i /semilla/semilla-firebird.sql
CREATE TABLE clientes (
  id INTEGER NOT NULL PRIMARY KEY,
  nombre VARCHAR(100) NOT NULL,
  email VARCHAR(100) NOT NULL
);
INSERT INTO clientes (id, nombre, email) VALUES (1, 'Ana Ruiz', 'ana@ejemplo.es');
INSERT INTO clientes (id, nombre, email) VALUES (2, 'Bruno Gil', 'bruno@ejemplo.es');
INSERT INTO clientes (id, nombre, email) VALUES (3, 'Carmen Paz', 'carmen@ejemplo.es');
COMMIT;
GRANT SELECT, INSERT, UPDATE, DELETE ON clientes TO demo;
COMMIT;

-- Tabla destino vacía para probar la exportación desde la Salida
-- (Añadir filas y después Actualizar por clave email).
CREATE TABLE clientes_destino (
  id INTEGER NOT NULL PRIMARY KEY,
  nombre VARCHAR(100) NOT NULL,
  email VARCHAR(100) NOT NULL UNIQUE
);
COMMIT;
GRANT SELECT, INSERT, UPDATE, DELETE ON clientes_destino TO demo;
COMMIT;
