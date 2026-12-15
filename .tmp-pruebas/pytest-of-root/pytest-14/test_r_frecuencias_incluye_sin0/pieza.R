datos <- data.frame(canal = c("a", "a", "sin valor", NA, ""), stringsAsFactors = FALSE)
# ETLMaster · banco de construcción · código generado v3
# Pieza: Pieza (Frecuencias y proporciones)
# R base, sin paquetes nuevos. R es el lenguaje del banco: este código es el de la pieza.
# Puedes tocarlo: entra una tabla en «datos» y debe salir «resultado»
# (data.frame, vector numérico con nombres o list(tabla = ..., cifra = ...)).
# Sin archivos, red ni sistema; solo se ejecuta cuando pulsas ejecutar.
set.seed(20261213)  # semilla visible: lo aleatorio se repite igual
etiquetar_grupo <- function(x) {
  x <- as.character(x)
  escrito <- !is.na(x) & tolower(trimws(x)) == "sin valor"
  x[escrito] <- paste0(x[escrito], " (escrito así en los datos)")
  x[is.na(x) | trimws(x) == ""] <- "sin valor"
  x
}
valores <- as.character(datos[["canal"]])
ausentes <- sum(is.na(valores) | trimws(valores) == "")
con_valor <- valores[!is.na(valores) & trimws(valores) != ""]
if (!length(con_valor)) stop("«canal» está vacía en todas las filas que llegan, así que no hay frecuencias que contar.")
con_valor <- etiquetar_grupo(con_valor)
# «porcentaje» reparte solo las filas con valor; el del total
# incluye los ausentes, que salen contados como «sin valor».
conteos <- sort(table(con_valor), decreasing = TRUE)
resultado <- data.frame(valor = names(conteos),
  filas = as.integer(conteos),
  porcentaje = 100 * as.numeric(conteos) / length(con_valor),
  porcentaje_del_total = 100 * as.numeric(conteos) / length(valores),
  porcentaje_acumulado = cumsum(100 * as.numeric(conteos) / length(con_valor)),
  stringsAsFactors = FALSE)
if (ausentes > 0) resultado <- rbind(resultado, data.frame(
  valor = "sin valor", filas = ausentes, porcentaje = NA_real_,
  porcentaje_del_total = 100 * ausentes / length(valores),
  porcentaje_acumulado = NA_real_, stringsAsFactors = FALSE))

cat(paste(resultado$valor, resultado$filas, resultado$porcentaje, resultado$porcentaje_del_total, sep = "=", collapse = ","))
