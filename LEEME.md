# Hogar Local · v0.3
Versión funcional experimental, para uso en **la misma PC con Windows 11**. Sin servidor externo, sin Docker, sin conexión bancaria, sin servicios de IA. No requiere pago mensual por software; PC y electricidad ya existentes no se contabilizan.

## Actualizar desde v0.1, v0.2, v0.2.1 o v0.2.2 (sin perder tus datos)
1. Cierra la versión anterior de Hogar Local con Ctrl+C en su consola. Ejecuta Crear_Respaldo.bat antes de cerrar la carpeta anterior si aún no tienes un respaldo reciente.
2. Conserva intacta la carpeta anterior y su carpeta data. Extrae por completo el nuevo ZIP en una carpeta **diferente**, privada.
3. Copia la carpeta data de la versión anterior dentro de la carpeta de v0.3 (hogar_local o Homefin) (debe quedar data/hogar.sqlite3 junto a app.py). Si usas HOGAR_DATA, conserva esa configuración y toma un respaldo de la base antes de iniciar.
4. Ejecuta Iniciar_Hogar.bat de la nueva carpeta. Al abrir una base v0.1, v0.2, v0.2.1 o v0.2.2, crea primero una copia verificada en data/respaldos/antes-v03-*.sqlite3 y migra el esquema a la versión 5. Conserva los pagos vinculados y añade sus datos previstos históricos. No borra ni reemplaza usuarios, cuentas, movimientos, sesiones, preferencias o auditoría.
5. Inicia sesión con las contraseñas anteriores; confirma saldos, perfiles, cartuchos y financiación de pareja. No vuelvas a crear perfiles si ya existían. No uses ambas versiones simultáneamente sobre la misma base.
6. Si debes regresar a una versión anterior, conserva toda la base v0.3 por separado y restaura el respaldo previo a la migración en la carpeta antigua: los cambios realizados después de actualizar no estarán incluidos. Nunca abras directamente con una versión anterior la base migrada de v0.3.

## Inicio
1. Instala Python 3.10 o superior (se recomienda una versión reciente compatible) si no lo tienes, desde https://www.python.org/downloads/windows/. En el instalador activa la opción de incluir Python en PATH si está disponible.
2. Extrae TODO el ZIP a una carpeta privada, por ejemplo Documentos\Finanzas del Hogar. Evita una carpeta sincronizada o compartida si contiene datos reales.
3. Abre **Iniciar_Hogar.bat**. La primera vez crea un entorno virtual y descarga FastAPI/Uvicorn; necesita Internet y puede tardar unos minutos.
4. Cuando indique que el servidor está iniciado, entra en **http://127.0.0.1:8765** con Firefox, Chrome o Edge. Mantén abierta la consola.
5. Crea los dos perfiles con contraseñas distintas de 12 caracteres como mínimo. Define los sueldos netos mensuales, sumando las quincenas correspondientes. **Recomendación: prueba primero con datos y contraseñas ficticios.** No existe todavía recuperación de contraseña desde la interfaz.
6. Inicia sesión. Agrega una cuenta del hogar o personal con saldo inicial y fecha de cobertura. Registra un gasto, ingreso o transferencia. Cierra sesión para usar el otro perfil.
7. Para parar la aplicación, pulsa Ctrl+C en la consola. Tus datos persisten en **data/hogar.sqlite3**.

El programa escucha exclusivamente en 127.0.0.1. No cambies a 0.0.0.0, no abras puertos en el router y no lo expongas a internet. En la fase homelab habilitaremos acceso remoto autenticado con HTTPS y red privada, después de una revisión técnica. El acceso desde celular/otra computadora todavía no está habilitado. Cuando la PC esté apagada, la aplicación no funcionará.

