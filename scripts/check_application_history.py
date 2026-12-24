"""Browser regression for actual application transitions and their recorded history.

Run with the same isolated prerequisites as scripts/smoke_workflow.py.
"""
import os

from playwright.sync_api import expect, sync_playwright
from smoke_workflow import run


def verify(origin, password):
    def login(page, username):
        page.get_by_role("button", name="Вход", exact=True).click()
        page.get_by_label("Логин", exact=True).fill(username)
        page.get_by_label("Пароль", exact=True).fill(password)
        page.get_by_role("button", name="Войти", exact=True).click()
        expect(page.get_by_role("button", name="Выйти", exact=True)).to_be_visible()

    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.getenv("TIMPRACTICE_CHROMIUM") or None)
        try:
            student = browser.new_context(viewport={"width":390,"height":844},locale="ru-RU").new_page()
            curator = browser.new_context(viewport={"width":1366,"height":900},locale="ru-RU").new_page()
            errors = []
            for page in [student, curator]:
                page.on("pageerror", lambda error: errors.append(str(error)))
            student.goto(origin+"/#place/1")
            login(student,"demo_student")
            original="Хочу анализировать полевые данные"
            student.get_by_label("Мотивация",exact=True).fill(original)
            student.get_by_role("button",name="Подать заявку",exact=True).click()
            student.get_by_role("link",name="Перейти в мои заявки").click()
            history=student.locator("details.student-home-history")
            expect(history.locator("summary")).to_contain_text("(1)")
            initial=student.request.get(origin+"/api/applications/").json()[0]
            curator.goto(origin+"/#curator/applications")
            login(curator,"demo_curator")
            reason="Уточните способ обработки данных"
            curator.get_by_role("button",name="Вернуть на доработку").click()
            curator.get_by_label("Причина возврата",exact=True).fill(reason)
            curator.get_by_role("button",name="Отправить на доработку").click()
            expect(curator.get_by_text("Студенту отправлена причина возврата.")).to_be_visible()
            student.get_by_role("button",name="Обновить список").click()
            expect(student.locator(".return-note")).to_contain_text(reason)
            revised="Хочу обрабатывать данные и строить таблицы"
            student.get_by_label("Исправленная мотивация").fill(revised)
            student.get_by_role("button",name="Отправить повторно").click()
            expect(student.get_by_text("Исправления отправлены куратору.")).to_be_visible()
            expect(history.locator("summary")).to_contain_text("(3)")
            curator.get_by_role("button",name="Обновить список").click()
            curator.get_by_role("button",name="Согласовать",exact=True).click()
            curator.get_by_label("Комментарий к решению (необязательно)").fill("Место подтверждено")
            curator.get_by_role("button",name="Да, подтвердить").click()
            expect(curator.get_by_text("Место согласовано.",exact=False)).to_be_visible()
            curator.get_by_label("Статус заявки").select_option("approved")
            curator.get_by_role("button",name="Подтвердить прохождение").click()
            curator.get_by_label("Комментарий к решению (необязательно)").fill("Отчёт принят")
            curator.get_by_role("button",name="Да, подтвердить").click()
            expect(curator.get_by_text("Прохождение практики подтверждено.",exact=False)).to_be_visible()
            student.get_by_role("button",name="Обновить список").click()
            expect(history.locator("summary")).to_contain_text("(5)")
            history.locator("summary").click()
            expect(history.locator("li")).to_have_count(5)
            expect(history).to_contain_text(reason)
            expect(history).to_contain_text(original)
            expect(history).to_contain_text(revised)
            expect(history).to_contain_text("Место подтверждено")
            expect(history).to_contain_text("Отчёт принят")
            result=student.request.get(origin+"/api/applications/").json()
            assert len(result)==1 and result[0]["id"]==initial["id"] and result[0]["status"]=="completed"
            assert result[0]["history_complete"] and result[0]["return_reason"]==""
            curator.get_by_label("Статус заявки").select_option("completed")
            curator.get_by_label("Дата подачи").select_option("today")
            expect(curator.locator("article.aw-record")).to_have_count(1)
            assert not errors,errors
            print("OK: student/curator UI, five actual events, preserved motivation/reason, two comments, filter today, stable ID")
        finally:
            browser.close()


if __name__=="__main__":
    run(scenario=verify)
