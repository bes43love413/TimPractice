import test from "node:test";
import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import {defaultSelection, remainingOptions, shouldShowComparisonRow, terms, metrics} from "../src/comparisonFields.js";

const rows = JSON.parse(readFileSync(new URL("../../backend/catalog/fixtures/demo_catalog.json", import.meta.url)));
const orgs = new Map(rows.filter(r=>r.model==="catalog.organization").map(r=>[r.pk, {id:r.pk, ...r.fields}]));
const places = rows.filter(r=>r.model==="catalog.placement").map(r=>({
  id:r.pk, ...r.fields, organization:orgs.get(r.fields.organization),
}));
const pay = terms.find(([k])=>k==="Предлагаемая оплата в месяц")[1];
const value = label=>metrics.find(([k])=>k===label)[1];

test("defaults compare distinct organizations; an explicit card can lead", ()=>{
  assert.deepEqual(defaultSelection(places),[1,2]);
  assert.deepEqual(defaultSelection(places,"3"),[3,2]);
  assert.deepEqual(defaultSelection([places[0],places[2]]),[1,3]);
  assert.deepEqual(defaultSelection([],55),[]);
  assert.deepEqual(defaultSelection([places[1]],99),[2]);
});

test("each selector keeps its value and excludes those used elsewhere", ()=>{
  assert.deepEqual(remainingOptions(places,[1,2],0).map(p=>p.id),[1,3]);
  assert.deepEqual(remainingOptions(places,[1,2,3],1).map(p=>p.id),[2]);
});

test("catalog distinguishes unpublished amount, zero and positive offer", ()=>{
  assert.equal(pay(places[0]),"Не указана");
  assert.match(pay(places[1]),/25\s000 ₽/);
  assert.equal(pay(places[2]),"Без оплаты (0 ₽)");
});

test("feedback uses each question's denominator, and keeps no answers distinct from zero", ()=>{
  const amount = value("Средняя оплата по отзывам"), mentor = value("Был наставник");
  assert.equal(amount({pay_answer_count:0,average_pay_rub:null}),"Нет ответов");
  assert.equal(amount({pay_answer_count:1,average_pay_rub:0}),"0 ₽ (ответов: 1)");
  assert.equal(mentor({had_mentor:{answered:0,yes:0,percent:null}}),"Нет ответов");
  assert.equal(mentor({had_mentor:{answered:2,yes:0,percent:0}}),"0 % (0 из 2)");
  assert.equal(mentor({had_mentor:{answered:3,yes:1,percent:33.3}}),"33,3 % (1 из 3)");
  assert.equal(value("Опубликовано отзывов")({review_count:0}),"0");
  assert.equal(value("Средняя оценка")({average_rating:null}),"Нет оценок");
});


test("explicit shortlist preserves order, deduplicates and ignores stale ids", ()=>{
  assert.deepEqual(defaultSelection(places,"3,1,2"),[3,1,2]);
  assert.deepEqual(defaultSelection(places,"2,2,1"),[2,1]);
  assert.deepEqual(defaultSelection(places,"999,3"),[3,2]);
  assert.deepEqual(defaultSelection(places,"bad"),[1,2]);
});

test("differences mode preserves unresolved rows and distinct unknown or zero values", ()=>{
  assert.equal(shouldShowComparisonRow(["Гибридный","Гибридный"],true),false);
  assert.equal(shouldShowComparisonRow(["Гибридный","Гибридный"],false),true);
  assert.equal(shouldShowComparisonRow(["Не указана","Без оплаты (0 ₽)"],true),true);
  assert.equal(shouldShowComparisonRow(["Загрузка…","Загрузка…"],true,true),true);
  assert.equal(shouldShowComparisonRow(["Не удалось загрузить","Не удалось загрузить"],true,true),true);
});
