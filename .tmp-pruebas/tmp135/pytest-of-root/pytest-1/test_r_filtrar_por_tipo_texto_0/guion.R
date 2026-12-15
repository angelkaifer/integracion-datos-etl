pdf(NULL)
datos <- data.frame(v=c("001","1","01"), stringsAsFactors=FALSE)
# ETLMaster · banco de construcción · código generado v3
# Pieza: filtrar (Filtrar)
# R base, sin paquetes nuevos. R es el lenguaje del banco: este código es el de la pieza.
# Puedes tocarlo: entra una tabla en «datos» y debe salir «resultado»
# (data.frame, vector numérico con nombres o list(tabla = ..., cifra = ...)).
# Sin archivos, red ni sistema; solo se ejecuta cuando pulsas ejecutar.
set.seed(20261213)  # semilla visible: lo aleatorio se repite igual
quedan <- if (is.numeric(datos[["v"]])) datos[["v"]] == 1 else datos[["v"]] == "1"
quedan[is.na(quedan)] <- FALSE  # los vacíos quedan fuera y se cuentan
resultado <- datos[quedan, , drop = FALSE]

cat("QUEDAN", paste(resultado$v, collapse="|"), "\n")
