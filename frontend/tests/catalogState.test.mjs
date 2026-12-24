import test from "node:test";
import assert from "node:assert/strict";
import {admissionLabel, canApply, cardTypeLabel, compareHash, courseLabel, favoriteKey, listUrl, money, parseIds, ratingLabel, readFavorites, searchAndSort, sourceUrl, toggleId, writeFavorites} from "../src/catalogState.js";
const places = [
  {id:1,title:"Опыт",organization:{name:"Северное поле", district:"Дмитровский"}, skills:"Посев", stipend_rub:null, average_rating:null},
  {id:2,title:"Агроданные",organization:{name:"Долина",district:"Клинский"},direction:"Информатика",skills:"Таблицы, SQL",stipend_rub:25000, average_rating:4.5,review_count:2},
  {id:3,title:"Поле",organization:{name:"Северное поле"},stipend_rub:0,average_rating:4.5,review_count:1}
];
const ids = items => items.map(p => p.id);
test("поиск: слова в разных полях, любом порядке и регистре", () => {
  for (const q of ["Таблицы sql", "SQL,  Таблицы", "SQL Клинский", "дОлина инфОрма"]) assert.deepEqual(ids(searchAndSort(places,q,"catalog")),[2]);
  assert.deepEqual(ids(searchAndSort(places,"SQL поле","catalog")),[]);
});
test("сортировка не меняет каталог, неизвестное значение всегда в конце", () => {
  assert.deepEqual(ids(searchAndSort(places,"","payment")),[2,3,1]);
  assert.deepEqual(ids(searchAndSort(places,"","rating")),[2,3,1]);
  assert.deepEqual(ids(searchAndSort(places,"","title")),[2,1,3]);
  assert.deepEqual(ids(places),[1,2,3]);
});
test("параметры запроса и отсутствие сведений", () => {
  assert.equal(listUrl({}),"/api/placements/");
  assert.equal(listUrl({course:"2",payment:"unknown",format:"onsite"}),"/api/placements/?work_format=onsite&course=2&payment=unknown");
  assert.notEqual(money(0), money(null)); assert.equal(money(undefined),"Оплата не указана");
  assert.equal(courseLabel(null),"Курс не указан"); assert.equal(ratingLabel(null,0),null);
  for (const [n,noun] of [[1,"отзыв"],[2,"отзыва"],[11,"отзывов"],[21,"отзыв"]]) {
    assert.equal(ratingLabel(4.5,n),"4,5 / 5 · "+n+" "+noun);
  }
});
test("избранное переживает перезагрузку и не повторяет ID", () => {
  const map = new Map(), store = () => ({getItem:k=>map.get(k),setItem:(k,v)=>map.set(k,v)});
  assert.equal(writeFavorites(store,toggleId([1],2)),true);
  assert.deepEqual(readFavorites(store),{ids:[1,2],persistent:true});
  map.set(favoriteKey,'[1, 1, 0, "2", -4, 2]');
  assert.deepEqual(readFavorites(store).ids,[1,2]);
  assert.deepEqual(toggleId([1,2],1),[2]);
});
test("недоступное или повреждённое хранилище не прерывает страницу", () => {
  const blocked = () => { throw Error("Storage unavailable"); };
  for (const raw of ["null","oops",'{"other":1}']) assert.deepEqual(parseIds(raw),[]);
  assert.deepEqual(readFavorites(blocked),{ids:[],persistent:false}); assert.equal(writeFavorites(blocked,[1]),false);
});
test("сравнивать можно только 2–3 разных места, источники только обычные веб-ссылки", () => {
  assert.equal(compareHash([3,1,2]),"#compare/3,1,2"); assert.equal(compareHash([1,2]),"#compare/1,2");
  for (const arr of [[1],[1,1],[0,2],[4,2,5,8]]) assert.equal(compareHash(arr),null);
  assert.equal(sourceUrl("https://example.com/place"),"https://example.com/place"); assert.equal(sourceUrl("javascript:alert(1)"),null);
});

test("подача разрешена только при явно положительном серверном флаге", () => {
  assert.equal(canApply({can_apply:true}), true);
  for (const row of [{can_apply:false}, {}, {can_apply:"true"}, null]) assert.equal(canApply(row), false);
  assert.equal(cardTypeLabel({card_type:"demo"}), "Учебное место");
  assert.equal(cardTypeLabel({card_type:"vacancy"}), "Реальное место");
  assert.equal(cardTypeLabel({reference:{label:"Опыт практики"}}), "Опыт практики");
  assert.equal(cardTypeLabel({}), "Тип места не уточнён");
  assert.equal(admissionLabel({}), "Приём не подтверждён");
  assert.equal(admissionLabel({admission_label:"Приём закрыт"}), "Приём закрыт");
});
test("новые поля поиска: город и дополнительные требования", () => {
  const row = {...places[0], organization:{...places[0].organization, city:"Черноголовка"}, requirements:"Ведение журнала"};
  assert.deepEqual(ids(searchAndSort([row,...places.slice(1)],"Черноголовка журнала","catalog")),[1]);
});