## Qué funciona
- Dos usuarios, sesiones y separación de cuentas personales. Movimientos de ámbito hogar visibles para ambos; el nombre de las cuentas personales de la pareja se enmascara. El administrador del equipo puede abrir directamente el archivo SQLite y ver todos los datos: este prototipo no cifra la base de datos ni protege frente al administrador local.
- Cuentas de efectivo, débito, ahorro y cartera digital, saldo inicial fechado, saldos derivados de movimientos. Tarjetas de crédito/deudas/MSI se incorporarán más adelante (no simularlas con cuentas de débito).
- Registro de ingresos, gastos y transferencias; las transferencias no incrementan ingresos ni gastos. Transferencias comunes a/desde cuenta personal y gastos comunes directos calculan financiación neta del hogar. Puedes anular únicamente los movimientos que registraste, conservando auditoría.
- Vista hogar/personal por mes, saldos registrados y gastos por categoría. El saldo de cuenta acumula todos los movimientos registrados, incluso fuera del mes mostrado; no es proyección; el panel de compromisos los muestra por separado. Registra únicamente movimientos ya ocurridos.
- Plan de financiación mensual y quincenal, objetivo proporcional, aportaciones reales, presupuesto por categoría, metas de reserva y proporciones salariales guardadas por mes. No existe liquidación automática entre integrantes. Los movimientos comunes pagados con una cuenta personal aparecen en el hogar, no en los gastos personales; sí afectan el saldo de la cuenta personal.
- Importación básica CSV: normalizado, UTF-8, hasta 1 MB/1000 filas. Revisión previa y posibles duplicados con autorización explícita. Exportación de movimientos autorizados por mes y ámbito. No es todavía un importador de CSV nativo específico de BBVA/Banamex/Revolut/Mercado Pago.
- Cartuchos Bosque, Océano, Lavanda, Cobre y Grafito, tema automático claro/oscuro, carga y exportación JSON; paleta guardada en perfil. Importes en MXN con centavos. Los módulos avanzados y dashboards configurables aún no están implementados.

## Nuevo: gastos recurrentes y calendario financiero
Consulta GUIA_DE_USO.md para el recorrido paso a paso.

- Recurrentes: reglas fijas o variables, personales o del hogar, con cuenta habitual, categoría, primer vencimiento, fecha final opcional y aviso previo de 0 a 30 días.
- Frecuencias: semanal, cada 14 días, mensual, bimestral, trimestral y anual. Cada 14 días **no equivale** a los días 15 y último del mes. El día 29–31 se ajusta al último día de un mes corto y recupera el día original cuando exista; años bisiestos se contemplan.
- Calendario: consulta el mes con las flechas y el ámbito Hogar/Personal. Muestra programados, próximos, vencidos y pagados. Los avisos son visuales dentro de la aplicación; no hay notificaciones de Windows, correo, ni procesos en segundo plano.
- Los vencimientos proyectados y atrasados no modifican saldos. Al confirmar un pago se crea un gasto o se vincula un movimiento existente con fecha y cuenta autorizadas. El importe real puede diferir del previsto. Una regla de ámbito hogar puede pagarse desde una cuenta personal propia o una común.
- El servidor impide confirmar dos veces el mismo vencimiento o vincular un movimiento a dos vencimientos. Una coincidencia por cuenta, fecha e importe se señala como posible duplicado (no puede identificar de forma inequívoca gastos reales distintos o cobros con fechas diferentes). Revisa antes de autorizar duplicados. Un gasto registrado en un ámbito incorrecto debe anularse y registrarse correctamente antes de vincularlo.
- Anular un movimiento vinculado vuelve a abrir el vencimiento. Solo el creador del movimiento puede anularlo; el creador de la regla puede finalizarla. Para corregir condiciones futuras, usa Acciones → Editar regla → Desde una fecha. No se pueden quitar retroactivamente vencimientos pasados ni cancelar un vencimiento ya pagado mediante Finalizar.
- Inicio muestra compromisos pendientes del mes seleccionado y atrasados de meses anteriores. La comparación con liquidez es orientativa, no presupuesto ni saldo libre real: incluye compromisos cuyo pago puede salir de otras cuentas, y no incluye deudas, reservas ni gastos sin programar.
- Las aportaciones proporcionales siguen basadas en movimientos reales, nunca en previsiones. La confirmación desde una cuenta personal de un gasto común actualiza la financiación neta; desde una cuenta común no la duplica.
- No cambia el sistema de privacidad, acceso local, cartuchos ni el tratamiento de tarjetas de crédito. Las reglas personales solo se muestran a su creador; las comunes se comparten y la cuenta personal ajena se enmascara.

