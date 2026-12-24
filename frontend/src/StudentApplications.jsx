import React, {useEffect, useId, useRef, useState} from "react";
import {apiErrorMessage} from "./apiErrors.js";

import {ApplicationJourney, ApplicationOverview} from "./ApplicationOverview.jsx";
import {STATUS_LABELS as statuses, applicationVersion} from "./applicationWorkspace.js";
import {ApplicationHistory, StudentAccount, StudentNext} from "./StudentWorkspace.jsx";
import {confirmedSubmission, selectStudentRows} from "./studentWorkspace.js";

const endpoint = "/api/applications/";
const dateFormat = new Intl.DateTimeFormat("ru-RU", {day:"numeric", month:"long", year:"numeric"});

async function jsonRequest(path, options = {}) {
  const response = await fetch(path, {credentials:"same-origin", ...options});
  const data = await response.json().catch(() => null);
  if (!response.ok) {
    const message = response.status === 403 && data?.code !== "csrf_failed"
      ? "Доступ не подтверждён. Обновите страницу и войдите как студент."
      : apiErrorMessage(data, "Не удалось выполнить запрос. Попробуйте ещё раз.",
          {motivation: "Интересующие задачи", placement: "Место практики"});
    throw Object.assign(new Error(message), {status: response.status});
  }
  if (data === null) throw new Error("Сервер вернул неполный ответ. Попробуйте ещё раз.");
  return data;
}

const explain = error => error instanceof TypeError ? "Сервер не отвечает. Проверьте соединение и попробуйте ещё раз." : error.message;

function MotivationForm({placement, application, onSaved, onRefresh, draft, onDraft, onBusy, locked = false}) {
  const [local,setLocal] = useState(application?.motivation || "");
  const value = draft ?? local;
  function setValue(next) { setLocal(next); onDraft?.(next); }
  const [busy,setBusy] = useState(false);
  const [error,setError] = useState(null);
  const inflight = useRef(null);
  const id = useId();
  useEffect(() => () => inflight.current?.abort(), []);
  const valid = value.trim().length > 0 && value.trim() !== application?.motivation;
  async function submit(event) {
    event.preventDefault();
    if (!valid || inflight.current || locked || error?.reload) return;
    const controller = new AbortController();
    inflight.current = controller;
    setBusy(true); onBusy?.(true);
    setError(null);
    try {
      const {csrf_token} = await jsonRequest("/api/auth/csrf/", {signal:controller.signal});
      const saved = await jsonRequest(application ? endpoint + application.id + "/resubmit/" : endpoint, {
        method:"POST", signal:controller.signal,
        headers:{"Content-Type":"application/json","X-CSRFToken":csrf_token},
        body: JSON.stringify(application ? {motivation:value.trim(),...applicationVersion(application)} : {placement,motivation:value.trim()}),
      });
      if (!confirmedSubmission(saved, {placement,application,motivation:value.trim()})) {
        throw Object.assign(new Error("Результат отправки не подтверждён. Обновите заявки перед повторной попыткой."), {status:409});
      }
      if (!controller.signal.aborted) onSaved(saved, Boolean(application));
    } catch (e) {
      if (!controller.signal.aborted) setError({text:explain(e), reload:e.status === 409 || e.status === 404 || e instanceof TypeError || e.status == null || e.status >= 500});
    } finally {
      inflight.current = null;
      if (!controller.signal.aborted) {setBusy(false);onBusy?.(false);}
    }
  }
  return <form className="motivation" onSubmit={submit} aria-busy={busy}>
    <label htmlFor={id}>{application ? "Исправленная мотивация" : "Мотивация"}</label>
    <p id={id+"-hint"} className="subtle">{application ? "Уточните описание с учётом замечания. Номер заявки сохранится." : "Расскажите, какие задачи вам интересны и чему хотите научиться."}</p>
    <textarea id={id} aria-describedby={id+"-hint "+id+"-count"} required rows={3} maxLength={1000} value={value}
      onChange={event => setValue(event.target.value)} disabled={busy || locked}/>
    <div className="form-actions"><span className="subtle" id={id+"-count"}>{value.length} / 1000</span>
      <button className="submit" disabled={!valid || busy || locked || error?.reload}>{busy ? "Отправляем…" : application ? "Отправить повторно" : "Подать заявку"}</button></div>
    {application && draft != null && draft !== application.motivation && <p className="student-home-draft">Черновик сохранён только до ухода из кабинета.</p>}
    {error && <div role="alert" className="form-error">{error.text} {error.reload && <button type="button" onClick={onRefresh}>Обновить заявки</button>}</div>}
  </form>;
}

