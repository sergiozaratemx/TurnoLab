# TurnoLab
Agenda local de citas | Sergio Ángel Juárez Zárate | UTSLP

## Docker Desktop · proyecto turnolab
Extrae el ZIP completo. Inicia Docker Desktop con contenedores Linux y Compose 2.20.2 o posterior. Haz doble clic en **Abrir con Docker.cmd** junto a compose.yaml. La primera compilación necesita Internet para descargar Python 3.12. También puedes abrir una terminal en esta carpeta y ejecutar

```sh
docker compose up -d --build --wait
docker compose ps
```

Abre http://127.0.0.1:18091 en la misma computadora. Elige **Crear cuenta** y sigue los pasos 1 a 4 de abajo con datos ficticios. La instalación inicia sin cuentas de práctica. El servidor escucha dentro del contenedor y solo se publica en la interfaz local de la computadora.

- **Pruebas** — `docker compose exec -T web python -m unittest -q` usa bases temporales.
- **Pausa y reanudación** — `docker compose stop` y `docker compose start`. Con la imagen ya construida puedes iniciar sin recompilar.
- **Diagnóstico** — `docker compose logs --tail 30 web`. Mantén libre el puerto 18091.
- **Datos** — SQLite guarda /data/turnolab.sqlite3 en el volumen turnolab_datos. Evita `docker compose down -v` porque elimina ese volumen. La base portátil, los perfiles de Google y el correo de Windows se mantienen separados. Docker muestra los avisos en vista previa. Para Google y Gmail usa los iniciadores específicos de Windows.

## Publicar la misma agenda de Docker

Con Docker Desktop abierto, ejecuta **Publicar Docker con Cloudflare.cmd** en la raíz. El conector de Windows dirige Cloudflare Tunnel a http://127.0.0.1:18091 y comprueba la página y el catálogo de espacios antes de mostrar la liga HTTPS. Solo se necesita un servidor y un volumen. Las cuentas y reservas creadas desde el teléfono también quedan en turnolab_datos.

Mantén la consola y Docker abiertos. Comparte la liga con cuidado y usa datos ficticios. Pulsa Ctrl+C para detener el túnel. La dirección cambia al volver a publicarlo. Si hay errores de conexión al puerto 7844, prueba otra red. Google y Gmail de Windows siguen separados. El iniciador Probar en celular.cmd es solo para la demostración aislada.

### Misma agenda por Wi-Fi

Con TurnoLab ya abierto en Docker, ejecuta **Docker en WiFi.cmd** en la raíz. El teléfono y la computadora deben usar la misma red privada de confianza y el mismo segmento /24. Abre la dirección que indica la consola. Este acceso HTTP en el puerto 18092 solo es para datos ficticios. Las operaciones se guardan en la base de Docker. Para retirar el acceso cierra esa consola. Si cambia la IP de la computadora, ejecuta otra vez el iniciador.

## Inicio rápido sin Docker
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

## Cómo presentar el proyecto en clase
1. Descarga el ZIP de GitHub con una cuenta con acceso o utiliza TurnoLab-Entrega.zip. Extrae todos los archivos en Windows x64. El profesor no necesita GitHub si recibe el ZIP por separado.
2. Dentro de TurnoLab, haz doble clic en **Abrir TurnoLab.cmd**. El iniciador elige un puerto disponible, inicia Python con SQLite y abre el navegador. Mantén la consola abierta. La base local conserva los datos. Al terminar cierra la consola.
3. Para mostrar la agenda en celulares usa **Probar en WiFi.cmd** con todos los equipos en la misma red privada de confianza. Windows puede pedir permiso para la red privada. Copia en el teléfono la dirección completa que aparece en la consola. Incluye el puerto y /dental-sonrisa. No uses 127.0.0.1 en el teléfono. Si se aísla a los usuarios de la red escolar, utiliza una red personal compartida.
4. Esa prueba usa otra base temporal. Emplea solo correos ficticios y claves de prueba, pues el acceso por Wi-Fi es HTTP. Para configurar tu propia clínica abre la dirección sin /dental-sonrisa, crea la cuenta de responsable y publica tu espacio. Comparte su enlace desde Administración. Al cerrar termina la prueba. Al abrir de nuevo se genera otra liga.
5. **Probar en celular.cmd** es una alternativa experimental con Internet y un túnel temporal de Cloudflare. En la primera ejecución descarga el conector oficial y verifica su huella. Si el dominio no responde, utiliza la prueba Wi-Fi. Ninguna de las dos pruebas móviles expone las cuentas locales ni usa el correo personal.

