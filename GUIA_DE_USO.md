# Hogar Local v0.5.1 · Guía de primer uso y uso diario

## Antes de empezar
Si ya utilizas v0.1, v0.2, v0.2.1, v0.2.2, v0.3 o v0.4, sigue primero **Actualizar desde v0.1, v0.2, v0.2.1, v0.2.2, v0.3 o v0.4** en LEEME.md. Así conservarás tus datos y tendrás respaldo automático previo a la migración. Si es tu primer uso, instala Python, extrae el ZIP, ejecuta Iniciar_Hogar.bat y entra en http://127.0.0.1:8765. Crea los dos perfiles con sueldos netos **mensuales** y contraseñas diferentes.

Practica con información ficticia antes de registrar datos reales. No publiques el servidor ni compartas la base de datos; el administrador de Windows puede leerla.

## Configuración inicial
1. **Cuentas:** selecciona Hogar o Personal, elige Nueva cuenta e introduce tipo, nombre, saldo inicial y fecha. Si importarás historial, usa el saldo inmediatamente anterior a los primeros movimientos.
2. **Apariencia:** elige un cartucho para tu perfil. No modifica datos ni la apariencia de tu pareja.
3. **Recurrentes:** selecciona el ámbito Hogar para gastos que comparten, o Personal para los individuales. Pulsa Nuevo recurrente.
4. Configura el compromiso: nombre, importe previsto, fijo/variable, frecuencia, primer vencimiento, cuenta habitual, categoría y días de aviso.
5. Guarda y revisa **Calendario**. Usa las flechas para cambiar de mes. Ningún vencimiento baja tu saldo hasta el pago real.

Ejemplos ficticios (MXN):
| Nombre | Importe | Frecuencia | Primer vencimiento | Ámbito |
|---|---:|---|---|---|
| Renta | 8,500 | Mensual, fijo | 1 de enero | Hogar |
| Internet | 599 | Mensual, fijo | 5 de enero | Hogar |
| Luz | 450 | Bimestral, estimado | 15 de enero | Hogar |
| Software personal | 299 | Mensual, fijo | 10 de enero | Personal |

Elige siempre la próxima fecha real de cobro. Si ya pagaste una factura y quieres enlazarla, puedes elegir el vencimiento pasado correspondiente, siempre que la fecha inicial de cuenta lo permita. Bimestral significa cada dos meses: el calendario muestra $450 en el mes de vencimiento, no $225 en cada mes.

## Confirmar un pago
1. En Recurrentes o Calendario, ubica el vencimiento y pulsa **Confirmar pago**.
2. Elige la cuenta que realmente utilizaste, la fecha real (no necesariamente la de vencimiento) y el importe real.
3. Si aún no existe el gasto, elige **Crear un movimiento nuevo**.
4. Si ya lo registraste o lo importaste mediante CSV, elige **Vincular un gasto ya registrado**, selecciona su cuenta, fecha y movimiento de la lista. Debe coincidir el ámbito. La aplicación toma el importe del movimiento seleccionado.
5. Pulsa Aplicar. Comprueba que el vencimiento aparece Pagado y que en Movimientos solo hay un gasto. Si lo pagaste anticipadamente, el calendario muestra la fecha de vencimiento y Movimientos la fecha efectiva.

Si recibes la advertencia de duplicado, revisa primero los movimientos existentes. La opción para autorizar una coincidencia solo se usa cuando verificaste que realmente son dos gastos distintos. Si un archivo bancario se importa después de confirmar un pago, una coincidencia de cuenta, fecha e importe aparecerá como posible duplicado aun cuando el texto bancario sea distinto. Si la fecha o el importe difieren, tendrás que conciliarlos manualmente antes de importar.

Para corregir un pago erróneo, pulsa **Editar pago** en Calendario o **Editar** en Movimientos. Introduce los datos reales y aplica. El movimiento conserva su identificador y vínculo: no se duplica el gasto. El importe previsto anterior permanece en el historial. Solo el creador del movimiento puede editarlo. Si el pago nunca ocurrió, anula el movimiento; si la regla está activa, el vencimiento vuelve a quedar pendiente.

