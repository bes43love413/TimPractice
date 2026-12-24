"""Полный локальный smoke-тест TimPractice: от заявки до опубликованного отзыва.

Из корня проекта, в отдельном Python-окружении:
  python -m pip install -r backend/requirements.txt
  python -m pip install playwright
  python -m playwright install chromium
  npm ci --prefix frontend
  python scripts/smoke_workflow.py

Нужны Node.js версии, указанной в frontend/package.json, и два свободных
локальных порта (выбираются автоматически). Уже запущенные серверы не
используются. База SQLite, ключ Django и пароли одноразовые; исходные
backend/db.sqlite3 и backend/.env не копируются и не открываются.
TIMPRACTICE_CHROMIUM — необязательный путь к установленному Chromium;
TIMPRACTICE_BACKEND_PYTHON — Python с Django, если он в отдельном окружении.
"""
import json
import os
from pathlib import Path
import secrets
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from urllib.error import URLError
from urllib.request import urlopen

from playwright.sync_api import expect, sync_playwright
from check_catalog_experience import check_catalog_experience
from check_home_navigation import check_home_navigation, navigate_section


ROOT = Path(__file__).resolve().parents[1]


def capture(page, name):
    folder = os.getenv("TIMPRACTICE_SCREENSHOTS")
    if folder:
        Path(folder).mkdir(parents=True, exist_ok=True)
        page.screenshot(path=str(Path(folder) / (name + ".png")), full_page=True)


def check_catalog_search(page, origin):
    page.goto(origin + "/#catalog")
    search = page.get_by_role("searchbox", name="Поиск по каталогу")
    cards = page.locator("article.card h2")
    formats = page.get_by_role("region", name="Поиск и фильтры").get_by_label("Формат практики", exact=True)
    expect(cards).to_have_count(3)
    initial = cards.all_text_contents()
    place = "Практикант в группе агроданных"

    for query in ("SQL Таблицы", "Таблицы SQL", "  тАбЛиЦы   sQl  ", "таблицы, SQL", "SQL",
                  "SQL Клинский", "информатика Луговая", "практикант SQL"):
        search.fill(query)
        expect(cards).to_have_text([place])
    search.fill("SQL НеизвестныйНавык")
    expect(cards).to_have_count(0)
    search.fill("   ")
    expect(cards).to_have_text(initial)

    search.fill("SQL Таблицы")
    formats.select_option("hybrid")
    expect(cards).to_have_text([place])
    formats.select_option("onsite")
    expect(page.get_by_text("Подходящих мест пока нет")).to_be_visible()
    page.get_by_role("button", name="Сбросить фильтры").click()
    expect(search).to_have_value("")
    expect(formats).to_have_value("")
    expect(cards).to_have_text(initial)


def check_match_return(page, origin):
    page.goto(origin + "/#match")
    values = {"course": "3", "direction": "Прикладная информатика", "skills": "SQL, таблицы",
              "work_format": "hybrid", "min_stipend_rub": "0"}
    for field, value in values.items():
        control = page.locator("#match-" + field)
        if field in ("course", "work_format"):
            control.select_option(value)
        else:
            control.fill(value)
    requests = []
    def record(request):
        if "/api/placements/match/" in request.url:
            requests.append(request.url)
    page.on("request", record)
    try:
        page.get_by_role("button", name="Подобрать места").click()
        cards = page.locator(".match-card")
        expect(cards).to_have_count(3)
        titles = cards.locator("h3").all_text_contents()
        scores = cards.locator(".match-score").all_text_contents()
        for index, browser_back in ((0, True), (1, False)):
            cards.nth(index).get_by_role("link").click()
            expect(page.get_by_role("heading", level=1)).to_have_text(titles[index])
            if browser_back:
                page.go_back()
            else:
                page.get_by_role("link", name="К подбору").click()
            for field, value in values.items():
                expect(page.locator("#match-" + field)).to_have_value(value)
            expect(cards.locator("h3")).to_have_text(titles)
            expect(cards.locator(".match-score")).to_have_text(scores)
        assert len(requests) == 1, "Возврат к подбору не должен повторять запрос"
    finally:
        page.remove_listener("request", record)