## Nuevo en v0.2.1: corregir y administrar sin duplicar
- En Recurrentes, abre **Acciones → Editar regla**. Todos los vencimientos no pagados aplica los nuevos datos generales sin tocar los pagos históricos ni las excepciones individuales. Si ya hay pagos o excepciones, los cambios de fecha, frecuencia o ámbito requieren **Desde una fecha**: elige hoy o una fecha futura de corte y el primer nuevo vencimiento. Se conserva la regla anterior y se crea una nueva desde esa fecha. Si hay pagos adelantados o excepciones desde el corte, el sistema solicita elegir otra fecha o restablecer esas excepciones.
- En el detalle mensual, **Editar** cambia solamente el nombre, importe previsto, fecha, categoría o cuenta habitual de ese vencimiento. La fecha original queda como identidad interna; el calendario muestra la fecha corregida. No se permiten dos vencimientos de la misma regla en una misma fecha.
- **Omitir** excluye un vencimiento sin crear cargo. **Restablecer** elimina la excepción y vuelve a los datos de la regla.
- **Pausar** suspende las obligaciones desde hoy; **Reactivar** continúa desde hoy sin generar atrasos en el intervalo pausado. Los pagos existentes se conservan y los atrasos anteriores a la pausa siguen pendientes.
- **Eliminar / archivar** oculta los vencimientos sin pagar y conserva todos los datos, incluso si no hay pagos. **Restaurar** vuelve a mostrar los pendientes, incluidos atrasos. **Duplicar** abre una copia editable con nombre y fecha inicial nuevos; confirma que es una obligación distinta. **Historial de pagos** incluye los pagos vigentes y anulados desde esta actualización.
- **Editar pago** (Calendario o Movimientos) corrige el gasto original en lugar de crear uno nuevo. El importe previsto histórico y el vínculo permanecen. Se recalculan los saldos y aportaciones desde los movimientos corregidos. Un pago vinculado debe seguir siendo un gasto del mismo ámbito y no puede tener fecha futura. Solo el creador del movimiento puede corregirlo, aunque lo haya vinculado la otra persona.
- Movimientos ordinarios: el creador puede cambiar fecha, tipo, importe, descripción, categoría, cuentas y ámbito autorizado, con prevención de coincidencias. En Cuentas puedes modificar nombre, tipo y (desde v0.2.2) saldo inicial; el ámbito y la fecha base siguen sin poder cambiarse.
- Las correcciones guardan estado anterior/posterior en SQLite (edit_history) y eventos en auditoría, sin exponer la información personal de la pareja. La base y los respaldos siguen siendo locales. La migración guarda la información prevista disponible en v0.2; no puede reconstruir estados históricos que nunca se registraron.
- Para actualizar mediante Git, cierra la aplicación y respalda data antes de ejecutar git pull. No publiques bases SQLite, respaldos, estados de cuenta o exportaciones. El repositorio puede ser público.

## Nuevo en v0.2.2: corregir, conciliar y administrar cuentas

