"""Registro con «quién» (F7 Grupo 2, canónica Bloque 8, D6 A).

Pieza pura del registro estructurado: tipos de hecho cerrados,
actor en llano y reglas que no dependen de HTTP ni de la base.
Quién hizo qué, cuándo y con qué resultado, sin valores
personales, sin secretos y sin IP jamás: la IP solo vive en el
freno de intentos del modo servidor y se purga con él (D6).

Arquitectura local primero: en local sin cuentas el actor es
«este equipo» y nunca se inventa un nombre; las cuentas solo
existen en modo servidor, donde firma la cuenta de la sesión.
La administración local (CLI) firma «administración local».
"""

import contextvars
import json
import re
import unicodedata
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

# Retención D6 A: 12 meses de registro, poda declarada al
# registrar o al listar. El histórico de avisos F6 conserva su
# retención propia de 13 meses: son dos memorias distintas y la
# poda del registro no toca la actividad ni el histórico F6.
RETENCION_MESES_REGISTRO = 12
# Lectura acotada y declarada (matriz G2-18): últimos 200 por
# defecto, con total y desplazamiento para seguir leyendo.
LIMITE_LECTURA_REGISTRO = 200
MAX_LIMITE_LECTURA_REGISTRO = 1000

# Tipos de hecho cerrados. Un tipo fuera de esta lista no se
# guarda como hecho nuevo y, si aparece guardado (corrupción o
# una versión futura), se enseña como aviso en su hueco (G2-15).
TIPOS_HECHO_REGISTRO = frozenset({
    "acceso_entrada",
    "acceso_salida",
    "acceso_fallo",
    "cuenta_creada",
    "contrasena_cambiada",
    "contrasena_restablecida",
    "administracion_cuenta",
    "exportacion",
    # Importar un .etlmaster (F7 G5-16): con qué traía
    # (paneles sí/no, datos sí/no), sin valores personales.
    "importacion",
    "aviso_visto",
    "aviso_pospuesto",
    "copia_hecha",
    "copia_descargada",
    "copia_restaurada",
    "copia_probada",
    "marca_personal",
    "proyecto_borrado",
    # Llaves de fuentes (F7 G4-15): conectar una fuente, actualizar
    # desde su origen y desconectar Google, sin ningún valor de
    # credencial. No visibles desde administración ajena.
    "fuente_conectada",
    "fuente_actualizada",
    "google_conectado",
    "google_desconectado",
    # Llaves guardadas de fuentes (G4.1): guardar o borrar la llave
    # de una fuente, sin ningún valor. No visibles desde
    # administración ajena.
    "llave_guardada",
    "llave_borrada",
    # Asistente de protección (F7 G6, D9 A): terminarlo o
    # saltarlo, con los pasos saltados declarados y sin valores.
    "proteccion_revisada",
    # Pasada programada (G1.2): una línea resumen por pasada,
    # firmada por la programación, nunca por la persona.
    "pasada_programada",
})

# Hechos de administración de cuentas (matriz G2-6: crear, rol,
# desactivar/reactivar, cuota, borrar y restablecer contraseña).
# Al borrar una cuenta se borra su registro salvo estos hechos
# que la nombran, firmados por quien administró (G2-16): un
# productor de administración nuevo declara aquí su tipo o su
# hecho no sobrevivirá al borrado de la cuenta que nombra.
TIPOS_HECHO_ADMINISTRACION_CUENTA = frozenset({
    "administracion_cuenta",
    "contrasena_restablecida",
})

# Accesos (matriz G2-5/10): entrar, salir y fallo de acceso.
TIPOS_HECHO_ACCESO = frozenset({
    "acceso_entrada",
    "acceso_salida",
    "acceso_fallo",
})

# Lo que administración ve de las demás cuentas (D6 A, G2-10):
# solo accesos y administración de cuentas. Copia, probar,
# restaurar, cambio de contraseña y la creación propia de otra
# cuenta quedan solo en el registro de su dueña: el registro
# protege al usuario honesto, no lo vigila. Un tipo nuevo no se
# ve desde administración hasta declararlo aquí a propósito.
TIPOS_HECHO_VISIBLES_ADMINISTRACION_AJENA = (
    TIPOS_HECHO_ACCESO | TIPOS_HECHO_ADMINISTRACION_CUENTA)

RESULTADOS_HECHO_REGISTRO = frozenset({"hecho", "fallo"})

ACTOR_CUENTA = "cuenta"
ACTOR_ESTE_EQUIPO = "este_equipo"
ACTOR_ADMINISTRACION_LOCAL = "administracion_local"
ACTOR_SIN_REGISTRAR = "sin_registrar"
# La programación automática firma lo suyo (G1.2): distinguible
# de la persona, de la cuenta y de «este equipo».
ACTOR_PROGRAMACION = "programacion"
TIPOS_ACTOR_REGISTRO = frozenset({
    ACTOR_CUENTA,
    ACTOR_ESTE_EQUIPO,
    ACTOR_ADMINISTRACION_LOCAL,
    ACTOR_SIN_REGISTRAR,
    ACTOR_PROGRAMACION,
})

# Detalle permitido: solo datos del hecho que no son valores de
# filas ni credenciales (formato, panel, archivo ya tapado,
# personales sí/no, cuenta objetivo de administración...).
# Cualquier otra clave se descarta al guardar, no se cuela.
CLAVES_DETALLE_REGISTRO = frozenset({
    "formato",
    "panel",
    "archivo",
    "personales_incluidos",
    "columnas_personales",
    "columnas",
    "estado_marca",
    "episodio_id",
    "regla_id",
    "resumen_id",
    "proyecto_id",
    "objetivo_correo",
    "rol",
    "activa",
    "cuota_mb",
    "motivo",
    "origen",
    "fuente",
    "adoptado_de_f6",
    # Clave del hecho cuando el mismo hecho se escribe en dos
    # sitios (restauración: registro central y base restaurada):
    # la vista fusionada lo cuenta una sola vez (G2-17).
    "hecho_id",
    # Copias e importación .etlmaster (F7 G5-16/19): con qué
    # traía y si la copia fue automática, sin valores.
    "paneles",
    "datos",
    "automatica",
    # Asistente de protección (F7 G6): resultado y pasos
    # saltados, nunca valores de columnas.
    "resultado_asistente",
    "pasos_saltados",
    # Pasada programada (G1.2): estado en llano y qué
    # programación fue por su id, nunca por su nombre libre:
    # el nombre puede llevar un secreto o una IP escritos por
    # la persona y el registro no lo repite (corrección
    # 0.11.237); el nombre y su historial quedan en
    # «6 · Programar», que es donde se sigue la trazabilidad.
    "programacion",
    "programacion_id",
    "estado_pasada",
})

