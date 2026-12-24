"""Проверки каталога в браузере. Запускаются с временными демоданными smoke_workflow.

check_catalog_experience принимает уже запущенный Playwright Browser, адрес
локального фронтенда и одноразовый пароль demo_student. Базу не изменяет.
"""
import os
from pathlib import Path
from playwright.sync_api import expect


def check_catalog_experience(browser, origin, password):
    def screenshot(page, name):
        folder = os.getenv("TIMPRACTICE_SCREENSHOTS")
        if folder:
            Path(folder).mkdir(parents=True, exist_ok=True)
            page.screenshot(path=str(Path(folder) / (name + ".png")), full_page=True)

    def verify_width(page):
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), page.viewport_size

    context = browser.new_context(viewport={"width": 1280, "height": 900}, locale="ru-RU")
    context.set_default_timeout(7000)
    errors = []
    context.on("weberror", lambda error: errors.append(str(error.error)))
    page = context.new_page()
    place2 = "Практикант в группе агроданных"
    place3 = "Наблюдатель полевых опытов"
    try:
        page.goto(origin + "/#catalog")
        cards = page.locator("article.card h2")
        expect(cards).to_have_count(3)
        initial = cards.all_text_contents()
        reset = page.get_by_role("button", name="Сбросить фильтры")
        expect(reset).to_be_visible()
        screenshot(page, "01-catalog-desktop")
        filters = page.get_by_role("region", name="Поиск и фильтры")
        filters.get_by_label("Мой курс").select_option("1")
        expect(cards).to_have_text([place3])
        filters.get_by_label("Оплата", exact=True).select_option("unknown")
        expect(page.get_by_role("heading", name="Подходящих мест пока нет")).to_be_visible()
        reset.click()
        filters.get_by_label("Оплата", exact=True).select_option("unknown")
        expect(cards).to_have_text([initial[0]])
        filters.get_by_label("Оплата", exact=True).select_option("unpaid")
        expect(cards).to_have_text([place3])
        filters.get_by_label("Оплата", exact=True).select_option("paid")
        filters.get_by_label("Мой курс").select_option("2")
        filters.get_by_label("Формат практики").select_option("hybrid")
        filters.get_by_label("Поиск по каталогу").fill("Таблицы SQL")
        expect(cards).to_have_text([place2])
        filters.get_by_label("Поиск по каталогу").fill("sQl,  ТАБЛИЦЫ")
        expect(cards).to_have_text([place2])
        reset.click()
        page.get_by_label("Порядок", exact=True).select_option("payment")
        expect(cards).to_have_text([place2, place3, initial[0]])
        for title in (place2, place3):
            page.get_by_role("button", name="Добавить в избранное: "+title, exact=True).click()
        page.reload()
        expect(page.get_by_role("button", name="Убрать из избранного: "+place2)).to_have_attribute("aria-pressed", "true")
        page.get_by_role("link", name="Избранное").click()
        expect(cards).to_have_text([place2, place3])
        expect(page.get_by_role("link", name="Сравнить выбранные")).to_have_attribute("href", "#compare/2,3")
        page.get_by_role("checkbox", name="Сравнить: "+place2).uncheck()
        expect(page.get_by_role("button", name="Сравнить выбранные")).to_be_disabled()
        page.get_by_role("checkbox", name="Сравнить: "+place2).check()
        second = context.new_page()
        second.goto(origin + "/#favorites")
        expect(second.locator("article.card h2")).to_have_count(2)
        second.get_by_role("button", name="Убрать из избранного: "+place3).click()
        expect(cards).to_have_text([place2])
        second.close()
        page.get_by_role("link", name=place2).click()
        expect(page.get_by_role("link", name="В избранное", exact=False)).to_have_attribute("href", "#favorites")
        expect(page.get_by_role("heading", name=place2)).to_be_visible()
        verify_width(page)
        screenshot(page, "02-placement-desktop")
        guest = page.get_by_role("button", name="Войти и подать заявку")
        guest.click()
        dialog = page.get_by_role("dialog", name="Вход в учётную запись")
        expect(dialog.get_by_label("Логин")).to_be_focused()
        page.keyboard.press("Escape")
        expect(dialog).to_have_count(0)
        expect(guest).to_be_focused()
        guest.click()
        dialog.get_by_label("Логин").fill("demo_student")
        dialog.get_by_label("Пароль").fill("not-the-password")
        dialog.get_by_role("button", name="Войти",exact=True).click()
        expect(dialog.get_by_role("alert")).to_have_text("Неверный логин или пароль.")
        dialog.get_by_label("Пароль").fill(password)
        dialog.get_by_role("button", name="Войти",exact=True).click()
        expect(page.get_by_label("Мотивация",exact=True)).to_be_visible()
        expect(page.get_by_role("button",name="Выйти",exact=True)).to_be_visible()
        assert page.url.endswith("#favorites/place/2")
        page.get_by_role("button",name="Выйти",exact=True).click()
        for width in (320,390,768,1280):
            page.set_viewport_size({"width":width,"height":844})
            for hash_, wait in (("catalog", "Где пройти практику?"),("place/2",place2),("favorites","Избранное")):
                page.goto(origin + "/#" + hash_)
                expect(page.get_by_role("heading", name=wait, exact=True,level=1)).to_be_visible()
                verify_width(page)
                if width==390 and hash_=="catalog": screenshot(page,"03-catalog-mobile")
        # A reference-only card is not in this revision of the demo fixture.
        # Add the documented reference field to a real response in this context only.
        def reference(route):
            response = route.fetch()
            detail = response.json()
            detail["reference"] = {"kind":"partner","label":"Справочная карточка","summary":"Условия набора уточняются.",
                                   "sources":[{"label":"Официальный источник","url":"https://example.org/program"}]}
            detail["min_course"] = None
            route.fulfill(response=response, json=detail)
        page.route("**/api/placements/1/", reference)
        page.goto(origin + "/#place/1")
        expect(page.get_by_text("Открытый набор не подтверждён.", exact=False)).to_be_visible()
        expect(page.get_by_role("link", name="Официальный источник")).to_have_attribute("href","https://example.org/program")
        expect(page.get_by_role("button", name="Войти и подать заявку")).to_have_count(0)
        assert not errors, errors
    finally:
        context.close()

    blocked = browser.new_context()
    blocked.add_init_script("Object.defineProperty(window, 'localStorage', {get(){throw new Error('Storage disabled')}})")
    page = blocked.new_page()
    try:
        page.goto(origin + "/#catalog")
        page.get_by_role("button", name="Добавить в избранное: "+place3).click()
        page.get_by_role("link", name="Избранное").click()
        expect(page.get_by_text("Браузер не разрешил постоянное сохранение.",exact=False)).to_be_visible()
        expect(page.get_by_role("link", name=place3)).to_be_visible()
    finally:
        blocked.close()
    print("OK: фильтры/поиск/сброс/сортировка; избранное, перезагрузка, вкладки, отказ хранилища; вход из карточки; справочная карточка (контракт); 320/390/768/1280 px.")
