import test from "node:test";
import assert from "node:assert/strict";
import {resolveRoute,navigationFor} from "../src/navigation.js";

test("корень сайта и #home ведут на главную, ссылки прежних разделов не изменены",()=>{
  for(const hash of ["","#","#home"]) assert.equal(resolveRoute(hash),"home");
  for(const route of ["catalog","match","place/17","match/place/1","favorites/place/2","favorites","compare","compare/3","compare/3,1,2/place/1","applications","curator/applications","reviews","curator/reviews","notifications"]){
    assert.equal(resolveRoute("#"+route),route);
  }
  for(const unknown of ["#compare/1,2,3,4","#place/invalid","#unexpected","#main-content"]){
    assert.equal(resolveRoute(unknown),"catalog");
  }
});
const links=(route,role,count=0)=>navigationFor(route,role,count).flatMap(s=>s.items);
test("каждая карточка выделяет раздел, из которого она открыта",()=>{
  const cases={"home":"Главная","catalog":"Каталог практики","place/1":"Каталог практики","match/place/2":"Умный подбор","favorites/place/2":"Избранное","compare/3,1/place/1":"Сравнение"};
  for(const [route,wanted] of Object.entries(cases)){
    const active=links(route).filter(item=>item.active);
    assert.deepEqual(active.map(i=>i.label),[wanted]);
  }
  assert.equal(links("compare/3,1/place/1").find(item=>item.label==="Сравнение").href,"#compare/3,1");
});
test("гостю доступны только открытые разделы, каждой роли свои",()=>{
  const guest=links("home").map(i=>i.href);
  assert.deepEqual(guest,["#home","#catalog","#match","#compare","#favorites"]);
  assert.deepEqual(links("applications","student").map(i=>i.href),[...guest,"#applications","#reviews","#notifications"]);
  assert.deepEqual(links("curator/reviews","curator").map(i=>i.href),[...guest,"#curator/applications","#curator/reviews","#notifications"]);
  assert.deepEqual(links("curator/reviews","curator").filter(i=>i.active).map(i=>i.href),["#curator/reviews"]);
  assert.equal(links("favorites",null,3).find(i=>i.href==="#favorites").count,3);
});

test("счётчик уведомлений виден только своей авторизованной роли",()=>{
  for(const role of ["student","curator"]){
    const notice=navigationFor("notifications",role,0,7).flatMap(s=>s.items).find(i=>i.href==="#notifications");
    assert.deepEqual([notice.active,notice.count],[true,7]);
  }
  assert.ok(!navigationFor("notifications",null,0,7).flatMap(s=>s.items).some(i=>i.href==="#notifications"));
});