## Envío con Gmail sin contraseña de aplicación
En el proyecto de Google Cloud del cliente de escritorio habilita la API de Gmail. Agrega el remitente como usuario de prueba y ejecuta **Conectar Gmail.cmd**. El permiso gmail.send permite enviar mensajes, sin leer la bandeja. Elige el remitente en Google y acepta el permiso. Escribe s para probar los dos tipos de correo inmediatamente. La autorización se guarda cifrada con el usuario de Windows en %LOCALAPPDATA%/TurnoLab. No compartas la carpeta de credenciales. Si Google revoca el permiso, vuelve a conectar.
Reinicia **Abrir TurnoLab.cmd**. Usa una cuenta con correo real y una reserva nueva con más de 24 horas de anticipación. Mantén el servidor conectado para que la cola envíe los recordatorios. En modo de aula sin configuración se generan vistas previas. Gmail por OAuth tiene prioridad sobre SMTP.

## Google en una dirección HTTPS
La prueba local por Wi-Fi usa únicamente correo y contraseña. Para una dirección HTTPS propia y estable, configura en Google Cloud un cliente de tipo Aplicación web. Registra la URI exacta https://TU-DOMINIO/api/google/callback y descarga su JSON fuera del repositorio. En el proceso del servidor configura TURNOLAB_PUBLIC_ORIGIN con https://TU-DOMINIO y TURNOLAB_GOOGLE_WEB_JSON con la ruta absoluta del archivo. El proxy HTTPS debe conservar el Host original. No expongas el servidor con cuentas de aula ni publiques las credenciales. La prueba Wi-Fi sigue sin utilizar Google.

## Prueba personal en el teléfono con correo real
El iniciador **Abrir movil con Google.cmd** es independiente del modo de aula y de las demostraciones sin correo. En esta modalidad únicamente puede entrar la cuenta de Google que conectaste como remitente. Usa datos ficticios para la consulta. Requiere Internet y Windows x64.

1. Configura el cliente de escritorio, habilita Gmail y ejecuta **Conectar Gmail.cmd**. Crea también un cliente de tipo Aplicación web en Google Cloud. Almacena su JSON fuera del repositorio. El primer inicio móvil pide la ruta y guarda una copia cifrada con el perfil de Windows.
2. Ejecuta **Abrir movil con Google.cmd**. En Clientes, edita el cliente web y reemplaza la URI de redireccionamiento anterior por la que imprime la consola, incluida la terminación /api/google/callback. Guarda y pulsa Enter en la consola. Abre desde Safari o Chrome el enlace que termina en /dental-sonrisa. Si Google todavía no reconoce el cambio, espera y reintenta.
3. La dirección es temporal. No vuelvas a iniciar el túnel mientras el anterior esté activo. Cuando cambie, sustituye la URI en Google y desecha la liga anterior. Al terminar retira las URI temporales que ya no uses.
4. La base separada dental-mobile.sqlite3 se guarda en %LOCALAPPDATA%\TurnoLab. Mantén la consola abierta y la laptop conectada para procesar avisos. La confirmación se programa al reservar. Solo las reservas con más de 24 horas de anticipación programan recordatorio. Una cancelación elimina el aviso pendiente.