- **Cuentas → Editar**: corrige el saldo inicial en su fecha original, introduce un motivo y revisa la diferencia y el saldo actual estimado. Se mantienen fecha inicial, ámbito y movimientos. No se crea un ingreso, gasto ni transferencia. Si habías conciliado, verifica el saldo real después de corregir el inicial.
- **Conciliar**: introduce el saldo real actual y un motivo. Se registra únicamente la diferencia, fechada hoy, en una tabla de ajustes separada. No modifica las categorías, ingresos, gastos ni aportaciones. El resumen muestra los ajustes del mes por separado. Si el saldo cambia mientras el formulario está abierto, se solicita recargar; si ya coincide, no se crea ajuste. No se acepta conciliar una cuenta con fecha inicial o movimientos vigentes futuros. Importa/registra los movimientos reales faltantes antes de conciliar; si posteriormente corriges el saldo inicial o importas movimientos antiguos, comprueba y reconcilia nuevamente.
- **Más acciones → Historial de ajustes**: consulta correcciones del saldo inicial y conciliaciones con fecha, monto anterior, diferencia, resultado y motivo. Una conciliación equivocada se corrige con una nueva, sin eliminar la anterior. Los cambios en cuentas comunes y sus motivos son visibles a ambos integrantes.
- **Eliminar definitivamente**: disponible para cuentas sin movimientos (ni siquiera anulados), ajustes, compromisos o referencias históricas. El saldo de una cuenta eliminada deja de formar parte del total. Se conserva un registro de auditoría y su identificador no se reutiliza.
- **Archivar cuenta**: conserva saldo, movimientos y ajustes; aparece en una sección separada. La cuenta archivada no puede recibir nuevos movimientos, transferencias, importaciones, conciliaciones ni nuevos compromisos. Todavía puede corregirse un movimiento ya registrado que usaba esa cuenta, o su saldo inicial. El saldo sigue incluido en el total registrado, pero se excluye del saldo de cuentas activas para la comparación con compromisos. **Restaurar** vuelve a habilitarla.
- **Reasignar recurrentes**: antes de archivar, reasigna o archiva todas las reglas no archivadas asociadas, incluidas las finalizadas y excepciones. La reasignación masiva cambia la cuenta habitual y las excepciones de tus propias reglas sin mover dinero ni alterar pagos históricos. Si la pareja creó alguna regla, deberá actualizarla desde su perfil o podrás modificar individualmente las tuyas. El destino debe ser una cuenta activa autorizada y compatible con el ámbito. Para restaurar una regla archivada que todavía referencia una cuenta archivada, restaura primero dicha cuenta.
- Al abrir una base de datos de versiones anteriores, la migración agrega tablas de estado y conciliación; no modifica el saldo de las cuentas existentes. Antes del cambio crea un respaldo SQLite verificado. Nunca uses una versión anterior sobre la base migrada.

## Nuevo en v0.3: Pareja, planificación mensual y quincenal

- El objetivo bruto suma los recurrentes de ámbito Hogar del mes (por vencimiento, con su importe previsto), presupuestos variables y metas de reserva. Excluye los vencimientos omitidos, pausados y archivados sin pago. Resta el importe previsto de vencimientos cubiertos por pagos de meses anteriores y los fondos previos que acuerden utilizar, sin generar objetivos negativos. Los atrasos anteriores se muestran aparte; no se añaden automáticamente.
- Las aportaciones objetivo se calculan con los sueldos netos de ambos, al centavo. La primera quincena abarca días 1–15 y la segunda 16–fin de mes; los recurrentes se asignan por vencimiento y los presupuestos y metas se dividen en dos. Los fondos previos se aplican primero a la primera quincena.
- La financiación real se calcula por fecha efectiva de movimientos vigentes hasta hoy: transferencias personales al hogar más gastos comunes pagados directamente, menos devoluciones del hogar a cuentas personales. No vuelve a contar los gastos desde el fondo común. Los ajustes de saldo no son aportaciones. Registrar movimientos reales no es lo mismo que configurar el plan.
- Ambos perfiles pueden editar el plan común, no los movimientos privados de la pareja. El primer cambio de plan guarda los sueldos del mes; también pueden fijarlos expresamente o actualizarlos con los sueldos actuales. Un mes sin política guardada utiliza los sueldos actuales. Los planes y recurrentes siguen siendo editables; el historial de financiación se recalcula con los movimientos vigentes, no es un cierre contable inmutable.
- Los presupuestos se comparan con gastos comunes no vinculados a recurrentes de la misma categoría (sin distinguir mayúsculas). Excesos y gastos sin presupuesto se muestran aparte; no incrementan automáticamente el objetivo. Confirma o vincula los pagos de facturas para evitar clasificarlos como gasto variable.
- Las metas de ahorro son montos de reserva del mes, no saldos ahorrados ni fondos separados. El equilibrio real muestra cuánto aportó cada quien sobre su parte proporcional de lo efectivamente financiado; no crea deuda ni transferencias automáticas.
- Puedes copiar presupuestos y metas del mes previo si el destino está vacío; no se copian movimientos, fondos previos ni política salarial histórica. Los recurrentes se calculan solos. El historial permite consultar los seis meses anteriores incluyendo el seleccionado.

