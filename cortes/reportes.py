"""Los cálculos de cada reporte.

Cada función recibe un ``Filtro`` y regresa un ``Reporte`` con sus cifras y
tablas. La pantalla, la hoja para imprimir y el Excel usan ese mismo resultado.
"""

from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import timedelta

from django.db.models import Count, F, Q, Sum
from django.urls import reverse
from django.utils import timezone

from adeudos.models import Adeudo
from horarios.models import Clase
from horarios.servicios import impartidas_por_nivel, sesiones_en_rango, sin_adornos
from incidencias.models import Incidencia
from incidencias.servicios import nombre_usuario
from maquinas.models import CambioEstado, Mantenimiento, Maquina, UsoMaquina
from maquinas.servicios import dias_por_estado, relojes_por_urgencia
from materiales.models import Material
from personal.roles import ENCARGADO, tiene_rol
from personal.tablas import Columna, Enlace, Tabla, formatear
from vales.models import DetalleVale, Vale

SIN_NIVEL = "Sin nivel"


@dataclass
class Definicion:
    clave: str
    titulo: str
    pregunta: str
    calcular: object
    # Filtros que sí cambian este reporte; los demás se avisan en pantalla.
    usa: tuple
    # Si también lo ve el almacenista.
    operativo: bool = False


@dataclass
class Reporte:
    definicion: Definicion
    filtro: object
    # (etiqueta, valor, tipo)
    cifras: list = field(default_factory=list)
    tablas: list = field(default_factory=list)
    notas: list = field(default_factory=list)

    @property
    def clave(self):
        return self.definicion.clave

    @property
    def titulo(self):
        return self.definicion.titulo

    @property
    def pregunta(self):
        return self.definicion.pregunta

    @property
    def alcance(self):
        return self.filtro.texto(self.definicion.usa)

    @property
    def cifras_texto(self):
        return [(etiqueta, formatear(valor, tipo)) for etiqueta, valor, tipo in self.cifras]

    @property
    def filtros_ignorados(self):
        """Los filtros elegidos que este reporte no toma en cuenta."""
        elegidos = {"nivel": self.filtro.nivel, "area": self.filtro.area}
        nombres = {"nivel": "nivel", "area": "área"}
        return [
            nombres[clave] for clave, valor in elegidos.items()
            if valor and clave not in self.definicion.usa
        ]


def _de_mayor_a_menor(filas, *columnas):
    """Ordena por esas columnas, de mayor a menor, y los empates por nombre."""
    return sorted(filas, key=lambda f: ([-(f[c] or 0) for c in columnas], str(f[0])))


def _detalles(filtro):
    """Renglones de los vales de esas fechas, nivel y área, sin los cancelados."""
    detalles = DetalleVale.objects.exclude(vale__estado=Vale.Estado.CANCELADO)
    detalles = filtro.por_nivel(detalles, "vale__")
    detalles = filtro.por_area(detalles, "material__seccion")
    return filtro.por_dia_de_vale(detalles).select_related(
        "material__seccion", "vale__alumno", "vale__materia_catalogo__periodo__nivel",
    )


def _nivel_de(vale):
    materia = vale.materia_catalogo
    return materia.nivel.nombre if materia else SIN_NIVEL


# =================================================================
# MATERIAL
# =================================================================