def check_comparison_return(page, origin, login):
    selects = page.get_by_role("region", name="Выбор мест для сравнения").get_by_role("combobox")
    table = page.get_by_role("table", name="Сравнение выбранных мест практики")
    buttons = lambda name: page.get_by_role("button", name=name, exact=True)

    def visit_column(index, use_back):
        before = selects.evaluate_all("items => items.map(el => el.value)")
        expect(table.get_by_text("Загрузка…", exact=True)).to_have_count(0)
        rows = table.inner_text()
        link = table.get_by_role("link").nth(index)
        title = link.inner_text()
        link.click()
        expect(page.get_by_role("heading", level=1)).to_have_text(title)
        expect(table).not_to_be_visible()
        if use_back:
            page.go_back()
        else:
            page.get_by_role("link", name="К сравнению").click()
        expect(table).to_be_visible()
        assert selects.evaluate_all("items => items.map(el => el.value)") == before
        assert table.inner_text() == rows

    page.goto(origin + "/#compare")
    expect(selects).to_have_count(2)
    replacement = selects.first.locator("option:not(:checked)").first.get_attribute("value")
    selects.first.select_option(replacement)
    visit_column(0, use_back=True)
    buttons("Добавить третье место").click()
    expect(selects).to_have_count(3)
    visit_column(2, use_back=True)
    visit_column(1, use_back=False)
    buttons("Убрать третье место").click()
    visit_column(0, use_back=False)
    expect(selects).to_have_count(2)

    # Список избранных мест можно сравнить в заданном порядке; отображаются только отличия.
    page.goto(origin + "/#compare/3,1,2")
    expect(selects).to_have_count(3)
    assert selects.evaluate_all("items => items.map(el => el.value)") == ["3", "1", "2"]
    expect(table.get_by_text("Загрузка…", exact=True)).to_have_count(0)
    differences = page.get_by_label("Только различия", exact=True)
    differences.check()
    expect(table.get_by_role("rowheader", name="Опубликовано отзывов", exact=True)).to_have_count(0)
    expect(table.get_by_role("rowheader", name="Предлагаемая оплата в месяц", exact=True)).to_be_visible()
    visit_column(1, use_back=True)
    expect(differences).to_be_checked()
    capture(page, "04-comparison")
    differences.uncheck()
    expect(table.get_by_role("rowheader", name="Опубликовано отзывов", exact=True)).to_be_visible()

    # Вход со страницы каталога сохраняет также первое место, заданное карточкой.
    page.goto(origin + "/#place/3")
    page.get_by_role("link", name="Добавить это место к сравнению").click()
    expect(selects.first).to_have_value("3")
    buttons("Добавить третье место").click()
    visit_column(2, use_back=False)
    assert page.url.endswith("#compare/3")
    # Смена пользователя должна начать новое сравнение даже на той же странице.
    login(page, "demo_student")
    expect(selects).to_have_count(2)
    buttons("Добавить третье место").click()
    buttons("Выйти").click()
    expect(selects).to_have_count(2)


