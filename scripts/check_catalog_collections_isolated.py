"""Run the catalog/collections checks with isolated demo data and localhost ports."""
import os
from pathlib import Path
from playwright.sync_api import sync_playwright
from check_catalog_collections import check_catalog_collections
from smoke_workflow import run


def verify(origin, _password):
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.getenv("TIMPRACTICE_CHROMIUM") or None)
        try:
            evidence = os.getenv("TIMPRACTICE_SCREENSHOTS")
            check_catalog_collections(browser, origin, Path(evidence) if evidence else None)
        finally:
            browser.close()


if __name__ == "__main__":
    run(verify)
