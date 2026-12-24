import React, {useEffect, useRef, useState} from "react";
import {apiErrorMessage} from "./apiErrors.js";

import {ApplicationOverview} from "./ApplicationOverview.jsx";
import {APPLICATION_STAGES, STATUS_LABELS as labels, replaceQueueRow, applicationVersion} from "./applicationWorkspace.js";
import {CuratorAnalytics, CuratorHint, CuratorMotivation, QueueSnapshot} from "./CuratorWorkspace.jsx";
import {confirmedDecision, selectCuratorRows} from "./curatorWorkspace.js";
import {ApplicationHistory} from "./StudentWorkspace.jsx";

const queue = "/api/curator/applications/";
const decisions = {
  approve: {label:"Согласовать", done:"Место согласовано."},
  return: {label:"Отправить на доработку", done:"Студенту отправлена причина возврата."},
  complete: {label:"Подтвердить прохождение", done:"Прохождение практики подтверждено."},
};
const shortDate = new Intl.DateTimeFormat("ru-RU", {day:"numeric",month:"long",year:"numeric"});
const describe = error => error instanceof TypeError ? "Нет связи с сервером. Проверьте соединение и обновите список." : error.message;

async function request(path, options) {
  const response = await fetch(path, {credentials:"same-origin", ...options});
  const data = await response.json().catch(() => null);
  if (!response.ok) {
    const message = response.status === 403 && data?.code !== "csrf_failed"
      ? "Доступ не подтверждён. Войдите заново как куратор."
      : response.status === 409 ? "Статус заявки уже изменился. Обновите список перед новым решением."
      : apiErrorMessage(data, "Не удалось выполнить запрос.", {reason: "Причина возврата"});
    throw Object.assign(new Error(message), {status:response.status});
  }
  if (data === null) throw new Error("Сервер вернул неполный ответ. Обновите список.");
  return data;
}

