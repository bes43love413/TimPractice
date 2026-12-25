import test from "node:test";
import assert from "node:assert/strict";
import {checkedAnalytics, completedShare, percentLabel} from "../src/analyticsState.js";

test("empty reports retain missing denominators instead of fake zero percent", ()=>{
  const empty={scope:"all",application_count:0,completed_count:0,review_count:0,
    statuses:[{status:"completed",label:"Завершено",count:0,percent:null}],
    directions:[],review_statuses:[{status:"pending",label:"На проверке",count:0,percent:null}]};
  assert.equal(checkedAnalytics(empty),empty);
  assert.equal(completedShare(empty),null);
  assert.equal(percentLabel(null),"—");
  assert.equal(percentLabel(0),"0 %");
  assert.throws(()=>checkedAnalytics({...empty,statuses:[{...empty.statuses[0],percent:0}]}));
});

test("curator report verifies totals, server-defined statuses and independent denominators", ()=>{
  const report={scope:"all",application_count:3,completed_count:1,review_count:2,
    statuses:[{status:"completed",label:"Завершено",count:1,percent:33.3},{status:"other-future",label:"Новый статус",count:2,percent:66.7}],
    directions:[{direction:"ГИС",count:2,percent:66.7},{direction:null,count:1,percent:33.3}],
    review_statuses:[{status:"published",label:"Опубликован",count:1,percent:50},{status:"pending",label:"На проверке",count:1,percent:50}]};
  assert.equal(checkedAnalytics(report),report);
  assert.equal(completedShare(report),33.3);
  assert.equal(percentLabel(66.7),"66,7 %");
  assert.throws(()=>checkedAnalytics({...report, completed_count:2}));
  assert.throws(()=>checkedAnalytics({...report, directions:report.directions.slice(0,1)}));
  assert.throws(()=>checkedAnalytics({...report, directions:[report.directions[0],report.directions[0]]}));
  assert.throws(()=>checkedAnalytics({...report, review_statuses:[{...report.review_statuses[0],percent:33.3},report.review_statuses[1]]}));
});
