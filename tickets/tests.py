from django.contrib.auth.models import Group, User
from django.test import TestCase, override_settings
from django.urls import reverse

from tickets.models import Perfil


@override_settings(STORAGES={
    'default': {'BACKEND': 'django.core.files.storage.FileSystemStorage'},
    'staticfiles': {'BACKEND': 'django.contrib.staticfiles.storage.StaticFilesStorage'},
})
class AltaYPasswordTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_superuser('root', password='root-pass-123')
        self.grupo = Group.objects.create(name='Staff')

    def crear(self, username='ana'):
        self.client.force_login(self.admin)
        r = self.client.post(reverse('admin:auth_user_add'), {
            'username': username, 'first_name': 'Ana', 'last_name': 'Pérez', 'groups': [self.grupo.pk],
        })
        self.client.logout()
        return r

    def test_alta_sin_password_ni_correo(self):
        self.crear()
        u = User.objects.get(username='ana')
        self.assertTrue(u.is_staff)
        self.assertEqual(list(u.groups.all()), [self.grupo])
        self.assertTrue(u.check_password('nueva'))
        self.assertTrue(u.perfil.debe_cambiar_password)

    @override_settings(DEFAULT_PASSWORD='otra-clave')
    def test_password_desde_settings(self):
        self.crear()
        self.assertTrue(User.objects.get(username='ana').check_password('otra-clave'))

    def test_bloquea_navegacion_hasta_cambiar(self):
        self.crear()
        self.client.login(username='ana', password='nueva')
        cambio = reverse('admin:password_change')
        for url in (reverse('admin:index'), reverse('admin:tickets_alumno_changelist')):
            self.assertRedirects(self.client.get(url), cambio, fetch_redirect_response=False)
        self.assertEqual(self.client.get(cambio).status_code, 200)

    def test_cambio_libera_y_rechaza_default(self):
        self.crear()
        self.client.login(username='ana', password='nueva')
        cambio = reverse('admin:password_change')
        r = self.client.post(cambio, {'old_password': 'nueva', 'new_password1': 'nueva', 'new_password2': 'nueva'})
        self.assertEqual(r.status_code, 200)
        self.assertTrue(Perfil.objects.get(user__username='ana').debe_cambiar_password)
        r = self.client.post(cambio, {'old_password': 'nueva', 'new_password1': 'Clave-segura-9271', 'new_password2': 'Clave-segura-9271'})
        self.assertRedirects(r, reverse('admin:index'), fetch_redirect_response=False)
        self.assertFalse(Perfil.objects.get(user__username='ana').debe_cambiar_password)
        self.assertEqual(self.client.get(reverse('admin:index')).status_code, 200)

    def test_usuario_sin_perfil_navega(self):
        self.client.force_login(self.admin)
        self.assertEqual(self.client.get(reverse('admin:index')).status_code, 200)


@override_settings(STORAGES={
    'default': {'BACKEND': 'django.core.files.storage.FileSystemStorage'},
    'staticfiles': {'BACKEND': 'django.contrib.staticfiles.storage.StaticFilesStorage'},
})
class DashboardTests(TestCase):
    def test_dashboard_muestra_resumen(self):
        from tickets.models import Alumno, Pago
        a = Alumno.objects.create(nombre='Luis', invitados_min=4, invitados_max=8, estado='pendiente')
        Alumno.objects.create(nombre='Eva', invitados_min=2, invitados_max=4, estado='al_corriente')
        Pago.objects.create(alumno=a, comprobante='x', cantidad_boletos=2, cantidad_ninos=1)
        User.objects.create_superuser('root', password='root-pass-123')
        self.client.login(username='root', password='root-pass-123')
        r = self.client.get(reverse('admin:index'))
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.context['boletos']['vendidos'], 3)
        self.assertEqual(r.context['boletos']['ninos'], 1)
        self.assertEqual(r.context['boletos']['recaudado'], '$3,450')
        self.assertContains(r, '2 adultos + 1 niño')
        self.assertEqual(r.context['boletos']['faltan_minimo'], 3)
        self.assertFalse(r.context['boletos']['minimo_cubierto'])
        self.assertEqual(r.context['boletos']['pct_rango'], 50.0)
        self.assertContains(r, 'pa-meta-pin--centro')
        self.assertContains(r, 'Alumnos por estado')
        self.assertContains(r, 'Luis')

    def test_dashboard_vacio(self):
        User.objects.create_superuser('root', password='root-pass-123')
        self.client.login(username='root', password='root-pass-123')
        r = self.client.get(reverse('admin:index'))
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, 'Todavía no hay pagos')


