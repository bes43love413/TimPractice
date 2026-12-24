"""Дополнительные браузерные проверки границ TimPractice, без рабочей БД.

Из корня: python scripts/check_release_edges.py [--case имя ...] [--json путь].
Установка и необязательная переменная TIMPRACTICE_CHROMIUM — как в smoke_workflow.py.
Каждый запуск поднимает свои localhost-порты и временную БД, каждый сценарий
получает отдельный браузерный контекст. Никаких внешних сервисов/учёток.
"""
import argparse
import json
import os
import re
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

from playwright.sync_api import expect, sync_playwright
from smoke_workflow import run

LIST = re.compile(r"/api/placements/(?:\?.*)?$")
APPS = re.compile(r"/api/applications/$")
AGRO = "Практикант в группе агроданных"
SAMPLE = "Ассистент в агрохимической лаборатории"
SIZES = (320, 390, 768, 1280)


def btn(page, name):
    return page.get_by_role("button", name=name, exact=True)


def login(page, name, password):
    page.get_by_role("button", name=re.compile(r"^(Вход|Войти)$")).first.click()
    dialog = page.get_by_role("dialog")
    dialog.get_by_label("Логин", exact=True).fill(name)
    dialog.get_by_label("Пароль", exact=True).fill(password)
    btn(dialog, "Войти").click()
    expect(btn(page, "Выйти")).to_be_visible()


def real_rows(page, origin, placement):
    reply = page.request.get(origin + "/api/applications/")
    assert reply.ok, reply.status
    return [row for row in reply.json() if row["placement"] == placement]


def list_cards(page):
    return page.get_by_role("main").get_by_role("article").get_by_role("heading", level=2)


class Runner:
    def __init__(self, browser, origin, password):
        self.browser, self.origin, self.password = browser, origin, password

    @contextmanager
    def page(self, expected_error_paths=()):
        """Console resource errors allowed only for faults injected in this case."""
        context = self.browser.new_context(viewport={"width": 1280, "height": 900}, locale="ru-RU")
        page = context.new_page()
        page.set_default_timeout(9000)
        js_errors, console_errors = [], []
        page.on("pageerror", lambda exc: js_errors.append(str(exc)))

        def on_console(msg):
            if msg.type != "error":
                return
            path = urlsplit(msg.location.get("url", "")).path
            if (path in expected_error_paths
                    and msg.text.startswith("Failed to load resource")):
                return
            console_errors.append(f"{Path(path).name}: {msg.text}")

        page.on("console", on_console)
        try:
            yield page
            assert not js_errors, f"Неперехваченные ошибки JS: {js_errors}"
            assert not console_errors, f"Неожиданные console.error: {console_errors}"
        finally:
            context.close()

    def goto(self, page, hash_):
        page.goto(self.origin + "/#" + hash_)


def catalog_connection(run):
    with run.page(["/api/placements/"]) as page:
        # First visit the real demo, then interrupt the list request for a filter.
        run.goto(page, "catalog")
        expect(list_cards(page)).to_have_count(3)
        requests = []
        def block(route):
            requests.append(route.request.url)
            route.abort("connectionreset")
        page.route(LIST, block)
        page.get_by_label("Оплата", exact=True).select_option("paid")
        expect(page.get_by_role("alert")).to_be_visible()
        expect(list_cards(page)).to_have_count(0)
        assert any("payment=paid" in url for url in requests), requests
        page.unroute(LIST, block)
        page.get_by_role("button", name=re.compile("Повторить")).click()
        expect(list_cards(page)).to_have_text([AGRO])
        expect(page.get_by_label("Оплата", exact=True)).to_have_value("paid")
        expect(page.get_by_role("alert")).to_have_count(0)
        # Now ask the real endpoint for a valid result with zero records.
        page.get_by_label("Мой курс", exact=True).select_option("1")
        expect(list_cards(page)).to_have_count(0)
        expect(page.get_by_role("heading", name=re.compile("мест пока нет|Ничего не найдено", re.I))).to_be_visible()
        expect(page.get_by_role("alert")).to_have_count(0)
        btn(page, "Сбросить фильтры").click()
        expect(list_cards(page)).to_have_count(3)
    return "Разрыв GET → сообщение и повтор → 1 место; 1 курс + платно → 0; сброс → 3."


