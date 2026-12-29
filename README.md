# Hogar Local · v0.1
Primera versión funcional experimental, para uso en **la misma PC con Windows 11**. Sin servidor externo, sin Docker, sin conexión bancaria, sin servicios de IA. No requiere pago mensual por software; PC y electricidad ya existentes no se contabilizan.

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
- Vista hogar/personal por mes, saldos registrados y gastos por categoría. El saldo de cuenta acumula todos los movimientos registrados, incluso fuera del mes mostrado; no es proyección ni incluye compromisos. Registra únicamente movimientos ya ocurridos.
- Proporción de sueldos netos mensuales actuales, objetivo sobre financiación neta registrada y balance provisional. No existe historial de las políticas salariales, presupuesto objetivo ni liquidación entre integrantes; los cambios de sueldo afectan el cálculo de otros meses. Los movimientos comunes pagados con una cuenta personal aparecen en el hogar, no en los gastos personales; sí afectan el saldo de la cuenta personal.
- Importación básica CSV: normalizado, UTF-8, hasta 1 MB/1000 filas. Revisión previa y posibles duplicados con autorización explícita. Exportación de movimientos autorizados por mes y ámbito. No es todavía un importador de CSV nativo específico de BBVA/Banamex/Revolut/Mercado Pago.
- Cartuchos Bosque, Océano, Lavanda, Cobre y Grafito, tema automático claro/oscuro, carga y exportación JSON; paleta guardada en perfil. Importes en MXN con centavos. Los módulos avanzados y dashboards configurables aún no están implementados.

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
- Para restaurar, detén el servidor, conserva una copia de la base actual y sustituye data/hogar.sqlite3 con el respaldo. No elimines los archivos existentes sin comprobar primero la restauración en una carpeta de prueba. No hay interfaz de restauración en v0.1.
- Si quieres reiniciar datos de prueba, detén el servidor y renombra la carpeta data a data-prueba. No borres una base que contenga información que necesites.

## Código y evolución
- app.py: API FastAPI, autenticación, persistencia SQLite, reglas de negocio e importación.
- static/: interfaz responsive, estilos y cartuchos.
- test_core.py: prueba HTTP con base de datos temporal. Requiere httpx para ejecución (instalar en entorno de desarrollo); no toca los datos habituales.
- requirements.txt: dependencias. Pruebas realizadas en Linux con Python 3.12, no se ejecutó el instalador real de Windows; la disponibilidad de las versiones en el equipo del usuario debe confirmarse.
- SQLite sustituye temporalmente PostgreSQL para evitar instalar un servidor de base de datos. Migrar al homelab requerirá planificar la transferencia de datos, revisar la autenticación, realizar migraciones de esquema, HTTPS, respaldos, control de acceso y pruebas en Windows/red. API y frontend están separados para facilitarlo.
- Siguientes prioridades: deudas y tarjetas/MSI, reglas de compensación versionadas/conciliación, metas/patrimonio, importadores por bancos, presupuestos/proyecciones, dashboards personalizables, notificaciones y análisis IA bajo autorización.

## Solución de problemas
- Si Windows no encuentra Python: abre terminal y prueba `py --version` o `python --version`. Instala Python si falta, abre de nuevo la terminal y repite.
- Si falla la instalación de dependencias, conserva el error de la consola. No deshabilites seguridad de Windows ni instales desde fuentes desconocidas.
- Si el puerto 8765 está ocupado, detén primero otro proceso de Hogar Local. No cambies el puerto sin cambiar también las comprobaciones del servidor.
- Si la interfaz no abre, confirma que la consola sigue ejecutándose y que la URL es http://127.0.0.1:8765 (http, no https).
