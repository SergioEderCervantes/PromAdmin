from django import forms
from django.conf import settings
from django.contrib import admin, messages
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from django.contrib.auth.models import User
from django.core.exceptions import PermissionDenied
from django.db.models import F, Sum
from django.db.models.functions import Coalesce
from django.http import JsonResponse
from django.urls import path
from django.utils.decorators import method_decorator
from django.utils.html import format_html
from django.views.decorators.http import require_POST
from tickets.models import PRECIO_ADULTO, PRECIO_NINO, Alumno, Pago, Perfil, pesos
from unfold.admin import ModelAdmin, TabularInline


def anotar_boletos(qs):
    """Agrega a un queryset de Alumno sus boletos pagados (adulto, niño y total) y el monto."""
    return qs.annotate(
        adultos=Coalesce(Sum('pagos__cantidad_boletos'), 0),
        ninos=Coalesce(Sum('pagos__cantidad_ninos'), 0),
    ).annotate(
        total_boletos=F('adultos') + F('ninos'),
        monto_pagado=F('adultos') * PRECIO_ADULTO + F('ninos') * PRECIO_NINO,
    )

def get_image_html(image_url):
    """Generates an HTML img tag with click-to-zoom functionality."""
    if not image_url:
        return "No Imagen"
    
    style_normal = "height: 50px; width: auto; cursor: zoom-in; transition: transform 0.2s;"
    style_zoomed = "position: fixed; top: 0; left: 0; width: 100%; height: 100%; object-fit: contain; background: rgba(0,0,0,0.8); z-index: 9999; cursor: zoom-out;"
    
    return format_html(
        '''
        <img src="{}" style="{}" onclick="
            if (this.classList.contains('enlarged')) {{
                this.classList.remove('enlarged');
                this.style.cssText = '{}';
            }} else {{
                this.classList.add('enlarged');
                this.style.cssText = '{}';
            }}
        " />
        ''',
        image_url,
        style_normal,
        style_normal,
        style_zoomed
    )

class PagoInline(TabularInline):
    model = Pago
    extra = 0
    fields = ('cantidad_boletos', 'cantidad_ninos', 'monto', 'comprobante', 'comprobante_preview')
    readonly_fields = ('monto', 'comprobante_preview')

    def comprobante_preview(self, obj):
        if obj.comprobante:
            return get_image_html(obj.comprobante.url)
        return "No Imagen"
    comprobante_preview.short_description = "Vista Previa"

    def monto(self, obj):
        return obj.monto_texto if obj.pk else "-"
    monto.short_description = "Monto"

@admin.register(Alumno)
class AlumnoAdmin(ModelAdmin):
    inlines = [PagoInline]
    list_display = ('nombre', 'estado', 'estado_color', 'invitados_min', 'invitados_max', 'boletos_pagados', 'monto_pagado', 'ultimo_comprobante')
    list_filter = ('estado',)
    search_fields = ('nombre',)
    ordering = ('nombre',)

    def get_readonly_fields(self, request, obj=None):
        if not request.user.is_superuser:
            return ('nombre', 'invitados_min', 'invitados_max') 
        return super().get_readonly_fields(request, obj)

    def get_list_editable(self, request):
        if request.user.is_superuser:
            return ('estado',)
        return ('estado',)

    def changelist_view(self, request, extra_context=None):
        self.list_editable = self.get_list_editable(request)
        return super().changelist_view(request, extra_context)
    
    def get_queryset(self, request):
        return anotar_boletos(super().get_queryset(request))

    def boletos_pagados(self, obj):
        if obj.ninos:
            return f'{obj.total_boletos} ({obj.ninos} niño{"s" if obj.ninos != 1 else ""})'
        return obj.total_boletos

    boletos_pagados.short_description = "Boletos Pagados"
    boletos_pagados.admin_order_field = 'total_boletos'

    def monto_pagado(self, obj):
        return pesos(obj.monto_pagado)
    monto_pagado.short_description = "Monto Pagado"
    monto_pagado.admin_order_field = 'monto_pagado'

    def estado_color(self, obj):
        colors = {
            'al_corriente': 'green',
            'pendiente': 'red',
            'prorroga': 'orange',
        }
        color = colors.get(obj.estado, 'gray')
        
        return format_html(
            '<span style="display:inline-block; width:15px; height:15px; border-radius:50%; background-color:{}; margin-right:5px; vertical-align:middle;"></span>',
            color
        )
    estado_color.short_description = "Estado Visual"
    estado_color.admin_order_field = 'estado' 

    def ultimo_comprobante(self, obj):
        ultimo_pago = obj.pagos.last()
        if ultimo_pago and ultimo_pago.comprobante:
            return get_image_html(ultimo_pago.comprobante.url)
        return "-"
    ultimo_comprobante.short_description = "Último Pago"

