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
| 6. Máquinas y mantenimiento | Fichas, checklists de tornos, taladros fresadores y fresadoras, relojes por horas de uso, incidencia por punto en MAL | Pendiente |
| 7. Cortes de administrador | Estadísticas, filtros por periodo, exportación a Excel y PDF | Pendiente |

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

## Preguntas abiertas

- ¿Qué significan las tres columnas BIEN / MAL / OBSERVACIONES de cada checklist?
- ¿La hoja de fresadoras lleva su propia lista? ¿Soldadura lleva checklist?
- Intervalos de mantenimiento: ¿por horas, por días o ambos?
- ¿Quiénes tendrán acceso especial?
- ¿Alumnos de TSU, Ingeniería y Centro de Capacitación también piden vales?
- ¿El servidor usa Windows o Linux y tiene salida a internet?
