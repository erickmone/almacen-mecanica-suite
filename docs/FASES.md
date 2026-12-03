# Plan por fases

Cada fase se trabaja en su propia rama y se integra con un pull request.
Al terminar una fase, el sistema queda usable.

| Fase | Contenido | Estado |
| --- | --- | --- |
| 1. Base | Cuentas del personal con roles, panel del personal, catálogos de niveles, carreras, periodos, materias y profesores; el vale elige materia y profesor del catálogo | Hecha (en revisión) |
| 2. Almacén e inventario | Pantalla del almacenista para preparar, entregar (asignando la máquina) y recibir; "Mis vales" para el alumno; existencias y movimientos | Hecha (en revisión) |
| 3. Bot de avisos | Telegram: vale nuevo, resumen de las 20:00, destinatarios administrables; WhatsApp después | Pendiente |
| 4. Incidencias | Alta, seguimiento y tablero al estilo del formato de Excel; incidencia automática por material dañado o perdido | Pendiente |
| 5. Horarios del taller | Clases por periodo y nivel, cierre de periodo, uso del taller por nivel | Pendiente |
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

## Preguntas abiertas

- ¿Qué significan las tres columnas BIEN / MAL / OBSERVACIONES de cada checklist?
- ¿La hoja de fresadoras lleva su propia lista? ¿Soldadura lleva checklist?
- Intervalos de mantenimiento: ¿por horas, por días o ambos?
- ¿Quiénes tendrán acceso especial?
- ¿Alumnos de TSU, Ingeniería y Centro de Capacitación también piden vales?
- ¿El servidor usa Windows o Linux y tiene salida a internet?
