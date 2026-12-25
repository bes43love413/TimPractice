import React,{useEffect,useState} from "react";
import {queueDistribution} from "./curatorWorkspace.js";
import {checkedAnalytics, completedShare, percentLabel} from "./analyticsState.js";
import {object} from "./reviewsApi.js";
import "./curator-workspace.css";

const hints={submitted:"Изучите мотивацию. Примите решение или объясните студенту, что уточнить.",returned:"Ожидается исправленный ответ студента. До повторной подачи решение недоступно.",approved:"Подтвердите результат только после фактического прохождения практики.",completed:"Практика подтверждена. Анкеты проверяются отдельно."};

export function QueueSnapshot({rows,loadedAt,onSelect,disabled=false}) {
  const {total,groups,reviewing,waiting,readyToConfirm}=queueDistribution(rows);
  const updated=loadedAt ? new Intl.DateTimeFormat("ru-RU",{hour:"2-digit",minute:"2-digit"}).format(loadedAt) : null;
  return <section className="curator-snapshot" aria-label="Распределение загруженной очереди">
    <div><p className="curator-kicker">РАБОЧИЙ СНИМОК</p><h2>Заявки по текущим статусам</h2>
      <p>Получено с сервера: <strong>{total}</strong>{updated && <> · Обновлено в {updated}</>}. Показатели не зависят от фильтров ниже.</p></div>
    {total ? <><div className="curator-distribution" aria-hidden="true">{groups.filter(group=>group.count).map(group=><span key={group.value} data-status={group.value} style={{flexGrow:group.count}}/>)}</div>
      <ul className="curator-legend">{groups.map(group=><li key={group.value}><span className="curator-dot" data-status={group.value}/><span>{group.label}</span><strong>{group.count}</strong><span className="curator-share">{group.percent.toLocaleString("ru-RU",{maximumFractionDigits:1})}%</span></li>)}</ul></> : <p className="curator-chart-empty">Пока нет данных для диаграммы.</p>}
    <div className="curator-tasks" role="group" aria-label="Рабочие задачи">
      <button type="button" className="aw-utility" disabled={disabled || !reviewing} onClick={()=>onSelect("submitted")}>К рассмотрению <strong>{reviewing}</strong></button>
      <button type="button" className="aw-utility" disabled={disabled || !readyToConfirm} onClick={()=>onSelect("approved")}>К подтверждению <strong>{readyToConfirm}</strong></button>
      <span>Ожидание студента: <strong>{waiting}</strong></span>
      <a href="#curator/reviews">Модерация анкет →</a>
    </div>
    <p className="curator-scope">Это распределение текущих загруженных записей, а не отчёт по периодам и не история переходов.</p>
  </section>;
}

export function CuratorMotivation({text}) {
  const [expanded,setExpanded]=useState(false);
  const canCollapse=text.length>280;
  return <><p className="aw-body-title">Мотивация студента</p><p className="user-text">{canCollapse && !expanded ? text.slice(0,280)+"…" : text}</p>
    {canCollapse && <button className="aw-utility curator-expand" type="button" aria-expanded={expanded} onClick={()=>setExpanded(value=>!value)}>{expanded ? "Свернуть мотивацию" : "Читать мотивацию полностью"}</button>}</>;
}

export function CuratorHint({status}) {
  return hints[status] ? <p className="curator-hint">{hints[status]}</p> : null;
}

function MetricsTable({title, rows, label}) {
  return <section className="curator-report-group"><h3>{title}</h3>
    {rows.length ? <table className="curator-report-table"><thead><tr><th scope="col">Показатель</th><th scope="col">Количество</th><th scope="col">Доля</th></tr></thead>
      <tbody>{rows.map(row=><tr key={row.status ?? JSON.stringify(row.direction)}><th scope="row">{label(row)}</th>
        <td>{row.count}</td><td>{percentLabel(row.percent)}</td></tr>)}</tbody></table>
      : <p>Пока нет данных.</p>}
  </section>;
}

export function CuratorAnalytics() {
  const [expanded,setExpanded]=useState(false), [version,setVersion]=useState(0), [state,setState]=useState({});
  useEffect(()=>{
    if (!expanded) return;
    const controller=new AbortController();
    setState({loading:true});
    object("/api/curator/analytics/",controller.signal).then(checkedAnalytics).then(data=>{
      if(!controller.signal.aborted) setState({data});
    }).catch(error=>{if(!controller.signal.aborted) setState({error:error.message});});
    return ()=>controller.abort();
  },[expanded,version]);
  const data=state.data;
  return <details className="curator-analytics" onToggle={event=>setExpanded(event.currentTarget.open)}>
    <summary>Дополнительная аналитика</summary>
    {expanded && <div className="curator-report" aria-label="Серверная аналитика">
      <p>Срез всех заявок за всё время по их текущим статусам, независимо от фильтров очереди. Направления ранжируются по числу заявок, а не по числу предприятий. CSV содержит только агрегированные показатели.</p>
      <div className="curator-report-actions"><button type="button" className="aw-utility" disabled={state.loading} onClick={()=>setVersion(v=>v+1)}>Обновить показатели</button>
        {data && <a className="cat-primary-link" href="/api/curator/analytics/export/" download>Скачать CSV</a>}</div>
      {state.error ? <p className="form-error" role="alert">{state.error}</p> : !data || state.loading ? <p role="status">Загружаем показатели…</p> : <>
        <dl className="curator-report-totals"><div><dt>Всего заявок</dt><dd>{data.application_count}</dd></div>
          <div><dt>Завершено практик</dt><dd>{data.completed_count} <small>{percentLabel(completedShare(data))}</small></dd></div>
          <div><dt>Всего анкет</dt><dd>{data.review_count}</dd></div></dl>
        {data.application_count===0 && <p role="status">Пока нет заявок. Доли не рассчитываются.</p>}
        <MetricsTable title="Распределение заявок по статусам" rows={data.statuses} label={row=>row.label}/>
        <MetricsTable title="Популярные направления" rows={data.directions} label={row=>row.direction ?? "Не указано"}/>
        <MetricsTable title="Модерация отзывов" rows={data.review_statuses} label={row=>row.label}/>
        {data.review_count===0 && <p>Пока нет отзывов. Доли не рассчитываются.</p>}
        <p>CSV формируется из актуальных данных на момент скачивания; если очередь изменилась, обновите показатели на экране.</p>
      </>}
    </div>}
  </details>;
}