_PATRON_URL = re.compile(r"https?://\S+|www\.\S+", re.IGNORECASE)
# Rutas del equipo (Windows y POSIX) fuera del registro, como en
# la foto de exportación: el registro dice qué pasó, no dónde
# vive el dato en el disco de nadie.
_PATRON_RUTA = re.compile(
    r"(?:[A-Za-z]:\\[^\s\"']+|\\\\[^\s\"']+"
    r"|/(?:home|Users|tmp|var|etc|opt|root|srv|mnt|media)/[^\s\"']*)"
)
_PATRON_CONTROL = re.compile(r"[\x00-\x1f\x7f]")
# Pares secreto=valor / secreto: valor fuera del registro
# (corrección QA G1.2 p4): un secreto escrito en un nombre libre
# («Pasada clave=…») no entra en texto ni detalle, al guardar ni
# al leer un hecho antiguo. La clave se normaliza (sin acentos,
# por tramos de separador, camelCase y sufijo numérico:
# «miClave», «clave2», «user_pass», «sessionid») y tapa su valor
# si contiene una raíz de credencial como tramo o pegada a un
# cualificador («claveacceso», «secretkey», «authkey»,
# «llave_api»): «enclave», «compass», «author» o «secretaria»
# contienen la raíz dentro de otra palabra y son texto normal,
# como la whitelist exacta «clave_principal», «primary_key»,
# «pide_clave» y «foreign_key». En frase suelta («la contraseña
# es …», «contraseña del servidor: …») solo se tapa si el valor
# tiene aspecto de credencial (mezcla de letras y dígitos, solo
# dígitos, símbolo interno o largo), nunca una palabra llana:
# «clave de sol: do mayor», «la clave del éxito: constancia» y
# «secreto de familia: la receta» se quedan. La frase de raíz
# de credencial, en singular y en plural, admite cualquier
# frase cualificadora tras «de»/«del»/«of»/«for»/«para» hasta
# el separador («claves del router: …», «contraseñas del
# servidor central de la oficina: …»), como la de
# «codigo»/«code»: enumerar cualificadores de raíz dejaba
# siempre el siguiente fuera. El marcador se
# reconoce a sí mismo para que limpiar dos veces (guardar y
# leer) no lo degrade. «codigo»/«code» a secas no es raíz
# («codigo=», «code=» son texto normal, y tampoco su plural
# «codigos»/«codes» a secas), pero compuesto con cualquier
# otro tramo o pegado a otra palabra, en singular o en
# plural («codigo_seguridad», «codigos_seguridad»,
# «codigoVerificacion», «codigotemporal», «security_code»,
# «security_codes», «backupcode») tapa su valor: enumerar
# cualificadores de credencial dejaba siempre el siguiente
# fuera. Solo se quedan los códigos de negocio de la
# whitelist exacta: raíz y cualificador de negocio en
# cualquier orden, idioma y número («codigo_postal»,
# «code_postal», «postal_codigo», «codigo_zip»,
# «codigos_postales», «postal_codes», «zip_code»,
# «product_code», «bar_code»...), en cualquier separador o
# camelCase y con sufijo numérico («codigo_barras2»,
# «codigo_postal_2»). La frase «código(s) de X» /
# «X code(s)» / «code(s) X», con las palabras que hagan
# falta tras el cualificador («código de seguridad
# personal del servidor central: …», «code for the main
# office server: …»), tapa solo con valor de aspecto
# credencial, como la frase suelta, y se quedan «código
# postal», «códigos de barras», «código de producto» (y
# «zip/product/bar code(s)») y la palabra llana («código
# de seguridad: constancia»).
_MARCADOR_SECRETO = "[secreto omitido]"
_RAICES_SECRETO = (
    "contrasena", "credencial", "credential", "password",
    "passphrase",
    "passwd", "apikey", "session", "sesion", "secreto",
    "secret", "clave", "llave", "token", "cookie", "auth",
    "pass", "pin", "otp",
)
_CLAVES_NO_SECRETO = frozenset({
    "claveprincipal", "primarykey", "pideclave", "foreignkey",
})
# Segmentos que por sí solos nombran credencial sin raíz de la
# lista («pwd», «oauth», «2fa»); «key» suelto solo como clave
# entera o en par conocido, que «public_key» es texto normal.
_SEGMENTOS_SECRETO_EXACTOS = frozenset({
    "pwd", "sig", "signature", "bearer", "oauth",
    "authorization", "autorizacion", "authentication",
    "autenticacion", "2fa", "mfa", "totp",
})
_PARES_SECRETO = frozenset({
    ("api", "key"), ("private", "key"), ("access", "key"),
    ("master", "key"), ("encryption", "key"),
    ("signing", "key"), ("ssh", "key"),
})
# Códigos de negocio que se quedan, en forma unida sin
# «de»/«del»/«of» («codigo_de_barras» y «codigoBarras» unen
# igual) y sin sufijo numérico («codigo_barras2»): raíz y
# cualificador de negocio en cualquier orden, idioma y
# número («code_postal», «postal_codigo», «codigo_zip»,
# «codigos_postales», «postal_codes»); cualquier otro
# compuesto con «codigo»/«code» tapa su valor, sea cual sea
# el otro tramo.
_RAICES_CODIGO = ("codigo", "codigos", "code", "codes")
_CUALIFICADORES_NEGOCIO = (
    "postal", "postales", "producto", "productos", "product",
    "products", "barras", "barra", "bar", "bars", "cliente",
    "clientes", "client", "clients", "pais", "paises",
    "country", "countries", "zip", "zips",
)
_CODIGOS_NO_SECRETO = frozenset(
    raiz + cualificador
    for raiz in _RAICES_CODIGO
    for cualificador in _CUALIFICADORES_NEGOCIO
) | frozenset(
    cualificador + raiz
    for raiz in _RAICES_CODIGO
    for cualificador in _CUALIFICADORES_NEGOCIO
)
# Cualificador pegado tras la raíz («claveacceso»,
# «sessionkey», «credenciales»); sin esto «secretaria»,
# «author», «pintura» o «llavero» taparían texto normal.
_CUALIFICADORES_TRAS_RAIZ = (
    "id", "key", "code", "codigo", "word", "phrase", "wd",
    "hash", "api", "acceso", "access", "personal", "privada",
    "privado", "private", "publica", "publico", "wifi", "red",
    "servidor", "server", "cuenta", "usuario", "user", "app",
    "aplicacion", "token", "secret", "secreto", "clave",
    "llave", "auth", "session", "sesion", "cookie", "pin",
    "otp", "credencial", "es", "s", "maestra", "maestro",
    "master", "principal", "seguridad", "segura", "seguro",
    "temporal", "actual", "nueva", "nuevo", "antigua",
    "antiguo", "correo", "email", "banco", "casa", "puerta",
    "trabajo", "oficina", "sistema", "programa", "equipo",
    "ordenador", "movil", "telefono", "datos", "database",
    "db", "valor", "value", "de", "del", "para",
)
# Prefijo pegado antes de la raíz («miclave», «userpass»);
# un prefijo largo cualquiera también vale («superclave»),
# pero «enclave» y «compass» se quedan: prefijo corto ajeno.
_PREFIJOS_ANTES_RAIZ = frozenset({
    "mi", "tu", "su", "my", "your", "el", "la", "un", "una",
    "db", "api", "x", "usuario", "user", "cliente", "client",
    "acceso", "access", "refresh", "auth", "oauth",
    "servidor", "server", "cuenta", "app", "aplicacion",
    "sistema", "programa", "equipo", "correo", "email",
    "banco", "casa", "trabajo", "oficina", "seguridad",
    "temporal", "actual", "nueva", "nuevo",
})
_VALOR_SECRETO = (
    r"(?:\[secreto omitido\]|\"[^\"]*\"|'[^']*'|«[^»]*»"
    r"|[^\s;,\"'«»\)\]\}<>]+)"
)
# Frase de código con cualquier cualificador, en singular
# o en plural («código de seguridad», «códigos de acceso»,
# «código verificación temporal», «security codes»,
# «codes of security», «code for the main office
# server»): enumerar cualificadores dejaba siempre el
# siguiente fuera. Se quedan los códigos de negocio
# («código postal», «códigos de barras», «código de
# producto», «código de cliente», «código de país»,
# «code postal», «zip/product/bar/postal/client/country
# code(s)») y «código»/«code» a secas («el código es …»,
# «the code is …»); el cualificador es palabra de letras,
# nunca el propio valor («código ABC123» no se come el
# valor como cualificador). Tras el cualificador caben
# las palabras que hagan falta antes del separador o del
# valor («código de seguridad personal del servidor
# central: …»): poner un tope dejaba fuera la siguiente
# frase larga, y la palabra llana se sigue quedando
# porque la frase solo tapa con aspecto de credencial.
_PALABRA_FRASE = (
    r"[A-Za-zÁÉÍÓÚÜÑáéíóúüñ]+"
    r"(?:-[A-Za-zÁÉÍÓÚÜÑáéíóúüñ]+)*")
