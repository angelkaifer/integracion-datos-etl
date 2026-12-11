-- Semilla de pruebas: tabla clientes con 3 filas (MariaDB/MySQL).
-- La ejecuta sola la imagen al crear la base (initdb).
CREATE TABLE IF NOT EXISTS clientes (
  id INT PRIMARY KEY,
  nombre VARCHAR(100) NOT NULL,
  email VARCHAR(100) NOT NULL
);
INSERT INTO clientes (id, nombre, email) VALUES
  (1, 'Ana Ruiz', 'ana@ejemplo.es'),
  (2, 'Bruno Gil', 'bruno@ejemplo.es'),
  (3, 'Carmen Paz', 'carmen@ejemplo.es')
ON DUPLICATE KEY UPDATE nombre = VALUES(nombre), email = VALUES(email);

-- Tabla destino vacía para probar la exportación desde la Salida
-- (Añadir filas y después Actualizar por clave email).
CREATE TABLE IF NOT EXISTS clientes_destino (
  id INT PRIMARY KEY,
  nombre VARCHAR(100) NOT NULL,
  email VARCHAR(100) NOT NULL UNIQUE
);
