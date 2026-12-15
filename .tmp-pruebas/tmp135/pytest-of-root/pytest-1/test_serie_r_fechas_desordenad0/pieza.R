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
etiquetar_grupo <- function(x) {
  x <- as.character(x)
  escrito <- !is.na(x) & tolower(trimws(x)) == "sin valor"
  x[escrito] <- paste0(x[escrito], " (escrito así en los datos)")
  x[is.na(x) | trimws(x) == ""] <- "sin valor"
  x
}

# Agrupar y comparar según el tipo de la columna, como la pieza: la
# misma fecha escrita de otra manera («05/02/2026» y «2026-02-05»), el
# mismo número («1», «1.0», «01») o el mismo instante con otra zona
# («10:00+01:00» y «09:00Z») son un solo grupo, con la etiqueta de la
# primera escritura. En texto manda el texto tal cual: «001» y «1»
# son códigos distintos. Sin tipo conocido («auto») solo se funde lo
# que la forma declara sin ambigüedad: fechas, instantes, porcentajes,
# duraciones y números con marca decimal o de moneda; los códigos
# «001»/«1» no se funden.
.clave_fecha <- function(x) {
  texto <- trimws(as.character(x)); texto[is.na(texto)] <- ""
  salida <- rep(NA_character_, length(texto))
  # La forma manda el formato: probar el ISO sobre «05/02/2026» lo
  # leía como año 5. Año primero si empieza por cuatro cifras; si no,
  # día/mes como en español.
  iso <- grepl("^[0-9]{4}[-/.][0-9]{1,2}[-/.][0-9]{1,2}$", texto)
  es <- grepl("^[0-9]{1,2}[-/.][0-9]{1,2}[-/.]([0-9]{2}|[0-9]{4})$", texto)
  for (formato in c("%Y-%m-%d", "%Y/%m/%d", "%Y.%m.%d")) {
    falta <- iso & is.na(salida)
    if (any(falta)) {
      fecha <- suppressWarnings(as.Date(texto[falta], format = formato))
      salida[falta] <- format(fecha, "%Y-%m-%d")
    }
  }
  es_corto <- grepl("^[0-9]{1,2}[-/.][0-9]{1,2}[-/.][0-9]{2}$", texto)
  for (formato in c("%d/%m/%Y", "%d-%m-%Y", "%d.%m.%Y")) {
    falta <- es & !es_corto & is.na(salida)
    if (any(falta)) {
      fecha <- suppressWarnings(as.Date(texto[falta], format = formato))
      salida[falta] <- format(fecha, "%Y-%m-%d")
    }
  }
  # Año de dos cifras solo si de verdad trae dos: con %y, «29/02/2026»
  # se leía 2020 recortando el año.
  for (formato in c("%d/%m/%y", "%d-%m-%y", "%d.%m.%y")) {
    falta <- es_corto & is.na(salida)
    if (any(falta)) {
      fecha <- suppressWarnings(as.Date(texto[falta], format = formato))
      salida[falta] <- format(fecha, "%Y-%m-%d")
    }
  }
  # Mes en texto: «5 de febrero de 2026», «febrero 5, 2026», «5-feb-2026».
  con_letras <- is.na(salida) & grepl("[A-Za-z]", texto)
  if (any(con_letras)) {
    meses <- c(enero = 1, febrero = 2, marzo = 3, abril = 4, mayo = 5,
               junio = 6, julio = 7, agosto = 8, septiembre = 9,
               setiembre = 9, octubre = 10, noviembre = 11, diciembre = 12,
               ene = 1, feb = 2, mar = 3, abr = 4, may = 5, jun = 6,
               jul = 7, ago = 8, sep = 9, sept = 9, oct = 10, nov = 11,
               dic = 12)
    limpio <- tolower(texto[con_letras])
    acentos <- c("á", "é", "í", "ó", "ú")
    for (i in seq_along(acentos)) {
      limpio <- gsub(acentos[i], substring("aeiou", i, i), limpio,
                     fixed = TRUE)
    }
    dias <- "^(lunes|martes|miercoles|jueves|viernes|sabado|domingo)"
    limpio <- gsub(paste0(dias, "[.,]?[[:space:]]+"), "", limpio)
    for (nombre in names(meses)) {
      limpio <- gsub(paste0("\\b", nombre, "\\b\\.?"), meses[[nombre]], limpio)
    }
    limpio <- gsub("[,/-]", " ", limpio)
    limpio <- gsub("\\bde\\b", " ", limpio)
    limpio <- trimws(gsub("[[:space:]]+", " ", limpio))
    empieza_letra <- grepl("^[A-Za-z]", texto[con_letras])
    fecha <- rep(as.Date(NA), length(limpio))
    if (any(!empieza_letra)) {
      fecha[!empieza_letra] <- suppressWarnings(
        as.Date(limpio[!empieza_letra], format = "%d %m %Y"))
      falta <- !empieza_letra & is.na(fecha)
      if (any(falta)) fecha[falta] <- suppressWarnings(
        as.Date(limpio[falta], format = "%d %m %y"))
    }
    if (any(empieza_letra)) {
      fecha[empieza_letra] <- suppressWarnings(
        as.Date(limpio[empieza_letra], format = "%m %d %Y"))
    }
    salida[con_letras] <- format(fecha, "%Y-%m-%d")
  }
  salida
}
.parse_momento <- function(x) {
  # Instante desde fecha_hora en cualquier escritura: segundos desde
  # 1970 en UTC (sin zona, la hora de pared como si fuera UTC, como
  # compara la pieza) y si traía zona, porque «09:00» sin zona y
  # «09:00Z» no son el mismo valor al comparar igual.
  texto <- trimws(as.character(x)); texto[is.na(texto)] <- ""
  segundos <- rep(NA_real_, length(texto))
  con_zona <- rep(FALSE, length(texto))
  patron <- paste0(
    "^([0-9]{4})-([0-9]{1,2})-([0-9]{1,2})",
    "(?:[T ]([0-9]{1,2}):([0-9]{2})(?::([0-9]{2})(?:\\.([0-9]+))?)?",
    "[[:space:]]*(a\\.?[[:space:]]?m\\.?|p\\.?[[:space:]]?m\\.?|am|pm)?",
    "[[:space:]]*(Z|z|[+-][0-9]{2}:?[0-9]{2})?)?$")
  patron_es <- paste0(
    "^([0-9]{1,2})[/.-]([0-9]{1,2})[/.-]([0-9]{2}|[0-9]{4})",
    "(?:[[:space:]]+([0-9]{1,2}):([0-9]{2})(?::([0-9]{2})(?:\\.([0-9]+))?)?",
    "[[:space:]]*(a\\.?[[:space:]]?m\\.?|p\\.?[[:space:]]?m\\.?|am|pm)?",
    "[[:space:]]*(Z|z|[+-][0-9]{2}:?[0-9]{2})?)?$")
  for (i in seq_along(texto)) {
    trozos <- regmatches(texto[i], regexec(patron, texto[i]))[[1]]
    es <- FALSE
    if (length(trozos) != 10) {
      trozos <- regmatches(texto[i], regexec(patron_es, texto[i]))[[1]]
      es <- TRUE
    }
    if (length(trozos) != 10) next
    if (es) {
      dia <- as.integer(trozos[2]); mes <- as.integer(trozos[3])
      anio <- as.integer(trozos[4])
      if (nchar(trozos[4]) == 2) anio <- if (anio <= 49) 2000 + anio else 1900 + anio
    } else {
      anio <- as.integer(trozos[2]); mes <- as.integer(trozos[3])
      dia <- as.integer(trozos[4])
    }
    fecha <- suppressWarnings(as.Date(sprintf("%04d-%02d-%02d", anio, mes, dia)))
    if (is.na(fecha)) next
    hora <- if (nzchar(trozos[5])) as.integer(trozos[5]) else 0L
    minuto <- if (nzchar(trozos[6])) as.integer(trozos[6]) else 0L
    segundo <- if (nzchar(trozos[7])) as.integer(trozos[7]) else 0L
    fraccion <- if (nzchar(trozos[8])) as.numeric(paste0("0.", trozos[8])) else 0
    am_pm <- tolower(gsub("[.[:space:]]", "", trozos[9]))
    if (nzchar(am_pm)) {
      if (hora < 1 || hora > 12) next
      hora <- hora %% 12 + if (startsWith(am_pm, "p")) 12L else 0L
    }
    if (hora > 23 || minuto > 59 || segundo > 59) next
    desplazamiento <- 0
    zona <- trozos[10]
    if (nzchar(zona)) {
      con_zona[i] <- TRUE
      if (!zona %in% c("Z", "z")) {
        digitos <- gsub(":", "", substring(zona, 2))
        zh <- as.integer(substring(digitos, 1, 2))
        zm <- as.integer(substring(digitos, 3, 4))
        if (zm > 59 || zh > 14 || (zh == 14 && zm > 0)) {
          con_zona[i] <- FALSE; next
        }
        desplazamiento <- (zh * 3600 + zm * 60) *
          if (startsWith(zona, "-")) -1 else 1
      }
    }
    base <- as.numeric(as.POSIXct(
      sprintf("%04d-%02d-%02d %02d:%02d:%02d", anio, mes, dia, hora, minuto, segundo),
      tz = "UTC"))
    segundos[i] <- base + fraccion - desplazamiento
  }
  list(segundos = segundos, con_zona = con_zona)
}
.minutos_duracion <- function(x) {
  # Duración a minutos: «7:30», «30:15», «-1:30», «7h 30min», «90 min».
  texto <- trimws(as.character(x)); texto[is.na(texto)] <- ""
  salida <- rep(NA_real_, length(texto))
  patron <- "^([+-])?([0-9]+):([0-5][0-9])(?::([0-5][0-9])(?:\\.([0-9]+))?)?$"
  for (i in seq_along(texto)) {
    trozos <- regmatches(texto[i], regexec(patron, texto[i]))[[1]]
    if (length(trozos) == 6) {
      total <- as.numeric(trozos[3]) * 60 + as.numeric(trozos[4]) +
        (if (nzchar(trozos[5])) as.numeric(trozos[5]) else 0) / 60 +
        (if (nzchar(trozos[6])) as.numeric(paste0("0.", trozos[6])) else 0) / 60
      salida[i] <- if (trozos[2] == "-") -total else total
      next
    }
    limpio <- tolower(texto[i])
    patron_hm <- paste0(
      "^([+-])?[[:space:]]*",
      "(?:([0-9]+(?:[.,][0-9]+)?)[[:space:]]*h(?:oras?)?)?[[:space:]]*",
      "(?:([0-9]+(?:[.,][0-9]+)?)[[:space:]]*min(?:utos?)?)?[[:space:]]*",
      "(?:([0-9]+(?:[.,][0-9]+)?)[[:space:]]*s(?:egundos?)?)?$")
    trozos <- regmatches(limpio, regexec(patron_hm, limpio))[[1]]
    if (length(trozos) == 5 && any(nzchar(trozos[3:5]))) {
      parte <- function(v) if (nzchar(v)) as.numeric(sub(",", ".", v, fixed = TRUE)) else 0
      total <- parte(trozos[3]) * 60 + parte(trozos[4]) + parte(trozos[5]) / 60
      salida[i] <- if (trozos[2] == "-") -total else total
    }
  }
  salida
}
.segundos_hora <- function(x) {
  texto <- trimws(as.character(x)); texto[is.na(texto)] <- ""
  salida <- rep(NA_real_, length(texto))
  patron <- paste0(
    "^([0-9]{1,2}):([0-9]{2})(?::([0-9]{2})(?:\\.([0-9]+))?)?",
    "[[:space:]]*(a\\.?[[:space:]]?m\\.?|p\\.?[[:space:]]?m\\.?|am|pm)?$")
  for (i in seq_along(texto)) {
    trozos <- regmatches(texto[i], regexec(patron, texto[i],
                                           ignore.case = TRUE))[[1]]
    if (length(trozos) != 6) next
    hora <- as.integer(trozos[2]); minuto <- as.integer(trozos[3])
    segundo <- if (nzchar(trozos[4])) as.integer(trozos[4]) else 0L
    fraccion <- if (nzchar(trozos[5])) as.numeric(paste0("0.", trozos[5])) else 0
    am_pm <- tolower(gsub("[.[:space:]]", "", trozos[6]))
    if (nzchar(am_pm)) {
      if (hora < 1 || hora > 12) next
      hora <- hora %% 12 + if (startsWith(am_pm, "p")) 12L else 0L
    }
    if (hora > 23 || minuto > 59 || segundo > 59) next
    salida[i] <- hora * 3600 + minuto * 60 + segundo + fraccion
  }
  salida
}
.tipo_auto <- function(x) {
  texto <- trimws(as.character(x)); texto[is.na(texto)] <- ""
  con_valor <- texto[nzchar(texto)]
  if (!length(con_valor)) return("texto")
  if (all(!is.na(.clave_fecha(con_valor)))) return("fecha")
  if (all(!is.na(.parse_momento(con_valor)$segundos)) &&
      any(grepl("[0-9]:[0-9]{2}", con_valor))) return("fecha_hora")
  if (all(grepl("%[[:space:]]*$", con_valor)) &&
      all(!is.na(.numero(sub("%[[:space:]]*$", "", con_valor))))) {
    return("porcentaje")
  }
  if (all(grepl("^[+-]?[0-9]+:[0-5][0-9](:[0-5][0-9])?$", con_valor))) {
    return("duracion")
  }
  numeros <- .numero(con_valor)
  if (all(!is.na(numeros)) &&
      any(grepl("[.,][0-9]|€|\\$|£|%|[0-9][eE][+-]?[0-9]|^\\(", con_valor))) {
    return("numero")
  }
  "texto"
}
.numero_tipo <- function(x, tipo = "auto") {
  # Número según su tipo: porcentaje en puntos («28,5 %» es 28,5) y
  # duración en minutos («7:30» es 450), como lo lee la pieza.
  if (is.numeric(x)) return(as.numeric(x))
  if (identical(tipo, "auto")) tipo <- .tipo_auto(x)
  if (identical(tipo, "porcentaje")) {
    return(.numero(sub("%[[:space:]]*$", "", trimws(as.character(x)))))
  }
  if (identical(tipo, "duracion")) return(.minutos_duracion(x))
  .numero(x)
}
.clave_canonica <- function(x, tipo = "auto") {
  if (is.logical(x) && tipo %in% c("si_no", "auto")) {
    return(ifelse(is.na(x), NA_character_, ifelse(x, "si_no:si", "si_no:no")))
  }
  texto <- as.character(x)
  limpio <- trimws(texto); limpio[is.na(limpio)] <- ""
  vacio <- !nzchar(limpio)
  if (identical(tipo, "auto")) tipo <- .tipo_auto(x)
  clave <- paste0("texto:", texto)
  if (tipo == "fecha") {
    fecha <- .clave_fecha(limpio)
    clave <- ifelse(is.na(fecha), paste0("texto:", limpio), paste0("fecha:", fecha))
  } else if (tipo == "fecha_hora") {
    momento <- .parse_momento(limpio)
    clave <- ifelse(
      is.na(momento$segundos), paste0("texto:", limpio),
      paste0(ifelse(momento$con_zona, "momento:", "momento_sin_zona:"),
             sprintf("%.6f", momento$segundos)))
  } else if (tipo == "hora") {
    segundos <- .segundos_hora(limpio)
    clave <- ifelse(is.na(segundos), paste0("texto:", limpio),
                    paste0("hora:", sprintf("%.6f", segundos)))
  } else if (tipo %in% c("entero", "numero", "porcentaje", "duracion")) {
    numero <- .numero_tipo(x, tipo)
    numero[!is.na(numero) & numero == 0] <- 0
    clave <- ifelse(is.na(numero), paste0("texto:", limpio),
                    paste0("numero:", sprintf("%.15g", numero)))
  } else if (tipo == "si_no") {
    bajo <- tolower(limpio)
    bajo <- gsub("á", "a", bajo, fixed = TRUE)
    bajo <- gsub("é", "e", bajo, fixed = TRUE)
    bajo <- gsub("í", "i", bajo, fixed = TRUE)
    bajo <- gsub("ó", "o", bajo, fixed = TRUE)
    bajo <- gsub("ú", "u", bajo, fixed = TRUE)
    clave <- ifelse(bajo %in% c("si", "true"), "si_no:si",
             ifelse(bajo %in% c("no", "false"), "si_no:no",
                    paste0("texto:", limpio)))
  } else if (tipo == "email") {
    clave <- paste0("email:", tolower(limpio))
  } else if (tipo == "url") {
    clave <- sub("^([A-Za-z][A-Za-z0-9+.-]*://)([^/]*)", "\\1\\2", limpio)
    trozos <- regmatches(clave, regexec("^([A-Za-z][A-Za-z0-9+.-]*://)([^/]*)(.*)$", clave))
    clave <- vapply(trozos, function(t) {
      if (length(t) == 4) paste0("url:", tolower(t[2]), tolower(t[3]), t[4])
      else paste0("texto:", t[1])
    }, character(1))
  }
  clave[vacio] <- NA_character_
  clave
}
.etiqueta_canonica <- function(x, tipo = "auto") {
  etiquetas <- etiquetar_grupo(x)
  claves <- .clave_canonica(x, tipo)
  claves[is.na(claves)] <- "vacio"
  etiquetas[match(claves, claves)]
}
.comparable <- function(x, tipo = "auto") {
  # Valor ordenable según su tipo para mayor/menor: instante, fecha,
  # hora o número; NA si no encaja (queda fuera y se cuenta).
  if (identical(tipo, "auto")) tipo <- .tipo_auto(x)
  if (tipo == "fecha_hora") return(.parse_momento(x)$segundos)
  if (tipo == "fecha") {
    return(as.numeric(suppressWarnings(as.Date(.clave_fecha(x)))))
  }
  if (tipo == "hora") return(.segundos_hora(x))
  .numero_tipo(x, tipo)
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
valores_todos <- .numero_tipo(datos[["ventas"]], "auto")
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
