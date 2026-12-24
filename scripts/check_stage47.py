"""QA for real UI, isolated demo databases provided by repository smoke workflow.
Usage: python /path/to/check_stage47.py /path/to/repo /path/to/evidence
Requires installed Playwright Chromium and dependencies in repo, see scripts/smoke_workflow.py.
"""
import os
import sys
from pathlib import Path
from playwright.sync_api import expect, sync_playwright
ROOT = Path(sys.argv[1]).resolve()
EVIDENCE = Path(sys.argv[2]).resolve()
EVIDENCE.mkdir(parents=True, exist_ok=True)
sys.path.insert(0, str(ROOT / 'scripts'))
import smoke_workflow
baseline = smoke_workflow.verify

def button(page, title):
    return page.get_by_role('button', name=title, exact=True)

def login(page, name, password):
    button(page,'Вход').click()
    page.get_by_label('Логин', exact=True).fill(name)
    page.get_by_label('Пароль', exact=True).fill(password)
    button(page,'Войти').click()
    expect(button(page,'Выйти')).to_be_visible()

def no_overflow(page):
    for width in (320,390,768,1366):
        page.set_viewport_size({'width':width,'height':930})
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth'), ('overflow',width,page.url)

def verify(origin, password):
    baseline(origin,password)
    expect.set_options(timeout=12000)
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.getenv('TIMPRACTICE_CHROMIUM') or None)
        guest = browser.new_page(viewport={'width':1366,'height':930},locale='ru-RU')
        student = browser.new_page(viewport={'width':390,'height':930},locale='ru-RU')
        curator = browser.new_page(viewport={'width':1366,'height':930},locale='ru-RU')
        errors=[]
        for page in (guest,student,curator):
            page.on('pageerror', lambda e: errors.append(str(e)))
        guest.goto(origin+'/#match')
        expect(guest.get_by_text('Начните с анкеты',exact=True)).to_be_visible()
        guest.locator('#match-course').select_option('2')
        guest.locator('#match-direction').fill('Прикладная информатика')
        guest.locator('#match-skills').fill('SQL, таблицы')
        guest.locator('#match-work_format').select_option('hybrid')
        guest.locator('#match-min_stipend_rub').fill('25000')
        guest.get_by_role('button',name='Убрать навык SQL',exact=True).click()
        expect(guest.locator('#match-skills')).to_have_value('таблицы')
        guest.locator('#match-skills').fill('SQL, таблицы')
        button(guest,'Подобрать места').click()
        cards=guest.locator('.match-card')
        expect(cards.first.locator('.match-score')).to_have_text('90%')
        expect(cards.first.locator('.match-highlights')).to_contain_text('Навыки: Частично')
        guest.get_by_label('Только места с совпадениями',exact=False).check()
        expect(cards).to_have_count(1)
        guest.get_by_label('Только места с совпадениями',exact=False).uncheck()
        expect(cards).to_have_count(3)
        guest.locator('#match-min_stipend_rub').fill('0')
        expect(cards).to_have_count(0)
        button(guest,'Вернуть параметры последней подборки').click()
        expect(cards).to_have_count(3)
        expect(guest.locator('#match-min_stipend_rub')).to_have_value('25000')
        guest.locator('.match-template summary').click()
        button(guest,'Сохранить анкету').click()
        expect(guest.get_by_text('Шаблон сохранён до закрытия этой вкладки.')).to_be_visible()
        guest.reload()
        expect(guest.locator('#match-course')).to_have_value('')
        expect(cards).to_have_count(0)
        guest.locator('.match-template summary').click()
        button(guest,'Загрузить шаблон').click()
        expect(guest.locator('#match-course')).to_have_value('2')
        expect(cards).to_have_count(0)
        button(guest,'Удалить шаблон').click()
        expect(guest.locator('#match-course')).to_have_value('2')
        no_overflow(guest)
        # Held local request: cancel before allowing the response to finish.
        pattern='**/api/placements/match/?*'
        held=[]
        def hold(route): held.append(route)
        guest.route(pattern,hold)
        button(guest,'Подобрать места').click()
        expect(button(guest,'Отменить подбор')).to_be_visible()
        button(guest,'Отменить подбор').click()
        expect(guest.get_by_text('Подбор отменён.',exact=False)).to_be_visible()
        expect(cards).to_have_count(0)
        for route in held:
            try: route.abort()
            except Exception: pass
        guest.unroute(pattern,hold)
        def fail(route): route.fulfill(status=503,content_type='application/json',body='{}')
        guest.route(pattern,fail)
        button(guest,'Подобрать места').click()
        expect(guest.locator('.match-form [role="alert"]')).to_be_visible()
        guest.unroute(pattern,fail)
        button(guest,'Подобрать места').click()
        expect(cards.first.locator('.match-score')).to_have_text('90%')
        cards.first.locator('summary').click()
        guest.screenshot(path=str(EVIDENCE/'stage04-desktop.png'),full_page=True)
        guest.set_viewport_size({'width':390,'height':930})
        guest.screenshot(path=str(EVIDENCE/'stage04-mobile.png'),full_page=True)
        print('OK stage04: server ranking, editing, explicit template, cancellation, retry, stale-restoration and 4 widths',flush=True)

        # The baseline has published one review (rating 5 at place 1). Generate
        # a second review at the same organization through the authorized UI.
        student.goto(origin+'/#place/3')
        login(student,'demo_student',password)
        student.get_by_label('Мотивация',exact=True).fill('Провести наблюдения за растениями.')
        button(student,'Подать заявку').click()
        student.get_by_role('link',name='Перейти в мои заявки').click()
        curator.goto(origin+'/#curator/applications')
        login(curator,'demo_curator',password)
        button(curator,'Согласовать').click(); button(curator,'Да, подтвердить').click()
        expect(curator.get_by_text('Место согласовано.',exact=False)).to_be_visible()
        curator.get_by_label('Статус заявки').select_option('approved')
        button(curator,'Подтвердить прохождение').click(); button(curator,'Да, подтвердить').click()
        expect(curator.get_by_text('Прохождение практики подтверждено.',exact=False)).to_be_visible()
        mobile_menu=student.get_by_role('button',name='Разделы',exact=True)
        if mobile_menu.is_visible(): mobile_menu.click()
        student.get_by_role('link',name='Мои отзывы',exact=True).click()
        button(student,'Оставить отзыв').click()
        expect(student.get_by_label('Общая оценка')).to_be_focused()
        student.get_by_label('Общая оценка').select_option('2')
        expect(student.get_by_text('Было больше сложностей, чем пользы.',exact=True)).to_be_visible()
        student.get_by_label('Какие задачи вы выполняли?').fill('Вёл дневник и наблюдал рост растений.')
        student.get_by_label('Был наставник').select_option('no')
        student.get_by_label('Помогли с отчётом').select_option('yes')
        no_overflow(student)
        student.set_viewport_size({'width':390,'height':930})
        student.locator('.rv-form').screenshot(path=str(EVIDENCE/'stage07-form-mobile.png'))
        button(student,'Отправить отзыв').click()
        expect(student.get_by_text('Отзыв отправлен куратору на проверку.')).to_be_visible()
        curator.get_by_role('link',name='Модерация отзывов').click()
        expect(curator.get_by_text('Вёл дневник и наблюдал рост растений.')).to_be_visible()
        button(curator,'Опубликовать отзыв').click()
        expect(curator.get_by_text('Отзыв опубликован и включён в статистику.')).to_be_visible()

        guest.goto(origin+'/#place/1')
        button(guest,'Вся организация').click()
        expect(guest.locator('.rv-count')).to_have_text('Организация · Опубликовано отзывов: 2')
        expect(guest.locator('.rv-average strong')).to_have_text('3,5 / 5')
        expect(guest.locator('.rv-pay strong')).to_have_text('0 ₽')
        expect(guest.locator('.rv-answer').nth(0)).to_contain_text('1 из 2')
        expect(guest.locator('.rv-answer').nth(1)).to_contain_text('1 из 1')
        expect(guest.locator('.rv-answer').nth(2)).to_contain_text('Пока нет ответов')
        guest.get_by_label('Порядок отзывов').select_option('highest')
        expect(guest.locator('.rv-public-row').first.locator('.rv-score')).to_contain_text('5 из 5')
        guest.get_by_label('Порядок отзывов').select_option('lowest')
        expect(guest.locator('.rv-public-row').first.locator('.rv-score')).to_contain_text('2 из 5')
        guest.get_by_role('combobox',name='Оценка в отзыве').select_option('5')
        expect(guest.locator('.rv-public-row')).to_have_count(1)
        expect(guest.locator('.rv-average strong')).to_have_text('3,5 / 5')
        guest.get_by_role('combobox',name='Оценка в отзыве').select_option('')
        assert not guest.get_by_text('demo_student', exact=True).count()
        no_overflow(guest)
        guest.locator('[aria-label="Опыт студентов"]').screenshot(path=str(EVIDENCE/'stage07-reviews-desktop.png'))
        guest.set_viewport_size({'width':390,'height':930})
        guest.locator('[aria-label="Опыт студентов"]').screenshot(path=str(EVIDENCE/'stage07-reviews-mobile.png'))
        # Real stat response remains visible if only the public text endpoint fails.
        target='**/api/placements/1/reviews/'
        guest.route(target,fail)
        guest.reload()
        expect(guest.locator('.rv-partial')).to_contain_text('Не загрузились отдельные отзывы')
        expect(guest.locator('.rv-average strong')).to_have_text('5 / 5')
        expect(guest.locator('.rv-distribution')).to_contain_text('Список оценок не загрузился')
        guest.unroute(target,fail)
        button(guest,'Повторить загрузку').click()
        expect(guest.locator('.rv-public-row')).to_have_count(1)
        # Inverse independent failure must not create fabricated answers.
        stats='**/api/placements/1/stats/'
        guest.route(stats,fail)
        guest.reload()
        expect(guest.locator('.rv-partial')).to_contain_text('Сводка по ответам недоступна')
        expect(guest.locator('.rv-public-row')).to_have_count(1)
        expect(guest.locator('.rv-answers')).to_have_count(0)
        guest.unroute(stats,fail)
        button(guest,'Повторить загрузку').click()
        expect(guest.locator('.rv-answers')).to_be_visible()
        assert not errors,errors
        print('OK stage07: keyboard focus, true ratings 5 and 2, average 3.5, sort, filter, independent denominators, anonymous text, partial endpoint failures and recovery; 4 widths',flush=True)
        browser.close()

smoke_workflow.run(verify)
