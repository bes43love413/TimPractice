"""Portal and real registration in an isolated database; published history is labelled demo."""
import os
from pathlib import Path

from playwright.sync_api import expect, sync_playwright
from smoke_workflow import run

PASSWORD = "Fictitious!Browser928$"


def launch(pw):
    return pw.chromium.launch(executable_path=os.getenv("TIMPRACTICE_CHROMIUM") or None)


def verify_registration(origin, _password):
    with sync_playwright() as pw:
        browser = launch(pw)
        try:
            page = browser.new_page(viewport={"width": 390, "height": 844}, locale="ru-RU")
            errors = []
            page.on("pageerror", lambda exc: errors.append(str(exc)))
            page.goto(origin)
            expect(page.locator(".portal-market-stats")).to_contain_text("3")
            expect(page.get_by_text("Здесь появятся первые отзывы")).to_be_visible()
            # Home search really navigates with its query, not a decorative input.
            page.get_by_role("searchbox",name="Поиск места, организации или навыка").fill("SQL")
            page.get_by_role("button", name="Найти", exact=True).click()
            expect(page.locator("article.card h2")).to_have_count(1)
            expect(page.locator("article.card h2")).to_contain_text("Практикант в группе агроданных")
            page.locator("article.card h2 a").click()
            page.get_by_role("button",name="Создать аккаунт студента").click()
            dialog=page.get_by_role("dialog",name="Создайте аккаунт студента")
            expect(dialog).to_be_visible()
            dialog.get_by_label("Логин",exact=True).fill("portal_student")
            dialog.get_by_label("Пароль",exact=True).fill(PASSWORD)
            dialog.get_by_label("Повторите пароль").fill("different-password")
            dialog.get_by_role("button",name="Зарегистрироваться",exact=True).click()
            expect(dialog.get_by_role("alert")).to_have_text("Пароли не совпадают.")
            dialog.get_by_label("Повторите пароль").fill(PASSWORD)
            dialog.get_by_role("button",name="Зарегистрироваться",exact=True).click()
            expect(page.get_by_role("button",name="Выйти",exact=True)).to_be_visible()
            expect(page.locator(".auth .role")).to_have_text("Студент")
            expect(page.get_by_role("heading",name="Откликнуться на место")).to_be_visible()
            page.get_by_label("Мотивация",exact=True).fill("Учебный сценарий: хочу работать с таблицами.")
            page.get_by_role("button",name="Подать заявку",exact=True).click()
            expect(page.get_by_role("heading",name="Вы уже подали заявку на это место")).to_be_visible()
            assert len(page.request.get(origin+"/api/applications/").json())==1
            assert page.request.get(origin+"/api/curator/applications/").status == 403
            page.reload()
            expect(page.locator(".auth .username")).to_have_text("portal_student")
            page.get_by_role("button",name="Выйти",exact=True).click()
            page.get_by_role("button",name="Вход",exact=True).click()
            dialog=page.get_by_role("dialog",name="Вход в учётную запись")
            dialog.get_by_label("Логин",exact=True).fill("portal_student")
            dialog.get_by_label("Пароль",exact=True).fill(PASSWORD)
            dialog.get_by_role("button",name="Войти",exact=True).click()
            expect(page.locator(".auth .username")).to_have_text("portal_student")
            page.get_by_role("button",name="Выйти",exact=True).click()
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            assert not errors, errors
            print("OK: поиск, регистрация из карточки, подтверждение пароля, исключительно роль студента, сохранение сессии, повторный вход.")
        finally:
            browser.close()


def verify_live_home(origin, _password):
    with sync_playwright() as pw:
        browser=launch(pw)
        try:
            page=browser.new_page(viewport={"width":1440,"height":1200},locale="ru-RU")
            errors=[]
            page.on("pageerror",lambda exc:errors.append(str(exc)))
            page.goto(origin)
            expect(page.locator(".portal-market-stats")).to_contain_text("34")
            expect(page.locator(".portal-market-stats")).to_contain_text("32")
            expect(page.locator(".portal-review blockquote")).to_contain_text("Учебный пример отзыва")
            expect(page.locator(".portal-review-meta")).to_contain_text("Учебное место")
            expect(page.get_by_text("Отзывов: 1",exact=True)).to_be_visible()
            expect(page.get_by_role("button",name="Регистрация",exact=True)).to_be_visible()
            folder=os.getenv("TIMPRACTICE_PORTAL_SCREENSHOTS")
            if folder:
                Path(folder).mkdir(parents=True,exist_ok=True)
                page.screenshot(path=str(Path(folder)/"portal-desktop.png"))
                page.screenshot(path=str(Path(folder)/"portal-desktop-full.png"),full_page=True)
            page.locator(".portal-direction").first.click()
            expect(page.get_by_role("heading",name="Где пройти практику?")).to_be_visible()
            expect(page.get_by_role("region",name="Поиск и фильтры")).to_be_visible()
            page.goto(origin)
            expect(page.locator(".portal-market-stats")).to_contain_text("34")
            for width in (320,390,768,1280):
                page.set_viewport_size({"width":width,"height":900})
                assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"),width
                if folder and width==390:
                    page.screenshot(path=str(Path(folder)/"portal-mobile.png"),full_page=True)
                    page.get_by_role("button",name="Регистрация",exact=True).click()
                    expect(page.get_by_role("dialog",name="Создайте аккаунт студента")).to_be_visible()
                    page.screenshot(path=str(Path(folder)/"registration-mobile.png"))
                    page.keyboard.press("Escape")
            assert not errors, errors
            print("OK: 34 места, 32 организации, один опубликованный учебный отзыв, реальные показатели, направления и 4 ширины.")
        finally:
            browser.close()


if __name__=="__main__":
    run(verify_registration, extra_scenario=verify_live_home)