def usados(filtro):
    detalles = list(_detalles(filtro))

    def agrupar(clave):
        """{clave: [vales, unidades pedidas, entregadas, vales por material]}."""
        grupos = defaultdict(lambda: [set(), 0, 0, defaultdict(set)])
        for d in detalles:
            grupo = grupos[clave(d)]
            grupo[0].add(d.vale_id)
            grupo[1] += d.cantidad_solicitada
            grupo[2] += d.cantidad_entregada
            grupo[3][d.material].add(d.vale_id)
        return grupos

    def lo_mas_pedido(por_material):
        # Con su área: hay materiales con el mismo nombre en áreas distintas.
        m = min(por_material, key=lambda m: (-len(por_material[m]), m.nombre, m.pk))
        return f"{m.nombre} ({m.seccion.nombre})"

    materiales = _de_mayor_a_menor([
        [m.nombre, m.seccion.nombre, m.get_tipo_display(), len(vales), pedidas, entregadas]
        for m, (vales, pedidas, entregadas, _) in agrupar(lambda d: d.material).items()
    ], 3, 4)

    def resumen(titulo, encabezados, clave):
        n = len(encabezados)
        return Tabla(
            titulo,
            [Columna(e) for e in encabezados] + [
                Columna("Vales", "entero", barra=True),
                Columna("Unidades pedidas", "entero"),
                Columna("Lo más pedido"),
            ],
            _de_mayor_a_menor([
                [*nombres, len(vales), pedidas, lo_mas_pedido(por_material)]
                for nombres, (vales, pedidas, _, por_material) in agrupar(clave).items()
            ], n, n + 1),
        )

    return {
        "cifras": [
            ("Vales", len({d.vale_id for d in detalles}), "entero"),
            ("Unidades pedidas", sum(d.cantidad_solicitada for d in detalles), "entero"),
            ("Lo más pedido", materiales[0][0] if materiales else None, "texto"),
        ],
        "tablas": [
            Tabla("Materiales y kits", [
                Columna("Material"), Columna("Área"), Columna("Tipo"),
                Columna("Vales", "entero", barra=True),
                Columna("Unidades pedidas", "entero"),
                Columna("Unidades entregadas", "entero"),
            ], materiales),
            resumen("Por área", ["Área"], lambda d: (d.material.seccion.nombre,)),
            resumen(
                "Por materia", ["Materia", "Nivel"],
                lambda d: (d.vale.materia or "Sin materia", _nivel_de(d.vale)),
            ),
            resumen("Por nivel", ["Nivel"], lambda d: (_nivel_de(d.vale),)),
        ],
        "notas": ["Cada vale cuenta en su día de entrega. Los cancelados no cuentan."],
    }


def demanda(filtro):
    detalles = DetalleVale.objects.exclude(vale__estado=Vale.Estado.CANCELADO)
    detalles = filtro.por_area(detalles, "material__seccion")
    por_material = defaultdict(list)
    for material, dia, unidades in (
        filtro.por_dia_de_vale(detalles.filter(material__consumible=False))
        .order_by()
        .values("material", "dia")
        .annotate(unidades=Sum("cantidad_solicitada"))
        .values_list("material", "dia", "unidades")
    ):
        por_material[material].append((dia, unidades))

    prestadas = dict(
        DetalleVale.objects.filter(
            vale__estado__in=Vale.ESTADOS_PRESTADOS, consumible=False,
            material__in=por_material,
        )
        .order_by()
        .values("material")
        .annotate(unidades=Sum(
            F("cantidad_entregada") - F("cantidad_devuelta")
            - F("cantidad_danada") - F("cantidad_perdida")
        ))
        .values_list("material", "unidades")
    )

    con_conteo, sin_conteo = [], []
    materiales = Material.objects.select_related("seccion").in_bulk(por_material)
    for pk, dias in por_material.items():
        material = materiales[pk]
        # El día de mayor demanda; si hay empate, el más reciente.
        dia, maximo = max(dias, key=lambda d: (d[1], d[0]))
        if not material.lleva_conteo:
            sin_conteo.append([material.nombre, material.seccion.nombre, maximo, dia])
            continue
        fuera = prestadas.get(pk, 0)
        total = material.existencia + fuera
        con_conteo.append([
            material.nombre, material.seccion.nombre, maximo, dia,
            material.existencia, fuera, total, max(maximo - total, 0),
            sum(unidades > total for _, unidades in dias),
        ])

    return {
        "cifras": [
            ("Materiales que no alcanzaron", sum(f[7] > 0 for f in con_conteo), "entero"),
            ("Unidades que faltaron", sum(f[7] for f in con_conteo), "entero"),
            ("Materiales sin conteo", len(sin_conteo), "entero"),
        ],
        "tablas": [
            Tabla("Lo pedido contra lo que hay", [
                Columna("Material"), Columna("Área"),
                Columna("Máximo pedido en un día", "entero"), Columna("Ese día fue", "fecha"),
                Columna("En almacén hoy", "entero"), Columna("Prestadas hoy", "entero"),
                Columna("Total que hay", "entero"),
                Columna("Faltan", "entero", barra=True),
                Columna("Días que no alcanzó", "entero"),
            ], _de_mayor_a_menor(con_conteo, 7, 8, 2)),
            Tabla("Sin conteo en el inventario", [
                Columna("Material"), Columna("Área"),
                Columna("Máximo pedido en un día", "entero"), Columna("Ese día fue", "fecha"),
            ], _de_mayor_a_menor(sin_conteo, 2),
                vacio="Todo lo que se pidió ya tiene conteo.",
                nota="No se sabe si alcanzan hasta registrar cuántos hay."),
        ],
        "notas": [
            "Suma todo lo pedido para un mismo día, aunque haya sido en clases distintas.",
            "Se compara con las unidades que hay hoy: las del almacén más las prestadas.",
            "Los consumibles tienen su propio reporte.",
        ],
    }