_CUALIFICADOR_NEGOCIO_FRASE = (
    r"(?:postal|postales|producto|productos|product|products"
    r"|barras|barra|bar|bars|cliente|clientes|client|clients"
    r"|pa[ií]s|pa[ií]ses|country|countries|zip|zips)")
_TRAS_FRASE_CODIGO = (
    r"(?:\s+(?!(?:es|is)\b)" + _PALABRA_FRASE + r")*")
_FRASE_CODIGO = (
    r"(?:c[óo]digos?(?:\s+(?:de|del|para))?\s+"
    r"(?:(?:el|la|los|las|un|una|unos|unas)\s+)?"
    r"(?!(?:" + _CUALIFICADOR_NEGOCIO_FRASE
    + r"|es|is|de|del|para|el|la|los|las|un|una|unos|unas)\b)"
    + _PALABRA_FRASE + _TRAS_FRASE_CODIGO
    + r"|(?:" + _PALABRA_FRASE + r"\s+)?"
    r"(?!(?:" + _CUALIFICADOR_NEGOCIO_FRASE
    + r"|the|a|an)\s+codes?\d*\b)"
    + _PALABRA_FRASE + r"\s+codes?" + _TRAS_FRASE_CODIGO
    + r"|(?<!zip )(?<!zips )(?<!product )(?<!products )"
    r"(?<!bar )(?<!bars )(?<!postal )(?<!postales )"
    r"(?<!client )(?<!clients )(?<!country )"
    r"(?<!countries )(?<!producto )(?<!productos )"
    r"(?<!barras )(?<!barra )(?<!cliente )(?<!clientes )"
    r"(?<!pais )(?<!país )(?<!paises )(?<!países )"
    r"codes?(?:\s+(?:of|for))?\s+(?:(?:the|a|an)\s+)?"
    r"(?!(?:" + _CUALIFICADOR_NEGOCIO_FRASE
    + r"|es|is|of|for|the|a|an)\b)"
    + _PALABRA_FRASE + _TRAS_FRASE_CODIGO + r")\d*"
)
# Raíz de credencial en frase o suelta, en singular y en
# plural («claves», «contraseñas», «credenciales»,
# «sesiones», «passwords», «tokens», «api keys»): enumerar
# solo el singular dejaba el plural en frase y suelto
# filtrando entero («claves de acceso: …», «contraseñas son
# …») aunque el par con separador sí tapara. Una sola
# definición para la frase larga y el suelto, para que no
# vuelvan a divergir; la palabra llana se sigue quedando
# porque ambas solo tapan con aspecto de credencial.
_RAIZ_SECRETO_FRASE = (
    r"contraseñas?|contrasenas?|credencial(?:es)?|credentials?"
    r"|passphrases?|passwords?|passwds?|pass(?:es)?|pwds?"
    r"|sesi(?:ón|on|ones)|sessions?|secretos?|secrets?"
    r"|claves?|llaves?|token(?:es|s)?|cookies?|oauths?|auths?"
    r"|api[ _\-]?keys?|pin(?:es|s)?|otps?|totps?|2fas?|mfas?"
    r"|signatures?|autorizaci(?:ón|on|ones)|authorizations?"
    r"|autenticaci(?:ón|on|ones)|authentications?"
)
# El valor suelto o tras «es»/«son» no puede ser otra raíz
# a secas («clave token …», «claves son token …»): taparla
# como valor llano la consumiría y el secreto de detrás
# quedaría huérfano; sin casar aquí, la raíz siguiente
# tapa lo suyo. Con separador sí («clave: token» es el
# valor, como en el par).
_VALOR_NO_RAIZ = (
    r"(?!(?i:" + _RAIZ_SECRETO_FRASE
    + r"|c[óo]digos?|codes?)(?:\s|$|[.,;:!?\)\]\}]))")
