import test from 'node:test';
import assert from 'node:assert/strict';
import {initialPreferences, buildMatchQuery, catalogChoices, preferenceCount, splitSkills, toggleSkill, isSelectedSkill,
  matchResponse, stipendLabel} from '../src/matchPreferences.js';

const prefs = (more = {}) => ({...initialPreferences(), course: '2', ...more});

test('course-only and a deliberate zero salary generate different requests', () => {
  assert.deepEqual([...buildMatchQuery(prefs())], [['course', '2']]);
  assert.deepEqual([...buildMatchQuery(prefs({min_stipend_rub: '0'}))], [['course', '2'], ['min_stipend_rub', '0']]);
  assert.equal(preferenceCount(prefs()), 0);
  assert.equal(preferenceCount(prefs({min_stipend_rub: '0'})), 1);
});

test('typed and catalogue skills round-trip without duplicate or empty tokens', () => {
  const typed = ' SQL,   ГИС,sql, ,';
  assert.deepEqual(splitSkills(typed), ['SQL', 'ГИС']);
  assert.ok(isSelectedSkill(typed, 'гис'));
  assert.equal(toggleSkill(typed, 'гис'), 'SQL');
  assert.equal(toggleSkill(typed, 'B2B'), 'SQL, ГИС, B2B');
  assert.equal(buildMatchQuery(prefs({skills: typed})).get('skills'), 'SQL, ГИС');
  assert.throws(() => buildMatchQuery(prefs({skills: ' , , '})));
});

test('suggest only real, eligible catalogue requirements', () => {
  const rows = [
    {min_course: 2, direction: 'Агрохимия', skills: 'SQL, Методика'},
    {min_course: 3, direction: 'Экономика', skills: 'Excel, SQL'},
    {min_course: null, direction: 'Неизвестный курс', skills: 'ГИС'},
    {min_course: 2, direction: 'агрохимия', skills: 'методика'},
  ];
  assert.deepEqual(catalogChoices(rows, '2'), {skills: ['Методика', 'SQL'], directions: ['Агрохимия']});
  assert.equal(catalogChoices(rows, '').directions.length, 3);
  assert.deepEqual(catalogChoices(rows, '1'), {skills: [], directions: []});
});

test('invalid course, malformed amounts, and overlength skills stay out of API requests', () => {
  for (const course of ['0', '7', '2.5', '']) assert.throws(() => buildMatchQuery(prefs({course})));
  for (const min_stipend_rub of ['-1', '1.50', '1e3', '2147483648']) assert.throws(() => buildMatchQuery(prefs({min_stipend_rub})));
  assert.equal(buildMatchQuery(prefs({min_stipend_rub:'2147483647'})).get('min_stipend_rub'), '2147483647');
  assert.throws(() => buildMatchQuery(prefs({skills: 'a'.repeat(81)})));
  assert.throws(() => buildMatchQuery(prefs({skills:Array.from({length:21},(_,i)=>'skill'+i).join(', ')})));
});

test('missing scores or salaries are not treated as actual zeroes', () => {
  assert.equal(stipendLabel(null), 'Оплата не указана');
  assert.equal(stipendLabel(0), 'Без оплаты');
  const raw = {eligible_count:2, excluded_by_course:0, results:[null,0].map((score_percent,i) =>
    ({placement:{id:i+1, organization:{}}, criteria:[], score_percent}))};
  assert.deepEqual(matchResponse(raw).results.map(row => row.score_percent), [null, 0]);
  assert.throws(() => matchResponse({...raw, eligible_count:1}));
  assert.throws(() => matchResponse({...raw, results:[{...raw.results[0], score_percent:120},raw.results[1]]}));
});