## Calendario e Inicio
- Programado: aún no está dentro de los días de aviso.
- Próximo: vence hoy o dentro del plazo de aviso.
- Vencido: la fecha pasó sin confirmación.
- Pagado: existe un gasto vigente vinculado.
- Omitido: excluido individualmente, sin cargo.
- Pausado: pertenece al intervalo suspendido, sin cargo.

Los pagos se agrupan por vencimiento en Calendario y por fecha real en Movimientos. Los importes variables pendientes son estimaciones.
El saldo de Inicio es actual (suma todos los movimientos registrados), mientras que los pendientes corresponden al mes seleccionado y los vencidos anteriores. El saldo menos dichos compromisos es una comparación orientativa, no dinero libre garantizado. Una renta pagada desde una cuenta personal, por ejemplo, puede no salir de la cuenta común.

## Corregir renta, servicios y otros recurrentes
1. En **Recurrentes**, selecciona **Acciones → Editar regla**.
2. Modifica el nombre, importe, categoría, cuenta habitual, aviso u otros campos. Para errores generales, elige **Todos los vencimientos no pagados**; no se tocarán los pagos confirmados ni los vencimientos personalizados.
3. Si cambian las condiciones a partir de cierta fecha, selecciona **Desde una fecha**, indica cuándo termina la regla anterior y desde cuándo vence la nueva. Debe ser hoy o una fecha futura y no haber pagos confirmados ni excepciones afectados por el corte.
4. Si solo te equivocaste en una factura, en el detalle del calendario pulsa **Editar** en su fila. Puedes modificar la fecha, importe, nombre, categoría o cuenta habitual de ese vencimiento. Pulsa **Restablecer** si quieres deshacer la excepción.
5. Para una factura que no debes pagar, usa **Omitir**. Para un servicio suspendido, usa **Pausar** y después **Reactivar**. Para cancelar definitivamente, **Eliminar / archivar** oculta los pendientes sin borrar datos ni pagos. Puedes restaurarlo si te equivocaste; reaparecerán los pendientes.
6. **Historial de pagos** muestra movimientos pagados y anulados registrados desde esta versión; los pagos vigentes de v0.2 se conservan al migrar.

En Movimientos ahora también puedes editar gastos, ingresos y transferencias ordinarios. En Cuentas puedes cambiar el nombre, el tipo y el saldo inicial. El ámbito y la fecha inicial se conservan.

## Corregir un error en el saldo de una cuenta

- Si al crear una cuenta te equivocaste con el saldo (por ejemplo, capturaste $10,000 en lugar de $12,500), abre **Cuentas → Editar**. Corrige el saldo inicial, escribe el motivo y revisa el saldo resultante. No se añadirá un ingreso ficticio. En el ejemplo, el saldo registrado subirá $2,500.
- Si el saldo inicial es correcto pero el saldo registrado ya no coincide con el banco, registra primero cualquier movimiento real faltante. Después pulsa **Conciliar**, introduce el saldo real de hoy y explica la diferencia. El ajuste se contabiliza aparte de ingresos, gastos y aportaciones. Si modificaste el historial después de una conciliación, verifica de nuevo el saldo.
- Consulta **Más acciones → Historial de ajustes** para revisar ambos tipos de corrección.
- Si creaste por error una cuenta sin ningún movimiento ni compromiso, **Más acciones → Eliminar definitivamente**. Antes de confirmar, revisa que es la cuenta correcta y que su saldo debe dejar de contarse.
- Si ya tiene historial, usa **Archivar cuenta**. Reasigna o archiva sus reglas recurrentes primero; se conserva el saldo en el total registrado, aunque ya no participará en nuevos movimientos ni en la comparación de saldo activo con compromisos. Puedes **Restaurar** cuando vuelvas a necesitarla.

## Planificar las finanzas en pareja

