# Hogar Local v0.2 · Guía de primer uso y uso diario

## Antes de empezar
Si ya utilizas v0.1, sigue primero **Actualizar desde v0.1** en LEEME.md. Así conservarás tus datos y tendrás respaldo automático previo a la migración. Si es tu primer uso, instala Python, extrae el ZIP, ejecuta Iniciar_Hogar.bat y entra en http://127.0.0.1:8765. Crea los dos perfiles con sueldos netos **mensuales** y contraseñas diferentes.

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

Para corregir un pago erróneo, su creador puede anular el movimiento desde Movimientos. El vencimiento volverá a quedar pendiente automáticamente; vuelve a confirmar o a vincularlo correctamente.

## Calendario e Inicio
- Programado: aún no está dentro de los días de aviso.
- Próximo: vence hoy o dentro del plazo de aviso.
- Vencido: la fecha pasó sin confirmación.
- Pagado: existe un gasto vigente vinculado.

Los pagos se agrupan por vencimiento en Calendario y por fecha real en Movimientos. Los importes variables pendientes son estimaciones.
El saldo de Inicio es actual (suma todos los movimientos registrados), mientras que los pendientes corresponden al mes seleccionado y los vencidos anteriores. El saldo menos dichos compromisos es una comparación orientativa, no dinero libre garantizado. Una renta pagada desde una cuenta personal, por ejemplo, puede no salir de la cuenta común.

## Cambios de renta, servicios cancelados y nuevos precios
En Recurrentes, el creador de la regla puede pulsar Finalizar e indicar desde qué fecha dejar de generar vencimientos. Se conservan los anteriores y los pagos realizados. No se puede finalizar retroactivamente ni eliminar vencimientos pagados. Para modificar el importe, frecuencia o cuenta habitual en el futuro, finaliza la regla anterior y crea una nueva que comience en el nuevo vencimiento. Evita superponer las fechas.

## Rutina sugerida
- **Diariamente:** registra los gastos no importados y confirma compromisos pagados. No registres transferencias como gastos.
- **Semanalmente:** revisa vencidos, importa CSV, comprueba duplicados y compara saldos. Haz un respaldo.
- **Cada quincena:** revisa el calendario de la siguiente quincena, aparta dinero y realiza las transferencias reales al fondo común.
- **Mensualmente:** revisa gastos y aportaciones proporcionales en Pareja. La financiación neta proviene de aportaciones y gastos compartidos ya pagados desde cuentas personales; el gasto desde cuenta común no cuenta dos veces. Los sueldos actuales se usan para el cálculo, aún no existe historial salarial ni liquidación automática.

## Respaldo
Ejecuta Crear_Respaldo.bat; conserva la copia en un lugar privado. Lee LEEME.md para restauración, requisitos, CSV y limitaciones. Las notificaciones aparecen solo al consultar Hogar Local. Tarjetas de crédito, MSI, presupuestos avanzados y metas de ahorro aún están pendientes.