def catalog_bad_payload(run):
    with run.page() as page:
        # This is a contract test, not a claim that the current Django emits null.
        page.route(LIST, lambda route: route.fulfill(status=200, content_type="application/json", body="null"))
        run.goto(page, "catalog")
        expect(page.get_by_role("alert")).to_be_visible(timeout=3500)
        page.unroute(LIST)
        page.get_by_role("button", name=re.compile("Повторить")).click()
        expect(list_cards(page)).to_have_count(3)
    return "На 200/null есть явная ошибка и повтор восстанавливает три реальных места."


def missing_place(run):
    with run.page(["/api/placements/99999/"]) as page:
        run.goto(page, "place/99999")
        expect(page.get_by_role("alert")).to_contain_text(re.compile("не найден|недоступ", re.I))
        expect(btn(page, "Войти и подать заявку")).to_have_count(0)
        page.get_by_role("main").get_by_role("link", name=re.compile("каталог|Все места практики", re.I)).first.click()
        expect(list_cards(page)).to_have_count(3)
    return "Настоящий 404 у несуществующей карточки; без кнопки заявки, с возвратом в рабочий каталог."


def filter_return(run):
    with run.page() as page:
        run.goto(page, "catalog")
        fields = page.get_by_role("region", name="Поиск и фильтры")
        fields.get_by_label("Оплата", exact=True).select_option("paid")
        fields.get_by_label("Мой курс", exact=True).select_option("2")
        fields.get_by_label("Формат практики", exact=True).select_option("hybrid")
        fields.get_by_role("searchbox").fill("Таблицы SQL")
        page.get_by_label("Порядок", exact=True).select_option("payment")
        expect(list_cards(page)).to_have_text([AGRO])
        page.get_by_role("link", name=AGRO, exact=True).click()
        expect(page.get_by_role("heading", name=AGRO, level=1)).to_be_visible()
        page.go_back()
        expect(list_cards(page)).to_have_text([AGRO])
        for label, value in [("Оплата", "paid"), ("Мой курс", "2"), ("Формат практики", "hybrid"), ("Порядок", "payment")]:
            expect(page.get_by_label(label, exact=True)).to_have_value(value)
        expect(fields.get_by_role("searchbox")).to_have_value("Таблицы SQL")
    return "Назад из карточки: три фильтра, текст, сортировка и одна найденная строка сохранились."


def missing_favorite(run):
    with run.page() as page:
        run.goto(page, "catalog")
        page.get_by_role("button", name="Добавить в избранное: "+SAMPLE, exact=True).click()
        # Simulate one formerly saved record dropping out of a valid catalogue response.
        def without_one(route):
            reply = route.fetch()
            assert reply.ok
            route.fulfill(response=reply, json=[item for item in reply.json() if item["id"] != 1])
        unpaged = re.compile(r"/api/placements/$")
        page.route(unpaged, without_one)
        run.goto(page, "favorites")
        # Catalog and Favorites can share a cached GET; force a new server read.
        page.reload()
        expect(page.get_by_role("heading", name="Недоступные места")).to_be_visible()
        btn(page, "Убрать место №1").click()
        expect(page.get_by_role("heading", name="Пока нет сохранённых мест")).to_be_visible()
        page.unroute(unpaged, without_one)
        page.reload()
        expect(page.get_by_role("heading", name="Пока нет сохранённых мест")).to_be_visible()
    return "Сохранённое место исчезло в ответе каталога: явное сообщение, удаление и пустой список после перезагрузки."


def compare_column(run):
    path = "/api/placements/1/stats/"
    with run.page([path]) as page:
        counts = {"1": 0, "2": 0}
        def count(req):
            for key in counts:
                if urlsplit(req.url).path == f"/api/placements/{key}/stats/":
                    counts[key] += 1
        page.on("request", count)
        page.route("**"+path, lambda route: route.abort("connectionreset"))
        run.goto(page, "compare/1,2")
        table = page.get_by_role("table", name="Сравнение выбранных мест практики")
        selected = page.get_by_role("region", name="Выбор мест для сравнения").get_by_role("combobox")
        expect(selected.nth(1)).to_have_value("2")
        cells = table.get_by_role("row", name=re.compile("^Опубликовано отзывов")).get_by_role("cell")
        expect(cells.nth(0)).to_contain_text(re.compile("Не удалось загрузить|Недоступ",re.I))
        expect(cells.nth(1)).to_have_text("0")
        before = counts.copy()
        page.unroute("**"+path)
        table.get_by_role("button", name=re.compile("Повторить")).click()
        expect(cells).to_have_text(["0", "0"])
        expect(selected.first).to_have_value("1")
        assert counts == {"1": before["1"]+1, "2": before["2"]}, (before, counts)
    return "Сбой первой колонки не обнулил вторую; повтор запросил статистику только для первой."