def danos(filtro):
    detalles = list(_detalles(filtro).order_by("-dia", "-vale_id"))
    malos = [d for d in detalles if d.cantidad_danada or d.cantidad_perdida]

    materiales = defaultdict(lambda: [0, 0, 0])
    for d in detalles:
        suma = materiales[d.material]
        suma[0] += d.cantidad_danada
        suma[1] += d.cantidad_perdida
        suma[2] += d.cantidad_entregada

    # «5.º A», «5° A» y «5a» son el mismo grupo; se muestra como se escribió.
    grupos = {}
    for d in malos:
        nombre = d.vale.alumno.grupo or "Sin grupo"
        grupo = grupos.setdefault(sin_adornos(nombre), [nombre, set(), 0, 0])
        grupo[1].add(d.vale_id)
        grupo[2] += d.cantidad_danada
        grupo[3] += d.cantidad_perdida

    danadas = sum(d.cantidad_danada for d in malos)
    perdidas = sum(d.cantidad_perdida for d in malos)
    return {
        "cifras": [
            ("Unidades dañadas", danadas, "entero"),
            ("Unidades perdidas", perdidas, "entero"),
            ("Vales con daño o pérdida", len({d.vale_id for d in malos}), "entero"),
        ],
        "tablas": [
            Tabla("Por material", [
                Columna("Material"), Columna("Área"),
                Columna("Dañadas", "entero"), Columna("Perdidas", "entero"),
                Columna("Total", "entero", barra=True),
                Columna("Entregadas", "entero"), Columna("De cada 100 entregadas", "dias"),
            ], _de_mayor_a_menor([
                [m.nombre, m.seccion.nombre, d, p, d + p, e, 100 * (d + p) / e if e else None]
                for m, (d, p, e) in materiales.items() if d + p
            ], 4)),
            Tabla("Por grupo", [
                Columna("Grupo"), Columna("Vales", "entero"),
                Columna("Dañadas", "entero"), Columna("Perdidas", "entero"),
                Columna("Total", "entero", barra=True),
            ], _de_mayor_a_menor([
                [nombre, len(vales), d, p, d + p] for nombre, vales, d, p in grupos.values()
            ], 4)),
            Tabla("Detalle", [
                Columna("Vale"), Columna("Día", "fecha"), Columna("Alumno"), Columna("Grupo"),
                Columna("Material"), Columna("Dañadas", "entero"), Columna("Perdidas", "entero"),
            ], [
                [_enlace_vale(d.vale), d.dia, str(d.vale.alumno), d.vale.alumno.grupo,
                 d.material.nombre, d.cantidad_danada, d.cantidad_perdida]
                for d in malos
            ]),
        ],
        "notas": [
            "Cada daño cuenta en el día de entrega de su vale. "
            "El grupo es el que el alumno tiene hoy en su registro.",
        ],
    }


def _enlace_vale(vale):
    return Enlace(str(vale), reverse("almacen:vale", args=[vale.pk]))


MESES = "ene feb mar abr may jun jul ago sep oct nov dic".split()

# Con menos días de historia, el ritmo de gasto no dice nada útil.
DIAS_PARA_ESTIMAR = 7


