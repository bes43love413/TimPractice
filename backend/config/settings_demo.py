"""Settings for the isolated HTTPS demonstration (not the development DB)."""
import os
from pathlib import Path
from urllib.parse import urlsplit

from django.core.exceptions import ImproperlyConfigured


def required(name):
    value = os.environ.get(name, "").strip()
    if not value:
        raise ImproperlyConfigured(f"Demo deployment requires {name}.")
    return value


# Check the actual process environment BEFORE local settings can read backend/.env.
# The separate demo secret must remain stable across restarts.
key = required("SECRET_KEY")
if len(key) < 50 or len(set(key)) < 5 or key.startswith("django-insecure-"):
    raise ImproperlyConfigured("Generate a strong separate demo SECRET_KEY.")

hosts = required("DJANGO_ALLOWED_HOSTS").split(",")
hosts = [host.strip() for host in hosts]
if any(not host or "*" in host or host.startswith(".") or "/" in host or " " in host
       for host in hosts):
    raise ImproperlyConfigured("Specify explicit hostnames in DJANGO_ALLOWED_HOSTS.")

origins = [origin.strip() for origin in required("DJANGO_CSRF_TRUSTED_ORIGINS").split(",")]
for origin in origins:
    try:
        parts = urlsplit(origin)
        port = parts.port
        permitted = (
            parts.scheme == "https" and parts.hostname in hosts
            and (port is None or 1 <= port <= 65535)
            and not (parts.path or parts.query or parts.fragment or parts.username or parts.password)
        )
    except ValueError:
        permitted = False
    if not permitted:
        raise ImproperlyConfigured("CSRF origins must be explicit HTTPS origins of allowed hosts.")

data_dir = Path(required("DEMO_DATA_DIR"))
static_root = Path(required("DEMO_STATIC_ROOT"))
if not data_dir.is_absolute() or not static_root.is_absolute():
    raise ImproperlyConfigured("Demo data and collected-static directories must be absolute.")

from .settings import *  # noqa: E402,F403

DEBUG = False
SECRET_KEY = key
ALLOWED_HOSTS = hosts
CSRF_TRUSTED_ORIGINS = origins
demo_db = (data_dir / "demo.sqlite3").resolve()
base_db = (BASE_DIR / "db.sqlite3").resolve()
if demo_db == base_db or demo_db.name != "demo.sqlite3":
    raise ImproperlyConfigured("The demo database must not be the development database.")
if demo_db.exists() and base_db.exists() and os.path.samefile(demo_db, base_db):
    raise ImproperlyConfigured("The demo database must not be linked to the development database.")
if not data_dir.is_dir() or not static_root.is_dir():
    raise ImproperlyConfigured("Create the demo data and static directories before starting.")
if (data_dir.resolve().is_relative_to(static_root.resolve())
        or static_root.resolve().is_relative_to(data_dir.resolve())):
    raise ImproperlyConfigured("Never expose the demo database in the static directory.")
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": demo_db,
        "OPTIONS": {"timeout": 20},
    }
}
STATIC_URL = "/static/"
STATIC_ROOT = static_root.resolve()

SESSION_COOKIE_SECURE = True
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
# Distinct cookies prevent collisions with the local development instance.
SESSION_COOKIE_NAME = "timpractice_demo_session"
CSRF_COOKIE_SECURE = True
CSRF_COOKIE_HTTPONLY = True
CSRF_COOKIE_SAMESITE = "Lax"
CSRF_COOKIE_NAME = "timpractice_demo_csrf"
SECURE_SSL_REDIRECT = True
SECURE_HSTS_SECONDS = 31536000
# This private rehearsal does not assert control of other subdomains or preload.
SECURE_HSTS_INCLUDE_SUBDOMAINS = False
SECURE_HSTS_PRELOAD = False
# Waitress is reachable ONLY through the private proxy network/loopback and
# sets the WSGI URL scheme itself; do not trust a client-supplied proxy header.
SECURE_PROXY_SSL_HEADER = None