def match_retry(run):
    path = "/api/placements/match/"
    with run.page([path]) as page:
        run.goto(page, "match")
        page.locator("#match-course").select_option("2")
        page.locator("#match-skills").fill("SQL, Таблицы")
        page.route("**"+path+"?*",lambda route: route.abort("connectionreset"))
        btn(page, "Подобрать места").click()
        expect(page.get_by_role("alert")).to_be_visible()
        expect(page.locator("#match-skills")).to_have_value("SQL, Таблицы")
        page.unroute("**"+path+"?*")
        btn(page, "Подобрать места").click()
        region = page.get_by_role("region", name="Результаты подбора")
        card = region.get_by_role("article").filter(has=page.get_by_role("link", name=AGRO))
        card.locator("summary").first.click()
        expect(card.get_by_text("Навыки", exact=True)).to_be_visible()
        expect(card).to_contain_text(re.compile("вес|соответств|совпа", re.I))
        expect(page.get_by_role("alert")).to_have_count(0)
    return "После потери связи сохранились курс и навыки; повтор вернул объяснение оценки от реального API."


def double_submit(run):
    with run.page() as page:
        run.goto(page, "place/3")
        login(page, "demo_student", run.password)
        assert not real_rows(page, run.origin, 3)
        field = page.get_by_label("Мотивация", exact=True)
        field.fill("Хочу вести дневник наблюдений на опытных делянках.")
        waiting = []
        def hold_once(route):
            if route.request.method == "POST":
                waiting.append(route)  # Hold the real HTTP write until both clicks have landed.
            else:
                route.continue_()
        page.route(APPS, hold_once)
        submit = btn(page, "Подать заявку")
        with page.expect_request(lambda r: r.method=="POST" and urlsplit(r.url).path=="/api/applications/"):
            submit.dblclick(delay=25)
        expect(field.locator("xpath=ancestor::form")).to_have_attribute("aria-busy","true")
        assert len(waiting) == 1, f"POST при двойном нажатии: {len(waiting)}"
        with page.expect_response(lambda r:r.request.method=="POST" and urlsplit(r.url).path=="/api/applications/") as response:
            waiting[0].continue_()
        assert response.value.status == 201
        page.unroute(APPS, hold_once)
        expect(page.get_by_role("link", name=re.compile("Перейти в мои заявки"))).to_be_visible()
        rows = real_rows(page, run.origin, 3)
        assert len(rows)==1 and rows[0]["status"]=="submitted", rows
        page.reload()
        expect(page.get_by_role("link", name=re.compile("Перейти в мои заявки"))).to_be_visible()
        assert [x["id"] for x in real_rows(page,run.origin,3)] == [rows[0]["id"]]
    return "Двойное нажатие во время незавершённого запроса: 1 POST, 201, в БД одна заявка; ID тот же после F5."


