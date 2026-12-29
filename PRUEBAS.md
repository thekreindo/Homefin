# Verificación v0.4
Ejecutar desde la carpeta del proyecto, en un entorno con Python 3.10+ y las dependencias de requirements.txt más httpx:
```
python -m pip install -r requirements.txt httpx
python -m unittest discover -v
```
En Windows, después de iniciar la aplicación una vez, se puede utilizar `.venv\Scripts\python.exe` en vez de `python`. Las pruebas crean bases temporales y no utilizan data/hogar.sqlite3.

Resultados de desarrollo (Linux, Python 3.12): 28 pruebas aprobadas.
- Flujo original: cuentas, privacidad, aportaciones, CSV, saldos, CSRF, anulación, sesiones.
- Migración aditiva desde el esquema v0.1: igualdad de filas de las seis tablas originales, respaldo previo verificado, versión y segunda ejecución sin respaldo adicional.
- Calendario, ausencia de débito automático, validación de vencimiento, confirmación concurrente, coincidencia CSV con descripción distinta, reversión por anulación.
- Vinculación sin nuevo cargo, importe variable, privacidad y cuenta enmascarada, autenticación, prohibición de reutilizar movimiento, aportaciones.
- Finalización, conservación de atrasos, validación de ámbito.
- Frecuencias y fecha anclada al día original, transición de año y 29 de febrero.
- Edición de regla completa, versión futura y conservación de importes previstos pagados.
- Corrección de pagos en el mismo movimiento, cambios de cuenta y financiación, control de acceso y auditoría.
- Vencimientos desplazados entre meses, omisión y restablecimiento.
- Pausa/reactivación, archivo/restauración, privacidad, edición de cuentas y movimientos ordinarios.
- Migración de v0.2 con respaldo previo y conservación de todas las filas, incluyendo pagos vinculados.
- Corrección del saldo inicial, historial, control de concurrencia y conservación de ingresos, gastos y aportaciones.
- Conciliación positiva, negativa y sin diferencia, historial, protección contra saldo obsoleto y movimientos futuros.
- Eliminación de cuenta sin historial sin reutilizar su ID; archivo, restauración, saldos separados y bloqueo de nuevos movimientos.
- Reasignación de reglas y excepciones, preservación de pagos históricos, autorización y restauración segura.
- Migración de v0.2.1 con todas las tablas previas intactas, saldos preservados y respaldo verificado.
- Objetivos mensuales y quincenales; recurrentes, presupuestos, metas, financiación efectiva y privacidad sin duplicar gastos.
- Pagos anticipados, vencimientos omitidos y fondos previos con límite.
- Proporciones mensuales guardadas, edición compartida, copia sin duplicados y eliminación de elementos del plan.
- Redondeo de centavos, sueldo cero, transacciones futuras, autorización y protección CSRF.
- Migración v0.2.2 a v0.3: integridad, respaldo verificado, tablas, pagos y saldos anteriores preservados.
- Tarjetas como deuda, liquidez y patrimonio neto separado; devoluciones, transferencias, aportaciones compartidas y privacidad.
- Pago parcial, duplicado, vínculo, desvínculo y anulación; calendario y Pareja.
- PDF sintético de texto con formato universal, detección de campos y filas MSI/con intereses, revisión atómica, fechas y redondeo exacto.
- Cargos CSV revisados, duplicados, bloqueo de pagos como ingresos y eliminación segura.
- Autorización, corrección y eliminación de tarjeta, archivo bloqueado si hay deuda.
- Migración v0.3 a v0.4, tablas, planes previos, respaldo e integridad.
- Comprobación sintáctica JavaScript y prueba básica de renderizado de funciones de calendario, reglas, tarjetas de cuenta, edición, conciliación e indicadores con Node.

Limitación: el ejecutable Chromium no estaba instalado completamente en el entorno, por lo que la prueba end-to-end real del navegador no pudo ejecutarse. No se ha validado todavía el arranque con los archivos .bat ni el diseño visual en una PC Windows 11. Los PDF de BBVA y Banamex reales todavía no están validados; las pruebas usan documentos sintéticos. Antes de introducir datos reales, prueba ambos perfiles y realiza una copia de seguridad.
