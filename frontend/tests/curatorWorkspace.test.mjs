import test from "node:test";
import assert from "node:assert/strict";
import {confirmedDecision,queueDistribution,selectCuratorRows} from "../src/curatorWorkspace.js";
const row=(id,status,day,motivation="Учиться")=>({id,status,placement:1,placement_title:"Полевой учёт",student_username:`student${id}`,motivation,return_reason:"",created_at:new Date(2026,2,day,14).toISOString()});
const rows=[row(1,"submitted",2),row(2,"returned",9,"Изучать кислотность"),row(3,"approved",15),row(4,"completed",15),row(5,"archived",15)];
const ids=items=>items.map(r=>r.id);
test("queue composition includes unknown statuses and derives percentages from loaded total",()=>{
 const result=queueDistribution(rows);assert.equal(result.total,5);assert.equal(result.reviewing,1);assert.equal(result.waiting,1);assert.equal(result.readyToConfirm,1);assert.deepEqual(result.groups.map(g=>g.percent),[20,20,20,20,20]);
 assert.ok(queueDistribution([]).groups.every(g=>g.percent===0));
});
test("calendar period uses local submission days inclusively and preserves whole snapshot",()=>{
 const now=new Date(2026,2,15,12);assert.deepEqual(ids(selectCuratorRows(rows,{period:"today"},now)),[3,4,5]);
 assert.deepEqual(ids(selectCuratorRows(rows,{period:"week"},now)),[2,3,4,5]);assert.deepEqual(ids(selectCuratorRows(rows,{period:"month"},now)),[1,2,3,4,5]);
 assert.deepEqual(ids(selectCuratorRows([...rows,row(6,"submitted",16)],{period:"today"},now)),[3,4,5]);assert.equal(queueDistribution(rows).total,5);
});
test("search includes motivation, exact number, date and status; priority puts decision work first",()=>{
 const now=new Date(2026,2,15,12);
 assert.deepEqual(ids(selectCuratorRows(rows,{query:"КИСЛОТНОСТЬ student2",period:"week",status:"returned"},now)),[2]);
 assert.deepEqual(ids(selectCuratorRows(rows,{query:"#2",period:"today"},now)),[]);
 assert.deepEqual(ids(selectCuratorRows(rows,{sort:"attention"},now)),[1,3,2,4,5]);assert.deepEqual(ids(rows),[1,2,3,4,5]);
});
test("curator accepts only a confirmed matching action response",()=>{
 const row=rows[0]; const saved={...row,status:"returned",return_reason:"Уточнить"};
 assert.equal(confirmedDecision(saved,row,"return"," Уточнить "),true);
 assert.equal(confirmedDecision({...saved,id:99},row,"return","Уточнить"),false);
 assert.equal(confirmedDecision({...saved,return_reason:""},row,"return","Уточнить"),false);
 assert.equal(confirmedDecision({...row,status:"approved"},row,"approve"),true);
 assert.equal(confirmedDecision({...rows[2],status:"completed"},rows[2],"complete"),true);
 assert.equal(confirmedDecision(null,row,"approve"),false);
});
