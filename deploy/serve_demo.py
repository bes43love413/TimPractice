"""Start only behind the TLS reverse proxy, never on a public interface."""
import os
from pathlib import Path
import sys

from waitress import serve

BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE / "backend"))
os.environ["DJANGO_SETTINGS_MODULE"] = "config.settings_demo"

from django.core.wsgi import get_wsgi_application  # noqa: E402

application = get_wsgi_application()
if __name__ == "__main__":
    # 0.0.0.0 is used only inside the private Docker network, not on the host.
    serve(application, host=os.environ.get("DEMO_LISTEN_HOST", "127.0.0.1"),
          port=int(os.environ.get("DEMO_LISTEN_PORT", "18080")),
          url_scheme="https", clear_untrusted_proxy_headers=True, threads=4,
          ident="TimPractice")
