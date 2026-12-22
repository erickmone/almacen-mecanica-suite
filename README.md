# Suite del Taller de Mecánica

Sistema web del almacén del taller de mecánica: vale electrónico para que los
alumnos pidan material y kits, y las herramientas del personal para atenderlos,
llevar inventario, horarios, mantenimiento de máquinas, incidencias y reportes.

Hecho con Django 5.2 y SQLite. Corre en la red local de la escuela.

El plan completo está en [docs/FASES.md](docs/FASES.md) y el diseño en el
documento [Suite del Taller de Mecánica: diseño](https://claude.ai/artifact/ULnqaEBPHA6vYFh8Ev2JTJ).

## Qué hay hoy

| Parte | Dirección | Quién la usa |
| --- | --- | --- |
| Inicio | `/` | Todos |
| Vale electrónico | `/alumnos/` | Alumnos (matrícula y contraseña) |
| Mis vales | `/vales/mis-vales/` | Alumnos: estado de sus vales y cancelar uno pendiente |
| Panel del personal | `/personal/` | Almacenista, encargado, acceso especial, profesores |
| Almacén: vales | `/almacen/` | Almacenista y encargado: preparar, entregar y recibir |
| Almacén: inventario | `/almacen/inventario/` | Almacenista y encargado: existencias y movimientos |
| Adeudos | `/adeudos/` | Almacenista y encargado: lo que un alumno debe reponer y el material sin devolver |
| Incidencias | `/incidencias/` | Almacenista, acceso especial y encargado: reportar problemas y darles seguimiento |
| Horarios del taller | `/horarios/` | Almacenista, acceso especial y encargado; el profesor ve solo sus clases |
| Máquinas y mantenimiento | `/maquinas/` | Almacenista, acceso especial y encargado: fichas, checklists, horas de uso y relojes |
| Cortes | `/cortes/` | Encargado: 9 reportes por fechas, nivel y área, con Excel y PDF. Almacenista: demanda, consumibles y adeudos |
| Avisos por Telegram | `/admin/avisos/` | Encargado: quién recibe avisos de vales nuevos, el resumen de las 20:00, las incidencias de prioridad alta y los mantenimientos. Guía: [docs/AVISOS_TELEGRAM.md](docs/AVISOS_TELEGRAM.md) |
| Administración | `/admin/` | Personal con rol (catálogos, vales, usuarios) |

## Instalar en una computadora nueva

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate    Linux/Mac: source .venv/bin/activate
pip install -r requirements.txt
python manage.py migrate
python manage.py createsuperuser      # tu cuenta de encargado
python manage.py runserver 0.0.0.0:8000
```

En una base de datos nueva, `migrate` carga solo el catálogo inicial de
secciones, materiales y kits (Torno, Taladro Fresador, Herramienta de Uso
General, Fresadora y Soldadura). Si alguna vez necesitas restaurarlo:

```bash
python manage.py cargar_materiales
```

El comando no duplica nada ni borra materiales que hayas agregado tú.

## Actualizar una instalación que ya funciona

`db.sqlite3` no viene en el repositorio porque tiene datos de alumnos. Para
conservar tus alumnos, vales y materiales, usa tu base de datos actual:

1. Haz una copia de `db.sqlite3` (por ejemplo `db_respaldo_2026-12-02.sqlite3`).
2. Pon tu `db.sqlite3` en la carpeta del código nuevo (junto a `manage.py`).
3. Ejecuta `pip install -r requirements.txt` (agrega `openpyxl`, que crea los
   archivos de Excel, y `Pillow`, que reduce las fotos) y después `python manage.py migrate`.
4. Si aún no tienes cuenta, ejecuta `python manage.py createsuperuser`.

## Entrar desde el celular

1. Conecta el celular a la misma red que la computadora.
2. Arranca con `python manage.py runserver 0.0.0.0:8000`.
3. En el celular abre `http://` seguido de la dirección de la computadora y
   `:8000`, por ejemplo `http://192.168.1.98:8000`.

La plataforma reconoce sola la dirección de la computadora al arrancar; si la red
cambia, detén el servidor y arráncalo otra vez. No edites `settings.py`. Si
necesitas otra dirección, crea `hosts_permitidos.txt` junto a `manage.py` y
escribe una por renglón. Ese archivo no se sube a GitHub.

## Roles

Los roles son grupos que se crean solos al ejecutar `migrate`. Para dar acceso
a alguien: Administración → Usuarios → Agregar, y en su ficha elige el grupo.
Al asignar un grupo, la cuenta queda habilitada para el panel.

| Rol | Puede |
| --- | --- |
| Encargado de talleres | Todo: cortes, catálogos, usuarios, vales, inventario, máquinas, incidencias, destinatarios de avisos |
| Almacenista | Atender vales, registrar y saldar adeudos, ver los cortes de demanda, consumibles y adeudos, llevar el inventario, reportar y atender incidencias, llenar checklists, corregir horas de uso, registrar mantenimientos, cambiar el estado de las máquinas, marcar clases no impartidas, consultar catálogos |
| Acceso especial | Reportar y atender incidencias, llenar checklists, consultar máquinas, horarios y catálogos |
| Profesor | Consultar periodos y materias, y sus propias clases en el horario |

## Periodos y materias

Cada materia pertenece a un periodo: semestre (Bachillerato Tecnológico),
cuatrimestre (TSU e Ingeniería) o curso (Centro de Capacitación). El alumno solo
ve en su vale las materias de periodos vigentes. Al terminar el periodo (o al
cerrarlo con la acción "Cerrar periodos" en la lista de periodos) sus materias
dejan de salir, pero se conservan para los reportes.

Para el periodo nuevo: Periodos → Agregar, y en "Copiar materias de" elige el
periodo anterior. También se copian sus clases del
horario. Luego quita o agrega lo que cambie.

Mientras no haya ninguna materia vigente, el alumno escribe la materia a mano
para no bloquear los vales.

## Atender vales (almacén)

En **Panel → Vales** están los vales en cuatro listas: por preparar, listos
para entregar, prestados y cerrados. Se busca por folio, matrícula o nombre.
Los que ya pasaron su día de entrega salen marcados como atrasados.

1. **Preparar**: al juntar el material, «Marcar como preparado».
2. **Entregar**: revisa cuántas unidades das de cada cosa (puedes dar menos
   o 0), elige la máquina donde trabajará el alumno y pulsa «Entregar».
3. **Recibir**: cuando el alumno regresa, anota cuántas unidades vuelven bien,
   dañadas o perdidas. Se puede recibir por partes; el vale se cierra solo
   cuando ya no queda nada pendiente.

Un vale pendiente o preparado también se puede cancelar.

## Adeudos de alumnos

En **Panel → Adeudos de alumnos** está lo que cada alumno debe reponer, con
buscador por matrícula, nombre o folio. Abajo sale el material prestado que aún
no regresa: se calcula de los vales y no hay que anotarlo.

- **Automáticos**: lo que se marca como perdido al recibir un vale crea su adeudo.
  Lo dañado no: si el alumno debe reponerlo, usa «Agregar adeudo» en ese vale.
- **Nuevo adeudo**: elige al alumno por matrícula y escribe qué debe, cuántos y por
  qué. El costo es solo un dato; el sistema no lleva pagos.
- **Saldar**: cuando lo repone. Si entregó una pieza nueva, súmala al inventario con
  una «Entrada».
- **Cancelar**: solo el encargado, escribiendo el motivo. Nada se borra.
- Un alumno con adeudos puede pedir material. El almacenista ve el aviso en la lista
  de vales y dentro del vale. El alumno los ve en «Mis vales».

## Inventario

Cada material empieza **sin conteo**: se presta normal, pero no se descuenta.
Para empezar a llevar su existencia, abre el material en **Inventario** y
registra un «Ajuste por conteo físico» con lo que hay en el anaquel. Desde ese
momento:

- Entregar un vale descuenta; la devolución en buen estado regresa.
- Lo dañado o perdido no regresa al almacén.
- Lo consumible (marca la casilla en el material) se descuenta al entregar y
  no se espera devolución.
- «Entrada» suma material nuevo, «Baja» retira material, y el «Ajuste» deja la
  existencia igual a lo que contaste.
- Si pones una existencia mínima, el material sale como «existencia baja».

Todo queda en **Movimientos**, con fecha, quién lo hizo y el vale. No se puede
entregar más de lo que hay en el almacén.

## Máquinas

El encargado da de alta las máquinas en **Administración → Máquinas** (tipo,
número y la sección de material con la que se usan, para que se sugieran al
entregar). Solo las máquinas **operativas** se pueden asignar en un vale; si
una está en mantenimiento o fuera de servicio, cámbiale el estado en su ficha.

En **Panel → Máquinas y mantenimiento** está la lista, y al abrir una máquina, su
ficha:

- **Checklist**: trae los puntos del formato de Excel de tornos, taladros
  fresadores y fresadoras. Hay que marcar BIEN o MAL en todos. Cada MAL abre una
  incidencia; si además es grave, avisa por Telegram y la máquina queda fuera de
  servicio. Los puntos se cambian en «Puntos de checklist» sin alterar las
  revisiones ya hechas.
- **Horas de uso**: salen de los vales con máquina asignada. Si el vale coincide
  con una clase del horario, cuentan las horas de esa clase; si no, el tiempo
  entre la entrega y la devolución. Se corrigen en el vale o en la ficha, y ahí
  mismo se anota el uso sin vale. Si el material regresa otro día, el sistema
  pide las horas.
- **Relojes de mantenimiento**: el encargado agrega cada tarea con «Agregar
  reloj», por horas de uso, por días o ambos, y puede copiarla a todas las
  máquinas del mismo tipo. Avisan por Telegram al 90 % y al vencer. Los que van
  por días se revisan con el resumen de las 20:00, así que ese comando debe estar
  programado. Con «Registrar mantenimiento» el reloj vuelve a cero.

## Incidencias

En **Panel → Incidencias** está el tablero, con los mismos datos del formato de
Excel: totales por estado y prioridad, incidencias cerradas por responsable y la
lista de registros, que se puede filtrar y buscar.

- **Nueva incidencia**: escribe qué pasó y elige la prioridad. Si quieres, la
  asignas a alguien y la ligas a una máquina, un material o un vale.
- **Seguimiento**: dentro de cada incidencia se cambia el estado, la prioridad o
  el responsable y se dejan comentarios. Todo queda en el historial. La fecha de
  resolución se guarda sola al pasarla a «Cerrado» y se quita al reabrirla.
- **Fotos**: hasta 5 al crear la incidencia y hasta 5 en cada seguimiento, con la
  cámara o de la galería. Se reducen solas y pierden los datos del celular, como
  el lugar donde se tomaron. No se borran y solo las ve quien entra a incidencias.
  Se guardan en la carpeta `fotos`, junto a `manage.py`.
- **Automáticas**: al recibir un vale, cada material dañado o perdido abre su
  incidencia, ligada al vale, al alumno y a la máquina. También cada punto en MAL
  de un checklist.
- Las incidencias no se borran. Si una no procede, márcala como «Bloqueado».

Entran el almacenista, el encargado y quien tenga el rol **Acceso especial**. Los
alumnos y los profesores no las ven.

## Horarios del taller

En **Panel → Horarios del taller** está la semana de lunes a sábado, con un
color por nivel y filtros por periodo, nivel, área y profesor.

- **En el celular** se ve un día a la vez y abre en el de hoy. Arriba se cambia de
  día; el número es cuántas clases hay.
- **Nueva clase**: elige materia, profesor, grupo, día, horas y áreas. Si la
  clase se da varios días, usa «Guardar y agregar otra» y cambia solo el día.
- **Empalmes**: si un profesor tiene dos clases a la misma hora, se guardan
  igual, pero salen marcadas con ⚠. Compartir área no es empalme.
- **Áreas y salones**: ahí se agregan o se cambian de nombre. En los salones,
  desmarca «Cuenta como uso del taller». Las áreas no se borran, se desactivan.
- **Clases del día**: marca las clases que no se dieron. Dejan de sumar horas de
  uso del taller y de las máquinas. Se puede deshacer.
- **Uso por nivel**: horas programadas y horas impartidas por semana de cada
  nivel, y horas en que el taller está ocupado cada día.
- **Periodos**: «Cerrar…» muestra las materias, las clases y los vales
  pendientes antes de confirmar. No se borra nada y se puede reabrir.
- En cada vale, el almacenista ve la hora y el grupo de la clase de ese día.

El encargado cambia el horario; el almacenista y el acceso especial lo
consultan. El profesor ve solo sus clases, si su cuenta está ligada a su nombre
en Administración → Profesores.

## Pruebas

```bash
python manage.py test
```

## Seguridad

- `db.sqlite3` no se sube al repositorio: tiene datos de alumnos.
- La carpeta `fotos` tampoco se sube. Al respaldar, copia `db.sqlite3` y `fotos`
  juntas.
- En la computadora del servidor define la variable `DJANGO_SECRET_KEY` con una
  clave propia; la que viene en el código es solo para desarrollo.
