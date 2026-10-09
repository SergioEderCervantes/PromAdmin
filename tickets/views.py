from django.conf import settings
from django.contrib import admin
from django.contrib.auth.forms import PasswordChangeForm
from django.contrib.auth.views import PasswordChangeView
from django.core.exceptions import ValidationError
from django.urls import reverse_lazy

from tickets.models import Perfil


class CambioPasswordForm(PasswordChangeForm):
    def clean_new_password1(self):
        password = self.cleaned_data.get('new_password1')
        if password == settings.DEFAULT_PASSWORD:
            raise ValidationError('La nueva contraseña no puede ser la contraseña inicial.')
        return password


class CambioPasswordView(PasswordChangeView):
    form_class = CambioPasswordForm
    template_name = 'registration/password_change_form.html'
    success_url = reverse_lazy('admin:index')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context.update(admin.site.each_context(self.request))
        return context

    def form_valid(self, form):
        response = super().form_valid(form)
        Perfil.objects.filter(user=self.request.user).update(debe_cambiar_password=False)
        return response