# Clave de varias palabras: raíz de credencial, en singular
# o en plural, con cualquier frase cualificadora tras
# «de»/«del»/«of»/«for»/«para», como la frase de
# «codigo»/«code» («claves del router: …», «contraseñas del
# portal: …», «passwords of the main office router: …»,
# «claves de acceso al portal principal: …», «contraseñas
# del servidor central de la oficina: …», «claves de
# Carmen: …»); enumerar cualificadores dejaba siempre el
# siguiente fuera y poner un tope tras el cualificador
# dejaba fuera la siguiente frase larga. Sin esto la
# limpieza de una palabra vería solo «router:» o «portal=»
# y el valor pasaría. Tras la frase cualificadora caben las
# palabras que hagan falta hasta el separador, el verbo o
# el valor, salvo el propio verbo («claves del router son
# …»); el cualificador es palabra de letras (con su sufijo
# numérico, «router2», «planta-2», «oficina 2»), nunca el
# propio valor («claves de ABC123xyz» tapa ese valor por el
# nexo «de», sin comérselo como cualificador). El
# cualificador pelado sin «de» sigue enumerado («claves
# privadas: …», «password server: …») o con nombre propio
# en mayúscula de verdad (sin IGNORECASE), también con las
# palabras que hagan falta detrás («claves privadas del
# servidor central: …»): pelado y libre se comería texto
# normal como «clave principal: cliente_id». Y solo tapa
# con valor de aspecto credencial (ver
# _parece_credencial): la frase con palabra llana («claves
# del router: constancia», «claves de sol: do mayor»,
# «secreto de familia: la receta») se queda. El separador
# admite la comilla de cierre de una clave JSON con frase,
# el verbo en singular y en plural («las claves son …»,
# «passwords are …») y ningún separador («claves del
# router …»), como el suelto de una palabra.
_CUALIFICADOR_SECRETO_FRASE = (
    r"accesos?|access|apis?|privadas?|private"
    r"|personal(?:es)?|maestras?|master|servidor(?:es)?"
    r"|servers?|cuentas?|accounts?|red(?:es)?|networks?"
    r"|wifis?|usuarios?|users?|aplicaci(?:ón|on|ones)"
    r"|applications?|apps?|bases?\s+de\s+datos|databases?"
    r"|casas?|home|puertas?|doors?|bancos?|banks?"
    r"|correos?|emails?|trabajos?|work|oficinas?|offices?"
    r"|sistemas?|systems?|programas?|programs?"
    r"|equipos?|ordenador(?:es)?|computers?"
    r"|m[óo]vil(?:es)?|mobile|tel[ée]fonos?|phones?")
_PALABRA_CUALIFICADORA = (
    _PALABRA_FRASE + r"(?:_" + _PALABRA_FRASE + r")*"
    r"(?:\d+(?![A-Za-zÁÉÍÓÚÜÑáéíóúüñ])"
    r"|-\d+(?![A-Za-zÁÉÍÓÚÜÑáéíóúüñ]))?")
_TOKEN_CUALIFICADOR = (
    r"(?:(?i:" + _PALABRA_CUALIFICADORA + r")"
    r"|\d+(?i:" + _PALABRA_FRASE + r")\d*|\d+)")
_TRAS_FRASE_RAIZ = (
    r"(?:\s+(?!(?:es|son|is|are)\b)" + _TOKEN_CUALIFICADOR
    + r")*")
_FRASE_RAIZ_SECRETO = (
    r"(?:(?i:" + _RAIZ_SECRETO_FRASE + r")"
    r"\s+(?i:de|del|of|for|para)\s+"
    r"(?!(?:es|son|is|are)\b)" + _TOKEN_CUALIFICADOR
    + _TRAS_FRASE_RAIZ + r")")
_PATRON_PAR_SECRETO_LARGO = re.compile(
    r"\b(?P<clave>(?i:" + _FRASE_CODIGO + r")"
    r"|" + _FRASE_RAIZ_SECRETO
    + r"|(?i:" + _RAIZ_SECRETO_FRASE + r")"
    r"(?:\s+(?:(?i:" + _CUALIFICADOR_SECRETO_FRASE
    + r"|de\s+accesos?)"
    r"|(?-i:[A-ZÁÉÍÓÚÜÑ][\wÁÉÍÓÚÜÑáéíóúüñ-]*))"
    + _TRAS_FRASE_RAIZ + r")?)"
    r"(?P<sep>\s*[\"'»]?\s*[:=]\s*"
    r"|\s+(?i:es|son|is|are)\s+" + _VALOR_NO_RAIZ
    + r"|\s+(?i:de|del|of|for|para)\s+" + _VALOR_NO_RAIZ
    + r"|\s+" + _VALOR_NO_RAIZ + r")"
    r"(?P<valor>" + _VALOR_SECRETO + r")"
)
_PATRON_PAR_SECRETO = re.compile(
    r"(?P<apertura>[\"'«]?)(?P<clave>[A-Za-zÁÉÍÓÚÜÑáéíóúüñ0-9_]"
    r"[A-Za-z0-9ÁÉÍÓÚÜÑáéíóúüñ_.\-/]*)"
    r"(?P<cierre>[\"'»]?)\s*(?P<sep>[:=])\s*"
    r"(?P<valor>" + _VALOR_SECRETO + r")"
)
# Esquema de autorización suelto («Bearer …»); va antes que el
# par para que «Authorization: Bearer …» no deje el valor tras
# tapar solo la palabra Bearer. «Basic» solo con valor de
# aspecto credencial, que es palabra normal en inglés.
_PATRON_ESQUEMA_SECRETO = re.compile(
    r"\b(?P<esquema>Bearer|Basic)\s+(?P<valor>" + _VALOR_SECRETO + r")",
    re.IGNORECASE,
)
# Sin separador («la contraseña es verano123», «token abc123»,
# «la llave es abc123», «código de seguridad abc123»,
# «security_code abc123») solo se tapa si el valor parece
# credencial; «el token es válido», «la clave es la
# constancia» y «código de seguridad caducado» se quedan.
# La clave compuesta con separador o pegada («codigo_
# seguridad», «miCodigoSeguridad», «backupcode») casa aquí
# y el manejador la juzga con la misma whitelist del par,
# sin comerse «codigo_postal 41001» ni «zip_code 41001»
# (la whitelist ni casa, para no consumir el valor
# siguiente si fuera otra raíz suelta).
_PATRON_SECRETO_SUELTO = re.compile(
    r"\b(?P<clave>" + _FRASE_CODIGO
    + r"|(?!(?:c[óo]digos?|codes?)[_\-./]"
    r"(?:(?:de|del|of)[_\-./])?"
    + _CUALIFICADOR_NEGOCIO_FRASE
    + r"(?:[_\-./]?\d+)?\b)"
    r"(?!" + _CUALIFICADOR_NEGOCIO_FRASE
    + r"[_\-./](?:(?:de|del|of)[_\-./])?"
    r"(?:c[óo]digos?|codes?)(?:[_\-./]?\d+)?\b)"
    r"(?:[\wÁÉÍÓÚÜÑáéíóúüñ]*[_\-./])?(?:c[óo]digos?|codes?)"
    r"(?:[_\-./][\wÁÉÍÓÚÜÑáéíóúüñ]+)+"
    r"|(?:[\wÁÉÍÓÚÜÑáéíóúüñ]+[_\-./])+(?:c[óo]digos?|codes?)\b"
    r"|(?!(?:(?:c[óo]digos?|codes?)"
    + _CUALIFICADOR_NEGOCIO_FRASE
    + r"|" + _CUALIFICADOR_NEGOCIO_FRASE
    + r"(?:c[óo]digos?|codes?)"
    r"|c[óo]digos|codes)(?:[_\-./]?\d+)?\b)"
    r"(?:[A-Za-zÁÉÍÓÚÜÑáéíóúüñ]+(?:c[óo]digo|code)"
    r"[A-Za-zÁÉÍÓÚÜÑáéíóúüñ]*"
    r"|[A-Za-zÁÉÍÓÚÜÑáéíóúüñ]*(?:c[óo]digo|code)"
    r"[A-Za-zÁÉÍÓÚÜÑáéíóúüñ]+)\d*"
    r"|" + _RAIZ_SECRETO_FRASE + r")"
    r"(?P<nexo>\s+(?:es|son|is|are)\s+" + _VALOR_NO_RAIZ
    + r"|\s+" + _VALOR_NO_RAIZ + r")"
    r"(?P<valor>" + _VALOR_SECRETO + r")",
    re.IGNORECASE,
)


