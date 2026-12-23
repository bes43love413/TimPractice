"""Generate a local-only environment file. Do not overwrite any existing setup."""
import secrets
from pathlib import Path

target = Path(__file__).resolve().parent / ".env"
try:
    with target.open("x", encoding="utf-8") as env:
        env.write(f"SECRET_KEY={secrets.token_urlsafe(64)}\nDEBUG=true\n")
    print("Создан backend/.env для локальной разработки.")
except FileExistsError:
    print("Файл .env уже есть; оставлен без изменений.")