def consumibles(filtro):
    entregados = filtro.por_area(
        DetalleVale.objects.filter(consumible=True, vale__fecha_entrega__isnull=False),
        "material__seccion",
    )
    gasto = defaultdict(Counter)
    primera = None
    for material, momento, unidades in entregados.values_list(
        "material", "vale__fecha_entrega", "cantidad_entregada",
    ):
        fecha = timezone.localdate(momento)
        primera = min(primera or fecha, fecha)
        if filtro.desde <= fecha <= filtro.hasta and unidades:
            gasto[material][fecha.year, fecha.month] += unidades

    # El ritmo se mide desde que hay entregas registradas, no desde antes.
    dias = 0
    if primera:
        dias = (min(filtro.hasta, filtro.hoy) - max(filtro.desde, primera)).days + 1

    meses = sorted({mes for por_mes in gasto.values() for mes in por_mes})
    materiales = filtro.por_area(
        Material.objects.filter(Q(consumible=True, activo=True) | Q(pk__in=gasto)), "seccion",
    ).select_related("seccion")
    filas = []
    for m in materiales:
        total = sum(gasto[m.pk].values())
        alcanza = None
        if total and m.lleva_conteo and dias >= DIAS_PARA_ESTIMAR:
            alcanza = int(m.existencia * dias / total)
        reponer = m.lleva_conteo and (m.stock_bajo or m.existencia == 0)
        filas.append([
            m.nombre, m.seccion.nombre,
            *(gasto[m.pk][mes] for mes in meses),
            total,
            m.existencia if m.lleva_conteo else "Sin conteo",
            m.stock_minimo or None,
            alcanza,
            "Sí" if reponer else "No" if m.lleva_conteo else None,
        ])
    n = len(meses)
    return {
        "cifras": [
            ("Unidades gastadas", sum(f[2 + n] for f in filas), "entero"),
            ("Consumibles por reponer", sum(f[6 + n] == "Sí" for f in filas), "entero"),
        ],
        "tablas": [Tabla("Gasto por mes y existencias", [
            Columna("Material"), Columna("Área"),
            *(Columna(f"{MESES[mes - 1]} {anio}", "entero") for anio, mes in meses),
            Columna("Gastado", "entero", barra=True),
            Columna("En almacén hoy", "entero"), Columna("Mínimo", "entero"),
            Columna("Alcanza para (días)", "entero"), Columna("Reponer"),
        ], _de_mayor_a_menor(filas, 2 + n),
            vacio="No hay materiales marcados como consumibles. "
                  "Se marcan en Inventario, dentro de cada material.")],
        "notas": [
            "«Alcanza para» supone que se sigue gastando al ritmo de estas fechas; "
            f"necesita al menos {DIAS_PARA_ESTIMAR} días de historia.",
            "«Reponer» dice Sí cuando no queda ninguno o hay menos del mínimo.",
        ],
    }


def _adeudos_registrados(filtro):
    """Lo que falta reponer: lo perdido y lo que el almacén anotó a mano."""
    pendientes = filtro.por_nivel(
        Adeudo.objects.filter(estado=Adeudo.Estado.PENDIENTE), "vale__",
    )
    return filtro.por_area(pendientes, "material__seccion").select_related(
        "alumno", "vale",
    ).order_by("fecha", "id")


