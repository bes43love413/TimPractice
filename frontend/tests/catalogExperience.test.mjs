import test from "node:test";
import a from "node:assert/strict";
import {CATALOG_KEY,applicationAvailability,catalogPage,catalogPayload,facetOptions,facetValue,nextFilters,pagedCatalogUrl,readCatalogFilters,sanitizeFilters,saveCatalogFilters} from "../src/catalogExperience.js";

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


test("основной каталог передаёт серверу всю комбинацию и номер страницы",()=>{
  const filters={...original,query:"SQL Таблицы",format:"hybrid",course:"2",payment:"paid",
    minPay:"0",direction:"Информатика",district:"Северный",city:"Тверь",sort:"payment",page:3};
  const url = new URL(pagedCatalogUrl(filters),"https://example.test");
  a.equal(url.pathname,"/api/placements/");
  a.deepEqual(Object.fromEntries(url.searchParams),{
    work_format:"hybrid",course:"2",payment:"paid",q:"SQL Таблицы",direction:"Информатика",
    district:"Северный",city:"Тверь",sort:"payment",min_stipend_rub:"0",page:"3",page_size:"6"
  });
  a.equal(nextFilters({...original,page:5},v=>({...v,minPay:"0"})).page,1);
  a.equal(sanitizeFilters({minPay:"0"}).minPay,"0");
  a.equal(sanitizeFilters({minPay:"-1",page:9e15}).minPay,"");
  a.equal(sanitizeFilters({page:9e15}).page,1);
});
test("серверная страница не фильтруется и не сортируется повторно на клиенте",()=>{
  const payload = {count:14,page:3,page_size:6,pages:3,
    results:[rows[13],rows[12]],facets:{direction:["Информатика","Экология"],district:["Северный"],city:["Тверь"]}};
  const url=pagedCatalogUrl({...original,page:3,query:"условие отсутствует"});
  a.equal(catalogPayload(url,payload),payload);
  const result = catalogPage(payload,{...original,sort:"title",query:"условие отсутствует"});
  a.deepEqual(result.items.map(row=>row.id),[14,13]);
  a.deepEqual([result.total,result.page,result.pages,result.start,result.end],[14,3,3,13,14]);
  a.deepEqual(facetOptions(payload,"direction"),["Информатика","Экология"]);
  a.deepEqual(facetOptions(payload,"city","Иной город"),["Иной город","Тверь"]);
  a.throws(()=>catalogPayload(url,rows),/неполные данные/);
  a.throws(()=>catalogPayload(url,{...payload,facets:{direction:[],district:[]}}),/неполные данные/);
  const empty={...payload,count:0,page:1,pages:1,results:[]};
  a.equal(catalogPage(catalogPayload(url,empty),original).total,0);
});

test("каталог использует официальные направления, бережно переносит старые фильтры и сохраняет пустую выдачу", async ()=>{
  const {officialDirectionOptions,officialDirections}=await import("../src/officialDirections.js");
  const opts=officialDirectionOptions();
  a.equal(opts.length,33);
  a.deepEqual(opts.find(([v])=>v==="Агрономия"),["Агрономия","35.03.04 Агрономия"]);
  a.equal(officialDirectionOptions("Агрономия").length,33);
  a.equal(officialDirectionOptions("Цифровые технологии в АПК").length,34);
  a.deepEqual(officialDirectionOptions("Цифровые технологии в АПК").at(-1),["Цифровые технологии в АПК","Тема каталога: Цифровые технологии в АПК"]);
  a.equal(sanitizeFilters({direction:"защита растений"}).direction,"Агрономия");
  a.equal(sanitizeFilters({direction:"Овощеводство"}).direction,"Садоводство");
  a.equal(sanitizeFilters({direction:"Цифровые технологии в АПК"}).direction,"Цифровые технологии в АПК");
  const filtered=pagedCatalogUrl(sanitizeFilters({direction:"Защита растений"}));
  a.equal(new URLSearchParams(filtered.split("?")[1]).get("direction"),"Агрономия");
  const sample=[{...rows[0],direction:"Защита растений"},{...rows[1],direction:"Селекция и семеноводство"},
    {...rows[2],direction:"Овощеводство"},{...rows[3],direction:"Агрономия"},{...rows[4],direction:"Цифровые технологии в АПК"}];
  a.deepEqual(catalogPage(sample,{...original,direction:"Агрономия"}).items.map(p=>p.id),[1,2,4]);
  a.deepEqual(catalogPage(sample,{...original,direction:"Садоводство"}).items.map(p=>p.id),[3]);
  a.equal(catalogPage(sample,{...original,direction:"Гидрометеорология"}).total,0);
  a.equal(officialDirections.length,33);
});