def lost_receipt(run):
    with run.page(["/api/applications/"]) as page:
        run.goto(page, "place/2")
        login(page, "demo_student", run.password)
        assert not real_rows(page, run.origin, 2)
        field = page.get_by_label("Мотивация", exact=True)
        text = "Хочу проверить расчёты и научиться составлять сводные таблицы."
        field.fill(text)
        processed, posted = [], []
        def record(req):
            if req.method == "POST" and urlsplit(req.url).path == "/api/applications/":
                posted.append(req.method)
        page.on("request", record)
        def drop_reply(route):
            if route.request.method != "POST":
                return route.continue_()
            processed.append(route.fetch().status)  # Real server has already committed.
            route.abort("connectionreset")         # Client did not receive the receipt.
        page.route(APPS, drop_reply)
        submit = btn(page, "Подать заявку")
        submit.click()
        expect(page.get_by_role("alert")).to_be_visible()
        assert processed == [201] and len(posted) == 1, (processed, posted)
        before = real_rows(page, run.origin, 2)
        assert len(before)==1 and before[0]["motivation"]==text
        expect(field).to_have_value(text)
        page.unroute(APPS, drop_reply)
        # Both server reconciliation via a 409 and a stronger UI that requires a
        # refresh *before* any new POST are safe. The invariants below apply to both.
        if submit.is_disabled():
            expected_posts = 1
            outcome = "Повтор заблокирован до обновления; лишний POST не был отправлен."
        else:
            with page.expect_response(lambda r:r.request.method=="POST" and urlsplit(r.url).path=="/api/applications/") as retry:
                submit.click()
            assert retry.value.status == 409, retry.value.status
            expected_posts = 2
            outcome = "Повторный POST получил 409."
        page.get_by_role("button", name=re.compile("Обновить заявки")).click()
        expect(page.get_by_role("link", name=re.compile("Перейти в мои заявки"))).to_be_visible()
        after = real_rows(page, run.origin, 2)
        assert len(after)==1 and after[0]["id"]==before[0]["id"], after
        assert len(posted) == expected_posts, posted
    return "При потере ответа после 201 обновление показало единственную исходную заявку. " + outcome


def role_navigation(run):
    with run.page() as page:
        run.goto(page, "place/1")
        expect(btn(page, "Войти и подать заявку")).to_be_visible()
        nav = page.get_by_role("navigation", name=re.compile("TimPractice|Основн", re.I)).first
        for href in ["#applications","#reviews","#curator/applications","#curator/reviews"]:
            expect(nav.locator('a[href="'+href+'"]')).to_have_count(0)
        login(page,"demo_student",run.password)
        expect(nav.locator('a[href="#applications"]')).to_be_visible()
        expect(nav.locator('a[href="#reviews"]')).to_be_visible()
        expect(nav.locator('a[href="#curator/reviews"]')).to_have_count(0)
        nav.locator('a[href="#reviews"]').click()
        expect(page.get_by_role("region", name="Мои отзывы")).to_be_visible()
        expect(page.get_by_role("button", name="Опубликовать отзыв")).to_have_count(0)
        btn(page,"Выйти").click()
        expect(nav.locator('a[href="#reviews"]')).to_have_count(0)
        expect(page.get_by_role("region",name="Мои отзывы")).to_have_count(0)
        login(page,"demo_curator",run.password)
        expect(nav.locator('a[href="#applications"]')).to_have_count(0)
        nav.locator('a[href="#curator/reviews"]').click()
        expect(page.get_by_role("region",name="Отзывы на проверке")).to_be_visible()
        expect(page.get_by_role("button",name="Оставить отзыв")).to_have_count(0)
    return "В одном браузере гость → студент → выход → куратор: меню сменилось, приватные секции исчезли после выхода."


def keyboard(run):
    with run.page() as page:
        run.goto(page,"catalog")
        page.keyboard.press("Tab")
        expect(page.get_by_role("link",name=re.compile("к содержанию",re.I))).to_be_focused()
        page.keyboard.press("Enter")
        expect(page.get_by_role("main")).to_be_focused()
        run.goto(page,"place/1")
        guest = btn(page, "Войти и подать заявку")
        expect(guest).to_be_visible()
        # Focus via real Tab events from the document, not JS focus() on the target.
        for _ in range(70):
            if guest.evaluate("el => el === document.activeElement"):
                break
            page.keyboard.press("Tab")
        expect(guest).to_be_focused()
        page.keyboard.press("Enter")
        dialog = page.get_by_role("dialog")
        expect(dialog.get_by_label("Логин")).to_be_focused()
        page.keyboard.press("Tab")
        expect(dialog.get_by_label("Пароль")).to_be_focused()
        page.keyboard.press("Tab")
        expect(btn(dialog, "Войти")).to_be_focused()
        page.keyboard.press("Shift+Tab")
        expect(dialog.get_by_label("Пароль")).to_be_focused()
        page.keyboard.press("Escape")
        expect(guest).to_be_focused()
        run.goto(page,"compare/1,2,3")
        diff = page.get_by_label("Только различия",exact=True)
        expect(diff).to_be_visible()
        for _ in range(80):
            if diff.evaluate("el => el === document.activeElement"):
                break
            page.keyboard.press("Tab")
        expect(diff).to_be_focused()
        page.keyboard.press("Space")
        expect(diff).to_be_checked()
    return "Только клавиатура: skip-link, переход к форме, Tab/Shift+Tab в диалоге, Escape и возврат фокуса, Space в сравнении."


