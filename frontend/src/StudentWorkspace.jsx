import React from "react";
import {STATUS_LABELS} from "./applicationWorkspace.js";
import {readHistory, studentNextAction} from "./studentWorkspace.js";
import "./student-workspace.css";

export function StudentNext({rows,onSelect,disabled=false}) {
  const action = studentNextAction(rows);
  return <section className="student-home-next" aria-label="Рекомендуемые действия">
    <div><p className="student-home-kicker">СЛЕДУЮЩИЙ ШАГ</p>
      <h2>{action?.title || "С чего начать"}</h2>
      <p>{action?.text || "Найдите практику в каталоге, сравните условия и подайте заявку."}</p>
      {action ? action.href ? <a href={action.href}>К отзывам →</a> : <button type="button" className="aw-utility" disabled={disabled} onClick={()=>onSelect(action.status)}>{action.action} ({action.count}) →</button>
        : <a href="#catalog">Найти практику →</a>}
    </div>
    <nav className="student-home-links" aria-label="Быстрые действия">
      <a href="#catalog"><strong>Найти место</strong><span>Каталог практики →</span></a>
      <a href="#favorites"><strong>Избранное</strong><span>Сохранённые в браузере →</span></a>
      <a href="#reviews"><strong>Анкеты практики</strong><span>Анкеты после практики →</span></a>
    </nav>
  </section>;
}

/** Show only recorded events; older applications may have an incomplete timeline. */
export function ApplicationHistory({events,complete}) {
  const history=readHistory(events);
  const format=new Intl.DateTimeFormat("ru-RU",{dateStyle:"medium",timeStyle:"short"});
  return <details className="student-home-history">
    <summary>История изменений {history ? "("+history.length+")" : "· недоступна"}</summary>
    {history === null ? <p>События истории пока недоступны.</p> : <>
      {complete === false && <p>История записывается с момента её подключения. Более ранние переходы этой заявки не восстановлены.</p>}
      {history.length ? <ol>{history.map(event=><li key={event.id}>
        <time dateTime={event.occurred_at}>{format.format(new Date(event.occurred_at))}</time>
        <strong>{event.previous_status ? STATUS_LABELS[event.previous_status]+" → " : ""}{STATUS_LABELS[event.status]}</strong>
        {(event.comment || event.reason) && <p className="user-text">{event.comment || event.reason}</p>}
        {event.previous_status==="returned" && event.new_status==="submitted" && <>
          {complete===false && event.previous_return_reason && <p className="user-text">Предыдущее замечание: {event.previous_return_reason}</p>}
          {event.previous_motivation && <p className="user-text">До исправления: {event.previous_motivation}</p>}
          {event.motivation && <p className="user-text">После исправления: {event.motivation}</p>}
        </>}
      </li>)}</ol> : <p>Пока нет записанных событий по этой заявке.</p>}
    </>}
  </details>;
}

/** Profile/notification transport is intentionally absent until the backend contract is agreed. */
export function StudentAccount({username, capabilities}) {
  return <details className="student-home-account">
    <summary>Учётная запись и возможности кабинета</summary>
    <dl><div><dt>Логин</dt><dd>{username || "Не указан"}</dd></div>
      <div><dt>Профиль</dt><dd>{typeof capabilities?.profile?.display_name === "string" && capabilities.profile.display_name.trim() ? capabilities.profile.display_name : "Редактирование пока недоступно"}</dd></div>
      <div><dt>Избранное</dt><dd>{capabilities?.favoritesSynced === true ? "Подключено к учётной записи" : "Сохраняется в браузере; синхронизации с аккаунтом нет"}</dd></div>
      <div><dt>Уведомления</dt><dd>{Number.isSafeInteger(capabilities?.notifications?.unread_count) && capabilities.notifications.unread_count >= 0
        ? `Непрочитанных: ${capabilities.notifications.unread_count}` : "Серверные уведомления пока не подключены. Проверяйте статусы заявок."}</dd></div>
    </dl>
  </details>;
}
