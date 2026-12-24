import test from "node:test";
import assert from "node:assert/strict";
import {blanks, reviewPayload, validId} from "../src/reviewFields.js";

const good = {...blanks(), rating: "4", tasks: "  Учёт посевов  "};

test("анкета отправляет введённые ответы; пустые поля не превращаются в ноль или отказ", () => {
  assert.deepEqual(reviewPayload(good), {
    rating: 4, tasks: "Учёт посевов", actual_pay_rub: null, had_mentor: null,
    helped_with_report: null, offered_employment: null, stayed_employed: null,
  });
  const a = reviewPayload({...good, actual_pay_rub: "0", had_mentor: "yes", helped_with_report: "no"});
  assert.equal(a.actual_pay_rub, 0); assert.equal(a.had_mentor, true); assert.equal(a.helped_with_report, false);
});

test("сохранённые ответы можно без потери значений отправить на повторную проверку", () => {
  const saved = {...reviewPayload(good), actual_pay_rub: 0, helped_with_report: false, stayed_employed: true};
  assert.deepEqual(reviewPayload(blanks(saved)), saved);
});

test("оплата проверяется как целое неотрицательное число до 2147483647", () => {
  for (const raw of ["-1", "1.5", "2e2", "рубли", "2147483648"])
    assert.throws(() => reviewPayload({...good, actual_pay_rub: raw}));
  assert.equal(reviewPayload({...good, actual_pay_rub: "2147483647"}).actual_pay_rub, 2147483647);
});

test("проверяются границы оценки, текст и согласованность трудоустройства", () => {
  for (const rating of ["", "0", "6", "3.5"]) assert.throws(() => reviewPayload({...good, rating}));
  for (const tasks of ["   ", "а".repeat(2001)]) assert.throws(() => reviewPayload({...good, tasks}));
  assert.throws(() => reviewPayload({...good, offered_employment: "no", stayed_employed: "yes"}));
  assert.equal(reviewPayload({...good, offered_employment: "", stayed_employed: "yes"}).stayed_employed, true);
});

test("страницы отзывов принимают только внутренние числовые идентификаторы", () => {
  for (const id of [null, 0, -1, 1.1, "1"]) assert.equal(validId(id), false);
  assert.equal(validId(1), true);
});

test('accessible rating descriptions correspond to the real 1–5 scale and lifecycle statuses', async () => {
  const {ratingChoices,ratingDescription,reviewStatusHelp} = await import('../src/reviewFields.js');
  assert.deepEqual(ratingChoices.map(([value])=>value),[1,2,3,4,5]);
  assert.match(ratingDescription(''),/1.*5/u);
  assert.equal(ratingDescription('5'),ratingChoices[4][2]);
  assert.match(reviewStatusHelp.pending,/не виден/u);
  assert.match(reviewStatusHelp.returned,/повторно/u);
  assert.match(reviewStatusHelp.published,/без имени/u);
});
