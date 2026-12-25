import React, {useCallback, useEffect, useId, useRef, useState} from "react";
import {blanks, numberRu, questions, ratingChoices, ratingDescription, reviewPayload, reviewStatusHelp, statuses, validId} from "./reviewFields.js";
import {arrangePublicRows, checkedStats, paymentInsight, publicRows, questionInsight, ratingDistribution, ratingScale} from "./reviewInsights.js";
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
  return <div className="rv-loading" role="status"><span aria-hidden="true"/>Загружаем данные…</div>;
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
  const ratingHelp = useId(), taskHelp = useId(), payHelp = useId();
  const errorArea = useRef(null);
  useEffect(() => { if (validation || act.error) errorArea.current?.focus(); }, [validation, act.error]);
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
      <div className="rv-rating-entry"><label>Общая оценка<select required autoFocus aria-describedby={ratingHelp} {...field("rating")}><option value="">Выберите оценку</option>
        {ratingChoices.map(([n, title]) => <option key={n} value={n}>{n} из 5 — {title}</option>)}</select></label>
        <div className="rv-rating-scale" aria-hidden="true">{ratingChoices.map(([n]) => <span className={Number(form.rating) >= n ? "chosen" : ""} key={n}>{n}</span>)}</div>
        <p className="rv-note" id={ratingHelp} aria-live="polite">{ratingDescription(form.rating)}</p></div>
      <label>Какие задачи вы выполняли?<textarea rows={4} required maxLength={2000} aria-describedby={taskHelp} {...field("tasks")}/></label>
      <div className="rv-task-hint" id={taskHelp}><span>Расскажите о конкретной работе, инструментах и навыках.</span><span>{form.tasks.length} / 2000</span></div>
      <label>Фактическая оплата в месяц, ₽<input type="text" inputMode="numeric" placeholder="Например, 25000" aria-describedby={payHelp} {...field("actual_pay_rub")}/></label>
      <p className="subtle" id={payHelp}>Если практика была неоплачиваемой, укажите 0. Если не хотите отвечать, оставьте поле пустым.</p>
      <div className="rv-fields">{questions.map(([key,title]) => <label key={key}>{title}
        <select {...field(key)}><option value="">Без ответа</option><option value="yes">Да</option><option value="no">Нет</option></select></label>)}</div>
      {(validation || act.error) && <p className="form-error" role="alert" ref={errorArea} tabIndex={-1}>{validation || act.error}</p>}
      <div className="rv-actions"><button className="submit" type="submit">{act.busy ? "Отправляем…" : row ? "Отправить повторно" : "Отправить отзыв"}</button>
        <button type="button" onClick={onBack}>Закрыть анкету</button></div>
    </fieldset></form>;
}

