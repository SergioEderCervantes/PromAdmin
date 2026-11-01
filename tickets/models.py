from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from django.db import models
from cloudinary.models import CloudinaryField

PRECIO_ADULTO = 1250
PRECIO_NINO = 950


def pesos(cantidad):
    return f'${cantidad:,}'


class Alumno(models.Model):
    nombre = models.CharField(max_length=200)
    invitados_min = models.IntegerField(default=0)
    invitados_max = models.IntegerField(default=0)
    
    ESTADOS = [
        ('pendiente', 'Pendiente de Pago'),
        ('al_corriente', 'Al Corriente'),
        ('prorroga', 'Prórroga'),
    ]
    estado = models.CharField(max_length=20, choices=ESTADOS, default='pendiente')

    def __str__(self):
        return self.nombre

class Pago(models.Model):
    alumno = models.ForeignKey(Alumno, on_delete=models.CASCADE, related_name='pagos')
    comprobante = CloudinaryField("Comprobante", folder="pagos_graduacion")
    # Los pagos registrados antes de existir el boleto de niño quedan como boletos de adulto.
    cantidad_boletos = models.IntegerField(default=1, validators=[MinValueValidator(0)], verbose_name="Boletos adulto")
    cantidad_ninos = models.IntegerField(default=0, validators=[MinValueValidator(0)], verbose_name="Boletos niño")
    fecha_subida = models.DateTimeField(auto_now_add=True)

    @property
    def total_boletos(self):
        return (self.cantidad_boletos or 0) + (self.cantidad_ninos or 0)

    @property
    def monto(self):
        return (self.cantidad_boletos or 0) * PRECIO_ADULTO + (self.cantidad_ninos or 0) * PRECIO_NINO

    @property
    def monto_texto(self):
        return pesos(self.monto)

    @property
    def desglose(self):
        partes = []
        if self.cantidad_boletos:
            partes.append(f'{self.cantidad_boletos} adulto{"s" if self.cantidad_boletos != 1 else ""}')
        if self.cantidad_ninos:
            partes.append(f'{self.cantidad_ninos} niño{"s" if self.cantidad_ninos != 1 else ""}')
        return ' + '.join(partes) or '0 boletos'

    def clean(self):
        if self.cantidad_boletos is not None and self.cantidad_ninos is not None and self.total_boletos < 1:
            raise ValidationError('El pago debe incluir al menos 1 boleto.')

    def __str__(self):
        return f"{self.alumno.nombre} - {self.desglose}"


class Perfil(models.Model):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='perfil')
    debe_cambiar_password = models.BooleanField(default=False)

    def __str__(self):
        return f"Perfil de {self.user}"