def adeudos(filtro):
    detalles = filtro.por_nivel(
        DetalleVale.objects.filter(vale__estado__in=Vale.ESTADOS_PRESTADOS), "vale__",
    )
    detalles = filtro.por_area(detalles, "material__seccion").select_related(
        "material", "vale__alumno", "vale__materia_catalogo__periodo__nivel",
    ).order_by("vale__fecha_entrega", "vale_id", "id")

    filas, grupos, alumnos = [], {}, set()
    for d in detalles:
        if not d.cantidad_pendiente:
            continue
        vale, alumno = d.vale, d.vale.alumno
        entrega = timezone.localdate(vale.fecha_entrega) if vale.fecha_entrega else None
        filas.append([
            f"{alumno.nombre} {alumno.apellido_paterno} {alumno.apellido_materno}".strip(),
            alumno.matricula, alumno.grupo, _nivel_de(vale), _enlace_vale(vale),
            d.material.nombre, d.cantidad_pendiente, entrega,
            (filtro.hoy - entrega).days if entrega else None,
        ])
        alumnos.add(alumno.pk)
        nombre = alumno.grupo or "Sin grupo"
        grupo = grupos.setdefault(sin_adornos(nombre), [nombre, set(), 0])
        grupo[1].add(alumno.pk)
        grupo[2] += d.cantidad_pendiente

    registrados = [
        [
            f"{a.alumno.nombre} {a.alumno.apellido_paterno} {a.alumno.apellido_materno}".strip(),
            a.alumno.matricula, a.alumno.grupo,
            Enlace(str(a), reverse("adeudos:detalle", args=[a.pk])),
            a.concepto, a.cantidad, a.get_motivo_display(), a.costo, a.fecha,
        ]
        for a in _adeudos_registrados(filtro)
    ]

    return {
        "cifras": [
            ("Alumnos con material", len(alumnos), "entero"),
            ("Unidades sin devolver", sum(f[6] for f in filas), "entero"),
            ("De días anteriores", sum(f[6] for f in filas if f[8]), "entero"),
            ("Unidades por reponer", sum(f[5] for f in registrados), "entero"),
        ],
        "tablas": [
            Tabla("Por alumno", [
                Columna("Alumno"), Columna("Matrícula"), Columna("Grupo"), Columna("Nivel"),
                Columna("Vale"), Columna("Material"), Columna("Debe", "entero"),
                Columna("Entregado el", "fecha"), Columna("Días", "entero", barra=True),
            ], filas, vacio="Nadie debe material."),
            Tabla("Por grupo", [
                Columna("Grupo"), Columna("Alumnos", "entero"),
                Columna("Unidades sin devolver", "entero", barra=True),
            ], _de_mayor_a_menor([[n, len(a), u] for n, a, u in grupos.values()], 2),
                vacio="Nadie debe material."),
            Tabla("Por reponer", [
                Columna("Alumno"), Columna("Matrícula"), Columna("Grupo"), Columna("Adeudo"),
                Columna("Qué debe"), Columna("Cantidad", "entero"), Columna("Motivo"),
                Columna("Costo", "dinero"), Columna("Desde", "fecha"),
            ], registrados, vacio="No hay adeudos pendientes."),
        ],
        "notas": [
            "Muestra lo que falta por devolver y por reponer hoy, sin importar las fechas elegidas.",
            "Los adeudos sin vale no tienen nivel, y los escritos a mano no tienen área: "
            "no salen al usar esos filtros.",
        ],
    }


# =================================================================
# TALLER Y MÁQUINAS
# =================================================================

def _minuto(hora):
    return hora.hour * 60 + hora.minute


