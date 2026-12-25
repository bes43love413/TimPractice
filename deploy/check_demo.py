"""Isolated end-to-end TLS rehearsal: never touches a local development database.

Run after building frontend/dist:
    python deploy/check_demo.py --caddy /path/to/caddy [--browser /path/to/chrome]
Requires the deploy Python requirements; optional browser check uses playwright.
"""
import argparse
import http.cookiejar
import json
import os
from pathlib import Path
import re
import secrets
import socket
import ssl
import subprocess
import sys
import tempfile
import time
from urllib.error import HTTPError, URLError
from urllib.request import build_opener, HTTPSHandler, HTTPCookieProcessor, Request

ROOT = Path(__file__).resolve().parents[1]
ORIGIN = "https://localhost:8443"


class Client:
    def __init__(self, ca):
        self.jar = http.cookiejar.CookieJar()
        self.opener = build_opener(HTTPSHandler(context=ssl.create_default_context(cafile=str(ca))),
                                   HTTPCookieProcessor(self.jar))

    def fetch(self, path, status=200, data=None, csrf=True, origin=ORIGIN, headers=None):
        request_headers = dict(headers or {})
        body = None
        if data is not None:
            body = json.dumps(data).encode()
            request_headers.update({"Content-Type": "application/json", "Origin": origin})
            if csrf:
                token = self.api("/api/auth/csrf/")["csrf_token"]
                request_headers["X-CSRFToken"] = token
        req = Request(ORIGIN + path, data=body, headers=request_headers)
        try:
            response = self.opener.open(req, timeout=8)
        except HTTPError as exc:
            response = exc
        with response:
            result = response.read()
            if response.code != status:
                raise AssertionError(f"{path}: HTTP {response.code}, expected {status}")
            return result, response.headers

    def api(self, path, status=200, data=None, **kw):
        raw, _ = self.fetch(path, status, data, **kw)
        return json.loads(raw)