function StudentCard({app, row, onSaved}) {
  const [open, setOpen] = useState(false);
  const openButton = useRef(null), previousOpen = useRef(false);
  useEffect(() => {
    if (previousOpen.current && !open) openButton.current?.focus();
    previousOpen.current = open;
  }, [open]);
  return <article className="rv-card">
    <div className="rv-heading"><h3>{app.placement_title}</h3>
      <span className={"status-badge " + (row?.status || "")}>{row ? statuses[row.status] || row.status : "Отзыва пока нет"}</span></div>
    {row && reviewStatusHelp[row.status] && <p className="rv-status-help">{reviewStatusHelp[row.status]}</p>}
    {row?.status === "returned" && <aside className="return-note"><strong>Комментарий куратора</strong><p className="user-text">{row.return_reason}</p></aside>}
    {row && !open && <details><summary>Посмотреть свой отзыв</summary><Summary row={row}/></details>}
    {!open && (!row || row.status === "returned") && <button type="button" ref={openButton} onClick={() => setOpen(true)}>{row ? "Исправить отзыв" : "Оставить отзыв"}</button>}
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
  const reasonHelp = useId();
  const returnButton = useRef(null), previousReturning = useRef(false);
  useEffect(() => {
    if (previousReturning.current && !returning) returnButton.current?.focus();
    previousReturning.current = returning;
  }, [returning]);
  const act = useAction();
  const correction = row.status === "published" ? "recall" : "return";
  function moderate(action) {
    const isCorrection = action !== "publish";
    const note = isCorrection ? reason.trim() : "";
    if (isCorrection && !note) return;
    act.run(async signal => {
      const updated = await post("/api/curator/reviews/" + row.id + "/" + action + "/",
        isCorrection ? {reason:note} : {}, signal);
      if (updated?.id!==row.id || updated.application!==row.application ||
          updated.status!==(isCorrection?"returned":"published") || updated.return_reason!==note)
        throw Error("Сервер не подтвердил решение. Обновите очередь.");
      return updated;
    }, () => onSaved(action));
  }
  return <article className="rv-card"><div className="rv-heading"><h3>{row.placement_title}</h3><span className={"status-badge "+row.status}>{statuses[row.status]} · Отзыв №{row.id}</span></div>
    <Summary row={row}/>
    {row.status === "returned" ? <aside className="return-note"><strong>Комментарий куратора</strong><p className="user-text">{row.return_reason}</p><p>Ожидается новая анкета от студента.</p></aside> :
    <><p className="rv-status-help">{row.status === "published"
      ? "Если обнаружены неточности или личные данные, снимите отзыв с публикации и объясните, что исправить. До повторной проверки отзыв не будет входить в сводку."
      : "Проверьте описание: после публикации в каталоге будут доступны только текст и оценка. Контакты и личные данные в тексте нужно убрать до публикации."}</p>
    {returning ? <form className="rv-form" aria-label={correction==="recall"?"Снятие отзыва с публикации":"Возврат отзыва"} onSubmit={e => {e.preventDefault(); moderate(correction);}}>
      <label>Причина возврата<textarea rows={3} maxLength={1000} required autoFocus aria-describedby={reasonHelp} disabled={act.busy} value={reason} onChange={e => setReason(e.target.value)}/></label>
      <div id={reasonHelp} className="rv-task-hint"><span>Что именно студенту следует изменить?</span><span>{reason.length} / 1000</span></div>
      <div className="rv-actions"><button className="submit" disabled={!reason.trim() || act.busy}>{correction==="recall"?"Подтвердить снятие":"Подтвердить возврат"}</button>
        <button type="button" disabled={act.busy} onClick={() => setReturning(false)}>Отмена</button></div>
    </form> : <div className="rv-actions">{row.status==="pending" && <button type="button" disabled={act.busy} className="submit" onClick={() => moderate("publish")}>Опубликовать отзыв</button>}
      <button ref={returnButton} type="button" disabled={act.busy} onClick={() => setReturning(true)}>{correction==="recall"?"Снять с публикации и вернуть":"Вернуть на доработку"}</button></div>}</>}
    {act.error && <p role="alert" className="form-error">{act.error}</p>}
  </article>;
}

function ModerationRows({stage,onSaved,version}) {
  const load=useCallback(signal=>list("/api/curator/reviews/?status="+stage,signal),[stage,version]);
  const resource=useLoad(load);
  if (!resource.data) return <LoadState resource={resource}/>;
  if (!resource.data.length) return <p>{stage==="pending"?"В очереди пока нет отзывов.":stage==="published"?"Пока нет опубликованных отзывов.":"Нет отзывов, возвращённых на доработку."}</p>;
  return resource.data.map(row=><ModerateCard key={row.id} row={row} onSaved={onSaved}/>);
}

function CuratorBoard() {
  const [stage,setStage]=useState("pending"), [notice,setNotice]=useState(""), [version,setVersion]=useState(0);
  function refresh(){setNotice("");setVersion(v=>v+1);}
  function saved(action){
    setNotice(action==="publish"?"Отзыв опубликован и включён в статистику.":action==="recall"
      ?"Отзыв снят с публикации и возвращён студенту.":"Отзыв возвращён студенту с комментарием.");
    setVersion(v=>v+1);
  }
  return <section className="app-panel rv" aria-label="Отзывы на проверке"><p className="eyebrow">МОДЕРАЦИЯ</p>
    <div className="rv-heading"><h2>Отзывы на проверке</h2><button type="button" onClick={refresh}>Обновить очередь</button></div>
    <label>Статус отзыва<select value={stage} onChange={e=>{setStage(e.target.value);setNotice("");}}>
      <option value="pending">На проверке</option><option value="published">Опубликованные</option><option value="returned">На доработке</option>
    </select></label>
    {notice && <p className="success" role="status">{notice}</p>}
    <ModerationRows key={stage+":"+version} stage={stage} version={version} onSaved={saved}/>
  </section>;
}
export function CuratorReviews({session}) {
  return session?.authenticated && session.user?.role === "curator" ? <CuratorBoard key={session.user.username}/> : null;
}

function RatingOverview({stats, rows}) {
  const pay = stats && paymentInsight(stats.average_pay_rub, stats.pay_answer_count);
  return <div className="rv-overview">
    <div className="rv-average"><p>Средняя оценка</p>
      <strong>{!stats || stats.average_rating == null ? "Нет данных" : numberRu(stats.average_rating)}{stats?.average_rating != null && <small> / 5</small>}</strong>
      <p>По опубликованным отзывам</p></div>
    <div className="rv-distribution"><h3>Как распределились оценки</h3>
      {rows ? rows.length ? <ul>{ratingDistribution(rows).map(({rating, count, share}) => <li key={rating}
        aria-label={"Оценка " + rating + " из 5, отзывов: " + count}>
        <span aria-hidden="true">{rating} <span className="rv-star">★</span></span>
        <span className="rv-track" aria-hidden="true"><i style={{width: share + "%"}}/></span>
        <span aria-hidden="true">{count}</span></li>)}</ul> : <p className="rv-note">Нет оценок</p> : <p className="rv-note">Список оценок не загрузился</p>}</div>
    <div className="rv-pay"><p>Средняя оплата в месяц</p><strong>{pay?.value || "Нет данных"}</strong><p>{pay?.note || "Суммы не загрузились."}</p></div>
  </div>;
}

