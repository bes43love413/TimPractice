"""Optional E2E smoke: run after running seed_demo and starting both servers.
Requires Python playwright, a Chromium browser, and a running frontend.
TIMPRACTICE_ORIGIN overrides http://127.0.0.1:5173.
Set TIMPRACTICE_CHROMIUM to the path to an already installed Chromium if needed.
Set TIMPRACTICE_TEST_STUDENT_PASSWORD and TIMPRACTICE_TEST_CURATOR_PASSWORD
to test session UI against locally provisioned demo accounts.
"""
import os
import re
from playwright.sync_api import sync_playwright, expect

origin = os.getenv("TIMPRACTICE_ORIGIN", "http://127.0.0.1:5173").rstrip("/")

with sync_playwright() as pw:
    executable = os.getenv("TIMPRACTICE_CHROMIUM")
    browser = pw.chromium.launch(executable_path=executable)
    try:
        page = browser.new_page(viewport={"width": 1180, "height": 840})
        page.goto(origin + "/")
        expect(page.get_by_role("heading", name="Найдите место для своей практики.")).to_be_visible()
        page.get_by_role("link", name="Открыть каталог").click()
        expect(page.get_by_text("Найдено мест: 3")).to_be_visible()
        page.get_by_label("Поиск по каталогу").fill("ЛАБОРАТОРИИ")
        expect(page.get_by_text("Найдено мест: 1")).to_be_visible()
        page.get_by_label("Поиск по каталогу").fill("")
        page.get_by_label("Формат практики").select_option("hybrid")
        expect(page.get_by_text("Найдено мест: 1")).to_be_visible()
        page.get_by_role("link", name="Практикант в группе агроданных").click()
        expect(page.get_by_role("heading", name="Практикант в группе агроданных")).to_be_visible()
        expect(page.get_by_text("Таблицы, SQL, проверка данных")).to_be_visible()
        page.get_by_role("link", name="Все места практики").click()
        expect(page.get_by_text("Найдено мест: 1")).to_be_visible()
        page.get_by_label("Формат практики").select_option("remote")
        expect(page.get_by_role("heading", name="Подходящих мест пока нет")).to_be_visible()
        page.get_by_role("button", name="Сбросить фильтры").click()
        expect(page.get_by_text("Найдено мест: 3")).to_be_visible()
        page.set_viewport_size({"width": 390, "height": 844})
        assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
        page.goto(origin + "/#place/9999")
        expect(page.get_by_role("alert")).to_contain_text("Такое место не найдено.")
        page.goto(origin + "/#catalog")
        catalog_requests = re.compile(r"/api/placements/(?:\?.*)?$")
        page.route(catalog_requests, lambda route: route.abort())
        page.reload()
        expect(page.get_by_role("alert")).to_contain_text("Сервер не отвечает.")
        page.unroute(catalog_requests)
        page.get_by_role("button", name="Повторить").click()
        expect(page.get_by_text("Найдено мест: 3")).to_be_visible()
        print("OK: каталог → поиск и фильтр → карточка → назад; пустая выдача, 404, ошибка сети, повтор, мобильная ширина.")
        accounts = (
            ("demo_student", "Студент", os.getenv("TIMPRACTICE_TEST_STUDENT_PASSWORD")),
            ("demo_curator", "Куратор", os.getenv("TIMPRACTICE_TEST_CURATOR_PASSWORD")),
        )
        for username, role, password in accounts:
            if not password:
                continue
            account = page.get_by_label("Учётная запись")
            page.get_by_role("button", name="Вход", exact=True).click()
            page.get_by_label("Логин", exact=True).fill(username)
            page.get_by_label("Пароль", exact=True).fill("deliberately wrong")
            page.get_by_role("button", name="Войти", exact=True).click()
            expect(account.get_by_role("alert")).to_have_text("Неверный логин или пароль.")
            page.get_by_label("Пароль", exact=True).fill(password)
            page.get_by_role("button", name="Войти", exact=True).click()
            expect(account.get_by_text(role, exact=True)).to_be_visible()
            page.reload()
            expect(account.get_by_text(role, exact=True)).to_be_visible()
            account.get_by_role("button", name="Выйти", exact=True).click()
            expect(account.get_by_role("button", name="Вход", exact=True)).to_be_visible()
            expect(page.get_by_text("Найдено мест: 3")).to_be_visible()
            assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
            print(f"OK: ошибка неверного пароля, вход как {role}, сохранение после обновления и выход.")
    finally:
        browser.close()
