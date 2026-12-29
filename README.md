# Homefin · Hogar Local v0.2

Aplicación local de finanzas personales y del hogar para Windows 11.

## Empezar

1. Clona el repositorio o descarga su código ZIP y extráelo en una carpeta privada.
2. Instala Python 3.10 o superior y ejecuta `Iniciar_Hogar.bat`.
3. Abre http://127.0.0.1:8765 en el navegador. Mantén abierta la consola.

Si actualizas desde v0.1, sigue primero las instrucciones de migración y respaldo en [LEEME.md](LEEME.md). Al trabajar con un clon, la carpeta de la aplicación es la raíz `Homefin`, donde está `app.py`.

## Documentación

- [Instalación, actualización, respaldo y limitaciones](LEEME.md)
- [Guía de primer uso y uso diario](GUIA_DE_USO.md)
- [Resultados y ejecución de pruebas](PRUEBAS.md)

## Novedades v0.2

- Gastos recurrentes fijos o variables y calendario financiero mensual.
- Confirmación y vinculación de pagos con prevención de duplicados.
- Compromisos pendientes y avisos internos.
- Migración aditiva de SQLite y respaldo verificado previo a la actualización.

La aplicación conserva los perfiles, privacidad individual, aportaciones proporcionales, cartuchos visuales y funciones de v0.1. No expongas el servidor a Internet. La base de datos local y los respaldos no deben subirse al repositorio.

Estado de verificación: seis pruebas automatizadas aprobadas; la prueba visual completa y el arranque real en Windows 11 siguen pendientes.
