import test from "node:test";
import a from "node:assert/strict";
import {CATALOG_KEY,applicationAvailability,catalogPage,catalogPayload,facetOptions,facetValue,nextFilters,readCatalogFilters,sanitizeFilters,saveCatalogFilters} from "../src/catalogExperience.js";

const rows=Array.from({length:14},(_,i)=>({id:i+1,title:"Место "+(i+1),direction:i%2?"Экология":"Информатика",organization:{id:4,name:"Лаборатория",district:"Северный",...(i===3?{city:"Тверь"}:{})}}));
const original=sanitizeFilters(null);
test("пагинация не теряет последний результат и ограничивает номер страницы после изменения базы",()=>{
  a.deepEqual(catalogPage(rows,{...original,page:999}).items.map(p=>p.id),[13,14]);
  a.deepEqual([catalogPage(rows,original).start,catalogPage(rows,original).end],[1,6]);
  a.equal(catalogPage([],original).total,0);a.equal(catalogPage([],original).start,0);
});
test("новое условие или порядок возвращает страницу 1, независимый переход листает выдачу",()=>{
  a.equal(nextFilters({...original,page:5},v=>({...v,direction:"Экология"})).page,1);
  a.equal(nextFilters({...original,page:5},v=>({...v,sort:"title"})).page,1);
  a.equal(nextFilters(original,v=>({...v,page:2})).page,2);
});
test("применяются слова поиска, направление, район и только явно переданный город",()=>{
  a.deepEqual(facetOptions(rows,"direction"),["Информатика","Экология"]);
  a.deepEqual(facetOptions(rows,"city"),["Тверь"]);a.equal(facetValue(rows[0],"city"),"");
  a.deepEqual(catalogPage(rows,{...original,query:"лаборатория",district:"Северный",direction:"Экология",city:"Тверь"}).items.map(p=>p.id),[4]);
  a.deepEqual(catalogPage(rows,{...original,city:"Северный"}).items,[]);
});
test("состояние фильтров переживает перезагрузку, битое или отключённое хранилище не мешает старту",()=>{
  const values=new Map(),storage=()=>({getItem:k=>values.get(k),setItem:(k,v)=>values.set(k,v)});
  saveCatalogFilters(storage,{...original,query:"SQL",page:2});a.equal(readCatalogFilters(storage).query,"SQL");a.equal(readCatalogFilters(storage).page,2);
  values.set(CATALOG_KEY,"oops");a.deepEqual(readCatalogFilters(storage),original);
  a.doesNotThrow(()=>saveCatalogFilters(()=>{throw Error("denied")},original));
  a.deepEqual(sanitizeFilters({page:-1,format:"junk",course:[],sort:"id",direction:{}}),original);
});
test("тип ответа каталога проверяется, пустой массив не считается ошибкой",()=>{
  a.equal(catalogPayload("/api/placements/",rows),rows);
  a.deepEqual(catalogPayload("/api/placements/?payment=unknown",[]),[]);
  a.equal(catalogPayload("/api/placements/6/",rows[5]),rows[5]);
  for (const bad of [null,{},[{title:"Без идентификатора"}],[{id:1,title:"Без организации",organization:null}]])
    a.throws(()=>catalogPayload("/api/placements/",bad),/неполные данные/);
  a.throws(()=>catalogPayload("/api/placements/2/",rows),/неполные данные/);
});
test("признак справочника важнее флага доступности; только явный отказ закрывает обычную карточку",()=>{
  a.equal(applicationAvailability({}),"closed");a.equal(applicationAvailability({can_apply:"true"}),"closed");a.equal(applicationAvailability({accepts_applications:true}),"closed");a.equal(applicationAvailability({can_apply:false,accepts_applications:true}),"closed");a.equal(applicationAvailability({can_apply:true,accepts_applications:false}),"application");a.equal(applicationAvailability({can_apply:false}),"closed");a.equal(applicationAvailability({card_type:"demo",can_apply:true}),"application");a.equal(applicationAvailability({card_type:"vacancy"}),"closed");a.equal(applicationAvailability({accepts_applications:false}),"closed");
  a.equal(applicationAvailability({reference:{kind:"partner"},can_apply:true}),"reference");
});
