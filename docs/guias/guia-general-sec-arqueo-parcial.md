# Pagos parciales: cuánto falta de verdad

Plantilla general por operación. Búscala en «¿Qué quieres resolver?» con tus palabras: pago parcial, paga una parte, arqueo, esperado cobrado, resto pendiente, no cuadra banco, descuadre dinero.

## Qué necesitas

Tu archivo con lo esperado y lo cobrado por entidad.

## Qué obtienes

Cada fila con su estado de arqueo y la diferencia exacta.

## Cómo se resuelve

Compara esperado frente a cobrado con tolerancia de redondeo. Espera columnas: entidad, esperado, cobrado.

Pasos que monta: Arqueo esperado frente a cobrado.

## Variantes

Al usarla eliges la variante en llano dentro de la plantilla; la más común viene preseleccionada y cada variante explica su consecuencia. Elegir columnas finales es un ajuste aparte cuando aplica. Cambiar de variante enseña la consecuencia en cuentas antes de confirmar y se puede deshacer.

## Ejemplo guiado ficticio

Entra: Archivo ficticio: cuota de 100 con 60 cobrados y otra de 50 pagada entera.

Sale: La primera sale «no cuadra» con su diferencia; la segunda cuadra.

## Qué no hace

No reclama la diferencia: dice cuánto falta y en qué fila.
