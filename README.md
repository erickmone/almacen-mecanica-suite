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
| Panel del personal | `/personal/` | Almacenista, encargado, acceso especial, profesores |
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
3. Ejecuta `python manage.py migrate`.
4. Si aún no tienes cuenta, ejecuta `python manage.py createsuperuser`.

## Roles

Los roles son grupos que se crean solos al ejecutar `migrate`. Para dar acceso
a alguien: Administración → Usuarios → Agregar, y en su ficha elige el grupo.
Al asignar un grupo, la cuenta queda habilitada para el panel.

| Rol | Puede |
| --- | --- |
| Encargado de talleres | Todo: catálogos, usuarios, vales |
| Almacenista | Ver y atender vales, consultar catálogos y materiales |
| Acceso especial | Consultar catálogos (en la fase 4: incidencias) |
| Profesor | Consultar periodos y materias |

## Periodos y materias

Cada materia pertenece a un periodo: semestre (Bachillerato Tecnológico),
cuatrimestre (TSU e Ingeniería) o curso (Centro de Capacitación). El alumno solo
ve en su vale las materias de periodos vigentes. Al terminar el periodo (o al
cerrarlo con la acción "Cerrar periodos" en la lista de periodos) sus materias
dejan de salir, pero se conservan para los reportes.

Para el periodo nuevo: Periodos → Agregar, y en "Copiar materias de" elige el
periodo anterior. Luego quita o agrega las materias que cambien.

Mientras no haya ninguna materia vigente, el alumno escribe la materia a mano
para no bloquear los vales.

## Pruebas

```bash
python manage.py test
```

## Seguridad

- `db.sqlite3` no se sube al repositorio: tiene datos de alumnos.
- En la computadora del servidor define la variable `DJANGO_SECRET_KEY` con una
  clave propia; la que viene en el código es solo para desarrollo.