def verify(origin, password):
    def btn(page, name):
        return page.get_by_role("button", name=name, exact=True)

    def login(page, name):
        btn(page, "Вход").click()
        page.get_by_label("Логин", exact=True).fill(name)
        page.get_by_label("Пароль", exact=True).fill(password)
        btn(page, "Войти").click()
        expect(btn(page, "Выйти")).to_be_visible()

    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.getenv("TIMPRACTICE_CHROMIUM") or None)
        try:
            student, curator, guest = [
                browser.new_context(viewport={"width": width, "height": 900}, locale="ru-RU").new_page()
                for width in (390, 1366, 390)
            ]
            errors = []
            for page in (student, curator, guest):
                page.on("pageerror", lambda exc: errors.append(str(exc)))
            check_home_navigation(browser, origin, password)
            check_catalog_experience(browser, origin, password)
            check_catalog_search(guest, origin)
            check_comparison_return(guest, origin, login)
            check_match_return(student, origin)
            capture(student, "05-match-mobile")
            student.goto(origin + "/#reviews")
            expect(student.get_by_text("Войдите как студент, чтобы увидеть свои отзывы.")).to_be_visible()
            login(student, "demo_student")
            expect(student.get_by_role("heading", name="Мои отзывы")).to_be_visible()
            navigate_section(student, "Умный подбор")
            expect(student.locator("#match-course")).to_have_value("")
            expect(student.locator(".match-card")).to_have_count(0)
            curator.goto(origin + "/#curator/applications")
            login(curator, "demo_curator")
            expect(curator.get_by_text("Заявок с таким статусом пока нет")).to_be_visible()
            guest.goto(origin + "/#place/1")
            expect(guest.get_by_role("link", name="Все места практики")).to_have_attribute("href", "#catalog")

            navigate_section(student, "Каталог практики")
            student.get_by_role("link", name="Ассистент в агрохимической лаборатории").click()
            student.get_by_label("Мотивация", exact=True).fill("Хочу исследовать почвенные пробы.")
            btn(student, "Подать заявку").click()
            student.get_by_role("link", name="Перейти в мои заявки").click()
            expect(student.get_by_text("На рассмотрении", exact=True)).to_be_visible()
            application_id = student.request.get(origin + "/api/applications/").json()[0]["id"]
            btn(curator, "Обновить список").click()
            btn(curator, "Вернуть на доработку").click()
            reason = "Уточните, какие показатели почвы будете измерять."
            curator.get_by_label("Причина возврата").fill(reason)
            btn(curator, "Отправить на доработку").click()
            expect(curator.get_by_text("Студенту отправлена причина возврата.", exact=False)).to_be_visible()
            btn(student, "Обновить список").click()
            expect(student.get_by_text(reason)).to_be_visible()
            capture(student, "06-student-mobile")
            capture(curator, "07-curator")
            student.get_by_label("Исправленная мотивация").fill("Хочу измерять кислотность почвы.")
            btn(student, "Отправить повторно").click()
            expect(student.get_by_text("Исправления отправлены куратору.")).to_be_visible()
            btn(curator, "Обновить список").click()
            btn(curator, "Согласовать").click()
            btn(curator, "Да, подтвердить").click()
            expect(curator.get_by_text("Место согласовано.", exact=False)).to_be_visible()
            curator.get_by_label("Статус заявки").select_option("approved")
            btn(curator, "Подтвердить прохождение").click()
            btn(curator, "Да, подтвердить").click()
            expect(curator.get_by_text("Прохождение практики подтверждено.", exact=False)).to_be_visible()
            apps = student.request.get(origin + "/api/applications/").json()
            assert len(apps) == 1 and (apps[0]["id"], apps[0]["status"]) == (application_id, "completed")

            navigate_section(student, "Мои отзывы")
            btn(student, "Оставить отзыв").click()
            student.get_by_label("Общая оценка").select_option("5")
            student.get_by_label("Какие задачи вы выполняли?").fill("Отбирал почвенные пробы.")
            student.get_by_label("Фактическая оплата в месяц").fill("0")
            student.get_by_label("Был наставник").select_option("yes")
            btn(student, "Отправить отзыв").click()
            expect(student.get_by_text("Отзыв отправлен куратору на проверку.")).to_be_visible()
            review = student.request.get(origin + "/api/reviews/").json()[0]
            paths = [origin + "/api/placements/1/", origin + "/api/organizations/1/"]

            def still_private(*hidden_texts):
                for path in paths:
                    assert guest.request.get(path + "stats/").json()["review_count"] == 0
                    assert guest.request.get(path + "reviews/").json() == []
                # A cached page must not be mistaken for a fresh public result.
                guest.reload()
                feedback = guest.get_by_role("region", name="Опыт студентов")
                expect(feedback.get_by_role("heading", name="Здесь пока нет опубликованных отзывов")).to_be_visible()
                for text in hidden_texts:
                    expect(feedback.get_by_text(text, exact=True)).to_have_count(0)

            still_private("Отбирал почвенные пробы.")
            curator.get_by_role("link", name="Модерация отзывов").click()
            btn(curator, "Вернуть на доработку").click()
            curator.get_by_label("Причина возврата").fill("Опишите также обработку результатов.")
            btn(curator, "Подтвердить возврат").click()
            expect(curator.get_by_text("Отзыв возвращён студенту с комментарием.")).to_be_visible()
            still_private("Отбирал почвенные пробы.", "Опишите также обработку результатов.")
            btn(student, "Обновить отзывы").click()
            expect(student.get_by_text("Опишите также обработку результатов.")).to_be_visible()
            btn(student, "Исправить отзыв").click()
            final = "Отбирал пробы и заносил измерения кислотности почвы в лабораторный журнал."
            student.get_by_label("Какие задачи вы выполняли?").fill(final)
            btn(student, "Отправить повторно").click()
            expect(student.get_by_text("Отзыв отправлен куратору на проверку.")).to_be_visible()
            edited = student.request.get(origin + "/api/reviews/").json()
            assert len(edited) == 1 and (edited[0]["id"], edited[0]["status"]) == (review["id"], "pending")
            still_private(final, "Опишите также обработку результатов.")
            btn(curator, "Обновить очередь").click()
            expect(curator.get_by_text(final)).to_be_visible()
            btn(curator, "Опубликовать отзыв").click()
            expect(curator.get_by_text("Отзыв опубликован и включён в статистику.")).to_be_visible()
            for path in paths:
                stats = guest.request.get(path + "stats/").json()
                assert (stats["review_count"], stats["average_pay_rub"], stats["pay_answer_count"]) == (1, 0, 1)
                assert stats["had_mentor"]["percent"] == 100 and stats["stayed_employed"]["percent"] is None
                rows = guest.request.get(path + "reviews/").json()
                assert len(rows) == 1 and rows[0]["tasks"] == final
                assert not set(rows[0]) & {"student", "username", "student_username", "application", "return_reason"}
            guest.reload()
            expect(guest.get_by_text(final)).to_be_visible()
            public = guest.get_by_role("region", name="Опыт студентов")
            expect(public.get_by_text("Опишите также обработку результатов.", exact=True)).to_have_count(0)
            expect(public.get_by_text("demo_student", exact=True)).to_have_count(0)
            public.get_by_role("combobox", name="Оценка в отзыве").select_option("1")
            expect(public.get_by_text(final, exact=True)).to_have_count(0)
            expect(public.get_by_role("button", name="Показать все отзывы")).to_be_visible()
            expect(public.locator(".rv-count")).to_contain_text("Опубликовано отзывов: 1")
            public.get_by_role("button", name="Показать все отзывы").click()
            expect(public.get_by_text(final, exact=True)).to_be_visible()
            capture(guest, "08-published-review")
            btn(guest, "Вся организация").click()
            expect(guest.locator(".rv-count")).to_have_text("Организация · Опубликовано отзывов: 1")
            expect(guest.get_by_text("demo_student", exact=True)).to_have_count(0)
            for page in (student, curator, guest):
                assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            btn(student, "Выйти").click()
            expect(student.get_by_text("Войдите как студент, чтобы увидеть свои отзывы.")).to_be_visible()
            assert not errors, errors
            print("OK: заявка и отзыв прошли возврат и повторную подачу; до публикации отзыв скрыт и в API, и в гостевом интерфейсе; фильтр оценок не меняет статистику; выход.")
        finally:
            browser.close()


