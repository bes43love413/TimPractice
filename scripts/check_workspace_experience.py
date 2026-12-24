import sys,os,re
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
ROOT=Path(os.environ.get('TIMPRACTICE_ROOT',Path.cwd())).resolve();sys.path.insert(0,str(ROOT/'scripts'))
import smoke_workflow as h
OUT=Path(os.environ.get('TIMPRACTICE_SCREENSHOTS','workspace-qa-screenshots'));OUT.mkdir(parents=True,exist_ok=True)
def verify(origin,password):
 with sync_playwright() as pw:
  browser=pw.chromium.launch(executable_path=os.getenv('TIMPRACTICE_CHROMIUM'),args=['--no-sandbox','--disable-dev-shm-usage'])
  student,curator,guest=[browser.new_context(viewport={'width':w,'height':920},locale='ru-RU').new_page() for w in (390,1366,390)]
  errors=[]
  for p in (student,curator,guest):p.on('pageerror',lambda e:errors.append(str(e)))
  b=lambda p,name:p.get_by_role('button',name=name,exact=True)
  article=lambda p,i:p.get_by_role('article',name=f'Заявка №{i}',exact=True)
  def go(p,hash):p.goto(origin+'/#'+hash)
  def login(p,user):
   b(p,'Вход').click();p.get_by_label('Логин',exact=True).fill(user);p.get_by_label('Пароль',exact=True).fill(password);b(p,'Войти').click();expect(b(p,'Выйти')).to_be_visible()
  def show(p,n,total):expect(p.get_by_text(f'Показано: {n} из {total}',exact=True)).to_be_visible()
  def no_overflow(p,w):
   p.set_viewport_size({'width':w,'height':920}); assert p.evaluate('document.documentElement.scrollWidth <= innerWidth'),(p.url,w,p.evaluate('document.documentElement.scrollWidth'))
  def chart(p, value,n):expect(p.locator('.curator-legend li').filter(has_text=value).locator('strong')).to_have_text(str(n))
  def screenshot(p,name):p.screenshot(path=str(OUT/(name+'.png')),full_page=True)
  try:
   go(guest,'applications');expect(guest.get_by_role('heading',name='Кабинет студента')).to_be_visible();expect(guest.locator('.aw-record')).to_have_count(0);go(guest,'curator/applications');expect(guest.get_by_role('heading',name='Очередь доступна только куратору')).to_be_visible()
   go(student,'applications');login(student,'demo_student');expect(student.get_by_role('heading',name='С чего начать')).to_be_visible();student.get_by_text('Учётная запись и возможности кабинета',exact=True).click();expect(student.get_by_text('Серверные уведомления пока не подключены.',exact=False)).to_be_visible();expect(student.get_by_text('Редактирование пока недоступно')).to_be_visible()
   go(student,'curator/applications');expect(student.get_by_text('Для вашей роли очередь заявок недоступна.')).to_be_visible()
   go(curator,'curator/applications');login(curator,'demo_curator');expect(curator.get_by_text('Пока нет данных для диаграммы.')).to_be_visible();curator.get_by_text('Дополнительная аналитика',exact=False).click();expect(curator.get_by_text('Серверный отчёт по периодам',exact=False)).to_be_visible()
   long='Изучаю кислотность почвы. '+('Проверяю пробы и записываю результаты. '*10)
   for i,text in [(1,long),(2,'Вести учёт посевов.'),(3,'Исследовать полевые данные.')]:
    go(student,f'place/{i}');student.get_by_label('Мотивация',exact=True).fill(text);b(student,'Подать заявку').click();expect(student.get_by_text('Заявка отправлена куратору.')).to_be_visible()
   go(student,'applications');show(student,3,3);student.get_by_label('Поиск по заявкам').fill('АГРОХИМИЧЕСКОЙ');show(student,1,3)
   raw=student.request.get(origin+'/api/applications/').json();ident=next(row['id'] for row in raw if row['placement']==1);expect(article(student,ident)).to_be_visible();b(student,'Сбросить фильтры').click();show(student,3,3);student.get_by_label('Сортировка').select_option('oldest');expect(student.locator('.aw-record').first).to_have_attribute('aria-label',f'Заявка №{ident}')
   b(curator,'Обновить список').click();show(curator,3,3);chart(curator,'На рассмотрении',3);curator.get_by_label('Поиск в очереди').fill('КИСЛОТНОСТЬ');show(curator,1,3);curator.get_by_label('Дата подачи').select_option('today');show(curator,1,3);chart(curator,'На рассмотрении',3)
   rec=article(curator,ident);b(rec,'Читать мотивацию полностью').click();expect(rec.get_by_text(long,exact=True)).to_be_visible();b(rec,'Свернуть мотивацию').click();b(rec,'Вернуть на доработку').click();reason='Уточните метод измерения.';rec.get_by_label('Причина возврата').fill(reason);b(rec,'Отправить на доработку').click();expect(curator.get_by_text('Студенту отправлена причина возврата.',exact=False)).to_be_visible();chart(curator,'На доработке',1);chart(curator,'На рассмотрении',2)
   b(curator,'Найти заявку №'+str(ident)).click();show(curator,1,3);expect(rec).to_contain_text(reason);screenshot(curator,'stage06-curator-desktop');no_overflow(curator,320);no_overflow(curator,390);screenshot(curator,'stage06-curator-mobile');no_overflow(curator,1366)
   b(student,'Обновить список').click();expect(student.get_by_role('heading',name='Есть заявки, требующие исправлений')).to_be_visible();b(student,'К исправлениям (1) →').click();show(student,1,3);student.get_by_text('История изменений · недоступна',exact=True).click();expect(student.get_by_text('Пока сервер сообщает только текущий статус',exact=False)).to_be_visible();rec=article(student,ident);expect(rec.get_by_text(reason)).to_be_visible();new='Измерю кислотность с помощью лабораторного pH-метра.';rec.get_by_label('Исправленная мотивация').fill(new);b(student,'Все заявки 3').click();show(student,3,3);b(student,'Нужны исправления 1').click();show(student,1,3);expect(rec.get_by_label('Исправленная мотивация')).to_have_value(new)
   no_overflow(student,320);no_overflow(student,390);screenshot(student,'stage05-student-mobile');no_overflow(student,1366);screenshot(student,'stage05-student-desktop');no_overflow(student,390)
   b(rec,'Отправить повторно').click();expect(student.get_by_text('Исправления отправлены куратору.',exact=True)).to_be_visible();b(student,'Показать заявку №'+str(ident)).click();show(student,1,3);expect(rec).to_contain_text(new);expect(rec.get_by_text(reason)).to_have_count(0)
   b(curator,'Обновить список').click();rec=article(curator,ident);expect(rec).to_contain_text(new);b(rec,'Согласовать').click();b(rec,'Да, подтвердить').click();expect(curator.get_by_text('Место согласовано.',exact=False)).to_be_visible();chart(curator,'Согласована',1);b(rec,'Подтвердить прохождение').click();b(rec,'Да, подтвердить').click();expect(curator.get_by_text('Прохождение практики подтверждено.',exact=False)).to_be_visible();chart(curator,'Практика подтверждена',1)
   b(student,'Обновить список').click();b(student,'Практика пройдена 1').click();rec=article(student,ident);expect(rec.locator('li.is-done')).to_have_count(3);rec.get_by_role('link',name='Перейти к анкетам').click();expect(student.get_by_role('heading',name='Мои отзывы')).to_be_visible()
   assert not errors,errors
   print('PASS: 3 real roles, 3 applications, unavailable server capabilities shown honestly, student search/attention/draft/return/resubmit same id, curator chart independent of search and date, expand motivation, approve/complete, review link, 320/390/1366 px, 0 JS errors.')
  finally:browser.close()
if __name__ == "__main__":
 h.run(verify)
