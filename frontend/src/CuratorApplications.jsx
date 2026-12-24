import React, {useEffect, useRef, useState} from "react";
import {apiErrorMessage} from "./apiErrors.js";

const queue = "/api/curator/applications/";
const stages = [
  ["submitted", "На рассмотрении"], ["returned", "На доработке"],
  ["approved", "Согласована"], ["completed", "Практика подтверждена"],
];
const labels = Object.fromEntries(stages);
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
  return <article className="app-panel" aria-label={"Заявка №"+row.id}>
    <div className="app-top"><p className="eyebrow">ЗАЯВКА №{row.id}</p>
      <span className={"status-badge "+row.status}>{labels[row.status] || row.status}</span></div>
    <h2><a href={"#place/"+row.placement}>{row.placement_title}</a></h2>
    <p className="subtle">Студент: <strong>{row.student_username}</strong> · Подана <time dateTime={row.created_at}>{shortDate.format(new Date(row.created_at))}</time></p>
    <p className="field-name">Мотивация студента</p><p className="user-text">{row.motivation}</p>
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

function Queue({filter}) {
  const [result, setResult] = useState({});
  const [notice, setNotice] = useState("");
  const [version, setVersion] = useState(0);
  const refresh = () => {setResult({});setNotice("");setVersion(v=>v+1);};
  useEffect(() => {
    const ctrl = new AbortController();
    request(queue + (filter ? "?status=" + encodeURIComponent(filter) : ""), {signal:ctrl.signal}).then(rows => {
      if (!Array.isArray(rows)) throw new Error("Не удалось прочитать очередь заявок.");
      if (!ctrl.signal.aborted) setResult({rows});
    }).catch(error=>{if (!ctrl.signal.aborted) setResult({issue:describe(error)});});
    return () => ctrl.abort();
  }, [filter, version]);
  function saved(updated, message) {
    // POST does not return the username; preserve it from the authenticated queue response.
    setResult(current=>({rows:current.rows.map(row=>row.id === updated.id ? {...row,...updated} : row)
      .filter(row=>!filter || row.status===filter)}));
    setNotice("Заявка №"+updated.id+". "+message);
  }
  if (result.issue) return <div className="app-panel"><p role="alert">{result.issue}</p><button onClick={refresh}>Повторить загрузку очереди</button></div>;
  if (!result.rows) return <p className="app-panel" role="status">Загружаем очередь заявок…</p>;
  return <><div className="app-toolbar"><p className="eyebrow">ЗАЯВОК В СПИСКЕ: {result.rows.length}</p><button onClick={refresh}>Обновить список</button></div>
    {notice && <p className="success" role="status">{notice}</p>}
    {result.rows.length ? result.rows.map(row=><Case key={row.id} row={row} onSaved={saved} onRefresh={refresh}/>) :
      <div className="app-panel"><h2>{filter ? "Заявок с таким статусом пока нет" : "Очередь пока пуста"}</h2>
        <p>{filter ? "Можно выбрать другой статус или посмотреть все заявки." : "Здесь появятся заявки, которые студенты отправят из каталога."}</p></div>}
  </>;
}

export default function CuratorApplications({session}) {
  const [filter, setFilter] = useState("submitted");
  if (!session) return <p className="app-panel" role="status">Проверяем доступ к очереди…</p>;
  if (!session.authenticated || session.user?.role!=="curator") return <section className="app-panel"><h2>Очередь доступна только куратору</h2>
    <p>{session.authenticated ? "Для вашей роли очередь заявок недоступна." : "Войдите как куратор через кнопку «Вход»."}</p><a href="#catalog">Вернуться в каталог →</a></section>;
  return <section aria-label="Заявки студентов"><div className="controls curator-filter"><label>Статус заявки
    <select value={filter} onChange={event=>setFilter(event.target.value)}><option value="">Все статусы</option>
      {stages.map(([value,label])=><option key={value} value={value}>{label}</option>)}</select></label></div>
    <Queue key={filter} filter={filter}/></section>;
}
