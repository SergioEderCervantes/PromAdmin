from django.conf import settings
from django.contrib import messages
from django.shortcuts import redirect
from django.urls import reverse

from tickets.models import Perfil


class ForcePasswordChangeMiddleware:
    """Obliga a cambiar la contraseña a quienes tienen debe_cambiar_password."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        user = request.user
        if user.is_authenticated and Perfil.objects.filter(user=user, debe_cambiar_password=True).exists():
            permitidas = (reverse('admin:password_change'), reverse('admin:logout'))
            if request.path not in permitidas and not request.path.startswith(settings.STATIC_URL):
                messages.warning(request, 'Debes cambiar tu contraseña antes de continuar.')
                return redirect('admin:password_change')
        return self.get_response(request)
