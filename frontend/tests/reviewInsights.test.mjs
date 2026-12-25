import test from 'node:test';
import assert from 'node:assert/strict';
import {paymentInsight, publicRows, questionInsight, ratingDistribution, rowsWithRating} from '../src/reviewInsights.js';

test('public feed keeps rating and text, never user or private moderation fields', () => {
  const approved = {rating:4, tasks:'Работал с картами полей.', username:'x', application:27, return_reason:'private', actual_pay_rub:1000};
  assert.deepEqual(publicRows([approved, null, {rating:6,tasks:'ошибка'}]), [{rating:4,tasks:'Работал с картами полей.'}]);
});

test('histogram counts published ratings, not average rating; filters do not alter its denominator', () => {
  const rows = [{rating:5,tasks:'A'}, {rating:3,tasks:'Б'}, {rating:5,tasks:'В'}, {rating:1,tasks:'Г'}];
  assert.deepEqual(ratingDistribution(rows).map(({rating,count,share}) => [rating,count,share]), [[5,2,50],[4,0,0],[3,1,25],[2,0,0],[1,1,25]]);
  assert.deepEqual(rowsWithRating(rows, '5').map(x => x.tasks), ['A','В']);
  assert.deepEqual(rowsWithRating(rows, '2'), []);
  assert.equal(rowsWithRating(rows, '').length, 4);
  assert.equal(ratingDistribution(rows)[0].count, 2);
  assert.ok(ratingDistribution([]).every(item => item.count === 0 && item.share === 0));
});

test('all four question rates retain independent valid denominators, and not answered is not no', () => {
  const metrics = [[2,3,66.7], [1,2,50], [0,1,0], [0,0,null]];
  const rows = metrics.map(([yes,answered,percent]) => questionInsight({yes,answered,percent}));
  assert.deepEqual(rows.map(x => x.value), ['66,7 %','50 %','0 %','Нет данных']);
  assert.deepEqual(rows.map(x => x.note), ['Ответили «да»: 2 из 3','Ответили «да»: 1 из 2','Ответили «да»: 0 из 1','Пока нет ответов']);
  assert.equal(questionInsight({yes:2,answered:1,percent:100}).percent, null);
});

test('an unanswered pay item is not an unpaid practice, and explicit zero participates', () => {
  assert.deepEqual(paymentInsight(null,0), {value:'Нет данных', note:'Сумму никто не указал.'});
  assert.deepEqual(paymentInsight(0,1), {value:'0 ₽', note:'Указана нулевая оплата. Ответов об оплате: 1.'});
  assert.equal(paymentInsight(12000.25,2).value.replace(/\s/gu,''), '12000,25₽');
});

test('sorts only available ratings and preserves server order for equal ratings', async () => {
  const {arrangePublicRows} = await import('../src/reviewInsights.js');
  const rows = [{rating:2,tasks:'first'},{rating:5,tasks:'second'},{rating:4,tasks:'third'},{rating:5,tasks:'fourth'}];
  assert.deepEqual(arrangePublicRows(rows,'','highest').map(x=>x.tasks),['second','fourth','third','first']);
  assert.deepEqual(arrangePublicRows(rows,'','lowest').map(x=>x.tasks),['first','third','second','fourth']);
  assert.deepEqual(arrangePublicRows(rows,'5','lowest').map(x=>x.tasks),['second','fourth']);
  assert.deepEqual(arrangePublicRows(rows),rows);
  assert.equal(rows[0].tasks,'first');
});

test('missing statistics are never mistaken for a genuinely empty set', async () => {
  const {checkedStats, questionInsight} = await import('../src/reviewInsights.js');
  const metrics = {review_count:0,average_rating:null,pay_answer_count:0,average_pay_rub:null};
  assert.deepEqual(checkedStats(metrics),metrics);
  assert.throws(()=>checkedStats({}));
  assert.throws(()=>checkedStats({...metrics,review_count:1}));
  assert.throws(()=>checkedStats({...metrics,pay_answer_count:1,average_pay_rub:0}));
  assert.equal(questionInsight(undefined).note,'Ответы недоступны');
  assert.equal(questionInsight({yes:0,answered:0,percent:null}).note,'Пока нет ответов');
});

test("question shares use rounded counts, reject incompatible percentages or too many respondents", ()=>{
  assert.equal(questionInsight({yes:1,answered:16,percent:6.3},16).value,"6,3 %");
  assert.equal(questionInsight({yes:1,answered:16,percent:6.2},16).percent,null);
  assert.equal(questionInsight({yes:1,answered:2,percent:50},1).percent,null);
  assert.equal(questionInsight({yes:0,answered:2,percent:0},2).value,"0 %");
});