## CSV
Usa el archivo Ejemplo_Importacion.csv como referencia, no lo registres en una cuenta con datos reales. Configura una cuenta con fecha inicial igual o anterior al CSV. Los campos son:
```
date,kind,amount,description,category
2026-12-15,income,12500.00,Sueldo de ejemplo,Sueldo
2026-12-16,expense,850.00,Supermercado de ejemplo,Alimentación
```
Conserva tu estado original, prepara una copia normalizada, selecciona la cuenta y el ámbito, revisa y confirma. Los movimientos con posibles duplicados quedan desmarcados. No incluyas transferencias en esta versión del CSV: regístralas manualmente.

## Protección de datos y respaldos
- Guardar la carpeta en una cuenta de Windows protegida, utilizar cifrado de disco si lo tienes habilitado, no compartir el archivo SQLite ni las copias. No registrar datos bancarios reales hasta haber probado la aplicación con registros de ejemplo. Los datos no se envían a servicios externos.
- El servidor utiliza autenticación, solicitudes mutantes con origen/CSRF, sesión de 12 horas, contraseñas con PBKDF2 y validación de ámbito; son medidas iniciales, no una auditoría de seguridad ni un sistema apto para publicación.
- Ejecuta **Crear_Respaldo.bat** para generar una copia de SQLite consistente en data/respaldos. Guarda una copia en medio seguro separado. Los respaldos contienen toda la información: restringe su acceso.
- Para restaurar, detén el servidor, conserva una copia de la base actual y sustituye data/hogar.sqlite3 con el respaldo. No elimines los archivos existentes sin comprobar primero la restauración en una carpeta de prueba. No hay interfaz de restauración en v0.3.
- Si quieres reiniciar datos de prueba, detén el servidor y renombra la carpeta data a data-prueba. No borres una base que contenga información que necesites.

## Código y evolución
- app.py: API FastAPI, autenticación, persistencia SQLite, reglas de negocio e importación.
- static/: interfaz responsive, estilos y cartuchos.
- test_core.py, test_planning.py, test_edits.py, test_accounts.py y test_pair_plan.py: pruebas HTTP, migración con esquema original y concurrencia con bases temporales. Ejecuta `python -m unittest discover -v`. Requiere httpx para ejecución (instalar en entorno de desarrollo); no toca los datos habituales.
- requirements.txt: dependencias. Pruebas de servidor realizadas en Linux con Python 3.12, no se ejecutó el instalador real de Windows; la disponibilidad de las versiones en el equipo del usuario debe confirmarse.
- SQLite sustituye temporalmente PostgreSQL para evitar instalar un servidor de base de datos. Migrar al homelab requerirá planificar la transferencia de datos, revisar la autenticación, realizar migraciones de esquema, HTTPS, respaldos, control de acceso y pruebas en Windows/red. API y frontend están separados para facilitarlo.
- Siguientes prioridades: deudas y tarjetas/MSI, liquidación de compensaciones, seguimiento de reservas reales/patrimonio, importadores por bancos, proyecciones avanzadas, dashboards personalizables, notificaciones fuera de la app y análisis IA bajo autorización.

## Solución de problemas
- Si Windows no encuentra Python: abre terminal y prueba `py --version` o `python --version`. Instala Python si falta, abre de nuevo la terminal y repite.
- Si falla la instalación de dependencias, conserva el error de la consola. No deshabilites seguridad de Windows ni instales desde fuentes desconocidas.
- Si el puerto 8765 está ocupado, detén primero otro proceso de Hogar Local. No cambies el puerto sin cambiar también las comprobaciones del servidor.
- Si la interfaz no abre, confirma que la consola sigue ejecutándose y que la URL es http://127.0.0.1:8765 (http, no https).
