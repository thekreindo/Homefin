# Homefin · Hogar Local v0.5.1

Aplicación local de finanzas personales y del hogar para Windows 11.

## Empezar

1. Clona el repositorio o descarga su código ZIP y extráelo en una carpeta privada.
2. Instala Python 3.10 o superior y ejecuta `Iniciar_Hogar.bat`.
3. Abre http://127.0.0.1:8765 en el navegador. Mantén abierta la consola.

Si actualizas desde v0.1, v0.2, v0.2.1, v0.2.2, v0.3 o v0.4, sigue primero las instrucciones de migración y respaldo en [LEEME.md](LEEME.md). Al trabajar con un clon, la carpeta de la aplicación es la raíz `Homefin`, donde está `app.py`.

## Documentación

- [Instalación, actualización, respaldo y limitaciones](LEEME.md)
- [Guía de primer uso y uso diario](GUIA_DE_USO.md)
- [Resultados y ejecución de pruebas](PRUEBAS.md)

## Novedades v0.5: uso diario

- Pantalla **Hoy** con saldo líquido, disponible estimado hasta el próximo ingreso programado, próximos pagos y acciones rápidas.
- Calendario con proyección diaria de liquidez y reglas de ingresos programados (15/fin de mes, cada 14 días, semanal, mensual).
- Navegación simplificada: Hoy, Movimientos, Calendario, Cuentas, Pareja y Más. Se conservan privacidad, cartuchos, presupuestos y aportaciones.
- Importador PDF local de BBVA débito con conciliación por totales, revisión de cargos/abonos, transferencias y vinculación de movimientos previos.
- Lector de BBVA crédito ajustado al diseño observado: campos del corte, compras a meses, pagos y cuotas finales; usa principal pendiente y cuota del banco cuando estén confirmados. Banamex requiere muestras reales.
- No se publica ningún estado de cuenta, base de datos ni archivo privado. Las proyecciones son estimaciones de compromisos registrados, no una garantía de dinero libre.

## Novedades v0.4: tarjetas de crédito

- Tarjetas personales y comunes como pasivos separados de la liquidez, límite y crédito disponible estimado.
- Lectura local de PDF de texto con sugerencias de campos y compras a meses según el formato universal mexicano; revisión obligatoria, sin guardar el archivo original.
- Estados de cuenta, fechas de corte y vencimiento, pago mínimo, mínimo con mensualidades, pago para no generar intereses y abonos vinculados.
- Proyección de MSI al centavo y de pagos fijos con intereses según importe indicado por el banco.
- Importación de cargos revisados, prevención de duplicados, saldo, gastos, calendario y referencias de financiación en Pareja.
- No hay conexión bancaria ni OCR; desde v0.5 se validó el formato observado de BBVA con documentos privados. Se requieren ejemplos de Banamex y de cualquier variante no reconocida. Las mensualidades proyectadas no son cargos reales ni se suman otra vez al presupuesto.

## Novedades v0.3: plan de pareja

- Objetivo de financiación mensual y por quincena, calculado a partir de recurrentes del hogar, presupuestos variables y metas de ahorro.
- Aportación proporcional por integrante, financiación efectiva, faltantes, excedentes y equilibrio de aportaciones.
- Presupuestos editables con gasto real por categoría, metas de reserva, fondos previos acordados y copia de planes entre meses.
- Proporciones salariales guardadas por mes e historial de financiación de seis meses.
- Migración aditiva con respaldo previo; no se crean pagos ni transferencias automáticos.

## Novedades v0.2.2

- Corregir el saldo inicial de una cuenta sin inventar ingresos o gastos.
- Conciliar el saldo actual mediante ajustes independientes, con historial y auditoría.
- Eliminar cuentas sin historial; archivar/restaurar las demás conservando saldos y movimientos.
- Reasignar reglas recurrentes sin transferir dinero ni modificar pagos históricos.
- Migración con respaldo previo, preservación de datos y control de acceso.

Se conservan los perfiles, privacidad individual, aportaciones proporcionales, cartuchos visuales y funciones de versiones anteriores. No expongas el servidor a Internet. La base de datos local, CSV reales y respaldos no deben subirse al repositorio.

Estado de verificación: 35 pruebas automatizadas aprobadas; la prueba visual completa y el arranque real en Windows 11 siguen pendientes.

## Corrección v0.5.1: Pareja
La vista muestra gasto común real aun sin presupuesto, distingue actividad de aportaciones y enlaza al ámbito Hogar. Permite reclasificar compras importadas sin duplicar operaciones ni cambiar saldos. No requiere migración adicional.
