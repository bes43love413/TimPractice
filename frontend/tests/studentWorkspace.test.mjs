import test from "node:test";
import assert from "node:assert/strict";
import {confirmedSubmission,readHistory,selectStudentRows,studentNextAction} from "../src/studentWorkspace.js";
const row=(id,status,placement_title="Практика")=>({id,status,placement:id,placement_title,created_at:`2026-03-0${id}T12:00:00Z`,motivation:"Учиться",return_reason:""});
const rows=[row(1,"returned","Полевой учёт"),row(2,"completed","Агролаборатория"),row(3,"approved"),row(4,"submitted")];
test("student search, status and priority sorting do not mutate the source",()=>{
  assert.deepEqual(selectStudentRows(rows,{query:" № 2 "}).map(r=>r.id),[2]);
  assert.deepEqual(selectStudentRows(rows,{query:"УЧЕТ",status:"submitted"}),[]);
  assert.deepEqual(selectStudentRows(rows,{sort:"attention"}).map(r=>r.id),[1,4,3,2]);
  assert.deepEqual(selectStudentRows(rows,{sort:"newest"}).map(r=>r.id),[4,3,2,1]);
  assert.deepEqual(selectStudentRows(rows,{sort:"oldest"}).map(r=>r.id),[1,2,3,4]);
  assert.deepEqual(rows.map(r=>r.id),[1,2,3,4]);
});
test("next action prioritizes corrections and does not claim a review is unfinished",()=>{
  assert.equal(studentNextAction(rows).status,"returned");assert.equal(studentNextAction(rows.slice(1)).href,"#reviews");
  assert.equal(studentNextAction(rows.slice(2)).status,"approved");assert.equal(studentNextAction(rows.slice(3)).status,"submitted");assert.equal(studentNextAction([]),null);
});
test("successful resubmission must confirm identity, status, reason and unchanged placement",()=>{
  const application=rows[0]; const saved={...application,status:"submitted",motivation:"Уточнённые задачи"};
  const input={application,motivation:saved.motivation};
  assert.equal(confirmedSubmission(saved,input),true);
  for(const changed of [{id:12},{status:"returned"},{return_reason:"old"},{placement:2},{motivation:"old"},{created_at:"invalid"}]) assert.equal(confirmedSubmission({...saved,...changed},input),false);
  assert.equal(confirmedSubmission({id:1},input),false);
  assert.equal(confirmedSubmission(saved,{placement:1,motivation:saved.motivation}),true);
});
test("history unavailable is distinct from a genuinely empty event array",()=>{
  assert.equal(readHistory(undefined),null);assert.equal(readHistory({}),null);assert.deepEqual(readHistory([]),[]);
  const events=[{id:2,status:"returned",occurred_at:"2026-03-02T12:00:00Z",reason:"Уточнить"},{id:1,status:"submitted",occurred_at:"2026-03-01T12:00:00Z"}];
  assert.deepEqual(readHistory(events).map(e=>e.id),[1,2]);assert.equal(events[0].id,2);
  assert.equal(readHistory([events[0],events[0]]),null);assert.equal(readHistory([{...events[0],occurred_at:"bad"}]),null);
});