def _segmentos_clave(clave: str) -> list[str]:
    """Tramos normalizados de una clave: separador, camel, dígito."""
    separada = re.sub(
        r"(?<=[a-záéíóúüñ0-9])(?=[A-ZÁÉÍÓÚÜÑ])", "_", clave)
    separada = re.sub(
        r"(?<=[A-ZÁÉÍÓÚÜÑ])(?=[A-ZÁÉÍÓÚÜÑ][a-záéíóúüñ])",
        "_", separada)
    # Sufijo numérico fuera del tramo («clave2», «token2»);
    # el dígito inicial se queda («2fa» es un tramo).
    separada = re.sub(r"(?<=[A-Za-zÁÉÍÓÚÜÑáéíóúüñ])(?=\d)", "_", separada)
    normalizada = unicodedata.normalize("NFKD", separada.casefold())
    normalizada = "".join(
        c for c in normalizada if not unicodedata.combining(c))
    return [t for t in re.split(r"[^a-z0-9]+", normalizada) if t]


def _segmento_es_secreto(segmento: str) -> bool:
    """Raíz de credencial en un tramo, sin comerse otra palabra."""
    if segmento in _SEGMENTOS_SECRETO_EXACTOS:
        return True
    for raiz in _RAICES_SECRETO:
        desde = 0
        while (pos := segmento.find(raiz, desde)) != -1:
            prefijo = segmento[:pos]
            sufijo = segmento[pos + len(raiz):]
            tras = any(
                sufijo.startswith(cualificador)
                for cualificador in _CUALIFICADORES_TRAS_RAIZ)
            antes = (
                prefijo in _PREFIJOS_ANTES_RAIZ
                or len(prefijo) >= 4)
            if (not prefijo and (not sufijo or tras)
                    or not sufijo and antes
                    or antes and tras):
                return True
            desde = pos + 1
    return False


def _sin_de(segmentos: list[str]) -> list[str]:
    """Tramos sin «de»/«del»/«of» («codigo_de_barras»)."""
    return [t for t in segmentos if t not in ("de", "del", "of")]


def _clave_es_codigo_compuesto(segmentos: list[str]) -> bool:
    """«codigo»/«code» compuesto con otro tramo o pegado.

    Cualquier otro tramo vale («codigo_seguridad»,
    «security_code», «mi_codigo», «codigo_de_verificacion»),
    también en plural («codigos_seguridad»,
    «security_codes», «codes_seguridad») y pegado a otra
    palabra («codigotemporal», «backupcode»,
    «miCodigoSeguridad» por camelCase); «codigo»/«code» a
    secas, con solo sufijo numérico («codigo2») o en plural
    a secas («codigos», «codes») no casa. La whitelist de
    negocio se juzga antes, en ``_clave_es_secreto``.
    """
    sin_de = _sin_de(segmentos)
    con_letras = [t for t in sin_de if any(c.isalpha() for c in t)]
    for tramo in sin_de:
        for raiz in ("codigo", "code"):
            if raiz not in tramo:
                continue
            resto = tramo.replace(raiz, "", 1)
            if resto and resto not in ("s", "es"):
                return True
            if len(con_letras) >= 2:
                # Singular o plural («codigos», «codes») con
                # otro tramo al lado: compuesto igual.
                return True
    return False


def _clave_contiene_codigo(clave: str) -> bool:
    """Si la clave o frase lleva «codigo»/«code» en algún tramo."""
    return any(
        "codigo" in tramo or "code" in tramo
        for tramo in _segmentos_clave(clave))


def _clave_es_secreto(clave: str) -> bool:
    """Si una clave de par guarda una credencial, no texto normal."""
    segmentos = _segmentos_clave(clave.strip("._-/"))
    if not segmentos:
        return False
    # Sufijo numérico fuera de la whitelist («codigo_barras2»,
    # «codigo_postal_2», «clave_principal2» se quedan).
    sin_numeros = [t for t in segmentos if not t.isdigit()]
    if "".join(sin_numeros) in _CLAVES_NO_SECRETO:
        return False
    if "".join(_sin_de(sin_numeros)) in _CODIGOS_NO_SECRETO:
        return False
    if segmentos == ["key"]:
        return True
    if any(par in _PARES_SECRETO
           for par in zip(segmentos, segmentos[1:], strict=False)):
        return True
    if _clave_es_codigo_compuesto(segmentos):
        return True
    return any(_segmento_es_secreto(t) for t in segmentos)


def _valor_con_puntuacion(valor: str) -> str:
    """Puntuación final de frase que el valor se llevó y se devuelve."""
    if valor[:1] in "\"'«[":
        return ""
    recortado = valor.rstrip(".!?")
    return valor[len(recortado):]


def _parece_credencial(
        valor: str, largo_minimo: int = 12,
        simbolos: bool = True) -> bool:
    """Valor con aspecto de credencial, no una palabra llana.

    Mezcla de letras y dígitos, solo dígitos (un PIN suelto),
    largo, con símbolo interno o con mayúscula interna
    («VeranoAzul»); «constancia», «receta» o «do» no.
    """
    limpio = valor.strip("\"'«»").rstrip(".!?")
    if limpio == _MARCADOR_SECRETO:
        return True
    letras = any(c.isalpha() for c in limpio)
    digitos = any(c.isdigit() for c in limpio)
    if letras and digitos:
        return True
    if digitos and limpio.isdigit() and len(limpio) >= 4:
        return True
    if letras and len(limpio) >= largo_minimo:
        return True
    if (simbolos and letras and len(limpio) >= 8
            and any(c in "_-./+@#$%*=" for c in limpio)):
        return True
    return (
        letras and len(limpio) >= 8
        and any(c.isupper() for c in limpio[1:])
        and any(c.islower() for c in limpio))


