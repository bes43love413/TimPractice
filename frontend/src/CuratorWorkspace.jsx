import React,{useState} from "react";
import {queueDistribution} from "./curatorWorkspace.js";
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

export function CuratorAnalytics({snapshot}) {
  return <details className="curator-analytics">
    <summary>Дополнительная аналитика {snapshot ? "" : "· не подключена"}</summary>
    {snapshot && typeof snapshot.scope === "string" && Number.isSafeInteger(snapshot.total) && snapshot.total >= 0
      ? <p>За период «{snapshot.scope}» сервер вернул заявок: {snapshot.total}.</p>
      : <p>Серверный отчёт по периодам, срокам рассмотрения и динамике статусов пока отсутствует. Выше показан только текущий снимок очереди.</p>}
  </details>;
}
