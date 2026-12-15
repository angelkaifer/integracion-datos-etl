pdf(NULL)
datos <- data.frame(mes = c('01/02/2026', '01/01/2026', '01/12/2025', '01/11/2025', '01/10/2025', '01/09/2025', '01/08/2025', '01/07/2025', '01/06/2025', '01/05/2025', '01/04/2025', '01/03/2025', '01/02/2025', '01/01/2025'), ventas = c('240,00 €', '230,00 €', '220,00 €', '210,00 €', '200,00 €', '190,00 €', '180,00 €', '170,00 €', '160,00 €', '150,00 €', '140,00 €', '130,00 €', '120,00 €', '110,00 €'), stringsAsFactors = FALSE)
# ETLMaster · banco de construcción · código generado v3
# Pieza: Pieza (Serie temporal)
# R base, sin paquetes nuevos. R es el lenguaje del banco: este código es el de la pieza.
# Puedes tocarlo: entra una tabla en «datos» y debe salir «resultado»
# (data.frame, vector numérico con nombres o list(tabla = ..., cifra = ...)).
# Sin archivos, red ni sistema; solo se ejecuta cuando pulsas ejecutar.
set.seed(20261213)  # semilla visible: lo aleatorio se repite igual
.numero <- function(x) {
  # El mismo número que entiende la pieza: «1.234,56», «1,234.56»,
  # «123 €», «€ 123», «1.234,56 EUR», contable «(250,00 €)» negativo,
  # miles «1.250.000» (un solo signo es decimal: «1.234» es 1,234).
  # Sin esto, R tiraba esas
  # filas como NA (o fallaba en inglés) y la pieza las contaba usadas.
  if (is.numeric(x)) return(as.numeric(x))
  x <- trimws(as.character(x)); x[is.na(x)] <- ""
  sin_moneda <- function(v) {
    v <- trimws(sub("€$", "", sub("^€", "", v)))
    v <- trimws(sub("(^|[[:space:]])EUR$", "\\1", v, ignore.case = TRUE))
    trimws(sub("^EUR([[:space:]]|$)", "", v, ignore.case = TRUE))
  }
  vapply(x, function(v) {
    v <- sin_moneda(trimws(v))
    negativo <- grepl("^\\(.*\\)$", v)
    if (negativo) v <- sin_moneda(trimws(sub("\\)$", "", sub("^\\(", "", v))))
    v <- gsub("[[:space:]]", "", v)
    if (!nzchar(v)) return(NA_real_)
    exponente <- ""
    trozos <- regmatches(v, regexec("^(.+?)([eE][+-]?[0-9]+)$", v))[[1]]
    if (length(trozos) == 3 && grepl("[0-9]$", trozos[2])) {
      v <- trozos[2]; exponente <- trozos[3]
    }
    if (grepl(".", v, fixed = TRUE) && grepl(",", v, fixed = TRUE)) {
      # Con los dos signos manda como decimal el último: «1.234,56»
      # y «1,234.56» son el mismo número.
      ultimo_punto <- max(gregexpr(".", v, fixed = TRUE)[[1]])
      ultima_coma <- max(gregexpr(",", v, fixed = TRUE)[[1]])
      if (ultima_coma > ultimo_punto) {
        v <- sub(",", ".", gsub(".", "", v, fixed = TRUE), fixed = TRUE)
      } else {
        v <- gsub(",", "", v, fixed = TRUE)
      }
    } else if (grepl("^[+-]?[0-9]{1,3}([.][0-9]{3}){2,}$", v)) {
      v <- gsub(".", "", v, fixed = TRUE)  # miles: 1.250.000
    } else if (grepl("^[+-]?[0-9]{1,3}([,][0-9]{3}){2,}$", v)) {
      v <- gsub(",", "", v, fixed = TRUE)
    } else {
      v <- sub(",", ".", v, fixed = TRUE)
    }
    numero <- suppressWarnings(as.numeric(paste0(v, exponente)))
    if (negativo && !is.na(numero)) numero <- -abs(numero)
    numero
  }, numeric(1), USE.NAMES = FALSE)
}
.clave_tiempo <- function(x) {
  # La misma clave que ordena la pieza: número, o fecha
  # ISO / dd/mm/aaaa; ordenar el texto «01/02/2025»
  # lexicográficamente desordenaba la serie.
  numero <- .numero(x)
  if (!all(is.na(numero))) return(numero)
  texto <- trimws(as.character(x))
  for (formato in c("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y",
                    "%Y/%m/%d", "%d/%m/%y")) {
    fecha <- suppressWarnings(as.Date(substr(texto, 1, 10),
                                      format = formato))
    if (!all(is.na(fecha))) return(as.numeric(fecha))
  }
  rep(NA_real_, length(x))
}
clave <- .clave_tiempo(datos[["mes"]])
valores_todos <- .numero(datos[["ventas"]])
completas <- !is.na(clave) & !is.na(valores_todos)
orden <- order(clave[completas])
serie <- datos[completas, , drop = FALSE][orden, , drop = FALSE]
clave <- clave[completas][orden]
valores <- valores_todos[completas][orden]
if (anyDuplicated(clave)) stop("Hay tiempos repetidos: junta esos pasos antes de la serie.")
n <- length(valores); t <- seq_len(n)
periodo <- 12  # 12 mensual, 7 semanal, 0 sin estacionalidad
pasos <- 3
ventana <- 0  # 0 = automática: el periodo, o 3
ventana <- if (ventana > 0) ventana else if (periodo >= 2) periodo else 3
ventana <- min(ventana, n)
# Media móvil centrada (bordes sin valor, declarado).
media_movil <- as.numeric(filter(valores,
  rep(1 / ventana, ventana), sides = 2))