def _ocupacion(sesiones, filtro):
    """Horas en que hubo al menos una clase, y qué parte de cada hora del día.

    Dos clases al mismo tiempo cuentan una vez.
    """
    por_fecha = defaultdict(set)
    for clase, fecha, no_dada in sesiones:
        if not no_dada:
            por_fecha[fecha].update(range(_minuto(clase.hora_inicio), _minuto(clase.hora_fin)))
    ocupados = Counter()
    for fecha, minutos in por_fecha.items():
        for minuto in minutos:
            ocupados[fecha.weekday(), minuto // 60] += 1

    # Cuántos lunes, martes... hubo dentro de algún periodo con clases.
    dias = Counter()
    periodos = {clase.materia.periodo for clase, _, _ in sesiones}
    if periodos:
        fecha = max(filtro.desde, min(p.fecha_inicio for p in periodos))
        while fecha <= min(filtro.hasta, filtro.hoy):
            if any(p.fecha_inicio <= fecha <= p.fecha_fin for p in periodos):
                dias[fecha.weekday()] += 1
            fecha += timedelta(days=1)

    horas = [hora for _, hora in ocupados]
    filas = [
        [f"{hora:02d}:00 a {hora + 1:02d}:00"] + [
            ocupados[dia, hora] / 60 / dias[dia] if dias[dia] else 0 for dia in Clase.Dia.values
        ]
        for hora in range(min(horas), max(horas) + 1)
    ] if horas else []
    return sum(ocupados.values()) / 60, filas


def taller(filtro):
    sesiones = sesiones_en_rango(
        *filtro.fechas, periodo=filtro.periodo, nivel=filtro.nivel, hoy=filtro.hoy,
    )
    niveles = impartidas_por_nivel(sesiones)
    impartidas = sum(n["impartidas"] for n in niveles)
    ocupado, por_hora = _ocupacion(sesiones, filtro)
    no_dadas = sorted(
        ((fecha, clase, s) for clase, fecha, s in sesiones if s),
        key=lambda x: (x[0], x[1].hora_inicio), reverse=True,
    )
    return {
        "cifras": [
            ("Horas impartidas", impartidas, "horas"),
            ("Horas no impartidas", sum(n["no_impartidas"] for n in niveles), "horas"),
            ("Taller ocupado", ocupado, "horas"),
        ],
        "tablas": [
            Tabla("Horas por nivel", [
                Columna("Nivel"), Columna("Clases", "entero"),
                Columna("Programadas", "horas"), Columna("No impartidas", "horas"),
                Columna("Impartidas", "horas", barra=True), Columna("Del total", "porcentaje"),
            ], [
                [n["nivel"].nombre, n["clases"], n["programadas"], n["no_impartidas"],
                 n["impartidas"], n["impartidas"] / impartidas if impartidas else 0]
                for n in niveles
            ], vacio="No hubo clases en el taller en estas fechas."),
            Tabla(
                "Ocupación por día y hora",
                [Columna("Hora"), *(Columna(dia, "calor") for dia in Clase.Dia.labels)],
                por_hora,
                vacio="No hubo clases en el taller en estas fechas.",
                nota="Qué parte de esa hora estuvo ocupado el taller. 100% = todas las semanas.",
            ),
            Tabla("Clases que no se dieron", [
                Columna("Fecha", "fecha"), Columna("Clase"), Columna("Profesor"),
                Columna("Horas", "horas"), Columna("Motivo"),
            ], [
                [fecha, str(clase), clase.profesor.nombre, clase.horas, s.motivo]
                for fecha, clase, s in no_dadas
            ], vacio="Ninguna clase se marcó como no impartida."),
        ],
        "notas": [
            "Se supone que toda clase se dio, salvo las marcadas en «Clases del día». "
            "Solo cuentan los días que ya llegaron y las clases que usan el taller.",
            "«Taller ocupado» cuenta una sola vez las clases que son a la misma hora.",
        ],
    }


def maquinas(filtro):
    usos = {
        u["maquina"]: u
        for u in UsoMaquina.objects.filter(anulado=False, fecha__range=filtro.fechas)
        .order_by()
        .values("maquina")
        .annotate(suma=Sum("horas"), dias=Count("fecha", distinct=True, filter=Q(horas__gt=0)))
    }
    vales = dict(
        UsoMaquina.objects.filter(anulado=False, fecha__range=filtro.fechas)
        .order_by()
        .values("maquina")
        .annotate(total=Count("vales", distinct=True))
        .values_list("maquina", "total")
    )
    lista = filtro.por_area(
        Maquina.objects.filter(Q(activa=True) | Q(pk__in=usos)), "seccion",
    ).con_horas()
    filas, tipos = [], defaultdict(lambda: [0, 0, 0])
    for m in lista:
        uso = usos.get(m.pk, {"suma": 0, "dias": 0})
        filas.append([
            str(m), m.get_estado_display(), uso["suma"], uso["dias"], vales.get(m.pk, 0),
            m.horas_totales,
        ])
        tipo = tipos[m.get_tipo_display()]
        tipo[0] += 1
        tipo[1] += uso["suma"]
        tipo[2] += not uso["suma"]
    filas = _de_mayor_a_menor(filas, 2)
    return {
        "cifras": [
            ("Horas de uso", sum(f[2] for f in filas), "horas"),
            ("La que más trabajó", filas[0][0] if filas and filas[0][2] else None, "texto"),
            ("Máquinas sin uso", sum(not f[2] for f in filas), "entero"),
        ],
        "tablas": [
            Tabla("Por máquina", [
                Columna("Máquina"), Columna("Estado hoy"),
                Columna("Horas de uso", "horas", barra=True),
                Columna("Días con uso", "entero"), Columna("Vales", "entero"),
                Columna("Horas en total", "horas"),
            ], filas, vacio="Aún no hay máquinas dadas de alta."),
            Tabla("Por tipo", [
                Columna("Tipo"), Columna("Máquinas", "entero"),
                Columna("Horas de uso", "horas", barra=True),
                Columna("Horas por máquina", "horas"), Columna("Sin uso", "entero"),
            ], _de_mayor_a_menor([
                [tipo, cuantas, horas, horas / cuantas, sin_uso]
                for tipo, (cuantas, horas, sin_uso) in tipos.items()
            ], 2), vacio="Aún no hay máquinas dadas de alta."),
        ],
        "notas": [
            "Dos alumnos en la misma máquina y clase cuentan una vez. "
            "«Horas en total» son todas las que lleva la máquina, no solo las de estas fechas.",
        ],
    }


def mantenimiento(filtro):
    hechos = filtro.por_area(
        Mantenimiento.objects.filter(fecha__range=filtro.fechas), "maquina__seccion",
    ).select_related("maquina")
    por_reloj = Counter(hechos.order_by().values_list("reloj", flat=True))
    relojes = relojes_por_urgencia(**({"maquina__seccion": filtro.area} if filtro.area else {}))

    Estado = Maquina.Estado
    dias = dias_por_estado(*filtro.fechas)
    paradas = []
    for m in filtro.por_area(Maquina.objects.filter(activa=True), "seccion"):
        suma = dias.get(m.pk, {})
        fuera, taller = suma.get(Estado.FUERA_SERVICIO, 0), suma.get(Estado.MANTENIMIENTO, 0)
        if fuera or taller or m.estado != Estado.OPERATIVA:
            paradas.append([str(m), m.get_estado_display(), fuera, taller, fuera + taller])

    notas = ["Los relojes muestran cómo están hoy; lo hecho y los días, lo de las fechas elegidas."]
    primero = CambioEstado.objects.first()
    if primero and timezone.localdate(primero.desde) > filtro.desde:
        notas.append(
            "Los días sin operar se cuentan desde el "
            f"{timezone.localdate(primero.desde):%d/%m/%Y}, cuando empezó a guardarse el "
            "historial de estados."
        )
    return {
        "cifras": [
            ("Mantenimientos hechos", len(hechos), "entero"),
            ("Vencidos hoy", sum(r.nivel == r.Nivel.VENCIDO for r in relojes), "entero"),
            ("Por vencer", sum(r.nivel == r.Nivel.POR_VENCER for r in relojes), "entero"),
            ("Días fuera de servicio", sum(f[2] for f in paradas), "dias"),
        ],
        "tablas": [
            Tabla("Relojes", [
                Columna("Máquina"), Columna("Tarea"), Columna("Toca"),
                Columna("Avance", "porcentaje", barra=True), Columna("Estado"),
                Columna("Último", "fecha"), Columna("Hechos en estas fechas", "entero"),
            ], [
                [str(r.maquina), r.tarea, r.intervalo, r.porcentaje / 100, r.nivel.label,
                 timezone.localdate(r.desde), por_reloj[r.pk]]
                for r in relojes
            ], vacio="Aún no hay relojes de mantenimiento."),
            Tabla("Mantenimientos hechos", [
                Columna("Fecha", "fecha"), Columna("Máquina"), Columna("Tarea"),
                Columna("Horas desde el anterior", "horas"), Columna("Quién lo hizo"),
                Columna("Notas"),
            ], [
                [m.fecha, str(m.maquina), m.tarea, m.horas_uso, m.realizado_por, m.notas]
                for m in hechos
            ], vacio="No se registró ninguno en estas fechas."),
            Tabla("Días sin operar", [
                Columna("Máquina"), Columna("Estado hoy"),
                Columna("Fuera de servicio", "dias"), Columna("En mantenimiento", "dias"),
                Columna("Total", "dias", barra=True),
            ], _de_mayor_a_menor(paradas, 4),
                vacio="Todas las máquinas estuvieron operativas."),
        ],
        "notas": notas,
    }


# =================================================================
# INCIDENCIAS
# =================================================================

def incidencias(filtro):
    Estado = Incidencia.Estado
    # fecha_apertura__date usa la zona horaria de la escuela.
    lista = list(
        Incidencia.objects.filter(fecha_apertura__date__range=filtro.fechas)
        .select_related("asignado_a", "maquina")
    )

    def dias_de_cierre(grupo):
        dias = [
            (i.fecha_resolucion - i.fecha_apertura).total_seconds() / 86400
            for i in grupo if i.estado == Estado.CERRADO and i.fecha_resolucion
        ]
        return sum(dias) / len(dias) if dias else None

    def tabla(titulo, encabezado, clave, orden=None):
        grupos = defaultdict(list)
        for i in lista:
            grupos[clave(i)].append(i)
        filas = []
        for nombre, grupo in grupos.items():
            estados = Counter(i.estado for i in grupo)
            filas.append([
                nombre, len(grupo), *(estados[e] for e in Estado.values), dias_de_cierre(grupo),
            ])
        filas = (
            sorted(filas, key=lambda f: orden.index(f[0])) if orden
            else _de_mayor_a_menor(filas, 1)
        )
        return Tabla(titulo, [
            Columna(encabezado), Columna("Total", "entero", barra=True),
            *(Columna(e, "entero") for e in Estado.labels),
            Columna("Días en cerrarse", "dias"),
        ], filas, vacio="No se abrió ninguna incidencia en estas fechas.")

    pendientes = sum(i.estado in (Estado.SIN_EMPEZAR, Estado.EN_PROCESO) for i in lista)
    return {
        "cifras": [
            ("Abiertas en estas fechas", len(lista), "entero"),
            ("Siguen sin resolver", pendientes, "entero"),
            ("Cerradas", sum(i.estado == Estado.CERRADO for i in lista), "entero"),
            ("Días en cerrarse (promedio)", dias_de_cierre(lista), "dias"),
        ],
        "tablas": [
            tabla(
                "Por prioridad", "Prioridad", lambda i: i.get_prioridad_display(),
                orden=Incidencia.Prioridad.labels,
            ),
            tabla("Por responsable", "Responsable", lambda i: nombre_usuario(i.asignado_a)),
            tabla(
                "Por máquina", "Máquina",
                lambda i: str(i.maquina) if i.maquina else "Sin máquina",
            ),
            tabla("Por origen", "Origen", lambda i: i.get_origen_display()),
        ],
        "notas": ["Cuenta las que se abrieron en estas fechas, con el estado que tienen hoy."],
    }


# =================================================================
# LISTA DE REPORTES
# =================================================================

REPORTES = {
    d.clave: d for d in [
        Definicion(
            "usados", "Más usados",
            "Qué materiales y kits se piden más, por área, materia y nivel.",
            usados, ("fechas", "nivel", "area"),
        ),
        Definicion(
            "demanda", "Demanda contra existencias",
            "Qué se pidió en un mismo día más de lo que hay. Sirve para la requisición.",
            demanda, ("fechas", "area"), operativo=True,
        ),
        Definicion(
            "danos", "Daños y pérdidas",
            "Qué se rompe o se pierde más, y en qué grupos.",
            danos, ("fechas", "nivel", "area"),
        ),
        Definicion(
            "consumibles", "Consumibles",
            "Cuánto se gasta por mes y para cuánto tiempo alcanza.",
            consumibles, ("fechas", "area"), operativo=True,
        ),
        Definicion(
            "taller", "Uso del taller",
            "Horas de clase por nivel y ocupación por día y hora.",
            taller, ("fechas", "nivel"),
        ),
        Definicion(
            "maquinas", "Horas por máquina",
            "Cuáles trabajan más y cuáles casi no se usan.",
            maquinas, ("fechas", "area"),
        ),
        Definicion(
            "mantenimiento", "Mantenimiento",
            "Lo hecho, lo vencido y los días fuera de servicio.",
            mantenimiento, ("fechas", "area"),
        ),
        Definicion(
            "incidencias", "Incidencias",
            "Por prioridad, responsable, máquina y origen, y cuánto tardan en cerrarse.",
            incidencias, ("fechas",),
        ),
        Definicion(
            "adeudos", "Adeudos",
            "Alumnos con material sin devolver o por reponer hoy.",
            adeudos, ("nivel", "area"), operativo=True,
        ),
    ]
}


def permitidos(usuario):
    """Los reportes que puede ver, en orden. El encargado los ve todos."""
    todos = tiene_rol(usuario, ENCARGADO)
    return [d for d in REPORTES.values() if todos or d.operativo]


def calcular(definicion, filtro):
    return Reporte(definicion=definicion, filtro=filtro, **definicion.calcular(filtro))
