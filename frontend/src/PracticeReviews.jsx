import React, {useCallback, useEffect, useRef, useState} from "react";
import {blanks, numberRu, questions, reviewPayload, statuses, validId} from "./reviewFields.js";
import {paymentInsight, publicRows, questionInsight, ratingDistribution, ratingScale, rowsWithRating} from "./reviewInsights.js";
import {list, object, post} from "./reviewsApi.js";
import "./practice-reviews.css";

function useLoad(load) {
  const [version, setVersion] = useState(0);
  const [state, set] = useState({});
  const refresh = () => { set({}); setVersion(x => x + 1); };
  useEffect(() => {
    const ctrl = new AbortController();
    load(ctrl.signal).then(data => { if (!ctrl.signal.aborted) set({data}); })
      .catch(e => { if (!ctrl.signal.aborted) set({error: e.message}); });
    return () => ctrl.abort();
  }, [load, version]);
  return {...state, refresh};
}

function useAction() {
  const inflight = useRef(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  useEffect(() => () => inflight.current?.abort(), []);
  async function run(action, success) {
    if (inflight.current) return;
    const ctrl = new AbortController();
    inflight.current = ctrl;
    setBusy(true); setError("");
    try {
      const row = await action(ctrl.signal);
      if (!ctrl.signal.aborted) success(row);
    } catch (e) {
      if (!ctrl.signal.aborted) setError(e.message);
    } finally {
      if (!ctrl.signal.aborted) setBusy(false);
      inflight.current = null;
    }
  }
  return {busy, error, run};
}

function LoadState({resource}) {
  if (resource.error) return <div><p role="alert">{resource.error}</p>
    <button type="button" onClick={resource.refresh}>Повторить загрузку</button></div>;
  return <p role="status">Загружаем данные…</p>;
}

function Summary({row}) {
  return <><p className="rv-score">Оценка: {row.rating} из 5</p>
    <p className="user-text">{row.tasks}</p>
    <dl className="rv-details">
      <div><dt>Оплата в месяц</dt><dd>{row.actual_pay_rub == null ? "Не указана" : row.actual_pay_rub === 0 ? "0 ₽ · без оплаты" : numberRu(row.actual_pay_rub) + " ₽"}</dd></div>
      {questions.map(([key, title]) => <div key={key}><dt>{title}</dt><dd>{row[key] == null ? "Нет ответа" : row[key] ? "Да" : "Нет"}</dd></div>)}
    </dl></>;
}

function ReviewForm({application, row, onSaved, onBack}) {
  const [form, set] = useState(() => blanks(row));
  const [validation, setValidation] = useState("");
  const act = useAction();
  const field = key => ({value: form[key], onChange: e => {
    set({...form, [key]: e.target.value}); setValidation("");
  }});
  function submit(e) {
    e.preventDefault();
    let payload;
    try { payload = reviewPayload(form); }
    catch (err) { setValidation(err.message); return; }
    setValidation("");
    act.run(signal => row ? post("/api/reviews/" + row.id + "/resubmit/", payload, signal)
      : post("/api/reviews/", {application: application.id, ...payload}, signal), onSaved);
  }
  return <form className="rv-form" aria-label="Анкета о практике" onSubmit={submit} aria-busy={act.busy}>
    <fieldset disabled={act.busy}><legend>{row ? "Исправить отзыв" : "Новый отзыв"}</legend>
      <p className="subtle">Обязательны только оценка и описание задач. После проверки текст будет виден без имени автора. Не указывайте контакты и чужие личные данные.</p>
      <label>Общая оценка<select required {...field("rating")}><option value="">Выберите оценку</option>
        {[1,2,3,4,5].map(x => <option key={x} value={x}>{x} из 5</option>)}</select></label>
      <label>Какие задачи вы выполняли?<textarea rows={3} required maxLength={2000} {...field("tasks")}/></label>
      <label>Фактическая оплата в месяц, ₽<input type="text" inputMode="numeric" placeholder="Например, 25000" {...field("actual_pay_rub")}/></label>
      <p className="subtle">Если практика была неоплачиваемой, укажите 0. Если не хотите отвечать, оставьте поле пустым.</p>
      <div className="rv-fields">{questions.map(([key,title]) => <label key={key}>{title}
        <select {...field(key)}><option value="">Без ответа</option><option value="yes">Да</option><option value="no">Нет</option></select></label>)}</div>
      {(validation || act.error) && <p className="form-error" role="alert">{validation || act.error}</p>}
      <div className="rv-actions"><button className="submit" type="submit">{act.busy ? "Отправляем…" : row ? "Отправить повторно" : "Отправить отзыв"}</button>
        <button type="button" onClick={onBack}>Закрыть анкету</button></div>
    </fieldset></form>;
}

function StudentCard({app, row, onSaved}) {
  const [open, setOpen] = useState(false);
  return <article className="rv-card">
    <div className="rv-heading"><h3>{app.placement_title}</h3>
      <span className={"status-badge " + (row?.status || "")}>{row ? statuses[row.status] || row.status : "Отзыва пока нет"}</span></div>
    {row?.status === "returned" && <aside className="return-note"><strong>Комментарий куратора</strong><p className="user-text">{row.return_reason}</p></aside>}
    {row && !open && <details><summary>Посмотреть свой отзыв</summary><Summary row={row}/></details>}
    {!open && (!row || row.status === "returned") && <button type="button" onClick={() => setOpen(true)}>{row ? "Исправить отзыв" : "Оставить отзыв"}</button>}
    {open && <ReviewForm application={app} row={row} onSaved={() => {setOpen(false); onSaved();}} onBack={() => setOpen(false)}/>}
  </article>;
}

async function studentData(signal) {
  const [apps, reviews] = await Promise.all([list("/api/applications/", signal), list("/api/reviews/", signal)]);
  return {apps: apps.filter(row => row.status === "completed"), reviews: new Map(reviews.map(row => [row.application, row]))};
}

function StudentBoard() {
  const resource = useLoad(studentData);
  const [notice, setNotice] = useState("");
  return <section className="app-panel rv" aria-label="Мои отзывы"><p className="eyebrow">ПОСЛЕ ПРАКТИКИ</p>
    <div className="rv-heading"><h2>Мои отзывы</h2><button type="button" onClick={() => {setNotice(""); resource.refresh();}}>Обновить отзывы</button></div>
    {notice && <p className="success" role="status">{notice}</p>}
    {!resource.data ? <LoadState resource={resource}/> : !resource.data.apps.length ?
      <p>Оставить отзыв можно после того, как куратор подтвердит завершение практики.</p> :
      resource.data.apps.map(app => <StudentCard key={app.id} app={app} row={resource.data.reviews.get(app.id)}
        onSaved={() => {setNotice("Отзыв отправлен куратору на проверку."); resource.refresh();}}/>)}
  </section>;
}
export function StudentReviews({session}) {
  return session?.authenticated && session.user?.role === "student" ? <StudentBoard key={session.user.username}/> : null;
}

function ModerateCard({row, onSaved}) {
  const [returning, setReturning] = useState(false);
  const [reason, setReason] = useState("");
  const act = useAction();
  function moderate(action) {
    if (action === "return" && !reason.trim()) return;
    act.run(signal => post("/api/curator/reviews/" + row.id + "/" + action + "/",
      action === "return" ? {reason: reason.trim()} : {}, signal), () => onSaved(action));
  }
  return <article className="rv-card"><div className="rv-heading"><h3>{row.placement_title}</h3><span className="status-badge">Отзыв №{row.id}</span></div>
    <Summary row={row}/>
    {returning ? <form className="rv-form" onSubmit={e => {e.preventDefault(); moderate("return");}}>
      <label>Причина возврата<textarea rows={2} maxLength={1000} required disabled={act.busy} value={reason} onChange={e => setReason(e.target.value)}/></label>
      <div className="rv-actions"><button className="submit" disabled={!reason.trim() || act.busy}>Подтвердить возврат</button>
        <button type="button" disabled={act.busy} onClick={() => setReturning(false)}>Отмена</button></div>
    </form> : <div className="rv-actions"><button type="button" disabled={act.busy} className="submit" onClick={() => moderate("publish")}>Опубликовать отзыв</button>
      <button type="button" disabled={act.busy} onClick={() => setReturning(true)}>Вернуть на доработку</button></div>}
    {act.error && <p role="alert" className="form-error">{act.error}</p>}
  </article>;
}
const pendingReviews = signal => list("/api/curator/reviews/?status=pending", signal);
function CuratorBoard() {
  const resource = useLoad(pendingReviews);
  const [notice, setNotice] = useState("");
  return <section className="app-panel rv" aria-label="Отзывы на проверке"><p className="eyebrow">МОДЕРАЦИЯ</p>
    <div className="rv-heading"><h2>Отзывы на проверке</h2><button type="button" onClick={() => {setNotice(""); resource.refresh();}}>Обновить очередь</button></div>
    {notice && <p className="success" role="status">{notice}</p>}
    {!resource.data ? <LoadState resource={resource}/> : resource.data.length ? resource.data.map(row => <ModerateCard key={row.id} row={row} onSaved={action => {
      setNotice(action === "publish" ? "Отзыв опубликован и включён в статистику." : "Отзыв возвращён студенту с комментарием."); resource.refresh();
    }}/>) : <p>В очереди пока нет отзывов.</p>}
  </section>;
}
export function CuratorReviews({session}) {
  return session?.authenticated && session.user?.role === "curator" ? <CuratorBoard key={session.user.username}/> : null;
}

function RatingOverview({stats, rows}) {
  const pay = paymentInsight(stats.average_pay_rub, stats.pay_answer_count);
  return <div className="rv-overview">
    <div className="rv-average"><p>Средняя оценка</p>
      <strong>{stats.average_rating == null ? "Нет данных" : numberRu(stats.average_rating)}{stats.average_rating != null && <small> / 5</small>}</strong>
      <p>По опубликованным отзывам</p></div>
    <div className="rv-distribution"><h3>Как распределились оценки</h3>
      <ul>{ratingDistribution(rows).map(({rating, count, share}) => <li key={rating}
        aria-label={"Оценка " + rating + " из 5, отзывов: " + count}>
        <span aria-hidden="true">{rating} <span className="rv-star">★</span></span>
        <span className="rv-track" aria-hidden="true"><i style={{width: share + "%"}}/></span>
        <span aria-hidden="true">{count}</span></li>)}</ul></div>
    <div className="rv-pay"><p>Средняя оплата в месяц</p><strong>{pay.value}</strong><p>{pay.note}</p></div>
  </div>;
}

function QuestionsOverview({stats}) {
  return <section className="rv-answers" aria-label="Ответы на вопросы анкеты">
    <h3>Что отметили студенты</h3>
    <p className="rv-note">Процент показывает долю ответов «да» на каждый вопрос. Если студент его пропустил, его не учитываем именно здесь.</p>
    <dl>{questions.map(([key, title]) => {
      const item = questionInsight(stats[key]);
      return <div key={key} className="rv-answer"><dt>{title}</dt><dd>
        <strong>{item.value}</strong><small>{item.note}</small>
        {item.percent !== null && <span className="rv-track" aria-hidden="true"><i style={{width: item.percent + "%"}}/></span>}
      </dd></div>;
    })}</dl>
  </section>;
}

function PublicTexts({rows}) {
  const [rating, setRating] = useState("");
  const displayed = rowsWithRating(rows, rating);
  return <section className="rv-texts" aria-label="Опубликованные тексты отзывов">
    <div className="rv-heading"><h3>Что делали на практике</h3>
      <label className="rv-rating-filter">Оценка в отзыве
        <select value={rating} onChange={event => setRating(event.target.value)}><option value="">Все оценки</option>
          {ratingScale.map(n => <option key={n} value={n}>{n} из 5</option>)}</select></label></div>
    <p className="rv-note" aria-live="polite">{rating ? "Отзывов с выбранной оценкой: " + displayed.length + ". Сводка выше учитывает все опубликованные отзывы." : "Тексты опубликованы без имён студентов."}</p>
    {displayed.length ? displayed.map((row, i) => <article key={i} className="rv-public-row">
      <p className="rv-score"><span aria-hidden="true">★ </span>Оценка: {row.rating} из 5</p>
      <p className="user-text">{row.tasks}</p></article>) :
      <p className="rv-no-match">Нет отзывов с такой оценкой. <button type="button" onClick={() => setRating("")}>Показать все отзывы</button></p>}
  </section>;
}

function PublicFeedback({base, scopeTitle}) {
  const load = useCallback(async signal => {
    const [stats, raw] = await Promise.all([object(base + "stats/", signal), list(base + "reviews/", signal)]);
    return {stats, reviews: publicRows(raw)};
  }, [base]);
  const resource = useLoad(load);
  if (!resource.data) return <LoadState resource={resource}/>;
  const {stats, reviews} = resource.data;
  if (!stats.review_count && !reviews.length) return <div className="rv-empty" role="status"><h3>Здесь пока нет опубликованных отзывов</h3>
    <p>Когда куратор проверит первый отзыв, здесь появятся опыт студентов и статистика. Отсутствие оценок не означает низкий балл.</p></div>;
  return <>
    <p className="rv-count">{scopeTitle} · Опубликовано отзывов: <b>{stats.review_count}</b></p>
    <RatingOverview stats={stats} rows={reviews}/>
    <QuestionsOverview stats={stats}/>
    <PublicTexts rows={reviews}/>
  </>;
}
function PublicBoard({organizationId, placementId}) {
  const [scope,setScope] = useState(validId(placementId) ? "placement" : "organization");
  const isPlace = scope === "placement";
  const base = isPlace ? "/api/placements/" + placementId + "/" : "/api/organizations/" + organizationId + "/";
  return <section className="app-panel rv" aria-label="Опыт студентов"><p className="eyebrow">ПО ОТЗЫВАМ СТУДЕНТОВ</p>
    <h2>Опыт студентов</h2><p className="subtle">Показатели рассчитаны по опубликованным анкетам. Пропущенные ответы не входят в расчёт.</p>
    {validId(placementId) && validId(organizationId) && <div className="rv-scope" role="group" aria-label="Область сравнения">
      <button type="button" aria-pressed={isPlace} onClick={() => setScope("placement")}>Это место практики</button>
      <button type="button" aria-pressed={!isPlace} onClick={() => setScope("organization")}>Вся организация</button></div>}
    <PublicFeedback key={base} base={base} scopeTitle={isPlace ? "Место практики" : "Организация"}/>
  </section>;
}
export function OrganizationFeedback({organizationId, placementId}) {
  return validId(organizationId) || validId(placementId) ?
    <PublicBoard key={String(organizationId) + ":" + String(placementId)} organizationId={organizationId} placementId={placementId}/> : null;
}
