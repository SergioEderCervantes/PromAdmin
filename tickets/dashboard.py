from django.db.models import Count, Sum
from django.urls import reverse

from .models import PRECIO_ADULTO, PRECIO_NINO, Alumno, Pago, pesos

ESTADOS_DASHBOARD = [
    ('al_corriente', 'Al corriente', '#16a34a'),
    ('prorroga', 'En prórroga', '#f59e0b'),
    ('pendiente', 'Pendientes', '#dc2626'),
]


def _pct(parte, total):
    return round(parte / total * 100, 1) if total else 0


def dashboard_callback(request, context):
    """Resumen de boletos y de alumnos por estado para la página de inicio del admin."""
    totales = Alumno.objects.aggregate(
        alumnos=Count('id'), minimo=Sum('invitados_min'), maximo=Sum('invitados_max'),
    )
    total_alumnos = totales['alumnos']
    minimo = totales['minimo'] or 0
    maximo = totales['maximo'] or 0
    pagos = Pago.objects.aggregate(adultos=Sum('cantidad_boletos'), ninos=Sum('cantidad_ninos'))
    adultos = pagos['adultos'] or 0
    ninos = pagos['ninos'] or 0
    vendidos = adultos + ninos

    conteo = dict(Alumno.objects.values_list('estado').annotate(n=Count('id')))
    url_alumnos = reverse('admin:tickets_alumno_changelist')
    estados = [
        {
            'label': label,
            'color': color,
            'count': conteo.get(clave, 0),
            'pct': _pct(conteo.get(clave, 0), total_alumnos),
            'link': f'{url_alumnos}?estado__exact={clave}',
        }
        for clave, label, color in ESTADOS_DASHBOARD
    ]

    # La barra se escala al máximo; si lo vendido lo rebasa, se escala a lo vendido.
    escala = max(maximo, vendidos)
    pct_minimo = _pct(minimo, escala)
    pct_maximo = _pct(maximo, escala)
    # La etiqueta del mínimo se centra en su marca, salvo cerca de un extremo, donde se recorre hacia dentro.
    if pct_minimo < 15:
        alinear_minimo = 'inicio'
    elif pct_minimo > 85:
        alinear_minimo = 'fin'
    else:
        alinear_minimo = 'centro'
    context.update({
        'boletos': {
            'vendidos': vendidos,
            'adultos': adultos,
            'ninos': ninos,
            'recaudado': pesos(adultos * PRECIO_ADULTO + ninos * PRECIO_NINO),
            'minimo': minimo,
            'maximo': maximo,
            'faltan_minimo': max(minimo - vendidos, 0),
            'pct_vendidos': _pct(vendidos, escala),
            'pct_minimo': pct_minimo,
            'pct_rango': round(pct_maximo - pct_minimo, 1),
            'alinear_minimo': alinear_minimo,
            'minimo_cubierto': minimo > 0 and vendidos >= minimo,
        },
        'total_alumnos': total_alumnos,
        'estados': estados,
        'url_nuevo_pago': reverse('admin:tickets_pago_add'),
        'url_nuevo_alumno': reverse('admin:tickets_alumno_add'),
        'recent_payments': Pago.objects.select_related('alumno').order_by('-fecha_subida')[:8],
    })
    return context
