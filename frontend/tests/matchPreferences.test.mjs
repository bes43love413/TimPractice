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

test('official university directions are independent of course and skills reflect eligible catalogue requirements', async () => {
  const {officialDirections} = await import('../src/officialDirections.js');
  const rows = [
    {min_course: 2, direction: 'Агрохимия', skills: 'SQL, Методика'},
    {min_course: 3, direction: 'Экономика', skills: 'Excel, SQL'},
    {min_course: null, direction: 'Неизвестный курс', skills: 'ГИС'},
    {min_course: 2, direction: 'агрохимия', skills: 'методика'},
  ];
  assert.deepEqual(catalogChoices(rows, '2'), {skills: ['Методика', 'SQL'], directions: officialDirections});
  assert.deepEqual(catalogChoices(rows, '1'), {skills: [], directions: officialDirections});
  assert.deepEqual(catalogChoices([], ''), {skills: [], directions: officialDirections});
  assert.equal(officialDirections.length, 33);
  assert.equal(new Set(officialDirections.map(item=>item.code)).size, 33);
  assert.equal(new Set(officialDirections.map(item=>item.name)).size, 33);
  assert.ok(officialDirections.every(item=>/^\d{2}\.(03|05)\.\d{2}$/.test(item.code) && item.name.length<=120));
  assert.deepEqual(officialDirections.find(item=>item.code==='09.03.03'),{code:'09.03.03',name:'Прикладная информатика'});
  assert.equal(officialDirections.find(item=>item.code==='44.03.04').name,'Профессиональное обучение (по отраслям)');
  assert.ok(!officialDirections.some(item=>['Защита растений','Овощеводство','Цифровые технологии в АПК','Управление качеством'].includes(item.name)));
  assert.equal(buildMatchQuery(prefs({direction:officialDirections.find(item=>item.code==='09.03.03').name})).get('direction'),'Прикладная информатика');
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

test('explicit template stores only supported preference strings, without assessment or user data', async () => {
  const {readTemplate, writeTemplate, removeTemplate} = await import('../src/matchPreferences.js');
  const data = new Map(), storage = {
    getItem: key => data.get(key),
    setItem: (key, value) => data.set(key, value),
    removeItem: key => data.delete(key),
  };
  assert.equal(readTemplate(storage), null);
  const values = prefs({skills:'SQL, ГИС', min_stipend_rub:'0'});
  assert.deepEqual(writeTemplate(storage, {...values, score_percent:100, login:'someone'}), values);
  assert.deepEqual(readTemplate(storage), values);
  assert.ok(!JSON.stringify([...data]).includes('someone'));
  assert.ok(!JSON.stringify([...data]).includes('score_percent'));
  assert.throws(() => writeTemplate(storage, prefs({work_format:'not-known'})));
  assert.equal(readTemplate({getItem:()=>'{broken'}), null);
  assert.equal(readTemplate({getItem:()=>JSON.stringify({version:2,values})}),null);
  assert.equal(readTemplate({getItem:()=>{throw Error('denied')}}),null);
  removeTemplate(storage);
  assert.equal(readTemplate(storage),null);
});

test('only server-supplied positive scores count as matches; no score is not zero', async () => {
  const {shownResults, equalPreferences} = await import('../src/matchPreferences.js');
  const rows = [100, 25, 0, null].map(score_percent => ({score_percent}));
  assert.deepEqual(shownResults({results:rows}, true), rows.slice(0,2));
  assert.deepEqual(shownResults({results:rows}, false), rows);
  assert.ok(equalPreferences(prefs(),prefs()));
  assert.ok(!equalPreferences(prefs(),prefs({min_stipend_rub:'0'})));
});

test('unknown scoring reason must not produce an unsupported UI interpretation', () => {
  const entry = {placement:{id:1,organization:{}},score_percent:70,
    criteria:[{key:'direction',label:'Направление',weight:40,status:'unknown',explanation:'Нет данных'}]};
  const response = {eligible_count:1,excluded_by_course:0,results:[entry]};
  assert.doesNotThrow(() => matchResponse(response));
  assert.throws(() => matchResponse({...response,results:[{...entry,criteria:[{...entry.criteria[0],status:'imaginary'}]}]}));
});

test('database profile round-trips empty fields, normalized labels and explicit zero', async () => {
  const {profilePayload, profileValues} = await import('../src/matchPreferences.js');
  const empty = {course:null,direction:'',skills:[],interests:[],work_format:null,min_stipend_rub:null};
  assert.deepEqual(profilePayload(profileValues(empty)),empty);
  const input = prefs({skills:' SQL, sql, Python ',interests:' GIS, GIS, Data analysis ',min_stipend_rub:'0'});
  const saved = {course:2,direction:'',skills:['SQL','Python'],interests:['GIS','Data analysis'],work_format:null,min_stipend_rub:0};
  assert.deepEqual(profilePayload(input),saved);
  assert.deepEqual(profilePayload(profileValues(saved)),saved);
  assert.equal(buildMatchQuery(input).get('interests'),'GIS, Data analysis');
  assert.equal(buildMatchQuery(profileValues(saved)).get('min_stipend_rub'),'0');
  assert.throws(()=>profileValues({...empty,skills:'SQL'}));
  assert.throws(()=>profilePayload(prefs({interests:'x'.repeat(81)})));
});

test('older local guest preference templates load with empty interests', async () => {
  const {readTemplate} = await import('../src/matchPreferences.js');
  const {interests, ...legacy} = prefs({skills:'SQL'});
  assert.deepEqual(readTemplate({getItem:()=>JSON.stringify({version:1,values:legacy})}), {...legacy,interests:''});
});
