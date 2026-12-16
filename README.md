# TurnoLab
Agenda local de citas | Sergio Ángel Juárez Zárate | UTSLP

## Inicio rápido
En Windows x64 descarga el ZIP del repositorio, extrae todo y abre **TurnoLab → Abrir TurnoLab.cmd**. Deja abierta la consola. Incluye Python portátil. En otros sistemas usa Python 3.12 desde la carpeta TurnoLab con `python3 server.py --aula --abrir`.

1. Selecciona **Crear cuenta**. Registra nombre, correo y contraseña de ocho caracteres o más.
2. Selecciona **Crear mi espacio** y publica el consultorio. Desde Administración agrega profesionales.
3. Cierra sesión. Registra otra cuenta con otro correo. En **Reservar una cita** busca el consultorio y selecciona profesional, día y hora. Confirma, descarga el PDF y consulta **Mis reservas**.
4. Entra de nuevo con la primera cuenta para administrar la agenda.

Los datos se conservan en la misma carpeta. El servidor es local. Usa datos ficticios en clase. El correo requiere configuración SMTP. Las pruebas usan datos temporales y se ejecutan dentro de TurnoLab con `"Abrir TurnoLab.cmd" --prueba`.

## Servicios opcionales
- Google Cloud → Google Auth Platform → Clientes → Aplicación de escritorio. Descarga el JSON fuera del repositorio. Abre Configurar Google.cmd y selecciona ese archivo. Usa el enlace 127.0.0.1 del iniciador en el navegador del sistema. La primera entrada con Google crea la cuenta. Las cuentas previas con contraseña conservan su acceso independiente.
- Gmail con verificación en dos pasos. Crea una contraseña de aplicación y ejecuta Configurar correo.cmd desde tu sesión normal de Windows. Reinicia TurnoLab. El archivo cifrado está en %LOCALAPPDATA%\TurnoLab. No distribuyas esa carpeta.
- Prueba una reserva nueva con correo real y más de 24 horas de anticipación. Mantén el servidor conectado para enviar los avisos. Los ejemplos previos no se envían retroactivamente.