def viewport(run, width):
    checks = []
    with run.page() as page:
        def fit(route, visible):
            run.goto(page, route)
            expect(visible()).to_be_visible()
            # Compare client and content widths; internal table scroll is allowed.
            sizes = page.evaluate("() => [document.documentElement.clientWidth, document.documentElement.scrollWidth]")
            assert sizes[1] <= sizes[0]+1, f"{route}: ширина страницы {sizes[1]} при окне {sizes[0]}"
            checks.append(route)
        page.set_viewport_size({"width":width,"height":844})
        fit("match", lambda: page.locator("#match-course"))
        fit("compare/1,2,3", lambda: page.get_by_role("table").get_by_role("rowheader",name="Минимальный курс"))
        if width in (320,390):
            scroll = page.get_by_role("region",name="Таблица сравнения мест")
            w = scroll.evaluate("el=>[el.clientWidth,el.scrollWidth]")
            if w[1] > w[0]+1:
                scroll.focus()
                page.keyboard.press("ArrowRight")
                page.wait_for_function("el => el.scrollLeft > 0",arg=scroll.element_handle())
        # Login may be in the mobile menu: use the common header at desktop for
        # session setup only, then exercise the actual target width for every page.
        page.set_viewport_size({"width":1280,"height":844})
        login(page,"demo_student",run.password)
        page.set_viewport_size({"width":width,"height":844})
        fit("applications",lambda:page.get_by_role("region",name="Личные заявки"))
        fit("reviews",lambda:page.get_by_role("region",name="Мои отзывы"))
        page.set_viewport_size({"width":1280,"height":844})
        btn(page,"Выйти").click()
        login(page,"demo_curator",run.password)
        page.set_viewport_size({"width":width,"height":844})
        fit("curator/applications",lambda:page.get_by_role("region",name="Заявки студентов"))
        fit("curator/reviews",lambda:page.get_by_role("region",name="Отзывы на проверке"))
    return f"{width}px: 6 из 6 маршрутов без горизонтальной прокрутки документа ({', '.join(checks)})."


CASES = {
    "catalog-connection": catalog_connection,
    "catalog-bad-payload": catalog_bad_payload,
    "missing-place": missing_place,
    "filter-return": filter_return,
    "missing-favorite": missing_favorite,
    "comparison-partial": compare_column,
    "match-retry": match_retry,
    "double-submit": double_submit,
    "lost-receipt": lost_receipt,
    "roles": role_navigation,
    "keyboard": keyboard,
    **{f"width-{w}": (lambda run,w=w: viewport(run,w)) for w in SIZES},
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case",nargs="+",choices=CASES,help="По умолчанию: все сценарии.")
    parser.add_argument("--json",type=Path,help="Сохранить версию браузера, время и факт по каждому сценарию.")
    args = parser.parse_args()
    report = {"started_utc": datetime.now(timezone.utc).isoformat(), "cases": []}

    def verify(origin,password):
        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=os.getenv("TIMPRACTICE_CHROMIUM") or None)
            try:
                report["browser"] = "Chromium " + browser.version
                runner = Runner(browser,origin,password)
                for name in dict.fromkeys(args.case or CASES):
                    try:
                        detail = CASES[name](runner)
                        result = {"case":name,"status":"PASS","detail":detail}
                    except Exception as exc:
                        message = str(exc).strip().replace(password,"<demo-password>")
                        main_message, _, log = message.partition("Call log:")
                        waiting = next((line.strip() for line in log.splitlines() if "waiting for" in line), "")
                        detail = main_message.strip() or type(exc).__name__
                        if waiting:
                            detail += " · " + waiting[:240]
                        result = {"case":name,"status":"FAIL","detail":detail}
                    print(f"{result['status']} {name}: {detail}",flush=True)
                    report["cases"].append(result)
            finally:
                browser.close()

    run(verify)
    report["finished_utc"] = datetime.now(timezone.utc).isoformat()
    if args.json:
        args.json.write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    n = len(report["cases"])
    ok = sum(x["status"]=="PASS" for x in report["cases"])
    print(f"Итог: {ok}/{n}.")
    raise SystemExit(int(ok != n))


if __name__ == "__main__":
    main()
