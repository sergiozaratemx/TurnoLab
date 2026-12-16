# TurnoLab

Agenda de turnos para espacios de práctica y para profesionales que prestan servicios por cita. Incluye calendario, comprobantes PDF, cancelaciones y administración por espacio. Guarda los datos en SQLite. La agenda abarca desde hoy hasta 365 días adelante. Cambia de mes con las flechas o elige la fecha directamente. Solo se confirman horas futuras disponibles.

## Abrir en el salón

1. Extrae `el ZIP de TurnoLab` completo en una carpeta que puedas escribir.
2. Abre **Abrir TurnoLab.cmd**. La aplicación se abre en el navegador. Deja abierta la ventana de la terminal hasta que termine la exposición.
3. Selecciona **Crear cuenta** o usa las cuentas locales de práctica. La base `turnolab.sqlite3` se crea al primer arranque y conserva tus cambios al cerrar.

| Cuenta de práctica | Correo | Contraseña |
| --- | --- | --- |
| Usuario | `estudiante@turnolab.test` | `TurnoLab2026` |
| Administrador | `admin@turnolab.test` | `TurnoLab2026` |

El paquete incluye Python para Windows x64 y funciona sin Internet. Para correr desde el código con un Python ya instalado, ejecuta `python server.py --aula --abrir`. La opción `--aula` habilita cuentas ficticias de práctica y el servidor escucha únicamente en el equipo local.

## Recorrido para la exposición

1. Entra como **usuario** y pulsa **Reservar una cita**. Elige un espacio y un día en el calendario. Selecciona una hora y confirma. Abre **Descargar comprobante PDF** para enseñar folio, ubicación e instrucciones.
2. En **Mis reservas**, conserva una cita y cancela otra para enseñar el historial y la liberación del horario.
3. En **Crear espacio**, escribe un propósito, agrega nombre y dirección, y carga un logo. Al publicar se abre **Administración**, con los horarios del espacio y la acción Bloquear o Reabrir.
4. Para enseñar Administración de los laboratorios incorporados, sal y entra con `admin@turnolab.test`. Elige el día, revisa el resumen de cada espacio, bloquea un turno libre y vuélvelo a abrir.

## Arquitectura y pruebas

El navegador utiliza HTML, CSS y JavaScript y consume la API HTTP de Python. SQLite guarda cuentas, sesiones, espacios, reservas, cancelaciones y bloqueos. Una restricción única y una transacción garantizan que el mismo espacio, día y hora no se asignen dos veces. El servidor controla quién puede administrar cada espacio y acceder al comprobante PDF.

Con Python instalado, ejecuta `python -m unittest -v`. Desde el paquete portátil, puedes ejecutar `"Abrir TurnoLab.cmd" --prueba` en una terminal. Las pruebas usan una base temporal.

## Personalizar una agenda
En Administración selecciona el espacio y abre Personalizar agenda. Marca los días laborales, define apertura y cierre, indica ambas horas de comida o deja las dos vacías. Agrega servicios con duración (mínimo 5 minutos) y precio en pesos mexicanos. Usa Agregar fechas para vacaciones inclusivas. Guarda y revisa el calendario de cada servicio. Una agenda representa una sola capacidad simultánea. El horario se repite los días elegidos. Los cambios conservan las citas confirmadas. Los precios son informativos, sin cobro electrónico. En el resumen diario se muestran los turnos de referencia del primer servicio y todas las citas y bloqueos del espacio.

## Enlace del consultorio
En Crear espacio escribe una ruta opcional como dental-sonrisa o deja que se genere. En Administración elige el espacio y pulsa Copiar enlace. En el equipo de aula el enlace es local, por ejemplo http://127.0.0.1:8091/dental-sonrisa si registraste esa ruta. Al abrirla se muestra solo esa agenda. La dirección raíz sigue siendo el acceso general. No se incluye dominio ni alojamiento público.

## Correo de citas
El servidor genera una confirmación al reservar. Si faltan más de 24 horas, programa un recordatorio para 24 horas antes. Cancelar elimina los avisos pendientes. Las cuentas .test y las reservas sin configuración SMTP muestran ejemplos desplegables junto al folio y nunca se envían. Configurar el correo después no reenvía estas muestras.

Para activar el envío real, configura en el entorno del proceso TURNOLAB_SMTP_HOST, TURNOLAB_SMTP_USER, TURNOLAB_SMTP_PASSWORD y TURNOLAB_SMTP_FROM. TURNOLAB_SMTP_PORT usa 587 con STARTTLS por defecto o 465 con TLS directo. Reinicia el servidor. No incluyas contraseñas en el proyecto. Usa una cuenta real del paciente en lugar del correo de práctica. Los precios y datos clínicos no se incluyen en los mensajes.

Mantén el servidor encendido con conexión y zona horaria local correcta. La cola SQLite se revisa cada 15 segundos y después de confirmar. Si falla el proveedor se reintenta con espera creciente. Al reiniciar se recuperan avisos pendientes de citas futuras. Un mensaje ya entregado al proveedor no se puede retirar. La aplicación de aula no verifica la titularidad de la dirección de correo.

## Equipo de profesionales
Desde Administración elige la clínica, define sus servicios y usa Agregar profesional. El correo opcional vincula una cuenta ya registrada (una agenda por cuenta). Verifica la dirección antes de conceder acceso. Si se omite, la clínica gestiona ese horario. El profesional inicia sesión desde la página principal y abre Administración para personalizar sus días, horas, comida, vacaciones y bloqueos. Los servicios y precios se comparten en la clínica. Las citas de la agenda general anteriores al alta del primer médico siguen en el resumen general y no se reasignan automáticamente.

Desde el enlace de la clínica elige un profesional o Sin preferencia. El sistema asigna al azar entre quienes tengan libre todo el intervalo y confirma el nombre en el comprobante. En Mis reservas el titular puede dar de 1 a 5 estrellas una sola vez tras la hora de fin de una cita no cancelada. Se comprueba el horario, no la asistencia presencial.

