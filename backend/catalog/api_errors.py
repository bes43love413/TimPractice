"""Consistent JSON errors for DRF and Django API endpoints."""
import json
from collections.abc import Mapping

from django.http import JsonResponse
from django.utils.cache import patch_cache_control
from rest_framework import exceptions
from rest_framework.authentication import SessionAuthentication


CSRF_MESSAGE = "Не удалось подтвердить безопасность запроса. Обновите страницу и повторите."
DEFAULT_ERRORS = {
    400: ("bad_request", "Некорректный запрос."),
    401: ("authentication_required", "Войдите в систему."),
    403: ("permission_denied", "Недостаточно прав для этого действия."),
    404: ("not_found", "Запрошенная запись или адрес не найдены."),
    405: ("method_not_allowed", "Этот метод запроса не поддерживается."),
    406: ("not_acceptable", "Запрошенный формат ответа не поддерживается."),
    409: ("conflict", "Действие конфликтует с текущим состоянием записи."),
    415: ("unsupported_media_type", "Ожидается JSON."),
    429: ("throttled", "Слишком много запросов. Повторите позже."),
    500: ("server_error", "Ошибка сервера. Повторите позже."),
}
RESERVED = {"code", "detail", "errors"}


def error_payload(status, *, code=None, detail=None, errors=None, aliases=None):
    default_code, default_detail = DEFAULT_ERRORS.get(
        status, ("server_error", "Ошибка сервера. Повторите позже.") if status >= 500
        else ("request_error", "Запрос не выполнен."))
    result = {key: value for key, value in (aliases or {}).items() if key not in RESERVED}
    result.update(code=code or default_code, detail=detail or default_detail, errors=errors or {})
    return result


def json_error(status, **kwargs):
    response = JsonResponse(error_payload(status, **kwargs), status=status)
    response.timpractice_error = True
    return response


def validation_fields(data):
    """Expose flat field paths and arrays of messages, including non-field errors."""
    fields = {}

    def add(path, value):
        if isinstance(value, Mapping):
            for key, child in value.items():
                add(f"{path}.{key}" if path else str(key), child)
        elif isinstance(value, (list, tuple)):
            for index, child in enumerate(value):
                add(f"{path}.{index}" if isinstance(child, (Mapping, list, tuple)) else path, child)
        else:
            fields.setdefault(path or "non_field_errors", []).append(str(value))

    add("", data)
    return fields


def unified_exception_handler(exc, context):
    from rest_framework.views import exception_handler

    response = exception_handler(exc, context)
    if response is None:
        # Unhandled failures remain server errors and keep Django's logging.
        return None

    status = response.status_code
    data = response.data
    if isinstance(exc, exceptions.ValidationError):
        fields = validation_fields(data)
        non_field = fields.get("non_field_errors") or fields.get("detail")
        payload = error_payload(
            status, code="validation_error",
            detail=" ".join(non_field) if non_field else "Проверьте данные запроса.",
            errors=fields,
            aliases=data if isinstance(data, Mapping) else {"non_field_errors": data},
        )
    elif isinstance(exc, CsrfFailure):
        payload = error_payload(status, code="csrf_failed", detail=CSRF_MESSAGE)
    elif isinstance(exc, exceptions.NotAuthenticated):
        payload = error_payload(status, code="authentication_required", detail="Войдите в систему.")
    elif isinstance(exc, exceptions.AuthenticationFailed):
        payload = error_payload(status, code="authentication_failed", detail="Не удалось подтвердить учётную запись.")
    elif isinstance(exc, exceptions.ParseError):
        payload = error_payload(status, code="parse_error", detail="Некорректный JSON.")
    else:
        # Preserve status and headers such as Allow, Retry-After and WWW-Authenticate.
        payload = error_payload(status)
    response.data = payload
    response.timpractice_error = True
    return response


class CsrfFailure(exceptions.PermissionDenied):
    default_detail = CSRF_MESSAGE
    default_code = "csrf_failed"


class ApiSessionAuthentication(SessionAuthentication):
    def enforce_csrf(self, request):
        try:
            super().enforce_csrf(request)
        except exceptions.PermissionDenied as exc:
            # Distinguish CSRF from an actual role denial without exposing its internals.
            raise CsrfFailure() from exc


def api_error_middleware(get_response):
    def middleware(request):
        response = get_response(request)
        if not request.path_info.startswith("/api/") or response.status_code < 400:
            return response

        if not getattr(response, "timpractice_error", False) and not response.streaming:
            status = response.status_code
            detail = None
            if status < 500 and response.get("Content-Type", "").split(";")[0] == "application/json":
                try:
                    data = json.loads(response.content)
                except (ValueError, UnicodeError):
                    data = None
                if isinstance(data, Mapping) and isinstance(data.get("detail"), str):
                    detail = data["detail"]
            # Manual DRF errors (e.g. 409), Django URL 404 and 405 share the
            # same contract. Do not copy HTML or exception details to the client.
            normalized = json_error(status, detail=detail)
            response.content = normalized.content
            response["Content-Type"] = normalized["Content-Type"]
            if response.has_header("Content-Length"):
                response["Content-Length"] = str(len(response.content))
        patch_cache_control(response, no_store=True)
        return response

    return middleware
