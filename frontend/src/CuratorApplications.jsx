import React, {useEffect, useRef, useState} from "react";
import {apiErrorMessage} from "./apiErrors.js";

import {ApplicationOverview} from "./ApplicationOverview.jsx";
import {APPLICATION_STAGES, STATUS_LABELS as labels, replaceQueueRow, selectQueueRows} from "./applicationWorkspace.js";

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

function Case({row, onSaved, onRefresh}) {
  const [kind, choose] = useState(null);
  const [reason, setReason] = useState("");
  const [issue, setIssue] = useState(null);
  const [busy, setBusy] = useState(false);
  const inflight = useRef(null);
  useEffect(() => () => inflight.current?.abort(), []);
  function open(action) { choose(action); setIssue(null); }
  async function submit(event) {
    event.preventDefault();
    if (!kind || inflight.current || (kind === "return" && !reason.trim())) return;
    const ctrl = new AbortController();
    inflight.current = ctrl;
    setBusy(true); setIssue(null);
    try {
      const {csrf_token} = await request("/api/auth/csrf/", {signal:ctrl.signal});
      const saved = await request(queue + row.id + "/" + kind + "/", {
        method:"POST", signal:ctrl.signal, headers:{"Content-Type":"application/json","X-CSRFToken":csrf_token},
        body: JSON.stringify(kind === "return" ? {reason:reason.trim()} : {}),
      });
      if (!ctrl.signal.aborted) {
        setReason(""); choose(null);
        onSaved(saved, decisions[kind].done);
      }
    } catch (error) {
      if (!ctrl.signal.aborted) setIssue({text:describe(error), stale:error.status===409 || error.status===404});
    } finally {
      inflight.current = null;
      if (!ctrl.signal.aborted) setBusy(false);
    }
  }
  return <article className="aw-record" data-status={row.status} aria-label={"Заявка №"+row.id}>
    <div className="aw-record-status"><span className="aw-number">ЗАЯВКА №{row.id}</span>
      <span className={"status-badge "+row.status}>{labels[row.status] || row.status}</span></div>
    <h2 className="aw-record-title"><a href={"#place/"+row.placement}>{row.placement_title}</a></h2>
    <p className="aw-meta">Студент: <strong>{row.student_username}</strong> · Подана <time dateTime={row.created_at}>{shortDate.format(new Date(row.created_at))}</time></p>
    <p className="aw-body-title">Мотивация студента</p><p className="user-text">{row.motivation}</p>
    {row.status==="returned" && <aside className="return-note"><strong>Причина возврата</strong><p className="user-text">{row.return_reason}</p></aside>}
    {!kind && <div className="decision-actions">
      {row.status==="submitted" && <><button className="submit" onClick={()=>open("approve")}>Согласовать</button>
        <button onClick={()=>open("return")}>Вернуть на доработку</button></>}
      {row.status==="approved" && <button className="submit" onClick={()=>open("complete")}>Подтвердить прохождение</button>}
    </div>}
    {kind && <form className="motivation decision-form" aria-label="Решение по заявке" aria-busy={busy} onSubmit={submit}>
      {kind==="return" ? <label>Причина возврата<textarea autoFocus required rows={3} maxLength={1000} value={reason} disabled={busy}
        placeholder="Что именно студенту нужно уточнить?" onChange={event=>setReason(event.target.value)}/></label>
        : <p>{kind==="approve" ? "Согласовать выбранное место практики для этого студента?" : "Подтвердить, что студент прошёл практику в этой организации?"}</p>}
      <div className="decision-actions"><button className="submit" disabled={busy || issue?.stale || (kind==="return" && !reason.trim())}>
        {busy ? "Сохраняем…" : kind==="return" ? decisions.return.label : "Да, подтвердить"}</button>
        <button type="button" disabled={busy} onClick={()=>{choose(null);setIssue(null);}}>Отмена</button></div>
      {issue && <div className="form-error" role="alert">{issue.text} <button type="button" onClick={onRefresh}>Обновить список заявок</button></div>}
    </form>}
  </article>;
}

