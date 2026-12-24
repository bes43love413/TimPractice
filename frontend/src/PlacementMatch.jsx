import React, {useEffect, useRef, useState} from 'react';
import {buildMatchQuery, catalogChoices, formatNames, initialPreferences, isSelectedSkill,
  matchResponse, preferenceCount, stipendLabel, toggleSkill} from './matchPreferences.js';
import {admissionLabel, cardTypeLabel} from './catalogState.js';
import './placement-match.css';

const labels = {course: 'Курс', direction: 'Направление', skills: 'Навыки', work_format: 'Формат', min_stipend_rub: 'Оплата'};
const statusLabels = {matched: 'Совпадает', partial: 'Частично', unmatched: 'Не совпадает', unknown: 'Нет данных'};

function MatchCard({entry}) {
  const {placement, score_percent: score, criteria} = entry;
  const total = criteria.reduce((sum, item) => sum + item.weight, 0);
  return <article className="match-card">
    <div className="match-card-head">
      <div><p className="match-kicker">{placement.organization.name} · {cardTypeLabel(placement)}</p>
        <h3><a href={'#match/place/' + placement.id}>{placement.title}</a></h3></div>
      {score !== null && <div className="match-score" aria-label={'Совпадение: ' + score + '%'}>
        <span>{score}<small>%</small></span><i aria-hidden="true"><b style={{width: score + '%'}}/></i>
      </div>}
    </div>
    <p className="match-conditions">{[placement.organization.city || placement.organization.district, placement.format_label, stipendLabel(placement.stipend_rub)].filter(Boolean).join(' · ')}</p>
    <p>{admissionLabel(placement)}{placement.min_course == null ? ", требования к курсу не указаны" : ""}</p>
    {criteria.length > 0 && <details className="match-explain">
      <summary>Из чего сложилась оценка</summary><ul>
        {criteria.map(c => <li key={c.key}>
          <div className="match-reason-heading"><strong>{c.label}</strong><span className={'match-status match-' + c.status}>{statusLabels[c.status]}</span></div>
          <p>{c.explanation}</p><small>Вес критерия: {c.weight} из {total}.</small>
        </li>)}
      </ul>
    </details>}
  </article>;
}

function SkillChoices({choices, current, onChange}) {
  const [all, showAll] = useState(false);
  if (!choices.length) return null;
  const shown = all ? choices : choices.slice(0, 5);
  return <div className="match-choices" role="group" aria-label="Навыки из каталога">
    {shown.map(skill => {
      const active = isSelectedSkill(current, skill);
      return <button key={skill} type="button" className="match-choice" aria-pressed={active}
        onClick={() => onChange(toggleSkill(current, skill))}>
        <span aria-hidden="true">{active ? '✓' : '+'}</span> {skill}
      </button>;
    })}
    {choices.length > 5 && <button className="match-more" type="button" aria-expanded={all}
      onClick={() => showAll(!all)}>{all ? 'Свернуть' : 'Ещё ' + (choices.length - shown.length)}</button>}
  </div>;
}

function QueryGuide({count}) {
  return <aside className="match-guide" aria-label="Как работает подбор">
    <p className="match-kicker">Как читать результат</p>
    <h2>Сначала курс.<br/> Затем ваши пожелания.</h2>
    <p>Если курс подходит, место останется в списке, даже когда его условия не совпадают с пожеланиями. Справочные примеры с неизвестным курсом отмечены отдельно.</p>
    <div className="match-guide-foot"><strong>{count} из 4</strong><span>пожеланий указано</span></div>
    <details><summary>Как считается процент?</summary>
      <p>У направления вес 40, навыков 30, формата 20, оплаты 10. Учитываются только заполненные поля. Для навыков важна доля требований места, которые вы покрываете.</p>
      <p>Баллы за совпадения делятся на сумму выбранных весов. Неизвестные условия не дают баллов. Процент не предсказывает зачисление.</p>
    </details>
  </aside>;
}

function MatchResults({response, dirty, busy}) {
  const results = response?.results;
  const ranked = results?.length > 0 && results[0].score_percent !== null;
  return <section className="match-results" aria-label="Результаты подбора" aria-busy={busy}>
    <p className="match-announcement" role="status">{busy ? 'Ищем места в каталоге…' :
      dirty ? 'Пожелания изменились. Нажмите «Подобрать места», чтобы обновить список.' :
      response ? 'Мест и справочных примеров: ' + response.eligible_count + '.' : ''}</p>
    {results && !dirty && <><h2>{results.length ? 'Результаты подбора' : 'Для этого курса мест пока нет'}</h2>
      {!results.length ? <div className="match-empty"><p>По курсу не подошло ни одно место. Изменение навыков или суммы оплаты не снимет это ограничение.</p>
        <a href="#catalog">Посмотреть весь каталог</a></div> : <>
        <p className="match-results-help">{ranked ? results.every(row => row.score_percent === 0)
          ? 'По вашим пожеланиям совпадений нет. Это варианты из каталога, не подтверждение набора.'
          : 'Сначала места с наибольшим совпадением. Откройте расчёт под карточкой, чтобы увидеть причину.'
          : 'Пока выбран только курс, поэтому процента нет. Добавьте пожелания, чтобы сравнить условия.'}</p>
        <div className="match-list">{results.map(entry => <MatchCard key={entry.placement.id} entry={entry}/>)}</div>
      </>}
      {response.excluded_by_course > 0 && <p className="match-caption">Не показано из-за ограничения по курсу: {response.excluded_by_course}.</p>}
    </>}
  </section>;
}