1. Entra a **Pareja** y selecciona el mes que deseas planificar. Los recurrentes de ámbito Hogar aparecen automáticamente por vencimiento.
2. En **Presupuestos variables**, pulsa **+ Presupuesto** y crea categorías como Alimentación o Transporte. Usa los mismos nombres que en Movimientos y no incluyas facturas ya previstas como recurrentes.
3. En **Metas de ahorro compartido del mes**, pulsa **+ Meta** y fija reservas mensuales. Puedes editar o quitar presupuestos y metas; no se eliminan los movimientos reales.
4. Revisa **Necesidades del mes**. Si acuerdan utilizar dinero reservado antes del mes, pulsa **Editar fondos previos**; no incluyas las nuevas aportaciones. Los pagos anticipados de otros meses se descuentan automáticamente.
5. Revisa **Aportaciones por integrante** y **Plan por quincena**. El primer cambio guarda los sueldos del mes; también puedes pulsar **Fijar proporciones**. Para corregirlos después, cambia tu propio sueldo en Ajustes y pulsa **Actualizar proporciones**.
6. Cuando transfieras dinero al fondo común o pagues un gasto compartido desde una cuenta personal, registra el movimiento con ámbito Hogar o confirma el pago recurrente. Se actualizará la financiación efectiva de cada integrante. Los pagos desde la cuenta común no se cuentan dos veces.
7. Consulta el **Equilibrio de aportaciones reales** para ajustar las próximas aportaciones, no como deuda automática. Revisa los meses anteriores en el historial. En un mes sin presupuestos ni metas puedes copiar los del anterior.

Ejemplo ficticio: si el hogar necesita $12,000 y las proporciones son 60% y 40%, los objetivos mensuales serán $7,200 y $4,800. Si ambos no han registrado aportaciones, la financiación real será $0, pero sus objetivos ya serán visibles. Un ingreso por sueldo en una cuenta personal no es por sí solo una aportación.

Los saldos y metas no se modifican al planificar. Los gastos reales pueden exceder el plan, y los atrasos de meses anteriores se muestran aparte. Las metas de ahorro todavía no tienen seguimiento de saldo acumulado ni asignación automática de fondos.

## Tarjetas de crédito: primer uso y rutina mensual

1. En **Tarjetas → Nueva tarjeta**, selecciona el ámbito Personal u Hogar. Registra la línea de crédito, banco, alias, días de corte y vencimiento, y deuda inicial facturada anterior a los movimientos que importarás. No registres números completos ni claves.
2. Selecciona **Importar estado PDF** y sube el archivo descargado del banco. Espera la extracción y revisa fechas, saldo informado, mínimo y pago para no generar intereses.
3. En **Mensualidades detectadas**, marca las compras que reconozcas y confirma sus importes y número de mensualidad. Para un plan a meses sin intereses de $12,000 a 12 meses, si el corte trae la cuota 4/12, la aplicación proyecta ocho mensualidades de $1,000. Para pagos fijos con intereses, usa el importe mensual del banco. Si no aparece una compra, usa **+ Compra a meses**. En el siguiente corte utiliza la misma referencia para actualizarla.
4. Guarda y revisa **Importar cargos CSV** si se generó un borrador del PDF. Confirma solo cargos reales no registrados, y corrige categorías y ámbitos. Los cargos de MSI corresponden a la mensualidad facturada, no al valor original completo. Los abonos son transferencias, no ingresos.
5. Consulta **Calendario** para el corte, vencimiento y futuros pagos estimados. Consulta **Inicio** para deuda facturada y liquidez; **Pareja** para las obligaciones de tarjetas comunes y referencias proporcionales, separadas del presupuesto de consumo.
6. Cuando pagues, pulsa **Abonos** en el estado correspondiente. Vincula la transferencia que ya registraste, o registra una nueva desde la cuenta que realmente pagó. Si pagas de forma parcial, el faltante se actualizará. No hagas ambas operaciones para el mismo pago.
7. Si cometiste un error, puedes editar tarjeta, estado o plan, desvincular un abono sin borrar el movimiento, o anular un movimiento incorrecto. Para conciliar deuda facturada usa Conciliar. No se crean ingresos o gastos ficticios.