def verify_partner_catalog(origin):
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.getenv("TIMPRACTICE_CHROMIUM") or None)
        try:
            page = browser.new_page(viewport={"width": 390, "height": 844}, locale="ru-RU")
            errors = []
            page.on("pageerror", lambda exc: errors.append(str(exc)))
            page.goto(origin + "/#catalog")
            expect(page.get_by_text("Найдено мест: 34", exact=False)).to_be_visible()
            expect(page.locator("article.card")).to_have_count(6)
            search = page.get_by_role("searchbox", name="Поиск по каталогу")
            search.fill("кормов 1С")
            card = page.locator("article.card")
            expect(card).to_have_count(1)
            expect(card).to_contain_text("ДолговГрупп")
            card.get_by_role("heading").get_by_role("link").click()
            info = page.get_by_role("region", name="Сведения о практике")
            expect(info).to_contain_text("Открытый набор не подтверждён")
            expect(info.get_by_role("link").first).to_have_attribute("href", "https://www.timacad.ru/stati/studenty-timiriazevki-prokhodiat-praktiku-na-predpriiatiiakh-rossii")
            expect(page.get_by_role("button", name="Подать заявку")).to_have_count(0)
            expect(page.get_by_role("button", name="Подача заявки недоступна")).to_be_disabled()
            details = page.locator("article.cat-detail dl")
            expect(details).to_contain_text("Не указан")
            expect(details).to_contain_text("Оплата не указана")
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            page.get_by_role("link", name="Добавить это место к сравнению").click()
            table = page.get_by_role("table", name="Сравнение выбранных мест практики")
            expect(table).to_contain_text("ДолговГрупп")
            expect(table).to_contain_text("Опыт практики")
            navigate_section(page, "Умный подбор")
            page.locator("#match-course").select_option("1")
            page.locator("#match-direction").fill("Зоотехния")
            page.get_by_role("button", name="Подобрать места").click()
            actual = page.locator(".match-card").filter(has_text="Учёт кормов и оценка рациона")
            expect(actual).to_contain_text("требования к курсу не указаны")
            expect(actual.locator(".match-score")).to_contain_text("100%")
            actual.get_by_role("link").click()
            expect(info).to_be_visible()
            assert not errors, errors
            print("OK: 34 места, поиск по темам, источник в карточке, сравнение и подбор, узкий экран.")
        finally:
            browser.close()


