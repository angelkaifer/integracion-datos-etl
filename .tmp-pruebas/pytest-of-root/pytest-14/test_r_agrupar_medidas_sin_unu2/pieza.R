datos <- data.frame(grupo = c("a", "a", "b"), v = c("x", "y", "z"), stringsAsFactors = FALSE)
# ETLMaster · banco de construcción · código generado v3
# Pieza: Pieza (Agrupar y resumir)
# R base, sin paquetes nuevos. R es el lenguaje del banco: este código es el de la pieza.
# Puedes tocarlo: entra una tabla en «datos» y debe salir «resultado»
# (data.frame, vector numérico con nombres o list(tabla = ..., cifra = ...)).
# Sin archivos, red ni sistema; solo se ejecuta cuando pulsas ejecutar.
set.seed(20261213)  # semilla visible: lo aleatorio se repite igual
# Último valor por grupo; los vacíos quedan fuera y se cuentan en la pieza.
etiquetar_grupo <- function(x) {
  x <- as.character(x)
  escrito <- !is.na(x) & tolower(trimws(x)) == "sin valor"
  x[escrito] <- paste0(x[escrito], " (escrito así en los datos)")
  x[is.na(x) | trimws(x) == ""] <- "sin valor"
  x
}
grupo_1 <- etiquetar_grupo(datos[["grupo"]])
resultado <- aggregate(datos[["v"]],
  by = list(grupo_1),
  FUN = function(x) { x <- x[!is.na(x) & x != ""]; if (!length(x)) NA else tail(x, 1) })

cat(paste(resultado$Group.1, resultado$x, sep = "=", collapse = ","))
