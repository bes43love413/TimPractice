import React, {useEffect, useState} from "react";
import {list, object} from "./reviewsApi.js";
import {defaultSelection, remainingOptions, shouldShowComparisonRow, terms, metrics} from "./comparisonFields.js";
import "./placement-comparison.css";

// Each column subscribes to its own public aggregate. Replacing a column never
// clears an unaffected one, nor can a late response overwrite another place.
function StatsLoader({id, onChange}) {
  const [attempt, setAttempt] = useState(0);
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    const controller = new AbortController();
    setFailed(false);
    onChange(prev => ({...prev, [id]: {pending:true}}));
    object("/api/placements/" + id + "/stats/", controller.signal).then(data => {
      if (!controller.signal.aborted) onChange(prev => ({...prev, [id]: {data}}));
    }).catch(() => {
      if (!controller.signal.aborted) {
        setFailed(true);
        onChange(prev => ({...prev, [id]: {error:true}}));
      }
    });
    return () => controller.abort();
  }, [id, attempt, onChange]);
  return failed ? <button className="pc-retry" onClick={()=>setAttempt(a=>a+1)}>Повторить загрузку статистики</button> : null;
}

function ComparisonBody({places, initialId}) {
  const compareHref = initialId == null ? "#compare" : "#compare/" + initialId;
  const [ids, setIds] = useState(() => defaultSelection(places, initialId));
  const [stats, setStats] = useState({});
  const [onlyDifferences, setOnlyDifferences] = useState(false);
  const selected = ids.map(id=>places.find(p=>p.id===id)).filter(Boolean);
  const termRows = terms.map(([label, value]) => ({label, values:selected.map(value)}))
    .filter(row => shouldShowComparisonRow(row.values, onlyDifferences));
  const unsettledStats = selected.some(p => !stats[p.id]?.data);
  const metricRows = metrics.map(([label, value]) => ({label, values:selected.map(p => {
    const result = stats[p.id];
    return result?.data ? value(result.data) : result?.error ? "Не удалось загрузить" : "Загрузка…";
  })})).filter(row => shouldShowComparisonRow(row.values, onlyDifferences, unsettledStats));
  if (places.length < 2) return <p className="pc-notice">Для сравнения нужны хотя бы два места. Сейчас в каталоге: {places.length}. <a href="#catalog">Вернуться в каталог</a></p>;

  return <>
    <section className="pc-choices" aria-label="Выбор мест для сравнения">
      {ids.map((id, i)=><label key={i}>
        Место {i+1}
        <select aria-label={"Место " + (i+1)} value={id} onChange={event=>{
          const next = Number(event.target.value);
          setIds(current=>current.map((old,j)=>j===i ? next : old));
        }}>
          {remainingOptions(places, ids, i).map(p=>
            <option key={p.id} value={p.id}>{p.title} · {p.organization.name}</option>)}
        </select>
      </label>)}
      <div className="pc-actions">
        {ids.length < 3 && places.length > ids.length && <button onClick={()=>setIds([...ids, places.find(p=>!ids.includes(p.id)).id])}>Добавить третье место</button>}
        {ids.length === 3 && <button onClick={()=>setIds(ids.slice(0,2))}>Убрать третье место</button>}
      </div>
    </section>
    <div className="pc-options">
      <div><strong>{selected.length} места в сравнении</strong><p>Сопоставляйте предложения по одинаковым критериям.</p></div>
      <label className="pc-toggle"><input type="checkbox" checked={onlyDifferences} onChange={event=>setOnlyDifferences(event.target.checked)}/> Только различия</label>
    </div>
    <p className="pc-scroll-tip">Прокрутите таблицу вправо, чтобы увидеть все места.</p>
    <div className="pc-table-wrap" role="region" aria-label="Таблица сравнения мест" tabIndex={0}>
      <table className="pc-table"><caption>Сравнение выбранных мест практики</caption>
        <thead><tr><th scope="col">Показатель</th>{selected.map(p=><th key={p.id} scope="col">
          <a href={compareHref+"/place/"+p.id}>{p.title}</a>
          <StatsLoader id={p.id} onChange={setStats}/>
        </th>)}</tr></thead>
        <tbody>
          <tr className="pc-section"><th colSpan={selected.length+1} scope="rowgroup">Условия из каталога</th></tr>
          {termRows.map(({label, values})=><tr key={label}><th scope="row">{label}</th>
            {selected.map((p, index)=><td key={p.id}>{values[index]}</td>)}</tr>)}
          {!termRows.length && <tr><td colSpan={selected.length+1} className="pc-same">Указанные условия совпадают.</td></tr>}
        </tbody>
        <tbody>
          <tr className="pc-section"><th colSpan={selected.length+1} scope="rowgroup">По опубликованным отзывам студентов</th></tr>
          {metricRows.map(({label, values})=><tr key={label}><th scope="row">{label}</th>
            {selected.map((p, index)=><td key={p.id}>{values[index]}</td>)}</tr>)}
          {!metricRows.length && <tr><td colSpan={selected.length+1} className="pc-same">Отображаемые показатели по отзывам совпадают.</td></tr>}
        </tbody>
      </table>
    </div>
    <p className="pc-footnote">Каждый столбец относится к одному месту, даже если организация совпадает. Процент рассчитывается только по ответившим на вопрос; в скобках указано число ответов «да» из числа ответивших. Нулевая оплата входит в среднее, пропущенная сумма не входит.</p>
  </>;
}

export default function PlacementComparison({initialId} = {}) {
  const [load, setLoad] = useState({});
  const [attempt, setAttempt] = useState(0);
  useEffect(()=>{
    const controller = new AbortController();
    setLoad({});
    list("/api/placements/", controller.signal).then(data=>{
      if (!controller.signal.aborted) setLoad({data});
    }).catch(error=>{
      if (!controller.signal.aborted) setLoad({error:error.message});
    });
    return ()=>controller.abort();
  }, [attempt]);
  return <section className="pc-view">
    <div className="pc-heading"><p className="eyebrow">КАТАЛОГ / СРАВНЕНИЕ</p><h1>Сравнение мест практики</h1>
      <p>Выберите два или три места. Сопоставьте требования и оплату из каталога, а ниже — опыт студентов из опубликованных отзывов.</p>
    </div>
    {load.error ? <div className="pc-notice" role="alert">{load.error} <button onClick={()=>setAttempt(a=>a+1)}>Повторить загрузку каталога</button></div>
      : load.data ? <ComparisonBody key={String(initialId ?? "")} places={load.data} initialId={initialId}/>
      : <p role="status">Загружаем каталог…</p>}
  </section>;
}
