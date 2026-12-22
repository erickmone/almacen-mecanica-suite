# Avisos por Telegram: cómo configurarlos

Con esto, el almacenista recibe en su teléfono:

- **Vale nuevo:** en cuanto un alumno genera un vale (folio, alumno, materia,
  profesor, día de entrega y lista de material).
- **Resumen de las 20:00:** cuántos vales hay para entregar mañana, cuáles
  van atrasados y cuántos tienen material prestado sin devolver.
- **Incidencia de prioridad alta:** cuando se registra una, o cuando una que ya
  existía sube a prioridad alta.
- **Mantenimiento de máquinas:** cuando un reloj llega al 90 % y cuando vence.

Necesitas: Telegram instalado en el teléfono del almacenista y que la
computadora donde corre el sistema tenga salida a internet.

## Paso 1. Crear el bot (una sola vez, 5 minutos)

1. En Telegram, busca **@BotFather** (tiene palomita azul) y abre el chat.
2. Escribe `/newbot`.
3. Te pide un **nombre**. Ejemplo: `Almacén Mecánica`.
4. Te pide un **usuario** que termine en `bot`. Ejemplo:
   `almacen_mecanica_cetis_bot`. Si ya existe, prueba otro.
5. BotFather responde con un **token**, algo así:
   `7123456789:AAH...xyz`. Es la clave del bot: **no la compartas ni la
   subas a GitHub**. Quien la tenga puede mandar mensajes como tu bot.

## Paso 2. Poner el token en el servidor

La forma más fácil:

1. En la carpeta del sistema (donde está `manage.py`) crea un archivo de
   texto llamado **`telegram_token.txt`**.
2. Pega dentro el token, solo eso, en una línea. Guarda.
3. Reinicia el servidor (cierra `runserver` y vuélvelo a abrir).

Ese archivo ya está en `.gitignore`, así que Git no lo sube nunca.

Si prefieres una variable de entorno, usa `TELEGRAM_BOT_TOKEN`; si existe,
tiene prioridad sobre el archivo.

## Paso 3. Sacar el número de chat de cada persona

Telegram no deja mandarle mensajes a alguien que no ha abierto el bot, y
para escribirle necesitamos su **número de chat**.

1. La persona (por ejemplo, Marcelino) abre en su teléfono el enlace
   `t.me/<usuario_de_tu_bot>`, pulsa **Iniciar** y escribe cualquier cosa,
   por ejemplo `hola`.
2. En la computadora del sistema, con el entorno activado, ejecuta:

   ```bash
   python manage.py telegram_chats
   ```

3. Verás algo así:

   ```
   Bot: @almacen_mecanica_cetis_bot
   Número de chat    Nombre
   812345678         Marcelino Rodríguez
   ```

   Copia el número.

Si sale "Nadie le ha escrito al bot", pide que mande otro mensaje y vuelve a
ejecutar el comando (Telegram solo guarda los mensajes de las últimas horas).

Tip: si quieren que varios lean los avisos, crea un grupo de Telegram, agrega
el bot al grupo, escribe algo en el grupo y ejecuta el comando. El grupo sale
con un número negativo (por ejemplo `-1001234567890`); dalo de alta igual.

## Paso 4. Dar de alta al destinatario

1. Entra al panel del personal → **Avisos por Telegram** (o Administración →
   Destinatarios de avisos) → **Agregar**.
2. Escribe el nombre, pega el número de chat y marca qué recibe: aviso de
   vale nuevo, resumen de las 20:00, incidencias de prioridad alta,
   mantenimiento. Guarda.
3. En la lista, marca la casilla de la persona, elige la acción **Enviar
   mensaje de prueba** y pulsa **Ir**. Le debe llegar un "Hola" al teléfono.

Para dejar de mandarle avisos sin borrarlo, desmarca **Activo**.

Solo el **Encargado de talleres** (y el administrador) pueden agregar,
cambiar o quitar destinatarios. El almacenista los puede consultar.

## Paso 5. Programar el resumen de las 20:00

El resumen se manda con el comando:

```bash
python manage.py enviar_resumen
```

Ese mismo comando revisa los relojes de mantenimiento que van por días y
reintenta los avisos de mantenimiento que no se pudieron enviar.

Para que corra solo cada día a las 20:00:

### En Windows (Programador de tareas)

1. Crea un archivo `enviar_resumen.bat` en la carpeta del sistema, con esto
   (cambia la ruta por la tuya):

   ```bat
   cd /d C:\Almacen_Mecanica
   .venv\Scripts\python.exe manage.py enviar_resumen >> resumen.log 2>&1
   ```

2. Abre una terminal (cmd) y ejecuta (otra vez, con tu ruta):

   ```bat
   schtasks /Create /SC DAILY /ST 20:00 /TN "Resumen almacen" /TR "C:\Almacen_Mecanica\enviar_resumen.bat"
   ```

   O hazlo con ventanas: Programador de tareas → Crear tarea básica →
   Diariamente → 20:00 → Iniciar un programa → elige el `.bat`.

### En Linux (cron)

Ejecuta `crontab -e` y agrega una línea (con tu ruta):

```
0 20 * * * cd /ruta/al/sistema && .venv/bin/python manage.py enviar_resumen >> resumen.log 2>&1
```

## ¿No llegó un aviso?

Ve a Administración → **Historial de avisos**. Cada mensaje queda anotado
como **Enviado** o **Falló**, con el motivo en palabras simples:

| Motivo | Qué hacer |
| --- | --- |
| Falta la clave del bot | Revisa el paso 2 y reinicia el servidor |
| El token del bot no es válido | Copia otra vez el token de BotFather |
| No encuentra ese número de chat / bloqueó el bot | La persona debe abrir el bot y pulsar Iniciar |
| No hay conexión con Telegram | La computadora del sistema no tiene internet |

Aunque un aviso falle, **el vale del alumno siempre se guarda**.

## Después: WhatsApp

El envío pasa por una pieza "canal" (`avisos/canales.py`). Para WhatsApp se
agregará otro canal y en cada destinatario se podrá elegir Telegram o
WhatsApp, sin cambiar lo demás.