def run_command(args, env):
    completed = subprocess.run(args, cwd=ROOT, env=env, encoding="utf-8",
                               errors="replace", stdout=subprocess.PIPE,
                               stderr=subprocess.STDOUT, check=False)
    if completed.returncode:
        # Seed commands may print passwords. Do not copy their output to logs.
        if args[-1] in ("seed_demo", "load_partner_catalog"):
            raise RuntimeError(f"Data initialization failed: {args[-1]}")
        raise RuntimeError(f"{args[1:3]} failed:\n{completed.stdout}")
    return completed.stdout


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--caddy", type=Path, required=True)
    parser.add_argument("--browser", type=Path)
    opt = parser.parse_args()
    caddy = str(opt.caddy.resolve(strict=True))
    assert (ROOT / "frontend/dist/index.html").is_file(), "Build the frontend first."
    for port in (8443, 18080):
        with socket.socket() as sock:
            try:
                sock.bind(("127.0.0.1", port))
            except OSError as exc:
                raise RuntimeError(f"Port {port} is already in use; no processes were stopped.") from exc

    env = os.environ.copy()
    processes = []
    runtime = ROOT / "deploy/.runtime"
    runtime.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="verify_", dir=runtime) as temp:
        state = Path(temp)
        for folder in ("demo", "restored", "static", "certs", "caddy-config"):
            (state / folder).mkdir()
        env.update({
            "DJANGO_SETTINGS_MODULE": "config.settings_demo",
            "SECRET_KEY": secrets.token_urlsafe(64),
            "DEBUG": "true",  # deliberately try to enable debug; must stay off
            "DJANGO_ALLOWED_HOSTS": "localhost",
            "DJANGO_CSRF_TRUSTED_ORIGINS": ORIGIN,
            "DEMO_DATA_DIR": str(state / "demo"),
            "DEMO_STATIC_ROOT": str(state / "static"),
            "DEMO_LISTEN_HOST": "127.0.0.1",
            "DEMO_LISTEN_PORT": "18080",
            "DEMO_BIND": "127.0.0.1",
            "DEMO_UPSTREAM": "127.0.0.1:18080",
            "DEMO_CADDY_STORAGE": str(state / "certs"),
            "DEMO_FRONTEND_DIR": str(ROOT / "frontend/dist"),
            "XDG_DATA_HOME": str(state / "caddy-config"),
            "XDG_CONFIG_HOME": str(state / "caddy-config"),
            "PYTHONIOENCODING": "utf-8",
        })

        def manage(*args):
            return run_command([sys.executable, "backend/manage.py", *args], env)

        def stop():
            for child, log in reversed(processes):
                if child.poll() is None:
                    child.terminate()
                    try:
                        child.wait(timeout=10)
                    except subprocess.TimeoutExpired:
                        child.kill()
                        child.wait(timeout=10)
                log.close()
            processes.clear()

        def start():
            for name, args in (
                ("backend", [sys.executable, "deploy/serve_demo.py"]),
                ("proxy", [caddy, "run", "--adapter", "caddyfile", "--config",
                           str(ROOT / "deploy/Caddyfile")]),
            ):
                log = (state / f"{name}.log").open("a", encoding="utf-8")
                child = subprocess.Popen(args, cwd=ROOT, env=env, stdout=log, stderr=log,
                                         creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
                processes.append((child, log))
            root_cert = state / "certs/pki/authorities/local/root.crt"
            for _ in range(80):
                try:
                    if root_cert.exists() and Client(root_cert).api("/api/auth/session/") == {
                        "authenticated": False, "user": None
                    }:
                        return root_cert
                except (URLError, OSError, AssertionError, ssl.SSLError):
                    pass
                if any(p.poll() is not None for p, _ in processes):
                    break
                time.sleep(.25)
            raise RuntimeError("HTTPS stack did not start. Check the HTTPS proxy and backend configuration.")

        try:
            expected = "assert not settings.DEBUG; assert settings.DATABASES['default']['NAME'].name == 'demo.sqlite3'; assert settings.SESSION_COOKIE_SECURE and settings.CSRF_COOKIE_SECURE and settings.SECURE_SSL_REDIRECT"
            manage("shell", "-c", "from django.conf import settings; " + expected)
            print("SETTINGS: DEBUG=False despite environment DEBUG=true; isolated database.", flush=True)
            for name, bad in [("SECRET_KEY", ""), ("DJANGO_ALLOWED_HOSTS", "*"),
                              ("DJANGO_CSRF_TRUSTED_ORIGINS", "http://localhost:8443"),
                              ("DEMO_STATIC_ROOT", env["DEMO_DATA_DIR"])]:
                attempt = subprocess.run([sys.executable, "backend/manage.py", "check"], cwd=ROOT,
                                         env={**env, name: bad}, capture_output=True)
                assert attempt.returncode != 0, name
            print("SETTINGS: missing key, wildcard host, HTTP CSRF origin and unsafe static path refused.", flush=True)
            print(manage("check", "--deploy", "--fail-level", "ERROR").strip(), flush=True)
            manage("migrate", "--noinput")
            manage("collectstatic", "--noinput")
            manage("seed_demo")
            manage("load_partner_catalog")
            # This one-time test credential is generated only for a disposable database.
            curator_password = secrets.token_urlsafe(26)
            env["DEMO_TEST_CURATOR_PASSWORD"] = curator_password
            manage("shell", "-c", "import os; from django.contrib.auth import get_user_model; u=get_user_model().objects.get(username='demo_curator'); u.set_password(os.environ['DEMO_TEST_CURATOR_PASSWORD']); u.save(update_fields=['password'])")
            env.pop("DEMO_TEST_CURATOR_PASSWORD")
            run_command([caddy, "validate", "--adapter", "caddyfile", "--config",
                         str(ROOT / "deploy/Caddyfile")], env)
            ca = start()
            guest, student, curator = Client(ca), Client(ca), Client(ca)
            html, _ = guest.fetch("/")
            asset = re.search(rb'src="(/assets/[^"]+\.js)"', html)
            assert asset, "The proxy must serve the compiled React frontend."
            assert guest.fetch(asset.group(1).decode())[0]
            assert guest.fetch("/static/admin/css/base.css")[0]
            guest.fetch("/admin/login/")
            print("HTTPS: certificate validated against isolated CA; SPA/JS/admin static loaded.", flush=True)
            places = guest.api("/api/placements/")
            assert len(places) >= 3
            paged = guest.api("/api/placements/?page=1&page_size=2")
            assert isinstance(paged, dict) and paged["next"].startswith(ORIGIN)
            chosen = next(p for p in places if p["can_apply"])
            pid = chosen["id"]
            assert guest.api(f"/api/placements/{pid}/")["id"] == pid
            assert guest.api("/api/placements/match/?course=3")
            guest.api("/api/applications/", 403)
            student.api("/api/auth/register/", 403, {"username":"bad", "password":"bad"}, csrf=False)
            student.api("/api/auth/register/", 403, {"username":"bad", "password":"bad"},
                        origin="https://wrong.invalid")
            username = "check_" + secrets.token_hex(5)
            password = secrets.token_urlsafe(26)
            account = student.api("/api/auth/register/", 201, {"username": username, "password": password})
            assert account["user"]["role"] == "student"
            sess = next(x for x in student.jar if x.name == "timpractice_demo_session")
            session_cookie = sess.value
            assert sess.secure and "HttpOnly" in sess._rest
            cs = next(x for x in student.jar if x.name == "timpractice_demo_csrf")
            assert cs.secure and "HttpOnly" in cs._rest
            curator.api("/api/auth/login/", 200, {"username":"demo_curator","password":curator_password})
            student.api("/api/curator/applications/", 403)
            application = student.api("/api/applications/", 201, {"placement":pid,"motivation":"Synthetic HTTPS check"})
            aid = application["id"]
            student.api("/api/applications/", 409, {"placement":pid,"motivation":"duplicate"})
            curator.api(f"/api/curator/applications/{aid}/return/", 200, {"reason":"clarify"})
            student.api(f"/api/applications/{aid}/resubmit/", 200, {"motivation":"Synthetic corrected check"})
            curator.api(f"/api/curator/applications/{aid}/approve/", 200, {})
            curator.api(f"/api/curator/applications/{aid}/complete/", 200, {})
            review = student.api("/api/reviews/", 201, {"application":aid,"rating":5,"tasks":"Synthetic HTTPS check"})
            rid = review["id"]
            curator.api(f"/api/curator/reviews/{rid}/publish/", 200, {})
            assert guest.api(f"/api/placements/{pid}/stats/")["review_count"] >= 1
            assert any(row["tasks"] == "Synthetic HTTPS check" for row in guest.api(f"/api/placements/{pid}/reviews/"))
            print("API: catalog, matching, auth/CSRF, roles, application return/resubmit/approval/completion, published review.", flush=True)
            if opt.browser:
                from playwright.sync_api import sync_playwright
                with sync_playwright() as pw:
                    browser = pw.chromium.launch(executable_path=str(opt.browser), headless=True)
                    # TLS already independently verified above. Do not modify the OS trust store.
                    page = browser.new_page(ignore_https_errors=True)
                    errors = []
                    page.on("pageerror", lambda exc: errors.append(str(exc)))
                    page.goto(ORIGIN + "/#catalog")
                    page.locator("article.card").first.wait_for(timeout=15000)
                    assert not errors, errors
                    browser.close()
                print("Browser: compiled React catalog rendered over HTTPS in isolated test profile.", flush=True)

            backup = state / "snapshot.sqlite3"
            run_command([sys.executable, "deploy/sqlite_backup.py", "backup", "--data-dir",
                         env["DEMO_DATA_DIR"], "--output", str(backup)], env)
            stop()
            start()
            assert student.api("/api/auth/session/")["user"]["username"] == username
            assert next(x.value for x in student.jar if x.name == "timpractice_demo_session") == session_cookie
            assert any(item["id"] == aid and item["status"] == "completed" for item in student.api("/api/applications/"))
            print("RESTART: same session ID and same completed application after proxy/backend restart.", flush=True)
            stop()
            run_command([sys.executable, "deploy/sqlite_backup.py", "restore", "--input", str(backup),
                         "--data-dir", str(state / "restored")], env)
            rejected = subprocess.run([sys.executable, "deploy/sqlite_backup.py", "restore", "--input",
                                       str(backup), "--data-dir", str(state / "restored")],
                                      cwd=ROOT, env=env, capture_output=True)
            assert rejected.returncode != 0, "Restoring over an existing DB must be refused."
            env["DEMO_DATA_DIR"] = str(state / "restored")
            start()
            assert student.api("/api/auth/session/")["user"]["username"] == username
            assert any(item["id"] == aid and item["status"] == "completed" for item in student.api("/api/applications/"))
            assert any(row["tasks"] == "Synthetic HTTPS check" for row in guest.api(f"/api/placements/{pid}/reviews/"))
            print("BACKUP/RESTORE: same session, application and published review in separate restored DB; overwrite refused.", flush=True)
        finally:
            stop()
    print("DEMO HTTPS CHECK: PASS; all temporary services stopped.", flush=True)


if __name__ == "__main__":
    main()