function Case({row, onSaved, onRefresh, onBusy, locked}) {
  const [kind, choose] = useState(null);
  const [reason, setReason] = useState("");
  const [issue, setIssue] = useState(null);
  const [busy, setBusy] = useState(false);
  const inflight = useRef(null);
  useEffect(() => () => inflight.current?.abort(), []);
  function open(action) { if(!locked){choose(action); setReason(""); setIssue(null);} }
  async function submit(event) {
    event.preventDefault();
    if (!kind || inflight.current || locked || issue?.stale || (kind === "return" && !reason.trim())) return;
    const ctrl = new AbortController();
    inflight.current = ctrl;
    setBusy(true); onBusy(true); setIssue(null);
    try {
      const {csrf_token} = await request("/api/auth/csrf/", {signal:ctrl.signal});
      const saved = await request(queue + row.id + "/" + kind + "/", {
        method:"POST", signal:ctrl.signal, headers:{"Content-Type":"application/json","X-CSRFToken":csrf_token},
        body: JSON.stringify({...applicationVersion(row), ...(kind === "return" ? {reason:reason.trim()} : {comment:reason.trim()})}),
      });
      if (!confirmedDecision(saved,row,kind,reason)) throw Object.assign(new Error("Результат решения не подтверждён. Обновите список перед повторной попыткой."),{status:409});
      if (!ctrl.signal.aborted) {
        setReason(""); choose(null);
        onSaved(saved, decisions[kind].done);
      }
    } catch (error) {
      if (!ctrl.signal.aborted) setIssue({text:describe(error), stale:error.status===409 || error.status===404 || error instanceof TypeError || error.status == null || error.status >= 500});
    } finally {
      inflight.current = null;
      if (!ctrl.signal.aborted) {setBusy(false);onBusy(false);}
    }
  }
  return <article className="aw-record" data-status={row.status} aria-label={"Заявка №"+row.id}>
    <div className="aw-record-status"><span className="aw-number">ЗАЯВКА №{row.id}</span>
      <span className={"status-badge "+row.status}>{labels[row.status] || row.status}</span></div>
    <h2 className="aw-record-title"><a href={"#place/"+row.placement}>{row.placement_title}</a></h2>
    <p className="aw-meta">Студент: <strong>{row.student_username}</strong> · Подана <time dateTime={row.created_at}>{shortDate.format(new Date(row.created_at))}</time></p>
    <CuratorMotivation text={row.motivation} key={row.id+":"+row.motivation}/>
    {row.status==="returned" && <aside className="return-note"><strong>Причина возврата</strong><p className="user-text">{row.return_reason}</p></aside>}
    <CuratorHint status={row.status}/>
    <ApplicationHistory events={row.history} complete={row.history_complete}/>
    {!kind && <div className="decision-actions">
      {row.status==="submitted" && <><button className="submit" disabled={locked} onClick={()=>open("approve")}>Согласовать</button>
        <button disabled={locked} onClick={()=>open("return")}>Вернуть на доработку</button></>}
      {row.status==="approved" && <button className="submit" disabled={locked} onClick={()=>open("complete")}>Подтвердить прохождение</button>}
    </div>}
    {kind && <form className="motivation decision-form" aria-label="Решение по заявке" aria-busy={busy} onSubmit={submit}>
      {kind==="return" ? <label>Причина возврата<textarea autoFocus required rows={3} maxLength={1000} value={reason} disabled={busy || locked}
        placeholder="Что именно студенту нужно уточнить?" onChange={event=>setReason(event.target.value)}/></label>
        : <><p>{kind==="approve" ? "Согласовать выбранное место практики для этого студента?" : "Подтвердить, что студент прошёл практику в этой организации?"}</p>
        <label>Комментарий к решению (необязательно)<textarea rows={2} maxLength={1000} value={reason} disabled={busy || locked}
          placeholder="Комментарий для студента" onChange={event=>setReason(event.target.value)}/></label></>}
      <div className="decision-actions"><button className="submit" disabled={busy || locked || issue?.stale || (kind==="return" && !reason.trim())}>
        {busy ? "Сохраняем…" : kind==="return" ? decisions.return.label : "Да, подтвердить"}</button>
        <button type="button" disabled={busy || locked} onClick={()=>{choose(null);setIssue(null);}}>Отмена</button></div>
      {issue && <div className="form-error" role="alert">{issue.text} <button type="button" onClick={onRefresh}>Обновить список заявок</button></div>}
    </form>}
  </article>;
}

