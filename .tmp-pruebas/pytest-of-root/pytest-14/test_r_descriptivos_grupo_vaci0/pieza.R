datos <- data.frame(grupo = c("sin valor", NA, "a"), importe = c(10, 20, 30), stringsAsFactors = FALSE)
# ETLMaster · banco de construcción · código generado v3
# Pieza: Pieza (Descriptivos)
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
valores <- .numero(datos[["importe"]])
grupos <- etiquetar_grupo(datos[["grupo"]])
# Descriptivos por grupo; los ausentes se cuentan, no se tiran
# en silencio, y los atípicos se cuentan, no se quitan.
describir <- function(x) {
  ausentes <- sum(is.na(x)); x <- x[!is.na(x)]
  if (!length(x)) return(data.frame(filas_usadas = 0,
    ausentes = ausentes, media = NA, mediana = NA,
    desviacion = NA, minimo = NA, cuartil_1 = NA,
    cuartil_3 = NA, maximo = NA, rango_intercuartilico = NA,
    atipicos = 0))
  q <- quantile(x, probs = c(0.25, 0.75), names = FALSE)
  iqr <- q[2] - q[1]
  data.frame(filas_usadas = length(x), ausentes = ausentes,
    media = mean(x), mediana = median(x), desviacion = sd(x),
    minimo = min(x), cuartil_1 = q[1], cuartil_3 = q[2],
    maximo = max(x), rango_intercuartilico = iqr,
    atipicos = sum(x < q[1] - 1.5 * iqr | x > q[2] + 1.5 * iqr))
}
resultado <- do.call(rbind, lapply(split(valores, grupos), describir))
resultado <- cbind(grupo = rownames(resultado), resultado)
rownames(resultado) <- NULL

cat(paste(resultado$grupo, resultado$media, sep = "=", collapse = ","))