def _tapar_par_secreto_largo(coincidencia: re.Match) -> str:
    if (_clave_contiene_codigo(coincidencia["clave"])
            and not _clave_es_secreto(coincidencia["clave"])):
        # Código de negocio en frase («código de cliente: …»)
        # o «codigo» a secas: texto normal, como en el par.
        return coincidencia[0]
    valor = coincidencia["valor"]
    if valor.casefold() in ("bearer", "basic"):
        # El esquema ya tapó su valor detrás: «Authorization:
        # Bearer [secreto omitido]» se queda legible, sin doble
        # marcador.
        return coincidencia[0]
    if valor == _MARCADOR_SECRETO or not _parece_credencial(valor):
        # Frase suelta con palabra llana: texto normal.
        return coincidencia[0]
    sep = coincidencia["sep"]
    if ":" in sep or "=" in sep:
        cierre = next(
            (c for c in sep if c in "\"'»"), "")
        sep = cierre + (":" if ":" in sep else "=")
    return (
        f"{coincidencia['clave']}{sep}"
        f"{_MARCADOR_SECRETO}{_valor_con_puntuacion(valor)}")


def _tapar_par_secreto(coincidencia: re.Match) -> str:
    if not _clave_es_secreto(coincidencia["clave"]):
        return coincidencia[0]
    if coincidencia["valor"].casefold() in ("bearer", "basic"):
        return coincidencia[0]
    return (
        f"{coincidencia['apertura']}{coincidencia['clave']}"
        f"{coincidencia['cierre']}{coincidencia['sep']}"
        f"{_MARCADOR_SECRETO}"
        f"{_valor_con_puntuacion(coincidencia['valor'])}")


def _tapar_esquema_secreto(coincidencia: re.Match) -> str:
    valor = coincidencia["valor"]
    if (coincidencia["esquema"].casefold() == "basic"
            and valor != _MARCADOR_SECRETO
            and not _parece_credencial(
                valor, largo_minimo=16, simbolos=False)):
        return coincidencia[0]
    return (
        f"{coincidencia['esquema']} {_MARCADOR_SECRETO}"
        f"{_valor_con_puntuacion(valor)}")


def _tapar_secreto_suelto(coincidencia: re.Match) -> str:
    if (_clave_contiene_codigo(coincidencia["clave"])
            and not _clave_es_secreto(coincidencia["clave"])):
        return coincidencia[0]
    valor = coincidencia["valor"]
    if "[secreto" in valor or (
            _clave_contiene_codigo(coincidencia["clave"])
            and ":" in valor):
        # «código de seguridad social: …» y «otp code: …» ya
        # los juzgó la frase larga con su separador: aquí
        # «social:» no es el valor suelto ni se degrada el
        # marcador ya puesto.
        return coincidencia[0]
    if valor == _MARCADOR_SECRETO:
        return coincidencia[0]
    es_pin = (
        coincidencia["clave"].casefold() in ("pin", "pins", "pines")
        and valor.strip("\"'«»").isdigit()
        and len(valor.strip("\"'«»")) >= 3)
    if not es_pin and not _parece_credencial(valor):
        return coincidencia[0]
    return (
        f"{coincidencia['clave']}{coincidencia['nexo']}"
        f"{_MARCADOR_SECRETO}{_valor_con_puntuacion(valor)}")


def _tapar_secretos(texto: str) -> str:
    """Texto sin valores de credencial en pares ni esquemas."""
    limpio = _PATRON_ESQUEMA_SECRETO.sub(_tapar_esquema_secreto, texto)
    limpio = _PATRON_PAR_SECRETO_LARGO.sub(
        _tapar_par_secreto_largo, limpio)
    limpio = _PATRON_PAR_SECRETO.sub(_tapar_par_secreto, limpio)
    return _PATRON_SECRETO_SUELTO.sub(_tapar_secreto_suelto, limpio)


# Direcciones de red fuera del registro (corrección QA G1.2 p4):
# una IP escrita en un nombre («Pasada 192.168.1.50 …») no entra
# en texto ni detalle. IPv4 con octetos válidos y puerto opcional
# (una versión «0.11.229» no es IP y se queda), también con ceros
# a la izquierda («192.168.001.050», corrección 0.11.237), IPv6
# entre corchetes o con «::» o con grupos hexadecimales, y la
# IPv6 con IPv4 incrustada («::ffff:192.168.1.50») entera, sin
# dejar el resto «.168.1.50», sin comerse una hora «07:30:00»
# escrita en un texto llano.
_OCTETO = r"(?:25[0-5]|2[0-4]\d|1\d\d|0\d\d|[1-9]?\d)"
_IPV4 = _OCTETO + r"(?:\." + _OCTETO + r"){3}"
_PATRON_IP = re.compile(
    r"\[(?=[0-9A-Fa-f:.]*[:.])[0-9A-Fa-f:.]+\](?::\d{1,5})?"
    # IPv6 con IPv4 incrustada, antes que la IPv4 suelta: si no,
    # se tapaba solo el primer trozo y quedaba «.168.1.50».
    r"|(?<![\w:])(?:[0-9A-Fa-f]{1,4}:){1,7}" + _IPV4
    + r"(?::\d{1,5})?(?![\d.])"
    r"|(?<![\w:])::(?:[0-9A-Fa-f]{1,4}:)*" + _IPV4
    + r"(?::\d{1,5})?(?![\d.])"
    r"|(?<![\d.])" + _IPV4
    + r"(?::\d{1,5})?(?![\d.])"
    r"|(?<![\w:])(?:[0-9A-Fa-f]{1,4}:){1,7}:[0-9A-Fa-f]{1,4}"
    r"(?![\w:])"
    r"|(?<![\w:])::(?:[0-9A-Fa-f]{1,4}:)*[0-9A-Fa-f]{1,4}"
    r"(?![\w:])"
    r"|(?<![\w:])(?:[0-9A-Fa-f]{1,4}:){5,7}[0-9A-Fa-f]{1,4}"
    r"(?![\w:])"
)


