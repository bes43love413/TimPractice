import React, {useEffect, useRef, useState} from "react";
import {changeNotificationReadState, listNotifications, notificationLimit, notificationScope} from "./notificationApi.js";
import "./notifications.css";

const dateFormat = new Intl.DateTimeFormat("ru-RU", {dateStyle:"medium", timeStyle:"short"});
const explain = error => error instanceof TypeError ? "Сервер не отвечает. Проверьте соединение и повторите." : error.message;

function Inbox({role, onChanged}) {
  const [unreadOnly, setUnreadOnly] = useState(false);
  const [offset, setOffset] = useState(0);
  const [version, setVersion] = useState(0);
  const [result, setResult] = useState(null);
  const [pending, setPending] = useState(null);
  const [issue, setIssue] = useState("");
  const inflight = useRef(null);
  const queryKey = JSON.stringify([unreadOnly, offset, version]);
  const data = result?.key === queryKey ? result.data : null;
  const loadError = result?.key === queryKey ? result.error : null;

  useEffect(() => {
    const controller = new AbortController();
    listNotifications({unreadOnly, offset}, controller.signal).then(payload => {
      if (controller.signal.aborted) return;
      if (offset > 0 && offset >= payload.count) {setOffset(Math.floor(Math.max(0, payload.count - 1) / notificationLimit) * notificationLimit); return;}
      setResult({key:queryKey, data:payload});
    }).catch(error => {
      if (!controller.signal.aborted) setResult({key:queryKey, error:explain(error)});
    });
    return () => controller.abort();
  }, [queryKey, unreadOnly, offset]);
  useEffect(() => () => inflight.current?.abort(), []);

  function refresh() {
    setIssue("");
    setVersion(v => v + 1);
    onChanged?.();
  }
  async function toggle(row) {
    if (inflight.current) return;
    const controller = new AbortController();
    inflight.current = controller;
    setPending(row.id);
    setIssue("");
    try {
      await changeNotificationReadState(row.id, !row.is_read, controller.signal);
      if (!controller.signal.aborted) refresh();
    } catch (error) {
      if (!controller.signal.aborted) setIssue(explain(error));
    } finally {
      if (inflight.current === controller) inflight.current = null;
      if (!controller.signal.aborted) setPending(null);
    }
  }
  function selectFilter(value) {
    setUnreadOnly(value);
    setOffset(0);
    setIssue("");
  }
  const href = role === "curator" ? "#curator/applications" : "#applications";
  return <section className="notice-inbox aw-workspace" aria-label="Внутренние уведомления">
    <div className="aw-list-head"><div><h2>Входящие</h2>
      <p className="aw-list-count" role="status">{data ? "Непрочитанных: " + data.unread_count : "Уведомления из личного кабинета"}</p></div>
      <button type="button" className="aw-utility" disabled={pending !== null} onClick={refresh}>Обновить список</button>
    </div>
    <div className="notice-controls" aria-label="Фильтр уведомлений">
      <button type="button" className="aw-utility" disabled={pending !== null} aria-pressed={!unreadOnly} onClick={()=>selectFilter(false)}>Все</button>
      <button type="button" className="aw-utility" disabled={pending !== null} aria-pressed={unreadOnly} onClick={()=>selectFilter(true)}>Непрочитанные</button>
    </div>
    {issue && <p className="form-error" role="alert">{issue}</p>}
    {loadError ? <section className="app-panel"><p role="alert">{loadError}</p><button type="button" onClick={refresh}>Повторить</button></section>
      : !data ? <p className="app-panel" role="status">Загружаем уведомления…</p>
      : !data.results.length ? <div className="aw-empty"><h2>{unreadOnly ? "Нет непрочитанных" : "Уведомлений пока нет"}</h2>
        <p>Здесь появятся сообщения о событиях по заявкам.</p><a href={href}>Перейти к заявкам →</a></div>
      : <><div role="list" className="notice-list">{data.results.map(row => <article key={row.id} role="listitem" className={"aw-record notice-record" + (row.is_read ? "" : " notice-unread")}>
        <div className="notice-heading"><time dateTime={row.created_at}>{dateFormat.format(new Date(row.created_at))}</time>
          <span>{row.is_read ? "Прочитано" : "Новое"}</span></div>
        <h3>{row.message}</h3><p className="notice-placement">{row.placement_title}</p>
        {row.reason && <p className="user-text">Причина возврата: {row.reason}</p>}
        <div className="notice-actions"><a href={href}>К заявкам →</a>
          <button type="button" className="aw-utility" disabled={pending !== null} onClick={()=>toggle(row)}>
            {pending === row.id ? "Сохраняем…" : row.is_read ? "Отметить непрочитанным" : "Отметить прочитанным"}</button></div>
      </article>)}</div>
        {data.count > notificationLimit && <nav className="notice-controls" aria-label="Страницы уведомлений">
          <button type="button" className="aw-utility" disabled={pending !== null || offset === 0} onClick={()=>setOffset(Math.max(0, offset-notificationLimit))}>Назад</button>
          <span>{offset+1}–{Math.min(data.count, offset+data.results.length)} из {data.count}</span>
          <button type="button" className="aw-utility" disabled={pending !== null || offset+notificationLimit >= data.count} onClick={()=>setOffset(offset+notificationLimit)}>Далее</button>
        </nav>}</>}
  </section>;
}

export default function NotificationsPage({session,onChanged}) {
  const scope = notificationScope(session);
  if (!session) return <p className="app-panel" role="status">Проверяем вход…</p>;
  if (!scope) return <section className="app-panel"><h2>Уведомления личного кабинета</h2><p>Войдите как студент или куратор.</p></section>;
  return <Inbox key={scope} role={session.user.role} onChanged={onChanged}/>;
}
