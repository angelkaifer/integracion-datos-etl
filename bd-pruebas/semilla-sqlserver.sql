-- Semilla de pruebas para SQL Server.
-- Se aplica con: docker compose -f docker-compose.yml -f docker-compose.bd.yml exec sqlserver /opt/mssql-tools18/bin/sqlcmd -S localhost -U sa -P "Demo1234!" -C -i /semilla/semilla-sqlserver.sql
IF NOT EXISTS (SELECT name FROM sys.databases WHERE name = 'demo')
  CREATE DATABASE demo;
GO
USE demo;
GO
IF OBJECT_ID('clientes', 'U') IS NOT NULL DROP TABLE clientes;
GO
CREATE TABLE clientes (
  id INT PRIMARY KEY,
  nombre VARCHAR(100) NOT NULL,
  email VARCHAR(100) NOT NULL
);
INSERT INTO clientes (id, nombre, email) VALUES
  (1, 'Ana Ruiz', 'ana@ejemplo.es'),
  (2, 'Bruno Gil', 'bruno@ejemplo.es'),
  (3, 'Carmen Paz', 'carmen@ejemplo.es');
GO
-- Tabla destino vacía para probar la exportación desde la Salida
-- (Añadir filas y después Actualizar por clave email). Si ya existe
-- no se toca, para no borrar lo exportado al repetir la semilla.
IF OBJECT_ID('clientes_destino', 'U') IS NULL
CREATE TABLE clientes_destino (
  id INT PRIMARY KEY,
  nombre VARCHAR(100) NOT NULL,
  email VARCHAR(100) NOT NULL UNIQUE
);
GO