function Queue() {
  const [result, setResult] = useState({});
  const [notice, setNotice] = useState("");
  const [version, setVersion] = useState(0);
  const [filter, setFilter] = useState("submitted");
  const [query, setQuery] = useState("");
  const [sort, setSort] = useState("oldest");
  const refresh = () => {setResult({});setNotice("");setVersion(v=>v+1);};
  useEffect(() => {
    const ctrl = new AbortController();
    // Read the complete private queue once: counters describe all accessible rows,
    // not the last filtered response or just the currently visible search results.
    request(queue, {signal:ctrl.signal}).then(rows => {
      if (!Array.isArray(rows)) throw new Error("Не удалось прочитать очередь заявок.");
      if (!ctrl.signal.aborted) setResult({rows});
    }).catch(error=>{if (!ctrl.signal.aborted) setResult({issue:describe(error)});});
    return () => ctrl.abort();
  }, [version]);
  function saved(updated, message) {
    setResult(current => current.rows ? {rows:replaceQueueRow(current.rows, updated)} : current);
    setNotice("Заявка №"+updated.id+". "+message);
  }
  if (result.issue) return <div className="app-panel"><p role="alert">{result.issue}</p><button onClick={refresh}>Повторить загрузку очереди</button></div>;
  if (!result.rows) return <p className="app-panel" role="status">Загружаем очередь заявок…</p>;
  const rows = selectQueueRows(result.rows, {status:filter, query, sort});
  function clearFilters() {setFilter("");setQuery("");}
  return <section className="aw-workspace" aria-label="Заявки студентов">
    <ApplicationOverview rows={result.rows} selected={filter} onSelect={setFilter} title="Обзор очереди"/>
    <div className="aw-tools" role="group" aria-label="Параметры очереди">
      <label>Поиск в очереди<input type="search" value={query} onChange={e=>setQuery(e.target.value)}
        placeholder="Логин, место или № заявки"/></label>
      <label>Статус заявки<select value={filter} onChange={e=>setFilter(e.target.value)}>
        <option value="">Все статусы</option>
        {APPLICATION_STAGES.map(({value,label})=><option key={value} value={value}>{label}</option>)}
      </select></label>
      <label>Порядок заявок<select value={sort} onChange={e=>setSort(e.target.value)}>
        <option value="oldest">Сначала ранние</option><option value="newest">Сначала новые</option><option value="student">По логину студента</option>
      </select></label>
    </div>
    <div className="aw-list-head"><div><h2>Список заявок</h2>
      <p className="aw-list-count" role="status">Показано: {rows.length} из {result.rows.length}</p></div>
      <div className="aw-room-tools"><a href="#curator/reviews">К проверке отзывов →</a>
        <button type="button" className="aw-utility" onClick={refresh}>Обновить список</button></div>
    </div>
    {notice && <p className="success" role="status">{notice}</p>}
    {rows.length ? rows.map(row=><Case key={row.id} row={row} onSaved={saved} onRefresh={refresh}/>) :
      <div className="aw-empty"><h2>{query.trim() ? "Ничего не найдено" : filter ? "Заявок с таким статусом пока нет" : "Очередь пока пуста"}</h2>
        <p>{query.trim() ? "Проверьте логин или название места. Для точного поиска по номеру введите, например, №12." : filter ? "Можно выбрать другой статус или посмотреть все заявки." : "Здесь появятся заявки, которые студенты отправят из каталога."}</p>
        {(query.trim() || filter) && <button type="button" className="aw-utility" onClick={clearFilters}>Показать все заявки</button>}
      </div>}
  </section>;
}

export default function CuratorApplications({session}) {
  if (!session) return <p className="app-panel" role="status">Проверяем доступ к очереди…</p>;
  if (!session.authenticated || session.user?.role!=="curator") return <section className="app-panel"><h2>Очередь доступна только куратору</h2>
    <p>{session.authenticated ? "Для вашей роли очередь заявок недоступна." : "Войдите как куратор через кнопку «Вход»."}</p><a href="#catalog">Вернуться в каталог →</a></section>;
  return <Queue/>;
}
