"""Local student self-registration; never grant staff or curator privileges."""
import json

from django.contrib.auth import get_user_model, login
from django.contrib.auth.models import Group
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.http import JsonResponse
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.http import require_POST

from .api_errors import json_error
from .roles import ROLE_GROUPS, STUDENT
from .session_views import session_data


def bad_field(field, message):
    return json_error(400, code="validation_error", detail="Проверьте данные регистрации.",
                      errors={field: message if isinstance(message, list) else [message]})


@never_cache
@require_POST
@csrf_protect
def register_student(request):
    if request.user.is_authenticated:
        return json_error(409, detail="Вы уже вошли в учётную запись. Выйдите, чтобы создать другую.")
    if request.content_type != "application/json":
        return json_error(415)
    try:
        values = json.loads(request.body)
    except (ValueError, RecursionError):
        return json_error(400, code="parse_error", detail="Некорректный JSON.")
    if not isinstance(values, dict) or set(values) != {"username", "password"}:
        return bad_field("non_field_errors", "Укажите только логин и пароль.")
    username, password = values["username"], values["password"]
    if not isinstance(username, str) or not 3 <= len(username.strip()) <= 150:
        return bad_field("username", "Логин должен содержать от 3 до 150 символов.")
    if not isinstance(password, str) or not 8 <= len(password) <= 1024:
        return bad_field("password", "Пароль должен содержать от 8 до 1024 символов.")
    User = get_user_model()
    username = User.normalize_username(username.strip())
    if username.casefold().startswith("demo_"):
        return bad_field("username", "Префикс demo_ зарезервирован для учебных аккаунтов.")
    user = User(username=username, is_staff=False, is_superuser=False)
    try:
        User._meta.get_field("username").clean(username, user)
    except ValidationError as error:
        return bad_field("username", error.messages)
    try:
        validate_password(password, user)
    except ValidationError as error:
        return bad_field("password", error.messages)
    group = Group.objects.filter(name=ROLE_GROUPS[STUDENT]).first()
    if group is None or group.permissions.exists():
        return json_error(503, detail="Регистрация временно недоступна.")
    # Unique username is also enforced by the database for simultaneous requests.
    try:
        with transaction.atomic():
            if User.objects.filter(username__iexact=username).exists():
                return json_error(409, code="username_taken", detail="Такой логин уже занят.")
            user.set_password(password)
            user.save(force_insert=True)
            user.groups.add(group)
    except IntegrityError:
        return json_error(409, code="username_taken", detail="Такой логин уже занят.")
    login(request, user, backend="django.contrib.auth.backends.ModelBackend")
    return JsonResponse(session_data(user), status=201)