@admin.register(Pago)
class PagoAdmin(ModelAdmin):
    list_display = ('alumno', 'cantidad_boletos', 'cantidad_ninos', 'monto', 'fecha_subida', 'comprobante_preview')
    list_filter = ('alumno__nombre',)
    fields = ('alumno', 'cantidad_boletos', 'cantidad_ninos', 'monto', 'comprobante', 'comprobante_preview')
    readonly_fields = ('monto', 'comprobante_preview')

    def comprobante_preview(self, obj):
        if obj.comprobante:
            return get_image_html(obj.comprobante.url)
        return "No Imagen"

    comprobante_preview.short_description = "Comprobante"

    def monto(self, obj):
        return obj.monto_texto if obj.pk else "-"
    monto.short_description = "Monto"

    # Registro rápido de pagos: el modal de templates/admin/tickets/pago/_pago_rapido.html
    # usa estas dos vistas en lugar del formulario estándar de alta.
    def get_urls(self):
        rapido = [
            path('rapido/alumnos/', self.admin_site.admin_view(self.pago_rapido_alumnos), name='tickets_pago_rapido_alumnos'),
            path('rapido/', self.admin_site.admin_view(self.pago_rapido), name='tickets_pago_rapido'),
        ]
        return rapido + super().get_urls()

    def pago_rapido_alumnos(self, request):
        if not self.has_add_permission(request):
            raise PermissionDenied
        estados = dict(Alumno.ESTADOS)
        alumnos = (
            anotar_boletos(Alumno.objects.all())
            .order_by('nombre')
            .values('id', 'nombre', 'invitados_min', 'invitados_max', 'estado', 'adultos', 'ninos', 'total_boletos', 'monto_pagado')
        )
        return JsonResponse({
            'precios': {'adulto': PRECIO_ADULTO, 'nino': PRECIO_NINO},
            'alumnos': [
                {
                    'id': a['id'],
                    'nombre': a['nombre'],
                    'min': a['invitados_min'],
                    'max': a['invitados_max'],
                    'pagados': a['total_boletos'],
                    'adultos': a['adultos'],
                    'ninos': a['ninos'],
                    'monto': a['monto_pagado'],
                    'estado': a['estado'],
                    'estado_label': estados.get(a['estado'], a['estado']),
                }
                for a in alumnos
            ],
        })

    @method_decorator(require_POST)
    def pago_rapido(self, request):
        if not self.has_add_permission(request):
            raise PermissionDenied
        form = PagoRapidoForm(request.POST, request.FILES)
        if not form.is_valid():
            return JsonResponse({'errors': {campo: [str(e) for e in errores] for campo, errores in form.errors.items()}}, status=400)
        pago = form.save()
        self.log_addition(request, pago, [{'added': {}}])
        messages.success(request, f'Pago de {pago.desglose} ({pago.monto_texto}) registrado para {pago.alumno.nombre}.')
        return JsonResponse({'ok': True})


class PagoRapidoForm(forms.ModelForm):
    class Meta:
        model = Pago
        fields = ('alumno', 'cantidad_boletos', 'cantidad_ninos', 'comprobante')

    def clean_comprobante(self):
        comprobante = self.cleaned_data['comprobante']
        if not getattr(comprobante, 'content_type', '').startswith('image/'):
            raise forms.ValidationError('El comprobante debe ser una imagen.')
        return comprobante


class UsuarioCreacionForm(forms.ModelForm):
    class Meta:
        model = User
        fields = ('username', 'first_name', 'last_name', 'groups')


admin.site.unregister(User)

@admin.register(User)
class UserAdmin(BaseUserAdmin, ModelAdmin):
    add_form = UsuarioCreacionForm
    add_fieldsets = (
        (None, {'fields': ('username', 'first_name', 'last_name', 'groups')}),
    )
    list_display = ('username', 'first_name', 'last_name', 'is_staff')

    def save_model(self, request, obj, form, change):
        if not change:
            obj.is_staff = True
            obj.set_password(settings.DEFAULT_PASSWORD)
        super().save_model(request, obj, form, change)
        if not change:
            Perfil.objects.update_or_create(user=obj, defaults={'debe_cambiar_password': True})
