import {test} from "node:test";
import assert from "node:assert/strict";
import {homeOverview} from "../src/homeActivity.js";
const org=id=>({id,name:"Организация "+id});
const sample=[
 {id:1,organization:org(1),direction:"Данные",card_type:"demo",can_apply:true,review_count:2},
 {id:2,organization:org(1),direction:"Данные",card_type:"reference",can_apply:true,review_count:0},
 {id:3,organization:org(2),direction:"Биология",card_type:"vacancy",can_apply:false,review_count:1},
 {id:4,organization:org(2),direction:null,accepts_applications:true,review_count:null},
];
test("summary uses distinct real placements and organizations, explicit availability and counts",()=>{
 const data=homeOverview([...sample,sample[0]],[3,999,1,3]);
 assert.deepEqual([data.total,data.organizations,data.referenceCount,data.openCount,data.reviews],[4,2,1,1,3]);
 assert.deepEqual(data.directions,[["Данные",2],["Биология",1]]);
 assert.deepEqual(data.recent.map(p=>p.id),[3,1]);
 assert.equal(data.featured[0].id,1);
 assert.deepEqual(data.reviewed.map(p=>p.id),[1,3]);
 assert.deepEqual(data.referenceHighlights.map(p=>p.id),[2]);
});
test("empty catalog emits no synthetic metrics or activity",()=>{
 const data=homeOverview([], [1]);
 assert.deepEqual([data.total,data.organizations,data.openCount,data.reviews,data.featured.length,data.recent.length],[0,0,0,0,0,0]);
});
