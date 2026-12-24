"""Small JSON endpoints using Django's real session and CSRF middleware."""
import json

from django.contrib.auth import authenticate, login, logout
from django.http import JsonResponse
from django.middleware.csrf import get_token
from django.views.csrf import csrf_failure
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.http import require_GET, require_POST

from .api_errors import CSRF_MESSAGE, json_error
from .roles import domain_role


def session_data(user):
    if not user.is_authenticated:
        return {"authenticated": False, "user": None}
    return {
        "authenticated": True,
        "user": {"username": user.get_username(), "role": domain_role(user)},
    }


@never_cache
@require_GET
def csrf_cookie(request):
    return JsonResponse({"csrf_token": get_token(request)})


@never_cache
@require_GET
def current_session(request):
    return JsonResponse(session_data(request.user))


@never_cache
@require_POST
@csrf_protect
def session_login(request):
    if request.content_type != "application/json":
        return json_error(415)
    try:
        values = json.loads(request.body)
    except (ValueError, RecursionError):
        return json_error(400, code="parse_error", detail="Некорректный JSON.")
    if not isinstance(values, dict):
        return json_error(400, code="validation_error", detail="Укажите логин и пароль.",
                          errors={"non_field_errors": ["Укажите логин и пароль."]})
    username = values.get("username")
    password = values.get("password")
    if (not isinstance(username, str) or not 1 <= len(username.strip()) <= 150
            or not isinstance(password, str) or not 1 <= len(password) <= 1024):
        return json_error(400, code="validation_error", detail="Укажите логин и пароль.",
                          errors={"non_field_errors": ["Укажите логин и пароль."]})
    user = authenticate(request, username=username.strip(), password=password)
    if user is None:
        return json_error(401, code="invalid_credentials", detail="Неверный логин или пароль.")
    login(request, user)
    return JsonResponse(session_data(user))


@never_cache
@require_POST
@csrf_protect
def session_logout(request):
    logout(request)
    return JsonResponse(session_data(request.user))


@never_cache
def csrf_rejected(request, reason=""):
    if request.path_info.startswith("/api/"):
        return json_error(403, code="csrf_failed", detail=CSRF_MESSAGE)
    return csrf_failure(request, reason=reason)
