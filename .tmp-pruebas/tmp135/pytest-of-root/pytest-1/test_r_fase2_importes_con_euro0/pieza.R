datos <- data.frame(valor = c("10 €", "12 €", "20 €", "22 €", "(30 €)", "32 €"), grupo = c("A", "A", "B", "B", "C", "C"), stringsAsFactors = FALSE)
# ETLMaster · banco de construcción · fase 2
# Comparar grupos: más de dos (ANOVA) — si algún grupo difiere y qué pares difieren (post-hoc)
# Paquete: stats (R base). Entra una tabla en «datos» y sale
# «resultado» como list(tabla = ..., cifra = ...), sin archivos, red
# ni sistema. Código visible y editable en la pieza.
# Aviso: El resultado global dice si algún grupo difiere; qué pares difieren lo dice el post-hoc de Tukey, ya corregido por mirar muchos pares.
# Aviso: Si la forma no es de campana, Kruskal-Wallis va al lado como alternativa.
set.seed(20261213)  # semilla visible: lo aleatorio se repite igual
.numero <- function(x) {
  # El mismo número que entiende la pieza: «1.234,56», «1,234.56»,
  # «123 €», «€ 123», «1.234,56 EUR», contable «(250,00 €)» negativo,
  # miles «1.250.000» (un solo signo es decimal: «1.234» es 1,234).
  # Como la pieza en Python, «28,5 %» y «7:30» no son un número a
  # secas: en columnas porcentaje/duración viajan ya convertidos a
  # puntos/minutos según su tipo antes de llegar a R.
  # Sin esto, R tiraba esas
  # filas como NA (o fallaba en inglés) y la pieza las contaba usadas.
  if (is.numeric(x)) return(as.numeric(x))
  x <- trimws(as.character(x)); x[is.na(x)] <- ""
  sin_moneda <- function(v) {
    v <- trimws(sub("[$€£¥₹₽]$", "", sub("^[$€£¥₹₽]", "", v)))
    codigos <- paste0("(EUR|USD|GBP|JPY|CHF|MXN|ARS|COP|CLP|PEN|BRL|",
                      "CAD|AUD|CNY|INR|RUB|KRW|TRY|ZAR|PLN|SEK|NOK|",
                      "DKK|CZK|HUF|RON|BGN|ILS|AED|SAR|QAR|KWD)")
    v <- trimws(sub(paste0("(^|[[:space:]])", codigos, "$"), "\\1", v,
                    ignore.case = TRUE))
    trimws(sub(paste0("^", codigos, "([[:space:]]|$)"), "", v,
               ignore.case = TRUE))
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
.texto <- function(x) {
  x <- trimws(as.character(x)); x[is.na(x)] <- ""
  # Escrituras del sí/no: «Sí»/«SI»/«si»/«true» son un solo «sí» y
  # «No»/«NO»/«false» un solo «no», como en la validación de la pieza.
  bajo <- tolower(x)
  bajo <- gsub("á", "a", bajo, fixed = TRUE)
  bajo <- gsub("é", "e", bajo, fixed = TRUE)
  bajo <- gsub("í", "i", bajo, fixed = TRUE)
  bajo <- gsub("ó", "o", bajo, fixed = TRUE)
  bajo <- gsub("ú", "u", bajo, fixed = TRUE)
  x[bajo %in% c("si", "true")] <- "sí"
  x[bajo %in% c("no", "false")] <- "no"
  x
}
.col_num <- function(nombre) .numero(datos[[nombre]])
.col_txt <- function(nombre) .texto(datos[[nombre]])
.completas <- function(...) {
  partes <- list(...); ok <- rep(TRUE, length(partes[[1]]))
  for (parte in partes) {
    ok <- ok & !is.na(parte)
    if (is.character(parte)) ok <- ok & trimws(parte) != ""
  }
  ok
}
.coef <- function(modelo) {
  m <- summary(modelo)$coefficients
  data.frame(termino = rownames(m), estimacion = m[, 1],
             error_estandar = m[, 2], estadistico = m[, 3],
             valor_p = m[, 4], row.names = NULL, stringsAsFactors = FALSE)
}
.vector_marco <- function(nombre) {
  crudo <- datos[[nombre]]; num <- .numero(crudo); txt <- .texto(crudo)
  if (any(!is.na(num)) && all(txt == "" | !is.na(num))) return(num)
  txt[txt == ""] <- NA; factor(txt)
}
.marco <- function(nombre_y, nombres_x, y_numerica = TRUE) {
  marco <- data.frame(
    y = if (y_numerica) .col_num(nombre_y) else .vector_marco(nombre_y),
    stringsAsFactors = FALSE)
  for (i in seq_along(nombres_x)) marco[[paste0("x", i)]] <- .vector_marco(nombres_x[i])
  marco[complete.cases(marco), , drop = FALSE]
}
.filas_marco <- function(nombre_y, nombres_x, y_numerica = TRUE) {
  partes <- list(if (y_numerica) .col_num(nombre_y) else .vector_marco(nombre_y))
  for (nombre in nombres_x) partes[[length(partes) + 1]] <- .vector_marco(nombre)
  ok <- rep(TRUE, length(partes[[1]]))
  for (parte in partes) ok <- ok & !is.na(parte)
  ok
}

valores <- .col_num("valor"); grupos <- .col_txt("grupo")
ok <- .completas(valores, grupos); valores <- valores[ok]; grupos <- factor(grupos[ok])
modelo <- aov(valores ~ grupos)
resumen <- summary(modelo)[[1]]
pares <- TukeyHSD(modelo)[[1]]  # qué pares difieren, ya corregido
kruskal <- kruskal.test(valores, grupos)  # alternativa sin suponer campana
resultado <- list(
  tabla = data.frame(par = rownames(pares), diferencia = pares[, "diff"],
                     intervalo_min = pares[, "lwr"], intervalo_max = pares[, "upr"],
                     valor_p = pares[, "p adj"], row.names = NULL,
                     stringsAsFactors = FALSE),
  cifra = c(filas_usadas = length(valores), grupos = nlevels(grupos),
            p_anova = resumen[["Pr(>F)"]][1], p_kruskal_wallis = kruskal$p.value,
            eta_cuadrado = resumen[["Sum Sq"]][1] / sum(resumen[["Sum Sq"]])))

resultado$tabla <- as.data.frame(resultado$tabla, stringsAsFactors = FALSE)
rownames(resultado$tabla) <- NULL
resultado$cifra <- resultado$cifra[is.finite(resultado$cifra)]

cat(resultado$cifra[["filas_usadas"]], resultado$cifra[["grupos"]])