@dataclass(frozen=True)
class ActorRegistro:
    """Quién hizo un hecho, en llano y sin inventar personas.

    En servidor firma la cuenta de la sesión (correo y rol); en
    local, «este equipo»; la CLI de administración, «administración
    local»; un hecho antiguo sin firma se enseña «sin registrar
    quién», nunca con una firma inventada a posteriori.
    """

    tipo: str
    cuenta_id: str | None = None
    correo: str | None = None
    rol: str | None = None

    @property
    def quien(self) -> str:
        """Texto enseñable de quién firmó el hecho."""
        if self.tipo == ACTOR_CUENTA:
            return self.correo or "la cuenta dueña de este proyecto"
        if self.tipo == ACTOR_ADMINISTRACION_LOCAL:
            return "administración local"
        if self.tipo == ACTOR_SIN_REGISTRAR:
            return "sin registrar quién"
        if self.tipo == ACTOR_PROGRAMACION:
            return "la programación automática"
        return "este equipo"


ACTOR_ESTE_EQUIPO_OBJ = ActorRegistro(tipo=ACTOR_ESTE_EQUIPO)
ACTOR_ADMINISTRACION_LOCAL_OBJ = ActorRegistro(
    tipo=ACTOR_ADMINISTRACION_LOCAL)
ACTOR_SIN_REGISTRAR_OBJ = ActorRegistro(tipo=ACTOR_SIN_REGISTRAR)
ACTOR_PROGRAMACION_OBJ = ActorRegistro(tipo=ACTOR_PROGRAMACION)


def actor_cuenta(
    cuenta_id: str | None, correo: str | None, rol: str | None = None,
) -> ActorRegistro:
    """Actor de una cuenta del modo servidor."""
    return ActorRegistro(
        tipo=ACTOR_CUENTA, cuenta_id=cuenta_id, correo=correo, rol=rol)


def actor_de_campos(
    tipo: Any, cuenta_id: Any = None, correo: Any = None,
    rol: Any = None,
) -> ActorRegistro:
    """Actor desde campos guardados; lo no entendido no se inventa.

    Una fila antigua sin actor (antes de F7) o con un actor que
    no se entiende se enseña «sin registrar quién» (G2-11).
    """
    if tipo not in TIPOS_ACTOR_REGISTRO or tipo == ACTOR_SIN_REGISTRAR:
        return ACTOR_SIN_REGISTRAR_OBJ
    return ActorRegistro(
        tipo=tipo,
        cuenta_id=cuenta_id if isinstance(cuenta_id, str) else None,
        correo=correo if isinstance(correo, str) and correo else None,
        rol=rol if isinstance(rol, str) and rol else None,
    )


# Actor de la petición en curso. La API lo fija por petición
# desde la sesión y lo retira al terminar: dos sesiones a la vez
# firman cada una lo suyo, sin contexto compartido entre
# peticiones (riesgo declarado en el mapa G2).
_actor_contexto: contextvars.ContextVar[ActorRegistro | None] = (
    contextvars.ContextVar("etlmaster_actor_registro", default=None))


@contextmanager
def con_actor_registro(
    actor: ActorRegistro | None,
) -> Iterator[None]:
    """Fija el actor de los hechos registrados dentro del bloque."""
    marca = _actor_contexto.set(actor)
    try:
        yield
    finally:
        _actor_contexto.reset(marca)


def fijar_actor_registro(actor: ActorRegistro | None) -> Any:
    """Fija el actor y devuelve la marca para retirarlo después."""
    return _actor_contexto.set(actor)


def retirar_actor_registro(marca: Any) -> None:
    """Retira el actor fijado con ``fijar_actor_registro``."""
    _actor_contexto.reset(marca)


def actor_registro_actual() -> ActorRegistro | None:
    """Actor de la petición en curso, o ``None`` fuera de petición."""
    return _actor_contexto.get()


def limpiar_texto_registro(texto: Any, maximo: int = 1000) -> str:
    """Texto llano del hecho, sin secretos, enlaces, rutas ni IP.

    Los textos se componen desde plantillas con nombres ya
    tapados por la red F5; esta limpieza es la segunda red para
    que ningún secreto en par, enlace, ruta del equipo ni
    dirección de red entre en el registro, venga en el texto o
    en el detalle. Se aplica al guardar y al leer
    (``payload_hecho_registro``), así un hecho antiguo con un
    secreto escrito tampoco se enseña.
    """
    limpio = _PATRON_CONTROL.sub(" ", str(texto or ""))
    limpio = _tapar_secretos(limpio)
    limpio = _PATRON_URL.sub("[enlace omitido]", limpio)
    limpio = _PATRON_RUTA.sub("[ruta del equipo omitida]", limpio)
    limpio = _PATRON_IP.sub("[dirección de red omitida]", limpio)
    limpio = " ".join(limpio.split())
    return limpio[:maximo]


# Cómo nombra el registro a la programación de una pasada
# (corrección 0.11.237): genérico, sin repetir su nombre libre.
# Enumerar formas de secreto en el nombre dejaba siempre la
# siguiente fuera (paréntesis, barra, coma, flecha, «nº», una IP
# de cualificador, «son las siguientes»…); no repetir el nombre
# cierra la fuga entera. La trazabilidad no se pierde: el hecho
# lleva proyecto, fecha, estado y ``programacion_id``, y el
# nombre con su historial por pasos queda en «6 · Programar».
TEXTO_PROGRAMACION_REGISTRO = (
    "una programación de este proyecto "
    "(el nombre y su historial quedan en «6 · Programar»)")


def limpiar_texto_pasada_registro(texto: Any, maximo: int = 1000) -> str:
    """Línea de registro de una pasada, sin el nombre libre.

    Las líneas nuevas ya nacen genéricas; una antigua que
    repetía el nombre entre «» («Pasada programada «…»
    terminada bien: …») se enseña y se guarda sin ese trozo,
    conservando el resultado y la declaración de foto/avisos
    que sigue al nombre. Si el trozo no se reconoce, la línea
    entera se sustituye por la genérica: antes perder el
    resumen que enseñar un secreto o una IP del nombre.
    """
    crudo = _PATRON_CONTROL.sub(" ", str(texto or ""))
    if crudo.startswith("Pasada programada «"):
        sin_nombre = re.sub(
            r"^Pasada programada\s+«.*»"
            r"(?=\s+(?:terminada|omitida|interrumpida|no se ha)\b)",
            "Pasada programada", crudo, count=1)
        if sin_nombre == crudo:
            return (
                "Pasada programada: el nombre y el detalle de "
                "esta vez quedan en el historial de "
                "«6 · Programar».")
        crudo = sin_nombre
    return limpiar_texto_registro(crudo, maximo)