function Record({row, onSaved, onRefresh, draft, onDraft, onBusy, locked, history}) {
  return <article className="aw-record" data-status={row.status} aria-label={"Заявка №"+row.id}>
    <div className="aw-record-status">
      <span className="aw-number">ЗАЯВКА №{row.id}</span>
      <span className={"status-badge "+row.status}>{statuses[row.status] || row.status}</span>
    </div>
    <h2 className="aw-record-title"><a href={"#place/"+row.placement}>{row.placement_title}</a></h2>
    <p className="aw-meta">Подана <time dateTime={row.created_at}>{dateFormat.format(new Date(row.created_at))}</time></p>
    <ApplicationJourney status={row.status}/>
    <p className="aw-body-title">Ваша мотивация</p><p className="user-text">{row.motivation}</p>
    {row.status === "returned" && <><aside className="return-note"><strong>Причина возврата</strong><p className="user-text">{row.return_reason}</p></aside>
      <MotivationForm application={row} key={row.id+":"+row.motivation} onSaved={onSaved} onRefresh={onRefresh} draft={draft} onDraft={onDraft} onBusy={onBusy} locked={locked}/></>}
    <ApplicationHistory events={history ?? row.history} complete={row.history_complete}/>
  </article>;
}

function Workspace({placement, session, capabilities}) {
  const [rows,setRows] = useState(null);
  const [filter,setFilter] = useState("");
  const [query,setQuery] = useState("");
  const [sort,setSort] = useState("newest");
  const [drafts,setDrafts] = useState({});
  const [pending,setPending] = useState(null);
  const [lastSaved,setLastSaved] = useState(null);
  const [issue,setIssue] = useState("");
  const [notice,setNotice] = useState("");
  const [version,setVersion] = useState(0);
  const refresh = () => { if(pending != null) return; setNotice(""); setLastSaved(null); setIssue(""); setRows(null); setVersion(v=>v+1); };
  function selectStatus(next) { if(pending == null) {setFilter(next);setQuery("");} }
  function clearFilters() {if(pending == null){setFilter("");setQuery("");setSort("newest");}}
  useEffect(() => {
    const ctrl = new AbortController();
    jsonRequest(endpoint, {signal:ctrl.signal}).then(list => {
      if (!Array.isArray(list)) throw new Error("Не удалось прочитать список заявок.");
      if (!ctrl.signal.aborted) {
        setRows(list);
        setDrafts(previous=>Object.fromEntries(list.filter(row=>row.status === "returned" && previous[row.id]?.original === row.motivation).map(row=>[row.id,previous[row.id]])));
      }
    }).catch(error => { if (!ctrl.signal.aborted) setIssue(explain(error)); });
    return () => ctrl.abort();
  }, [version]);
  function saved(row, correction) {
    setRows(list => [row,...list.filter(item=>item.id!==row.id)].sort((a,b)=>b.created_at.localeCompare(a.created_at) || b.id-a.id));
    setDrafts(previous=>{const next={...previous};delete next[row.id];return next;});
    setLastSaved(row.id);setPending(null);
    setNotice(correction ? "Исправления отправлены куратору." : "Заявка отправлена куратору.");
  }
  if (issue) return <div className="app-panel"><p role="alert">{issue}</p><button onClick={refresh}>Повторить загрузку заявок</button></div>;
  if (!rows) return <p className="app-panel" role="status">Загружаем ваши заявки…</p>;
  if (placement != null) {
    const existing = rows.find(row=>row.placement===placement);
    return <section className="app-panel"><p className="eyebrow">ЗАЯВКА НА ПРАКТИКУ</p>
      {notice && <p className="success" role="status">{notice}</p>}
      {existing ? <><h2>Вы уже подали заявку на это место</h2><p>Заявка №{existing.id} · {statuses[existing.status] || existing.status}</p>
        <a href="#applications">Перейти в мои заявки →</a></> :
        <><h2>Откликнуться на место</h2><MotivationForm placement={placement} onSaved={saved} onRefresh={refresh}/></>}
    </section>;
  }
  const visible = selectStudentRows(rows,{status:filter,query,sort});
  return <section className="aw-workspace" aria-label="Личные заявки">
    <StudentNext rows={rows} onSelect={selectStatus} disabled={pending != null}/>
    <ApplicationOverview rows={rows} selected={filter} onSelect={next=>pending == null && setFilter(next)} title="Обзор заявок" disabled={pending != null}/>
    {rows.length>0 && <div className="student-home-filter" role="group" aria-label="Поиск и порядок личных заявок">
      <label>Поиск по заявкам<input type="search" value={query} disabled={pending != null} placeholder="Место практики или № заявки" onChange={event=>setQuery(event.target.value)}/></label>
      <label>Сортировка<select value={sort} disabled={pending != null} onChange={event=>setSort(event.target.value)}><option value="newest">Сначала новые</option><option value="oldest">Сначала ранние</option><option value="attention">Сначала требующие внимания</option></select></label>
      <button type="button" className="aw-utility" disabled={pending != null || (!filter && !query && sort === "newest")} onClick={clearFilters}>Сбросить фильтры</button>
    </div>}
    <div className="aw-list-head">
      <div><h2>{filter ? statuses[filter] : "Список заявок"}</h2>
        <p className="aw-list-count" role="status">Показано: {visible.length} из {rows.length}</p></div>
      <button type="button" className="aw-utility" disabled={pending != null} onClick={refresh}>Обновить список</button>
    </div>
    {notice && <div className="success student-home-success" role="status"><span>{notice}</span>
      {lastSaved != null && <button className="aw-utility" type="button" disabled={pending != null} onClick={()=>{setFilter("");setQuery("№"+lastSaved);}}>Показать заявку №{lastSaved}</button>}
    </div>}
    {!rows.length ? <div className="aw-empty"><h2>У вас пока нет заявок</h2><p>Выберите место практики и расскажите, почему хотите туда попасть.</p><a href="#catalog">Найти место в каталоге →</a></div>
      : !visible.length ? <div className="aw-empty"><h2>{query.trim() ? "Ничего не найдено" : "В этом статусе нет заявок"}</h2><p>Попробуйте другой запрос или посмотрите все заявки.</p><button type="button" className="aw-utility" onClick={clearFilters}>Показать все заявки</button></div>
      : visible.map(row=><Record key={row.id} row={row} onSaved={saved} onRefresh={refresh}
          draft={drafts[row.id]?.original === row.motivation ? drafts[row.id].value : undefined}
          onDraft={value=>setDrafts(current=>({...current,[row.id]:{original:row.motivation,value}}))}
          onBusy={busy=>setPending(busy ? row.id : null)} locked={pending != null && pending !== row.id}
          history={capabilities?.applicationHistory?.[row.id]}/>)}
    <StudentAccount username={session?.user?.username} capabilities={capabilities}/>
  </section>;
}

export default function StudentApplications({session,placement,capabilities}) {
  if (!session) return <p className="app-panel" role="status">Проверяем доступ к заявкам…</p>;
  if (session?.user?.role !== "student") return <section className="app-panel"><h2>{placement != null ? "Заявка на практику" : "Кабинет студента"}</h2>
    <p>{session.authenticated ? "Этот раздел доступен только студентам." : "Войдите как студент через кнопку «Вход», чтобы работать со своими заявками."}</p>
    {placement == null && <a href="#catalog">Открыть каталог →</a>}</section>;
  return <Workspace placement={placement} session={session} capabilities={capabilities}/>;
}
