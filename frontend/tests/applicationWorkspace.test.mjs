import test from "node:test";
import assert from "node:assert/strict";
import {
  APPLICATION_STAGES, countApplications, getApplicationJourney, replaceQueueRow, selectQueueRows,
} from "../src/applicationWorkspace.js";

const rows = [
  {id: 12, status:"returned", student_username:"student2", placement_title:"Полевой учёт", created_at:"2026-03-15T12:00:00+03:00"},
  {id: 3, status:"submitted", student_username:"student10", placement_title:"Агролаборатория", created_at:"2026-03-15T09:00:00Z"},
  {id: 2, status:"approved", student_username:"demo", placement_title:"Практика", created_at:"2026-03-12T12:00:00Z"},
  {id: 1, status:"submitted", student_username:"student2", placement_title:"Работа в поле", created_at:"2026-03-13T10:00:00Z"},
];
const ids = items => items.map(row => row.id);

test("counters are calculated from the full snapshot, including zero buckets", () => {
  assert.deepEqual(countApplications(rows), {total:4, counts:{submitted:2,returned:1,approved:1,completed:0}});
  assert.deepEqual(countApplications([]), {total:0, counts:{submitted:0,returned:0,approved:0,completed:0}});
});

test("unknown status stays in the overall total and is not classified as submitted", () => {
  assert.deepEqual(countApplications([{status:"archived"}]), {total:1, counts:{submitted:0,returned:0,approved:0,completed:0}});
});

test("queue combines status with word search in title/login, in any order", () => {
  assert.deepEqual(ids(selectQueueRows(rows, {status:"returned", query:"УЧЕТ student2"})), [12]);
  assert.deepEqual(ids(selectQueueRows(rows, {status:"submitted", query:"учет"})), []);
  assert.deepEqual(ids(selectQueueRows(rows, {query:"  поле  student2 "})), [1,12]);
});

test("prefix number search looks for an exact application id", () => {
  assert.deepEqual(ids(selectQueueRows(rows, {query:" № 1 "})), [1]);
  assert.deepEqual(ids(selectQueueRows(rows, {query:"#12"})), [12]);
  assert.deepEqual(ids(selectQueueRows(rows, {query:"#9"})), []);
});

test("chronological and natural login ordering do not mutate API rows", () => {
  const before = ids(rows);
  assert.deepEqual(ids(selectQueueRows(rows, {sort:"oldest"})), [2,1,3,12]);
  assert.deepEqual(ids(selectQueueRows(rows, {sort:"newest"})), [12,3,1,2]);
  assert.deepEqual(ids(selectQueueRows(rows, {sort:"student"})), [2,1,12,3]);
  assert.deepEqual(ids(rows), before);
});

test("both time sorts put missing dates at the end", () => {
  const missing = {id:99, created_at:"bad date"};
  for (const sort of ["oldest", "newest"]) assert.equal(selectQueueRows([...rows, missing], {sort}).at(-1).id, 99);
});

test("after a decision, the student login is kept and counters, filters and reason change immediately", () => {
  const updated = replaceQueueRow(rows, {id:3, status:"returned", return_reason:"Уточните задачи."});
  const changed = updated.find(row=>row.id === 3);
  assert.equal(changed.student_username, "student10");
  assert.equal(changed.return_reason, "Уточните задачи.");
  assert.deepEqual(ids(selectQueueRows(updated,{status:"submitted"})), [1]);
  assert.deepEqual(ids(selectQueueRows(updated,{status:"returned",query:"student10"})), [3]);
  assert.equal(countApplications(updated).counts.returned, 2);
  assert.equal(rows[1].status, "submitted");
});

test("progress describes current stage, including return to editing; no dates/history inferred", () => {
  for (const {value} of APPLICATION_STAGES) {
    const journey = getApplicationJourney(value);
    assert.ok(journey.next);
    assert.equal(journey.steps.length, 3);
    assert.deepEqual(Object.keys(journey).sort(), ["current","next","steps"]);
  }
  assert.equal(getApplicationJourney("submitted").current, 1);
  assert.equal(getApplicationJourney("returned").current, 0);
  assert.equal(getApplicationJourney("approved").current, 2);
  assert.equal(getApplicationJourney("completed").current, null);
  assert.equal(getApplicationJourney("cancelled"), null);
});

test("application transition version is absent for old servers, null for a legacy empty timeline, and latest id otherwise", async () => {
  const {applicationVersion}=await import("../src/applicationWorkspace.js");
  assert.deepEqual(applicationVersion({}),{});
  assert.deepEqual(applicationVersion({history:[]}),{expected_event_id:null});
  assert.deepEqual(applicationVersion({history:[{id:7},{id:4},{id:11}]}),{expected_event_id:11});
  assert.deepEqual(applicationVersion({history:[{id:"bad"}]}),{});
});