@override_settings(STORAGES={
    'default': {'BACKEND': 'django.core.files.storage.FileSystemStorage'},
    'staticfiles': {'BACKEND': 'django.contrib.staticfiles.storage.StaticFilesStorage'},
})
class PagoRapidoTests(TestCase):
    def setUp(self):
        from tickets.models import Alumno, Pago
        self.alumno = Alumno.objects.create(nombre='José Pérez', invitados_min=2, invitados_max=5)
        Alumno.objects.create(nombre='Ana', invitados_min=1, invitados_max=3)
        Pago.objects.create(alumno=self.alumno, comprobante='x', cantidad_boletos=1, cantidad_ninos=1)
        self.admin = User.objects.create_superuser('root', password='root-pass-123')
        self.client.force_login(self.admin)

    def imagen(self, nombre='recibo.png', tipo='image/png'):
        from django.core.files.uploadedfile import SimpleUploadedFile
        return SimpleUploadedFile(nombre, b'\x89PNG fake', content_type=tipo)

    def test_lista_alumnos_con_pagados(self):
        r = self.client.get(reverse('admin:tickets_pago_rapido_alumnos'))
        self.assertEqual(r.status_code, 200)
        alumnos = {a['nombre']: a for a in r.json()['alumnos']}
        self.assertEqual(alumnos['José Pérez']['pagados'], 2)
        self.assertEqual(alumnos['José Pérez']['ninos'], 1)
        self.assertEqual(alumnos['José Pérez']['monto'], 2200)
        self.assertEqual(alumnos['Ana']['pagados'], 0)
        self.assertEqual(alumnos['Ana']['monto'], 0)
        self.assertEqual(r.json()['precios'], {'adulto': 1250, 'nino': 950})
        self.assertEqual(alumnos['Ana']['estado_label'], 'Pendiente de Pago')

    def test_registra_pago(self):
        from unittest import mock
        from cloudinary import CloudinaryResource
        from tickets.models import Pago
        subida = CloudinaryResource('pagos_graduacion/recibo', format='png', type='upload', resource_type='image')
        with mock.patch('cloudinary.uploader.upload_resource', return_value=subida) as upload:
            r = self.client.post(reverse('admin:tickets_pago_rapido'), {
                'alumno': self.alumno.pk, 'cantidad_boletos': 3, 'cantidad_ninos': 2, 'comprobante': self.imagen(),
            })
        self.assertEqual(r.status_code, 200, r.content)
        self.assertTrue(r.json()['ok'])
        upload.assert_called_once()
        self.assertEqual(Pago.objects.filter(alumno=self.alumno).count(), 2)
        pago = Pago.objects.latest('id')
        self.assertEqual((pago.cantidad_boletos, pago.cantidad_ninos), (3, 2))
        self.assertEqual(pago.monto, 3 * 1250 + 2 * 950)

    def test_registra_pago_solo_ninos(self):
        from unittest import mock
        from cloudinary import CloudinaryResource
        from tickets.models import Pago
        subida = CloudinaryResource('pagos_graduacion/recibo', format='png', type='upload', resource_type='image')
        with mock.patch('cloudinary.uploader.upload_resource', return_value=subida):
            r = self.client.post(reverse('admin:tickets_pago_rapido'), {
                'alumno': self.alumno.pk, 'cantidad_boletos': 0, 'cantidad_ninos': 1, 'comprobante': self.imagen(),
            })
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(Pago.objects.latest('id').monto, 950)

    def test_rechaza_datos_invalidos(self):
        from tickets.models import Pago
        r = self.client.post(reverse('admin:tickets_pago_rapido'), {
            'alumno': self.alumno.pk, 'cantidad_boletos': -1, 'cantidad_ninos': 0, 'comprobante': self.imagen('a.txt', 'text/plain'),
        })
        self.assertEqual(r.status_code, 400)
        self.assertIn('cantidad_boletos', r.json()['errors'])
        self.assertIn('comprobante', r.json()['errors'])
        self.assertEqual(Pago.objects.count(), 1)

    def test_rechaza_pago_sin_boletos(self):
        from tickets.models import Pago
        r = self.client.post(reverse('admin:tickets_pago_rapido'), {
            'alumno': self.alumno.pk, 'cantidad_boletos': 0, 'cantidad_ninos': 0, 'comprobante': self.imagen(),
        })
        self.assertEqual(r.status_code, 400)
        self.assertIn('__all__', r.json()['errors'])
        self.assertEqual(Pago.objects.count(), 1)

    def test_lista_de_alumnos_muestra_monto(self):
        r = self.client.get(reverse('admin:tickets_alumno_changelist'))
        self.assertContains(r, '$2,200')
        self.assertContains(r, '2 (1 niño)')

    def test_formularios_estandar_incluyen_ninos(self):
        for url in (reverse('admin:tickets_pago_add'), reverse('admin:tickets_alumno_change', args=[self.alumno.pk])):
            self.assertContains(self.client.get(url), 'cantidad_ninos')
        self.assertContains(self.client.get(reverse('admin:tickets_pago_changelist')), '$2,200')

    def test_requiere_permiso_de_alta(self):
        staff = User.objects.create_user('lector', password='x', is_staff=True)
        self.client.force_login(staff)
        self.assertEqual(self.client.get(reverse('admin:tickets_pago_rapido_alumnos')).status_code, 403)
        self.assertEqual(self.client.post(reverse('admin:tickets_pago_rapido'), {}).status_code, 403)

    def test_modal_en_dashboard_y_lista(self):
        for url in (reverse('admin:index'), reverse('admin:tickets_pago_changelist')):
            self.assertContains(self.client.get(url), 'window.pagoRapido')