function Queue({analytics}) {
  const [result, setResult] = useState({});
  const [notice, setNotice] = useState("");
  const [version, setVersion] = useState(0);
  const [filter, setFilter] = useState("submitted");
  const [query, setQuery] = useState("");
  const [sort, setSort] = useState("oldest");
  const [period,setPeriod] = useState("");
  const [pending,setPending] = useState(null);
  const [loadedAt,setLoadedAt] = useState(null);
  const [lastSaved,setLastSaved] = useState(null);
  const refresh = () => {if(pending!=null)return;setResult({});setNotice("");setLastSaved(null);setLoadedAt(null);setVersion(v=>v+1);};
  useEffect(() => {
    const ctrl = new AbortController();
    // Read the complete private queue once: counters describe all accessible rows,
    // not the last filtered response or just the currently visible search results.
    request(queue, {signal:ctrl.signal}).then(rows => {
      if (!Array.isArray(rows)) throw new Error("Не удалось прочитать очередь заявок.");
      if (!ctrl.signal.aborted) {setResult({rows});setLoadedAt(new Date());}
    }).catch(error=>{if (!ctrl.signal.aborted) setResult({issue:describe(error)});});
    return () => ctrl.abort();
  }, [version]);
  function saved(updated, message) {
    setResult(current => current.rows ? {rows:replaceQueueRow(current.rows, updated)} : current);
    setNotice("Заявка №"+updated.id+". "+message);
    setLastSaved(updated.id);setPending(null);
  }
  if (result.issue) return <div className="app-panel"><p role="alert">{result.issue}</p><button onClick={refresh}>Повторить загрузку очереди</button></div>;
  if (!result.rows) return <p className="app-panel" role="status">Загружаем очередь заявок…</p>;
  const rows = selectCuratorRows(result.rows, {status:filter, query, sort, period});
  function clearFilters() {if(pending==null){setFilter("");setQuery("");setPeriod("");setSort("oldest");}}
  function selectTask(status) {if(pending==null){setFilter(status);setQuery("");setPeriod("");}}
  return <section className="aw-workspace" aria-label="Заявки студентов">
    <QueueSnapshot rows={result.rows} loadedAt={loadedAt} onSelect={selectTask} disabled={pending!=null}/>
    <ApplicationOverview rows={result.rows} selected={filter} onSelect={setFilter} title="Обзор очереди" disabled={pending!=null}/>
    <div className="aw-tools curator-filters" role="group" aria-label="Параметры очереди">
      <label>Поиск в очереди<input type="search" value={query} disabled={pending!=null} onChange={e=>setQuery(e.target.value)}
        placeholder="Логин, место, номер, мотивация"/></label>
      <label>Статус заявки<select value={filter} disabled={pending!=null} onChange={e=>setFilter(e.target.value)}>
        <option value="">Все статусы</option>
        {APPLICATION_STAGES.map(({value,label})=><option key={value} value={value}>{label}</option>)}
      </select></label>
      <label>Порядок заявок<select value={sort} disabled={pending!=null} onChange={e=>setSort(e.target.value)}>
        <option value="oldest">Сначала ранние</option><option value="newest">Сначала новые</option><option value="student">По логину студента</option><option value="attention">Сначала требуют решения</option>
      </select></label>
      <label>Дата подачи<select value={period} disabled={pending!=null} onChange={event=>setPeriod(event.target.value)}>
        <option value="">За всё время</option><option value="today">Сегодня</option><option value="week">Последние 7 дней</option><option value="month">Последние 30 дней</option>
      </select></label>
    </div>
    <div className="aw-list-head"><div><h2>Список заявок</h2>
      <p className="aw-list-count" role="status">Показано: {rows.length} из {result.rows.length}</p></div>
      <div className="aw-room-tools"><a href="#curator/reviews">К проверке отзывов →</a>
        <button type="button" className="aw-utility" disabled={pending!=null} onClick={clearFilters}>Сбросить фильтры</button><button type="button" className="aw-utility" disabled={pending!=null} onClick={refresh}>Обновить список</button></div>
    </div>
    {notice && <div className="success" role="status"><span>{notice}</span>{lastSaved!=null && <button className="aw-utility" type="button" disabled={pending!=null} onClick={()=>{setFilter("");setPeriod("");setQuery("№"+lastSaved);}}>Найти заявку №{lastSaved}</button>}</div>}
    {rows.length ? rows.map(row=><Case key={row.id} row={row} onSaved={saved} onRefresh={refresh} onBusy={busy=>setPending(busy?row.id:null)} locked={pending!=null && pending !== row.id}/>) :
      <div className="aw-empty"><h2>{(query.trim() || period) ? "Ничего не найдено" : filter ? "Заявок с таким статусом пока нет" : "Очередь пока пуста"}</h2>
        <p>{(query.trim() || period) ? "Проверьте поиск и период подачи заявки. Для точного номера введите, например, №12." : filter ? "Можно выбрать другой статус или посмотреть все заявки." : "Здесь появятся заявки, которые студенты отправят из каталога."}</p>
        {(query.trim() || period || filter) && <button type="button" className="aw-utility" onClick={clearFilters}>Показать все заявки</button>}
      </div>}
    <CuratorAnalytics snapshot={analytics}/>
  </section>;
}

export default function CuratorApplications({session,analytics}) {
  if (!session) return <p className="app-panel" role="status">Проверяем доступ к очереди…</p>;
  if (!session.authenticated || session.user?.role!=="curator") return <section className="app-panel"><h2>Очередь доступна только куратору</h2>
    <p>{session.authenticated ? "Для вашей роли очередь заявок недоступна." : "Войдите как куратор через кнопку «Вход»."}</p><a href="#catalog">Вернуться в каталог →</a></section>;
  return <Queue analytics={analytics}/>;
}
