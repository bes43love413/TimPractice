import test from "node:test";
import a from "node:assert/strict";
import {catalogSelection,compareSkills,comparisonCsv,getIds,putIds,readEntry,withVisit} from "../src/selectionTools.js";

test("история без повторов: последний просмотр первый, сохраняется не более восьми",()=>{
  let ids=[];for(let i=1;i<=12;i++) ids=withVisit(ids,i);
  a.deepEqual(ids,[12,11,10,9,8,7,6,5]);a.deepEqual(withVisit(ids,8),[8,12,11,10,9,7,6,5]);a.equal(withVisit(ids,-1),ids);
});
test("при заблокированном sessionStorage выбранные публичные ID доступны в текущей вкладке",()=>{
  const fails=()=>{throw Error("blocked");};
  a.equal(readEntry("test.never",fails),null);
  putIds("test.selection",[4,4,0,2,"1"],fails);a.deepEqual(getIds("test.selection",fails),[4,2]);
  putIds("test.selection",[],fails);a.deepEqual(getIds("test.selection",fails),[]);
});
test("в сравнении только существующие места и не более трёх",()=>{
  a.deepEqual(catalogSelection([9,42,2,4,6],[9,4,2,6].map(id=>({id}))),[9,2,4]);
});
test("навыки сравниваются целиком, без повторов, регистр/ё не меняют результат",()=>{
  a.equal(compareSkills(" SQL;sql, учёт, Python ","учет,  SQLAlchemy, SQL"),"2 из 3: SQL, учет");
  a.equal(compareSkills("SQL","SQLAlchemy"),"0 из 1");
  a.equal(compareSkills("SQL",null),"Навыки не указаны");a.equal(compareSkills(" ;,", "SQL"),null);
});
test("CSV соответствует порядку колонок и показанным строкам; учитывает кавычки, разделитель и перенос",()=>{
  const csv=comparisonCsv([{title:'Поле; «А»'},{title:'Учебный "Восток"'}],[["Условия",[{label:"Оплата",values:["0 ₽","Не указана"]},{label:"Детали",values:["строка\nвторая","текст"]}]]]);
  a.ok(csv.startsWith('\uFEFF"Группа";"Показатель";"Поле; «А»";"Учебный ""Восток"""\r\n'));
  a.ok(csv.includes('"Условия";"Оплата";"0 ₽";"Не указана"'));a.ok(csv.includes('"строка\nвторая"'));
});
test("CSV записывает похожие на формулы заголовки и значения как текст",()=>{
  const csv=comparisonCsv([{title:" =СУММ(1)"}],[["Тест",[{label:"@sum",values:["-2+2"]}]]]);
  a.ok(csv.includes(`"' =СУММ(1)"`));a.ok(csv.includes(`"'@sum";"'-2+2"`));
});