export default function PlacementMatch() {
  const [values, setValues] = useState(initialPreferences);
  const [response, setResponse] = useState(null);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [dirty, setDirty] = useState(false);
  const [places, setPlaces] = useState(null);
  const [noHints, setNoHints] = useState(false);
  const current = useRef(null);
  useEffect(() => () => current.current?.abort(), []);
  useEffect(() => {
    if (places !== null) return;
    const controller = new AbortController();
    fetch('/api/placements/', {signal: controller.signal}).then(async res => {
      if (!res.ok) throw Error();
      const data = await res.json();
      if (!Array.isArray(data)) throw Error();
      if (!controller.signal.aborted) { setPlaces(data); setNoHints(false); }
    }).catch(() => { if (!controller.signal.aborted) setNoHints(true); });
    return () => controller.abort();
  }, [places]);

  const {directions, skills} = catalogChoices(places || [], values.course);
  function edit(name, value) {
    current.current?.abort(); current.current = null;
    setBusy(false); setDirty(Boolean(response)); setError('');
    setValues(prev => ({...prev, [name]: value}));
  }
  const field = name => ({id: 'match-' + name, name, value: values[name], onChange: e => edit(name, e.target.value)});
  function reset() {
    current.current?.abort(); current.current = null;
    setValues(initialPreferences()); setError(''); setResponse(null); setDirty(false); setBusy(false);
  }
  async function submit(event) {
    event.preventDefault();
    let query;
    try { query = buildMatchQuery(values); }
    catch (e) { setError(e.message); return; }
    current.current?.abort();
    const request = new AbortController(); current.current = request;
    setBusy(true); setError(''); setDirty(false); setResponse(null);
    try {
      const res = await fetch('/api/placements/match/?' + query, {signal: request.signal});
      if (!res.ok) {
        let message = 'Не удалось получить подборку. Попробуйте ещё раз.';
        if (res.status === 400) {
          const detail = await res.json().catch(() => null);
          if (detail && typeof detail === 'object') message = Object.entries(detail)
            .map(([key,v]) => (labels[key] || 'Параметры') + ': ' + (Array.isArray(v) ? v.join(' ') : v)).join(' ');
        }
        throw Error(message);
      }
      const result = matchResponse(await res.json());
      if (current.current === request && !request.signal.aborted) setResponse(result);
    } catch (e) {
      if (current.current === request && !request.signal.aborted) setError(e instanceof TypeError ?
        'Нет связи с каталогом. Проверьте соединение и повторите подбор.' : e.message);
    } finally { if (current.current === request) setBusy(false); }
  }
  const count = preferenceCount(values);
  return <section className="placement-match" aria-labelledby="match-heading">
    <div className="hero"><p className="eyebrow">ПОДБОР ПРАКТИКИ</p>
      <h1 id="match-heading">Какие места вам подходят?</h1>
      <p>Укажите курс и то, что вам важно. Сравним с условиями в каталоге и покажем, почему место попало в вашу подборку.</p></div>
    <div className="match-layout">
      <form className="match-form" onSubmit={submit}>
        <div className="match-fields">
          <div><label htmlFor="match-course">Курс <span>· обязательно</span></label>
            <select {...field('course')} required><option value="">Выберите курс</option>{[1,2,3,4,5,6].map(n => <option key={n} value={n}>{n}-й курс</option>)}</select></div>
          <div><label htmlFor="match-direction">Направление подготовки</label><input {...field('direction')} list="match-directions" maxLength={120} placeholder="Введите или выберите"/>
            <datalist id="match-directions">{directions.map(name => <option key={name} value={name}/>)}</datalist></div>
          <div><label htmlFor="match-work_format">Предпочтительный формат</label><select {...field('work_format')}><option value="">Любой формат</option>
            {Object.entries(formatNames).map(([key,label]) => <option key={key} value={key}>{label}</option>)}</select></div>
          <div><label htmlFor="match-min_stipend_rub">Оплата от, ₽ в месяц</label>
            <input {...field('min_stipend_rub')} type="number" inputMode="numeric" min="0" max="2147483647" step="1" placeholder="Не учитывать" aria-describedby="match-pay-help"/>
            <small id="match-pay-help">0 ₽ означает, что подходит и неоплачиваемая практика.</small></div>
          <div className="match-wide"><label htmlFor="match-skills">Ваши навыки</label><input {...field('skills')} maxLength={500}
            placeholder="Например, SQL, таблицы" aria-describedby="match-skills-help"/>
            <small id="match-skills-help">{noHints ? 'Подсказки сейчас недоступны. Введите свои навыки через запятую.' :
              skills.length ? 'Выберите из требований мест или впишите свои через запятую.' : 'Перечислите навыки через запятую.'}</small>
            <SkillChoices choices={skills} current={values.skills} onChange={value => edit('skills', value)}/></div>
        </div>
        <div className="match-actions"><button className="submit" disabled={busy}>{busy ? 'Идёт подбор…' : 'Подобрать места'}</button>
          <button type="button" className="match-reset" onClick={reset} disabled={!Object.values(values).some(Boolean) && !response && !error}>Сбросить анкету</button></div>
        {error && <p className="form-error" role="alert">{error}</p>}
      </form>
      <QueryGuide count={count}/>
    </div>
    <MatchResults response={response} dirty={dirty} busy={busy}/>
  </section>;
}
