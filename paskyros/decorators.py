"""
Prieigos teisių tikrinimas serveryje pagal rolę (NR28, CRUD matrica).

Naudojimas funkciniuose languose (views):

    from paskyros.decorators import role_required, patvirtinta_paskyra_required
    from paskyros.models import Naudotojas

    @role_required(Naudotojas.Role.ADMINISTRATORIUS)
    def treniruociu_sarasas(request): ...

    @role_required(Naudotojas.Role.KLIENTAS)
    @patvirtinta_paskyra_required
    def rezervuoti(request, treniruotes_id): ...

Klasiniams langams naudokite RoleRequiredMixin.
"""
from functools import wraps

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.mixins import LoginRequiredMixin
from django.core.exceptions import PermissionDenied
from django.shortcuts import redirect


def role_required(*roles):
    """Neprisijungęs naudotojas nukreipiamas prisijungti, kitos rolės gauna 403."""

    def dekoratorius(view):
        @wraps(view)
        def apvalkalas(request, *args, **kwargs):
            if request.user.role not in roles:
                raise PermissionDenied
            return view(request, *args, **kwargs)

        return login_required(apvalkalas)

    return dekoratorius


def patvirtinta_paskyra_required(view):
    """DR2: nepatvirtinta paskyra negali rezervuoti treniruočių ir įsigyti narystės."""

    @wraps(view)
    def apvalkalas(request, *args, **kwargs):
        if not request.user.paskyra_patvirtinta:
            messages.warning(
                request,
                "Šis veiksmas galimas tik patvirtinus el. pašto adresą. "
                "Patikrinkite el. paštą arba išsiųskite patvirtinimo laišką iš naujo.",
            )
            return redirect("paskyros:profilis")
        return view(request, *args, **kwargs)

    return login_required(apvalkalas)


class RoleRequiredMixin(LoginRequiredMixin):
    """Klasiniams langams: allowed_roles = [Naudotojas.Role.ADMINISTRATORIUS]"""

    allowed_roles = ()

    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated and request.user.role not in self.allowed_roles:
            raise PermissionDenied
        return super().dispatch(request, *args, **kwargs)
