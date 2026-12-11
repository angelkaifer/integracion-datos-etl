-- Semilla de pruebas para Db2.
-- Se aplica con: docker compose -f docker-compose.yml -f docker-compose.bd.yml exec db2 su - db2inst1 -c "db2 -tvf /semilla/semilla-db2.sql"
CREATE TABLE clientes (
  id INTEGER NOT NULL PRIMARY KEY,
  nombre VARCHAR(100) NOT NULL,
  email VARCHAR(100) NOT NULL
);
INSERT INTO clientes (id, nombre, email) VALUES (1, 'Ana Ruiz', 'ana@ejemplo.es');
INSERT INTO clientes (id, nombre, email) VALUES (2, 'Bruno Gil', 'bruno@ejemplo.es');
INSERT INTO clientes (id, nombre, email) VALUES (3, 'Carmen Paz', 'carmen@ejemplo.es');

-- Tabla destino vacía para probar la exportación desde la Salida
-- (Añadir filas y después Actualizar por clave email).
CREATE TABLE clientes_destino (
  id INTEGER NOT NULL PRIMARY KEY,
  nombre VARCHAR(100) NOT NULL,
  email VARCHAR(100) NOT NULL UNIQUE
);
