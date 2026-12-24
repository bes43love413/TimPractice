"""Read-only browser checks for stages 2/3 (a local demo server with demo_catalog).

python scripts/check_catalog_collections.py http://127.0.0.1:5173 --evidence /tmp/catalog-check
The project API is read, not changed. Extra city / closed / pagination contracts are
tested separately with controlled HTTP responses, not presented as live catalog data.
"""
import argparse
import csv
import io
import os
import re
from pathlib import Path
from urllib.parse import parse_qs, urlparse
from playwright.sync_api import expect, sync_playwright


def check_catalog_collections(browser, origin, folder=None):
    if urlparse(origin).hostname not in ("127.0.0.1","localhost","::1"):
        raise ValueError("Use a local demo origin.")
    if folder:
        folder=Path(folder);folder.mkdir(parents=True,exist_ok=True)
    ctx=browser.new_context(viewport={"width":1280,"height":920},locale="ru-RU",accept_downloads=True)
    ctx.set_default_timeout(10000)
    js_errors=[]
    ctx.on("weberror",lambda error:js_errors.append(str(error.error)))
    page=ctx.new_page()
    place2="Практикант в группе агроданных";place3="Наблюдатель полевых опытов"
    def shot(name):
        if folder: page.screenshot(path=str(folder/(name+".png")),full_page=True)
    def go(hash_): page.goto(origin+"/#"+hash_)
    def width_ok(): assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"),page.viewport_size
    def nav(text): return page.get_by_role("link",name=text,exact=True)
    def btn(text): return page.get_by_role("button",name=text,exact=True)
    def cards(): return page.locator("article.cat-card h2")
    try:
        go("catalog");expect(cards()).to_have_count(3)
        rows=page.request.get(origin+"/api/placements/").json()
        assert len(rows)==3
        assert page.get_by_label("Город",exact=True).count()==0
        page.get_by_label("Направление",exact=True).select_option("Прикладная информатика")
        page.get_by_role("searchbox",name="Поиск по каталогу").fill("Таблицы SQL")
        expect(cards()).to_have_text([place2]);expect(btn("Убрать фильтр: Поиск: Таблицы SQL")).to_be_visible()
        btn("Убрать фильтр: Поиск: Таблицы SQL").click()
        expect(page.get_by_label("Направление",exact=True)).to_have_value("Прикладная информатика")
        page.get_by_label("Оплата",exact=True).select_option("paid")
        expect(cards()).to_have_text([place2]);shot("02-filter-chips")
        nav(place2).click();expect(page.get_by_role("heading",name=place2,level=1)).to_be_visible()
        page.go_back();expect(cards()).to_have_text([place2])
        page.reload();expect(cards()).to_have_text([place2])
        expect(page.get_by_label("Оплата",exact=True)).to_have_value("paid")
        expect(page.get_by_label("Направление",exact=True)).to_have_value("Прикладная информатика")
        btn("Сбросить фильтры").click();expect(cards()).to_have_count(3)
        print("PASS 01 — направление, фильтр оплаты, чипы, карточка/Назад, перезагрузка, сброс.")
        for title in (place2,place3):
            btn("Добавить в избранное: "+title).click()
            page.get_by_role("checkbox",name="Сравнить: "+title).check()
        page.get_by_label("Оплата",exact=True).select_option("unknown")
        expect(cards()).to_have_count(1)
        expect(nav("Открыть сравнение")).to_have_attribute("href","#compare/2,3")
        nav("Открыть сравнение").click()
        sel=page.get_by_role("region",name="Выбор мест для сравнения").get_by_role("combobox")
        expect(sel).to_have_count(2);assert sel.evaluate_all("els=>els.map(e=>e.value)")==["2","3"]
        page.get_by_role("button",name="Добавить третье место").click()
        expect(sel).to_have_count(3)
        go("favorites");expect(cards()).to_have_text([place2,place3])
        nav(place3).click();expect(page.get_by_role("heading",name=place3,level=1)).to_be_visible()
        page.get_by_role("link",name="В избранное").click()
        page.get_by_role("button",name="Недавно просмотренные").click()
        expect(cards()).to_have_text([place3,place2]);shot("03-recent")
        nav(place2).click();expect(page.get_by_role("heading",name=place2,level=1)).to_be_visible()
        page.get_by_role("link",name="В избранное").click();expect(cards()).to_have_text([place2,place3])
        btn("Очистить историю").click();expect(cards()).to_have_count(0)
        page.get_by_role("button",name="Сохранённые").click();expect(cards()).to_have_count(2)
        print("PASS 02 — корзина сравнения через смену фильтра; отдельные избранное, история, порядок, очистка без потери закладок.")
        go("compare");expect(sel).to_have_count(3)
        assert sel.evaluate_all("els=>els.map(e=>e.value)")==["2","3","1"]
        page.reload();expect(sel).to_have_count(3)
        assert sel.evaluate_all("els=>els.map(e=>e.value)")==["2","3","1"]
        inp=page.get_by_role("textbox",name="Мои навыки для сравнения")
        inp.fill("SQL, Таблицы")
        comp=page.get_by_role("table",name="Сравнение выбранных мест практики")
        expect(comp.get_by_role("rowheader",name="Совпадение моих навыков")).to_be_visible()
        expect(comp.get_by_text("2 из 2: SQL, Таблицы")).to_be_visible()
        page.get_by_label("Только различия",exact=True).check()
        expect(btn("Скачать CSV")).to_be_enabled()
        expect(comp.get_by_role("rowheader",name="Опубликовано отзывов")).to_have_count(0)
        with page.expect_download() as downloaded: btn("Скачать CSV").click()
        file=downloaded.value
        assert file.suggested_filename=="timpractice-comparison-2-3-1.csv"
        raw=Path(file.path()).read_bytes();assert raw.startswith(b"\xef\xbb\xbf")
        matrix=list(csv.reader(io.StringIO(raw.decode("utf-8-sig")),delimiter=";"))
        assert matrix[0][2:]==[place2,place3,rows[0]["title"]]
        assert [r[1] for r in matrix[1:]]==comp.locator("tbody th[scope=row]").all_text_contents()
        assert next(r for r in matrix if r[1]=="Совпадение моих навыков")[2:]==["2 из 2: SQL, Таблицы","0 из 2","0 из 2"]
        if folder: file.save_as(str(folder/file.suggested_filename))
        # Headless Chromium has no desktop print dialog. Verify the app callback and render an actual print PDF.
        page.evaluate("window.print=()=>window.__printRequested=document.documentElement.classList.contains('pc-print')")
        btn("Распечатать").click();assert page.evaluate("window.__printRequested")
        page.emulate_media(media="print")
        assert not btn("Скачать CSV").is_visible()
        assert comp.is_visible()
        pdf=page.pdf(prefer_css_page_size=True,print_background=True)
        assert pdf.startswith(b"%PDF-")
        if folder:(folder/"comparison-print.pdf").write_bytes(pdf)
        page.evaluate("dispatchEvent(new Event('afterprint'))")
        page.emulate_media(media="screen")
        expect(btn("Скачать CSV")).to_be_visible()
        print("PASS 03 — восстановление 3 мест, точное совпадение навыков, только различия, настоящий CSV и PDF печатной версии.")
        page.get_by_label("Только различия",exact=True).uncheck()
        for width in (320,390,768,1280):
            page.set_viewport_size({"width":width,"height":860})
            width_ok();expect(comp).to_be_visible()
            expect(btn("Скачать CSV")).to_be_enabled()
            expect(comp.get_by_text("Загрузка…",exact=True)).to_have_count(0)
            wrapper=page.get_by_role("region",name="Таблица сравнения мест")
            box=wrapper.evaluate("el=>[el.clientWidth,el.scrollWidth]")
            if width<680:
                assert box[1]>box[0]
                first=comp.locator("thead th").first
                before=first.bounding_box()["x"]
                wrapper.evaluate("el=>el.scrollLeft=150")
                assert abs(first.bounding_box()["x"]-before)<3
                wrapper.evaluate("el=>el.scrollLeft=0")
            if width==390:shot("03-comparison-phone")
            if width==1280:shot("03-comparison-desktop")
            for route,title in (("catalog","Где пройти практику?"),("place/2",place2),("favorites","Избранное")):
                go(route);expect(page.get_by_role("heading",name=title,level=1,exact=True)).to_be_visible();width_ok()
            go("compare");expect(sel).to_have_count(3)
        print("PASS 04 — каталог, карточка, избранное и сравнение: 320/390/768/1280, мобильная прокрутка внутри таблицы.")
        state={"mode":"null"}
        paged_list = re.compile(r"/api/placements/\?.*")
        def response(route):
            mode=state["mode"]
            if mode=="null": route.fulfill(status=200,content_type="application/json",body="null")
            elif mode in ("empty", "collection"):
                # Separate fixture for the paginated response contract.
                extended=[] if mode=="empty" else [
                    dict(rows[i%3],id=101+i,title="Тестовая строка "+str(i+1),
                         organization=dict(rows[i%3]["organization"],city="Город тестовой фикстуры"))
                    for i in range(8)]
                query=parse_qs(urlparse(route.request.url).query)
                size=int(query.get("page_size",["6"])[0])
                count=len(extended)
                pages=max(1,(count+size-1)//size)
                number=min(int(query.get("page",["1"])[0]),pages)
                start=(number-1)*size
                route.fulfill(json={"count":count,"page":number,"pages":pages,"page_size":size,
                                    "next":None,"previous":None,
                                    "facets":{"direction":[],"district":[],
                                              "city":["Город тестовой фикстуры"] if count else []},
                                    "results":extended[start:start+size]})
            else: route.continue_()
        page.route(paged_list,response)
        go("catalog");btn("Сбросить фильтры").click()
        expect(page.get_by_role("alert")).to_contain_text("неполные данные")
        state["mode"]="live";btn("Повторить").click();expect(cards()).to_have_count(3)
        state["mode"]="empty";page.reload();expect(page.get_by_role("heading",name="Подходящих мест пока нет")).to_be_visible()
        assert page.get_by_role("alert").count()==0
        state["mode"]="collection";page.reload();expect(cards()).to_have_count(6)
        page.get_by_label("Город",exact=True).select_option("Город тестовой фикстуры")
        btn("Дальше").click();expect(cards()).to_have_text(["Тестовая строка 7","Тестовая строка 8"])
        page.reload();expect(cards()).to_have_text(["Тестовая строка 7","Тестовая строка 8"])
        btn("Убрать фильтр: Город: Город тестовой фикстуры").click();expect(cards()).to_have_count(6)
        def closed(route):
            response=route.fetch();route.fulfill(response=response,json={**response.json(),"can_apply":False})
        page.route("**/api/placements/2/",closed);go("place/2")
        expect(page.get_by_role("heading",name="Заявки на это место не принимаются")).to_be_visible()
        expect(btn("Войти и подать заявку")).to_have_count(0)
        page.unroute(paged_list,response)
        bad={"value":True}
        def aggregate(route):
            if bad["value"]:route.fulfill(json={})
            else:route.continue_()
        page.route("**/api/placements/2/stats/",aggregate)
        go("compare/2,3")
        again=btn("Повторить загрузку статистики")
        expect(again).to_be_visible()
        expect(comp.get_by_text("Не удалось загрузить",exact=True).first).to_be_visible()
        bad["value"]=False;again.click();expect(again).to_have_count(0)
        expect(comp.get_by_text("Загрузка…",exact=True)).to_have_count(0)
        expect(comp.get_by_text("Не удалось загрузить",exact=True)).to_have_count(0)
        print("PASS 05 — отдельные контрактные ответы: 200/null и retry, валидная пустая страница, поле city, 6+2 места, закрытая карточка, повтор отдельной статистики.")
        assert not js_errors,js_errors
        print("PASS — исключений JavaScript:",len(js_errors))
    finally:ctx.close()


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("origin");parser.add_argument("--evidence")
    args=parser.parse_args()
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=os.getenv("TIMPRACTICE_CHROMIUM") or None)
        try:check_catalog_collections(browser,args.origin,args.evidence)
        finally:browser.close()
