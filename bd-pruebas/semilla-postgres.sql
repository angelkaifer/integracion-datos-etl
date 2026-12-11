-- Semilla de pruebas para PostgreSQL: la aplica sola el servicio
-- «postgres» de docker-compose.bd.yml al arrancar por primera vez.
CREATE TABLE IF NOT EXISTS clientes (
  id INTEGER PRIMARY KEY,
  nombre VARCHAR(100) NOT NULL,
  email VARCHAR(100) NOT NULL
);
INSERT INTO clientes (id, nombre, email) VALUES
  (1, 'Ana Ruiz', 'ana@ejemplo.es'),
  (2, 'Bruno Gil', 'bruno@ejemplo.es'),
  (3, 'Carmen Paz', 'carmen@ejemplo.es')
ON CONFLICT (id) DO UPDATE SET nombre = EXCLUDED.nombre, email = EXCLUDED.email;

-- Tabla destino vacía para probar la exportación desde la Salida
-- (Añadir filas y después Actualizar por clave email).
CREATE TABLE IF NOT EXISTS clientes_destino (
  id INTEGER PRIMARY KEY,
  nombre VARCHAR(100) NOT NULL,
  email VARCHAR(100) NOT NULL UNIQUE
);
