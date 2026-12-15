datos <- data.frame(importe = c(9, 100, 101))
# ETLMaster · banco de construcción · código generado v3
# Pieza: Pieza (Filtrar)
# R base, sin paquetes nuevos. R es el lenguaje del banco: este código es el de la pieza.
# Puedes tocarlo: entra una tabla en «datos» y debe salir «resultado»
# (data.frame, vector numérico con nombres o list(tabla = ..., cifra = ...)).
# Sin archivos, red ni sistema; solo se ejecuta cuando pulsas ejecutar.
set.seed(20261213)  # semilla visible: lo aleatorio se repite igual
quedan <- if (is.numeric(datos[["importe"]])) datos[["importe"]] > 100 else datos[["importe"]] > "100"
quedan[is.na(quedan)] <- FALSE  # los vacíos quedan fuera y se cuentan
resultado <- datos[quedan, , drop = FALSE]

cat(paste(resultado$importe, collapse = ","))