def run(scenario=verify, extra_scenario=None):
    frontend = ROOT / "frontend"
    vite = frontend / "node_modules/vite/bin/vite.js"
    node = shutil.which("node")
    if not node or not vite.is_file():
        raise SystemExit("Нужны Node.js и зависимости: npm ci --prefix frontend")
    # Keep both sockets open while reserving ports so they cannot be identical.
    with socket.socket() as a, socket.socket() as b:
        a.bind(("127.0.0.1", 0)); b.bind(("127.0.0.1", 0))
        backend_port, frontend_port = a.getsockname()[1], b.getsockname()[1]
    origin = f"http://127.0.0.1:{frontend_port}"
    password = secrets.token_urlsafe(24)
    env = dict(os.environ, DJANGO_SETTINGS_MODULE="qa_settings", SECRET_KEY=secrets.token_urlsafe(48), DEBUG="false", QA_PASSWORD=password)
    python = os.getenv("TIMPRACTICE_BACKEND_PYTHON") or sys.executable
    with tempfile.TemporaryDirectory(prefix="timpractice-smoke-") as directory:
        temp = Path(directory)
        backend = temp / "backend"
        backend.mkdir()
        shutil.copy2(ROOT / "backend/manage.py", backend)
        for name in ("config", "catalog"):
            shutil.copytree(ROOT / "backend" / name, backend / name, ignore=shutil.ignore_patterns("__pycache__", ".env*", "*.sqlite3*"))
        (backend / "qa_settings.py").write_text(
            "from config.settings import *\n"
            "DATABASES = {'default': {'ENGINE': 'django.db.backends.sqlite3', 'NAME': BASE_DIR / 'smoke.sqlite3'}}\n",
            encoding="utf-8",
        )
        def manage(*args):
            subprocess.run([python, "manage.py", *args], cwd=backend, env=env, stdout=subprocess.DEVNULL, check=True)
        manage("migrate", "--noinput")
        manage("seed_demo")
        manage("shell", "-c", "import os; from django.contrib.auth import get_user_model; "
               "users = get_user_model().objects.filter(username__in=['demo_student','demo_curator']); "
               "[(u.set_password(os.environ['QA_PASSWORD']), u.save()) for u in users]")
        cfg = temp / "vite.config.mjs"
        cfg.write_text("export default " + json.dumps({
            "root": str(frontend), "cacheDir": str(temp / "vite-cache"),
            "envDir": str(temp), "server": {"host": "127.0.0.1", "port": frontend_port,
                "strictPort": True, "proxy": {"/api": {"target": f"http://127.0.0.1:{backend_port}", "changeOrigin": False}}},
        }), encoding="utf-8")
        procs = []
        try:
            for command, path in [([python, "manage.py", "runserver", f"127.0.0.1:{backend_port}", "--noreload"], backend),
                                  ([node, str(vite), "--config", str(cfg), "--configLoader", "native"], frontend)]:
                procs.append(subprocess.Popen(command, cwd=path, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL))
            deadline = time.monotonic() + 30
            while time.monotonic() < deadline and all(p.poll() is None for p in procs):
                try:
                    with urlopen(origin + "/api/placements/", timeout=1) as response:
                        if response.status == 200 and len(json.load(response)) == 3:
                            break
                except (URLError, OSError):
                    pass
                time.sleep(.15)
            else:
                raise RuntimeError("Учебные серверы не запустились или демоданные недоступны.")
            scenario(origin, password)
            if scenario is verify:
                manage("load_partner_catalog")
                manage("load_partner_catalog")
                verify_partner_catalog(origin)
            if extra_scenario is not None:
                manage("load_partner_catalog")
                manage("seed_demo", "--with-history")
                extra_scenario(origin, password)
        finally:
            for proc in reversed(procs):
                if proc.poll() is None:
                    proc.terminate()
                    try:
                        proc.wait(timeout=5)
                    except subprocess.TimeoutExpired:
                        proc.kill(); proc.wait()


if __name__ == "__main__":
    run()
