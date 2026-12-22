# Plan por fases

Cada fase se trabaja en su propia rama y se integra con un pull request.
Al terminar una fase, el sistema queda usable.

| Fase | Contenido | Estado |
| --- | --- | --- |
| 1. Base | Cuentas del personal con roles, panel del personal, catálogos de niveles, carreras, periodos, materias y profesores; el vale elige materia y profesor del catálogo | Hecha |
| 2. Almacén e inventario | Pantalla del almacenista para preparar, entregar (asignando la máquina) y recibir; "Mis vales" para el alumno; existencias y movimientos | Hecha |
| 3. Bot de avisos | Telegram: vale nuevo, resumen de las 20:00, destinatarios administrables; WhatsApp después | Hecha |
| 4. Incidencias | Alta, seguimiento y tablero al estilo del formato de Excel; incidencia automática por material dañado o perdido | Hecha |
| 5. Horarios del taller | Clases por periodo y nivel, cierre de periodo, uso del taller por nivel | Hecha |
| 6. Máquinas y mantenimiento | Fichas, checklists de tornos, taladros fresadores y fresadoras, relojes por horas de uso, incidencia por punto en MAL | Hecha |
| 7. Cortes de administrador | Estadísticas, filtros por periodo, exportación a Excel y PDF | Hecha |

## Decisiones tomadas

- 2026-12-02: "Depurar horarios" significa que las materias pertenecen a un
  periodo y dejan de salir en la solicitud al cerrarlo.
- 2026-12-02: el alumno solo elige la materia; el almacenista asigna la máquina
  al entregar.
- 2026-12-02: avisos al teléfono del almacenista por Telegram; WhatsApp oficial
  después. Los destinatarios se dan de alta y de baja desde la app.

- 2026-12-03 (fase 2): el inventario empieza "sin conteo" para no frenar los
  préstamos. Cada material empieza a descontar cuando el almacenista registra
  su primer conteo. Se puede entregar menos de lo pedido. Lo dañado o perdido
  no regresa al inventario (en la fase 4 abrirá una incidencia sola). El
  alumno puede cancelar su vale solo mientras está pendiente.

- 2026-12-04 (fase 3): los avisos son texto simple. El aviso de vale nuevo
  se envía en segundo plano: si Telegram falla, el vale se guarda igual y el
  fallo queda en el historial de avisos. El token del bot vive fuera de Git
  (`telegram_token.txt` o variable `TELEGRAM_BOT_TOKEN`). Los destinatarios
  los administra el encargado; el almacenista solo los consulta. Guía:
  [AVISOS_TELEGRAM.md](AVISOS_TELEGRAM.md).

- 2026-12-21 (fase 4): entran a las incidencias el almacenista, el acceso
  especial y el encargado. Lo dañado y lo perdido de cada material abren una
  incidencia cada uno, con prioridad Media y sin responsable. Las incidencias no
  se borran: si no proceden, quedan en Bloqueado. Los daños anteriores a esta
  fase no generan incidencias. Se avisa por Telegram solo de las de prioridad
  Alta. Pendiente: fotos, exportar a Excel (fase 7) e incidencias desde un
  checklist (fase 6).

- 2026-12-21 (fase 5): los empalmes de profesor o de área avisan pero no impiden
  guardar, porque dos grupos pueden compartir el taller. El grupo se escribe a
  mano. Un periodo con material sin devolver se puede cerrar: los vales siguen
  abiertos. El alumno puede pedir material aunque su materia no tenga clase ese
  día. Solo el encargado cambia el horario; el profesor ve solo sus clases.
  Pendiente para la fase 6: registrar si la clase se impartió y las horas
  reales por máquina. Fuera por ahora: horario para alumnos.

- 2026-12-21 (ajuste a la fase 5): dos clases en la misma área a la misma hora no
  son empalme; solo se avisa cuando coincide el profesor. Las áreas son un
  catálogo que administra el encargado e incluye salones, que no suman horas de
  uso del taller.

- 2026-12-21 (fase 6): las tres columnas BIEN / MAL / OBSERVACIONES del Excel son
  tres revisiones en fechas distintas; aquí cada una es un checklist aparte. Las
  fresadoras usan la misma lista que los taladros fresadores y las soldadoras no
  llevan checklist. Cada punto en MAL abre una incidencia de prioridad Media; si
  es grave, sube a Alta y la máquina queda fuera de servicio. Si el punto ya
  tiene una abierta, se comenta en ella.
- 2026-12-21 (fase 6): las horas de uso son las de la clase del horario o, si el
  vale no coincide con una clase, el tiempo entre la entrega y la devolución.
  Dos alumnos en la misma máquina cuentan una vez. Se supone que toda clase se
  dio, salvo las marcadas. Los relojes van por horas, por días o por lo que
  ocurra primero, y empiezan vacíos: los intervalos los pone el encargado.
  Pendiente: fotos.

- 2026-12-21 (fase 7): el encargado ve los 9 reportes; el almacenista solo
  demanda, consumibles y adeudos; profesores y acceso especial no entran. Un
  corte se calcula al abrirlo: si se corrige un dato, cambia, y el Excel bajado
  queda como constancia. El nivel aplica a vales y horarios; máquinas,
  inventario e incidencias salen completos. Los días fuera de servicio se
  cuentan desde que se instala esta fase. El PDF se hace desde la impresión del
  navegador. Pendiente: envío automático del corte, fotos y cortes para
  profesores.

- 2026-12-21 (mejoras, entrega 1): el panel del personal se adapta al celular. El
  horario muestra un día a la vez y las tablas que no caben se ven como tarjetas.
  La dirección de la computadora se reconoce sola (`config/red.py`). Quedan fuera
  las pantallas de Administración de Django. Siguen la entrega 2, fotos en las
  incidencias, y la entrega 3, adeudos de alumnos.

- 2026-12-21 (mejoras, entrega 2): fotos en las incidencias, al crearlas y en cada
  seguimiento. Se guardan a 1600 px en la carpeta `fotos`, fuera de Git, y se
  entregan solo a quien tiene acceso a incidencias. No se borran.

- 2026-12-21 (mejoras, entrega 3): adeudos de alumnos. Se debe material, con un
  costo opcional como dato. Lo perdido crea el adeudo solo; lo dañado lo decide el
  almacenista. No bloquean pedir otro vale. Almacenista y encargado los agregan y
  saldan; solo el encargado los cancela. Lo perdido antes de esta entrega no
  genera adeudos.

## Preguntas abiertas

- ¿Cada cuántas horas o días toca cada mantenimiento? (faltan los intervalos)
- ¿Quiénes tendrán acceso especial?
- ¿Alumnos de TSU, Ingeniería y Centro de Capacitación también piden vales?
- ¿El servidor usa Windows o Linux y tiene salida a internet?
