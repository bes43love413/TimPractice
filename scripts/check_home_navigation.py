"""Проверка главной и навигации со временной учебной базой smoke_workflow."""
import os
from pathlib import Path
from playwright.sync_api import expect


def navigate_section(page, label):
    nav = page.get_by_role("navigation", name="Разделы TimPractice")
    toggle=nav.locator(".site-menu-toggle")
    if toggle.is_visible() and toggle.get_attribute("aria-expanded")=="false":
        toggle.click()
    nav.get_by_role("link", name=label, exact=True).click()


def check_home_navigation(browser, origin, password):
    def capture(page,name):
        folder=os.getenv("TIMPRACTICE_SCREENSHOTS")
        if folder:
            Path(folder).mkdir(parents=True,exist_ok=True)
            page.screenshot(path=str(Path(folder)/(name+".png")),full_page=True)

    def verify_width(page):
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), page.viewport_size

    def active(page, label):
        expect(page.get_by_role("navigation", name="Разделы TimPractice").locator("a[aria-current=page]")).to_have_text(label)

    def login(page, username):
        dialog=page.get_by_role("dialog")
        expect(dialog).to_be_visible()
        dialog.get_by_label("Логин",exact=True).fill(username)
        dialog.get_by_label("Пароль",exact=True).fill(password)
        dialog.get_by_role("button",name="Войти",exact=True).click()
        expect(page.get_by_role("button",name="Выйти",exact=True)).to_be_visible()

    context=browser.new_context(viewport={"width":1280,"height":920},locale="ru-RU")
    context.set_default_timeout(10000)
    errors=[]
    context.on("weberror",lambda error:errors.append(str(error.error)))
    page=context.new_page()
    title=page.get_by_role("heading",name="Найдите место для своей практики.",level=1)
    nav=page.get_by_role("navigation",name="Разделы TimPractice")
    toggle=nav.locator(".site-menu-toggle")
    try:
        # "/" is now home, not catalogue; no dependence on catalogue API.
        page.route("**/api/placements/",lambda route:route.abort())
        page.goto(origin+"/")
        expect(title).to_be_visible()
        expect(page.get_by_role("button",name="Вход",exact=True)).to_be_visible()
        active(page,"Главная")
        expect(page.get_by_text("Демонстрационные организации, места и условия вымышлены.",exact=False)).to_be_visible()
        expect(page.get_by_role("button",name="Войти в кабинет")).to_be_visible()
        page.unroute("**/api/placements/")
        capture(page,"01-home-desktop")
        page.get_by_role("link",name="Открыть каталог").click()
        expect(page.get_by_text("Найдено мест: 3")).to_be_visible()
        active(page,"Каталог практики")
        page.go_back()
        expect(title).to_be_visible()
        page.go_forward()
        expect(page.get_by_text("Найдено мест: 3")).to_be_visible()
        page.get_by_role("link",name="TimPractice, главная",exact=True).click()
        expect(title).to_be_visible()
        page.get_by_role("link",name="Подобрать по навыкам").click()
        expect(page.locator("#match-course")).to_be_visible()
        active(page,"Умный подбор")
        page.go_back()
        expect(title).to_be_visible()
        page.get_by_role("link",name="Сравнение предложений",exact=False).click()
        expect(page.get_by_role("table",name="Сравнение выбранных мест практики")).to_be_visible()
        active(page,"Сравнение")
        page.go_back()
        page.get_by_role("link",name="Сохранённые места",exact=False).click()
        expect(page.get_by_role("heading",name="Избранное",level=1)).to_be_visible()
        active(page,"Избранное")
        page.go_back()

        for width in (320,390,768,1280):
            page.set_viewport_size({"width":width,"height":900})
            page.goto(origin+"/#home")
            expect(title).to_be_visible()
            verify_width(page)
            if width<=760:
                expect(toggle).to_have_attribute("aria-expanded","false")
                expect(nav.get_by_role("link",name="Главная",exact=True)).not_to_be_visible()
                toggle.focus()
                page.keyboard.press("Enter")
                expect(toggle).to_have_attribute("aria-expanded","true")
                active(page,"Главная")
                page.keyboard.press("Tab")
                expect(nav.get_by_role("link",name="Главная",exact=True)).to_be_focused()
                page.keyboard.press("Escape")
                expect(toggle).to_be_focused()
                expect(toggle).to_have_attribute("aria-expanded","false")
                toggle.click()
                page.get_by_role("heading",name="Найдите место для своей практики.").click()
                expect(toggle).to_have_attribute("aria-expanded","false")
                if width==390:
                    capture(page,"02-home-mobile")
                    toggle.click()
                    capture(page,"03-home-mobile-menu")
                    page.keyboard.press("Escape")
                navigate_section(page,"Каталог практики")
                expect(page.get_by_text("Найдено мест: 3")).to_be_visible()
                expect(toggle).to_have_attribute("aria-expanded","false")
                active(page,"Каталог практики")
                verify_width(page)
                page.go_back()
                expect(title).to_be_visible()
                expect(toggle).to_have_attribute("aria-expanded","false")
            else:
                expect(toggle).not_to_be_visible()
                expect(nav.get_by_role("link",name="Каталог практики",exact=True)).to_be_visible()

        # Student/curator action changes on the home route after sign-in/out.
        page.set_viewport_size({"width":320,"height":850})
        page.get_by_role("button",name="Войти в кабинет").click()
        login(page,"demo_student")
        expect(page.get_by_role("heading",name="Ваши заявки и отзывы")).to_be_visible()
        expect(page.get_by_role("link",name="Мои заявки",exact=True)).not_to_be_visible()
        verify_width(page)
        toggle.click()
        expect(nav.get_by_role("link",name="Мои заявки",exact=True)).to_be_visible()
        expect(nav.get_by_role("link",name="Очередь заявок",exact=True)).to_have_count(0)
        page.keyboard.press("Escape")
        page.get_by_role("link",name="Перейти к заявкам").click()
        expect(page.get_by_role("heading",name="Мои заявки",level=1)).to_be_visible()
        active(page,"Мои заявки")
        verify_width(page)
        navigate_section(page,"Главная")
        expect(title).to_be_visible()
        page.set_viewport_size({"width":1280,"height":920})
        capture(page,"04-home-student")
        page.get_by_role("button",name="Выйти",exact=True).click()
        expect(page.get_by_role("button",name="Войти в кабинет")).to_be_visible()
        expect(page.get_by_role("button",name="Вход",exact=True)).to_be_focused()
        expect(nav.get_by_role("link",name="Мои заявки",exact=True)).to_have_count(0)
        page.get_by_role("button",name="Войти в кабинет").click()
        login(page,"demo_curator")
        expect(page.get_by_role("heading",name="Рабочее место куратора")).to_be_visible()
        capture(page,"05-home-curator")
        page.set_viewport_size({"width":390,"height":900})
        toggle.click()
        expect(nav.get_by_role("link",name="Очередь заявок",exact=True)).to_be_visible()
        expect(nav.get_by_role("link",name="Мои заявки",exact=True)).to_have_count(0)
        page.keyboard.press("Escape")
        page.get_by_role("link",name="Рассмотреть заявки").click()
        expect(page.get_by_role("heading",name="Очередь заявок",level=1)).to_be_visible()
        active(page,"Очередь заявок")
        verify_width(page)
        navigate_section(page,"Главная")
        page.get_by_role("link",name="Перейти к модерации").click()
        expect(page.get_by_role("heading",name="Модерация отзывов",level=1)).to_be_visible()
        active(page,"Модерация отзывов")
        verify_width(page)
        page.get_by_role("button",name="Выйти",exact=True).click()
        expect(page.get_by_role("button",name="Вход",exact=True)).to_be_visible()
        navigate_section(page,"Главная")
        expect(title).to_be_visible()
        assert not errors,errors
    finally:
        context.close()
    print("OK: главная без каталожного API, все основные действия, Back/Forward, роли, меню Enter/Tab/Escape/клик вне, активный раздел, 320/390/768/1280 px.")