La detección PDF orientada a BBVA y Banamex requiere revisión (el formato observado de BBVA se ha validado, Banamex queda pendiente). Los archivos escaneados y protegidos no se reconocen. Si faltan datos, captura o corrige manualmente; no adivines saldos, tasas ni fechas.

## El flujo diario en v0.5

- **Hoy:** elige Personal u Hogar. Mira el saldo líquido, el disponible estimado antes de tu próximo depósito y los próximos pagos. Desde aquí registra gasto, ingreso o transferencia en pocos pasos.
- **Ingresos programados:** agrega el importe por quincena y cuenta donde recibes el sueldo. Elige 15 y fin de mes, cada 14 días, semanal o mensual según el caso. El monto proyectado no crea un depósito, regístralo cuando llegue.
- **Calendario:** revisa el saldo agregado estimado al cierre de cada día, además de vencimientos reales y previstos. El cálculo no garantiza dinero libre: no reserva gastos variables no registrados ni metas de ahorro automáticamente.
- **Cuentas:** verifica efectivo y débito; abre Tarjetas para las deudas. **Pareja:** conserva el presupuesto, recurrentes, ahorro, aportaciones y proporciones de ambos.
- **Más:** agrupa Tarjetas, Recurrentes, Importar estados y Ajustes. Usa Recurrentes para la renta, luz, internet y suscripciones.

### Importar historial existente
1. Crea tu cuenta de débito con saldo y fecha de inicio justo antes del primer estado. No uses el saldo actual si importarás los movimientos anteriores.
2. Más → Importar estados → BBVA Débito. Sube primero el PDF más antiguo. Verifica que se concilie con el saldo final. Clasifica y confirma solo operaciones reconocidas. Si un cargo o depósito es en realidad una transferencia a otra cuenta tuya, selecciona Transferencia. Si está contabilizado, vincula el movimiento existente.
3. Deja sin clasificar los cargos desconocidos y los retiros que no puedas identificar; se pueden revisar al volver a subir el PDF. No se guardan como gasto por defecto.
4. Para crédito, abre Más → Tarjetas → Importar estado PDF. Revisa los datos propuestos y las mensualidades; los importes del banco de principal pendiente y cuota permiten mejorar el pronóstico. Los abonos no se importan como ingresos.
5. No vuelvas a ingresar el total de una compra financiada y su mensualidad como dos gastos. Verifica el saldo de apertura y las filas del estado; confirma únicamente las que estén realmente facturadas.

## Rutina sugerida
- **Diariamente:** registra los gastos no importados y confirma compromisos pagados. No registres transferencias como gastos.
- **Semanalmente:** revisa vencidos, importa CSV, comprueba duplicados y compara saldos. Haz un respaldo.
- **Cada quincena:** revisa el plan de Pareja y el calendario de la siguiente quincena, aparta dinero y realiza las transferencias reales al fondo común.
- **Mensualmente:** revisa gastos y aportaciones proporcionales en Pareja. La financiación neta proviene de aportaciones y gastos compartidos ya pagados desde cuentas personales; el gasto desde cuenta común no cuenta dos veces. Fija o revisa las proporciones guardadas, prepara el plan del siguiente mes y revisa los gastos no presupuestados. No existe liquidación automática.

## Respaldo
Ejecuta Crear_Respaldo.bat; conserva la copia en un lugar privado. Lee LEEME.md para restauración, requisitos, CSV y limitaciones. Las notificaciones aparecen solo al consultar Hogar Local. OCR, préstamos y seguimiento de ahorro acumulado aún están pendientes.

## Si Pareja aparece en cero
- Selecciona el mes correcto. La actividad real muestra el gasto común neto, incluso sin presupuesto.
- Desde Pareja, revisa los movimientos del hogar. Para corregir una compra existente, abre «Revisar mis movimientos personales», elige Editar, cambia Ámbito a Hogar y guarda. También funciona en compras importadas sin alterar su conciliación.
- Usa presupuestos, metas y recurrentes del hogar para calcular el objetivo de financiación. Los pagos desde cuentas comunes no vuelven a contar como aportaciones.
- No conviertas ingresos o gastos privados automáticamente; solo comparte los movimientos que corresponden al hogar.