# Modelo aditivo declarado: tendencia recta + estacional.
# La previsión supone que el patrón sigue: no promete acierto.
estacional <- periodo >= 2 && n >= 2 * periodo && n > periodo + 2
if (estacional) {
  posicion <- factor((t - 1) %% periodo + 1)
  modelo <- lm(valores ~ t + posicion)
  futuro <- data.frame(t = (n + 1):(n + pasos),
    posicion = factor(((n + 1):(n + pasos) - 1) %% periodo + 1,
                      levels = levels(posicion)))
  indices <- c(0, coef(modelo)[paste0("posicion", 2:periodo)])
  media_indices <- mean(indices)
  estacional_de <- function(tt) indices[(tt - 1) %% periodo + 1] - media_indices
  tendencia_de <- function(tt) coef(modelo)[1] +
    coef(modelo)[2] * tt + media_indices
} else {
  modelo <- lm(valores ~ t)
  futuro <- data.frame(t = (n + 1):(n + pasos))
  estacional_de <- function(tt) rep(0, length(tt))
  tendencia_de <- function(tt) coef(modelo)[1] + coef(modelo)[2] * tt
}
prevision <- predict(modelo, newdata = futuro,
                     interval = "prediction", level = 0.95)
resultado <- data.frame(
  "mes" = c(as.character(serie[["mes"]]), rep(NA, pasos)),
  "ventas" = c(valores, rep(NA, pasos)),
  tendencia = tendencia_de(c(t, (n + 1):(n + pasos))),
  "media móvil" = c(media_movil, rep(NA, pasos)),
  estacional = estacional_de(c(t, (n + 1):(n + pasos))),
  ajustado = c(fitted(modelo), rep(NA, pasos)),
  resto = c(residuals(modelo), rep(NA, pasos)),
  "previsión" = c(rep(NA, n), prevision[, "fit"]),
  "intervalo mínimo" = c(rep(NA, n), prevision[, "lwr"]),
  "intervalo máximo" = c(rep(NA, n), prevision[, "upr"]),
  check.names = FALSE)

cat(paste(resultado$previsión[!is.na(resultado$previsión)], collapse = ','))
