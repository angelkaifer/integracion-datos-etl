pdf(NULL)
datos <- data.frame(categoría = c('Málaga', 'A Coruña', 'Jaén'), `importe €` = c('1.234,56 €', '900,00 €', '2.000,00 €'), `coste €` = c('100,00 €', '200,00 €', '300,00 €'), `grupo ñ` = c('niños', '', 'sin valor'), check.names = FALSE, stringsAsFactors = FALSE)
# ETLMaster · banco de construcción · código generado v3
# Pieza: Pieza (Gráfico de investigación)
# R base, sin paquetes nuevos. R es el lenguaje del banco: este código es el de la pieza.
# «datos» es la tabla que llega a la pieza.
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
x <- .numero(datos[["x"]])
y <- .numero(datos[["importe €"]])
completas <- !is.na(x) & !is.na(y)
valores <- y[!is.na(y)]
# Automático como la pieza: raíz de Sturges acotada.
intervalos <- min(50, max(1, ceiling(log2(length(valores))) + 1))
cortes <- seq(min(valores), max(valores),
              length.out = intervalos + 1)
hist(valores, breaks = cortes, right = FALSE,
     include.lowest = TRUE,
     xlab = "importe €", main = "")

cat('ok')