def limpiar_detalle_registro(detalle: Any) -> dict:
    """Detalle del hecho con solo claves permitidas y valores llanos.

    Sin valores de filas, sin credenciales y sin IP: lo que no
    está en la lista cerrada de claves no se guarda.
    """
    if not isinstance(detalle, dict):
        return {}
    limpio: dict[str, Any] = {}
    for clave, valor in detalle.items():
        if clave not in CLAVES_DETALLE_REGISTRO:
            continue
        if clave == "programacion":
            # Nunca el nombre libre (corrección 0.11.237): ni al
            # guardar ni al leer un hecho antiguo.
            limpio[clave] = TEXTO_PROGRAMACION_REGISTRO
            continue
        if clave == "programacion_id":
            # Solo el id hexadecimal de la programación; otra
            # cosa escrita ahí no entra.
            if isinstance(valor, str) and re.fullmatch(
                    r"[0-9a-f]{32}", valor):
                limpio[clave] = valor
            continue
        if (isinstance(valor, bool) or valor is None
                or isinstance(valor, int)):
            limpio[clave] = valor
        elif isinstance(valor, str):
            limpio[clave] = limpiar_texto_registro(valor, 320)
        elif isinstance(valor, (list, tuple)):
            limpio[clave] = [
                limpiar_texto_registro(item, 200)
                for item in valor[:50]
                if isinstance(item, str)
            ]
    return limpio


def _sumar_meses(fecha: datetime, meses: int) -> datetime:
    """Fecha desplazada meses de calendario, día acotado al mes destino."""
    total = (fecha.year * 12 + fecha.month - 1) + meses
    ano, mes = divmod(total, 12)
    mes += 1
    ultimo_dia = 31 if mes == 12 else (
        datetime(ano, mes + 1, 1, tzinfo=UTC) - timedelta(days=1)).day
    return fecha.replace(
        year=ano, month=mes, day=min(fecha.day, ultimo_dia))


def corte_retencion_registro(ahora: datetime) -> datetime:
    """Desde cuándo se conserva el registro (D6 A: 12 meses)."""
    if ahora.tzinfo is None:
        ahora = ahora.replace(tzinfo=UTC)
    return _sumar_meses(
        ahora.astimezone(UTC), -RETENCION_MESES_REGISTRO)


def detalle_registro_de_json(crudo: Any) -> tuple[dict, bool]:
    """Detalle guardado y si está corrupto (G2-15).

    Solo un JSON objeto es detalle válido: roto, lista, escalar
    o vacío se declara corrupto en vez de pasar en silencio como
    ``{}``; el hecho se enseña entonces como aviso en su hueco
    y su texto crudo no se enseña. Pieza única para la base de
    la cuenta (o local) y el registro central.
    """
    try:
        detalle = json.loads(crudo)
    except (ValueError, TypeError):
        return {}, True
    if not isinstance(detalle, dict):
        return {}, True
    return detalle, False


def hecho_es_entendido(hecho: dict) -> bool:
    """Si un hecho guardado se puede enseñar tal cual (G2-15)."""
    return (
        hecho.get("tipo") in TIPOS_HECHO_REGISTRO
        and hecho.get("resultado", "hecho")
        in RESULTADOS_HECHO_REGISTRO
        and isinstance(hecho.get("fecha"), datetime)
        and isinstance(hecho.get("texto"), str)
        and bool(hecho.get("texto"))
        and not hecho.get("detalle_corrupto")
        and isinstance(hecho.get("detalle", {}), dict)
    )


def payload_hecho_registro(hecho: dict) -> dict:
    """Hecho listo para la API: quién, cuándo (Madrid), qué y dónde.

    La fecha se guarda en UTC y se enseña en Europe/Madrid
    (fecha de negocio), con la UTC también declarada. Un hecho
    corrupto o de tipo no entendido se enseña como aviso en su
    hueco, con su fecha si la hay, sin tumbar la lista (G2-15) y
    sin enseñar su texto crudo, que podría llevar cualquier cosa.
    """
    from zoneinfo import ZoneInfo

    fecha = hecho.get("fecha")
    fecha_madrid = None
    fecha_utc = None
    if isinstance(fecha, datetime):
        if fecha.tzinfo is None:
            fecha = fecha.replace(tzinfo=UTC)
        fecha_utc = fecha.astimezone(UTC).isoformat()
        fecha_madrid = fecha.astimezone(
            ZoneInfo("Europe/Madrid")).isoformat()
    actor = actor_de_campos(
        hecho.get("actor_tipo"), hecho.get("actor_cuenta_id"),
        hecho.get("actor_correo"), hecho.get("actor_rol"))
    # Hecho adoptado del registro de avisos F6: su «quién»
    # original se conserva tal cual, sin reescribir la historia.
    quien_original = hecho.get("quien_original")
    quien = (
        quien_original
        if isinstance(quien_original, str) and quien_original
        else actor.quien)
    entendido = hecho_es_entendido(hecho)
    tipo = hecho.get("tipo")
    return {
        "id": hecho.get("id"),
        "tipo": tipo if entendido else "no_entendido",
        "tipo_crudo": (
            tipo if isinstance(tipo, str)
            and re.fullmatch(r"[a-z0-9_]{1,60}", tipo) else None),
        "fecha": fecha_madrid,
        "fecha_utc": fecha_utc,
        "quien": quien,
        "actor_tipo": actor.tipo,
        "actor_correo": actor.correo,
        "actor_rol": actor.rol,
        "texto": (
            (limpiar_texto_pasada_registro(hecho["texto"])
             if tipo == "pasada_programada"
             else limpiar_texto_registro(hecho["texto"]))
            if entendido else
            "Un hecho del registro no se entiende (puede ser de "
            "otra versión o estar dañado); el resto del registro "
            "se lee entero."),
        "resultado": (
            hecho.get("resultado", "hecho") if entendido else "fallo"),
        "proyecto_id": hecho.get("proyecto_id"),
        "panel_id": hecho.get("panel_id"),
        "objetivo_correo": hecho.get("objetivo_correo"),
        "detalle": (
            limpiar_detalle_registro(hecho.get("detalle"))
            if entendido else {}),
        "corrupto": not entendido,
    }


def declaracion_retencion_registro(
    desde: datetime | None, purgados: int = 0,
) -> str:
    """Frase llana de retención y desde cuándo hay registro (G2-13)."""
    from zoneinfo import ZoneInfo

    base = (
        f"El registro conserva {RETENCION_MESES_REGISTRO} meses "
        "y lo más antiguo se poda al registrar o "
        "al mirar, declarándolo aquí; podar no toca la actividad "
        "del proyecto ni el histórico de avisos.")
    if purgados:
        base += (
            f" En esta mirada se han podado {purgados} hechos de "
            f"más de {RETENCION_MESES_REGISTRO} meses.")
    if desde is not None:
        if desde.tzinfo is None:
            desde = desde.replace(tzinfo=UTC)
        dia = desde.astimezone(ZoneInfo("Europe/Madrid")).strftime(
            "%d/%m/%Y")
        base += f" Hay registro desde el {dia}."
    else:
        base += " Todavía no hay hechos en el registro."
    return base