function QuestionsOverview({stats}) {
  return <section className="rv-answers" aria-label="Ответы на вопросы анкеты">
    <h3>Что отметили студенты</h3>
    <p className="rv-note">Процент показывает долю ответов «да» на каждый вопрос. Если студент его пропустил, его не учитываем именно здесь.</p>
    <dl>{questions.map(([key, title]) => {
      const item = questionInsight(stats[key], stats.review_count);
      return <div key={key} className="rv-answer"><dt>{title}</dt><dd>
        <strong>{item.value}</strong><small>{item.note}</small>
        {item.percent !== null && <span className="rv-track" aria-hidden="true"><i style={{width: item.percent + "%"}}/></span>}
      </dd></div>;
    })}</dl>
  </section>;
}

function PublicTexts({rows}) {
  const [rating, setRating] = useState("");
  const [sort, setSort] = useState("default");
  const displayed = arrangePublicRows(rows, rating, sort);
  return <section className="rv-texts" aria-label="Опубликованные тексты отзывов">
    <div className="rv-heading"><h3>Что делали на практике</h3>
      <div className="rv-text-controls"><label className="rv-rating-filter">Оценка в отзыве
        <select value={rating} onChange={event => setRating(event.target.value)}><option value="">Все оценки</option>
          {ratingScale.map(n => <option key={n} value={n}>{n} из 5</option>)}</select></label>
      <label className="rv-rating-filter">Порядок отзывов
        <select value={sort} onChange={event => setSort(event.target.value)}>
          <option value="default">Как в каталоге</option><option value="highest">С высокой оценки</option><option value="lowest">С низкой оценки</option></select></label></div></div>
    <p className="rv-note" aria-live="polite">{rating ? "Отзывов с выбранной оценкой: " + displayed.length + ". Сводка выше учитывает все опубликованные отзывы." : "Тексты опубликованы без имён студентов."}</p>
    {displayed.length ? displayed.map((row, i) => <article key={i} className="rv-public-row">
      <p className="rv-score"><span aria-hidden="true">★ </span>Оценка: {row.rating} из 5</p>
      <p className="user-text">{row.tasks}</p></article>) :
      <p className="rv-no-match">Нет отзывов с такой оценкой. <button type="button" onClick={() => setRating("")}>Показать все отзывы</button></p>}
  </section>;
}

function PublicFeedback({base, scopeTitle}) {
  const load = useCallback(async signal => {
    const [stats, raw] = await Promise.allSettled([object(base + "stats/", signal).then(checkedStats), list(base + "reviews/", signal).then(publicRows)]);
    if (stats.status === "rejected" && raw.status === "rejected") throw stats.reason;
    return {stats: stats.status === "fulfilled" ? stats.value : null, reviews: raw.status === "fulfilled" ? raw.value : null};
  }, [base]);
  const resource = useLoad(load);
  if (!resource.data) return <LoadState resource={resource}/>;
  const {stats, reviews} = resource.data;
  if (stats?.review_count === 0 && reviews?.length === 0) return <div className="rv-empty" role="status"><h3>Здесь пока нет опубликованных отзывов</h3>
    <p>Когда куратор проверит первый отзыв, здесь появятся опыт студентов и статистика. Отсутствие оценок не означает низкий балл.</p></div>;
  return <>
    <p className="rv-count">{scopeTitle} · Опубликовано отзывов: <b>{stats?.review_count ?? reviews?.length ?? "Нет данных"}</b></p>
    {(!stats || !reviews || stats.review_count !== reviews.length) && <div className="rv-partial" role="status"><p>{!stats ? "Сводка по ответам недоступна. Ниже показаны загруженные тексты." : !reviews ? "Не загрузились отдельные отзывы. Сводка сохраняется." : "Сводка и список получены в разное время. Обновите, чтобы сверить количество отзывов."}</p>
      <button type="button" onClick={resource.refresh}>Повторить загрузку</button></div>}
    <RatingOverview stats={stats} rows={reviews}/>
    {stats && <QuestionsOverview stats={stats}/>}
    {reviews && <PublicTexts rows={reviews}/> }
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
