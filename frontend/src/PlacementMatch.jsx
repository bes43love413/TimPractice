import React, {useEffect, useRef, useState} from 'react';
import './placement-match.css';

const initial = {course: '', direction: '', skills: '', work_format: '', min_stipend_rub: ''};
const labels = {course: 'Курс', direction: 'Направление подготовки', skills: 'Ваши навыки', work_format: 'Формат практики', min_stipend_rub: 'Желаемая оплата'};
const statusLabels = {matched: 'Совпадает', partial: 'Частично', unmatched: 'Не совпадает', unknown: 'Нет данных'};
function stipend(value) {
  return value == null ? 'Оплата не указана' : value === 0 ? 'Без оплаты' : `${new Intl.NumberFormat('ru-RU').format(value)} ₽ в месяц`;
}
function MatchCard({entry}) {
  const {placement, score_percent: score, criteria} = entry;
  return <article className="match-card">
    <div className="match-card-head"><div><p className="match-kicker">{placement.organization.name}{placement.reference ? ' · ' + placement.reference.label : ' · Учебное место'}</p><h3><a href={'#match/place/' + placement.id}>{placement.title}</a></h3></div>
      {score !== null && <span className="match-score" aria-label={`Совпадение: ${score}%`}>{score}% <small>совпадения</small></span>}</div>
    <p className="match-conditions">{[placement.organization.district, placement.format_label, stipend(placement.stipend_rub)].filter(Boolean).join(' · ')}</p>
    {placement.reference && <p>Справочно: открытый набор не подтверждён{placement.min_course == null ? ', требования к курсу не указаны' : ''}.</p>}
    {criteria.length > 0 && <details className="match-explain"><summary>Из чего сложилась оценка</summary><ul>
      {criteria.map(c => <li key={c.key}><div><strong>{c.label}</strong><span className={'match-status match-' + c.status}>{statusLabels[c.status]}</span></div><p>{c.explanation} <small>Вес: {c.weight} из {criteria.reduce((sum, item) => sum + item.weight, 0)}.</small></p></li>)}
    </ul></details>}
  </article>;
}
export default function PlacementMatch() {
  const [values, setValues] = useState(initial);
  const [response, setResponse] = useState(null);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [dirty, setDirty] = useState(false);
  const current = useRef(null);
  useEffect(() => () => current.current?.abort(), []);
  const field = name => ({id: 'match-' + name, name, value: values[name], onChange(e) {
    const value = e.target.value;
    current.current?.abort(); current.current = null;
    setBusy(false); setDirty(Boolean(response)); setError('');
    setValues(prev => ({...prev, [name]: value}));
  }});
  async function submit(event) {
    event.preventDefault();
    current.current?.abort();
    const request = new AbortController(); current.current = request;
    const qs = new URLSearchParams(Object.entries(values).map(([k,v])=>[k,v.trim()]).filter(([,v])=>v !== ''));
    setBusy(true); setError(''); setDirty(false); setResponse(null);
    try {
      const res = await fetch('/api/placements/match/?' + qs, {signal: request.signal});
      if (!res.ok) {
        let message = 'Не удалось получить подборку. Попробуйте ещё раз.';
        if (res.status === 400) {
          const detail = await res.json();
          message = Object.entries(detail).map(([key,v]) => `${labels[key] || 'Параметры'}: ${Array.isArray(v) ? v.join(' ') : v}`).join(' ');
        }
        throw new Error(message);
      }
      const data = await res.json();
      if (current.current === request) setResponse(data);
    } catch (e) {
      if (current.current === request && !request.signal.aborted) setError(e instanceof TypeError ? 'Нет связи с каталогом. Проверьте соединение и повторите подбор.' : e.message);
    } finally { if (current.current === request) setBusy(false); }
  }
  return <section className="placement-match" aria-labelledby="match-heading">
    <div className="hero"><p className="eyebrow">ПОДБОР ПРАКТИКИ</p><h1 id="match-heading">Какие места вам подходят?</h1><p>Показываем учебные места по вашему курсу и справочные примеры практики. Если условия приёма неизвестны, это будет указано. Пожелания определяют порядок результатов.</p></div>
    <form className="match-form" onSubmit={submit}>
      <div className="match-fields">
        <div><label htmlFor="match-course">На каком вы курсе? <span>(обязательно)</span></label><select {...field('course')} required><option value="">Выберите курс</option>{[1,2,3,4,5,6].map(n=><option key={n} value={n}>{n}-й курс</option>)}</select></div>
        <div><label htmlFor="match-direction">Направление подготовки</label><input {...field('direction')} maxLength={120} placeholder="Например, прикладная информатика"/></div>
        <div><label htmlFor="match-work_format">Предпочтительный формат</label><select {...field('work_format')}><option value="">Любой</option><option value="onsite">На площадке</option><option value="hybrid">Гибридный</option><option value="remote">Удалённый</option></select></div>
        <div><label htmlFor="match-min_stipend_rub">Минимальная оплата, ₽ в месяц</label><input {...field('min_stipend_rub')} type="number" min="0" max="2147483647" step="1" placeholder="Не учитывать оплату"/></div>
        <div className="match-wide"><label htmlFor="match-skills">Ваши навыки</label><input {...field('skills')} maxLength={500} placeholder="Например, SQL, таблицы" aria-describedby="match-skills-help"/><small id="match-skills-help">Перечислите через запятую. Подбор сравнит их с навыками, нужными на месте практики.</small></div>
      </div>
      <div className="match-actions"><button className="submit" disabled={busy}>{busy ? 'Идёт подбор…' : 'Подобрать места'}</button><span>Кроме курса, все поля необязательны.</span></div>
    </form>
    {error && <p className="form-error" role="alert">{error}</p>}
    <div className="match-results" aria-busy={busy}>
      <p className="match-announcement" role="status">{busy ? 'Ищем места в каталоге…' : dirty ? 'Пожелания изменились. Нажмите «Подобрать места», чтобы обновить список.' : response ? `Мест и справочных примеров в подборке: ${response.eligible_count}.` : ''}</p>
      {response && !dirty && <><h2>{response.results.length ? 'Результаты подбора' : 'По вашему курсу мест пока нет'}</h2>
        {!response.results.length ? <p>Посмотрите <a href="#catalog">весь каталог</a>: в карточке каждого места указан минимальный курс.</p> : <>
          {response.results[0].score_percent === null ? <p>Здесь учебные места и справочные примеры. Чтобы получить процент совпадения, укажите хотя бы одно пожелание.</p> : <p>{response.results.every(x => x.score_percent === 0) ? 'Ни одно место не получило баллов по указанным пожеланиям. Ниже показаны результаты без совпадений.' : 'Сначала показаны места с наибольшим совпадением. Оценка учитывает только выбранные пожелания и не гарантирует зачисление.'}</p>}
          {response.excluded_by_course > 0 && <p className="match-caption">Не показано из-за ограничения по курсу: {response.excluded_by_course}.</p>}
          <div className="match-list">{response.results.map(entry=><MatchCard key={entry.placement.id} entry={entry}/>)}</div>
        </>}
      </>}
    </div>
  </section>;
}
