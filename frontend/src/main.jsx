import React, {Activity, useEffect, useState} from "react";
import {createRoot} from "react-dom/client";
import AuthPanel from "./AuthPanel.jsx";
import StudentApplications from "./StudentApplications.jsx";
import CuratorApplications from "./CuratorApplications.jsx";
import {StudentReviews, CuratorReviews, OrganizationFeedback} from "./PracticeReviews.jsx";
import PlacementComparison from "./PlacementComparison.jsx";
import PlacementMatch from "./PlacementMatch.jsx";
import "./style.css";

const formats = [["","Все форматы"],["onsite","На площадке"],["hybrid","Гибридный"],["remote","Удалённый"]];
const pay = value => value === null ? "Оплата не указана" : value === 0 ? "Без оплаты" : new Intl.NumberFormat("ru-RU").format(value) + " ₽ / мес.";
const comparisonRoute = /^(compare(?:\/(\d+))?)(?:\/place\/(\d+))?$/;
function getRoute() {
  if (window.location.hash === "#applications") return "applications";
  if (window.location.hash === "#curator/applications") return "curator";
  if (window.location.hash === "#reviews") return "reviews";
  if (window.location.hash === "#curator/reviews") return "moderation";
  if (window.location.hash === "#match") return "match";
  const hash = window.location.hash.slice(1);
  if (comparisonRoute.test(hash)) return hash;
  const detail = window.location.hash.match(/^#(match\/)?place\/(\d+)$/);
  return detail ? (detail[1] ? "match/place/" + detail[2] : detail[2]) : null;
}
function App() {
  const [route, setRoute] = useState(getRoute);
  const myApplications = route === "applications";
  const curatorQueue = route === "curator";
  const studentReviews = route === "reviews";
  const curatorReviews = route === "moderation";
  const isWorkspace = myApplications || curatorQueue || studentReviews || curatorReviews;
  const [, compareOrigin, initialId, comparePlace] = route?.match(comparisonRoute) ?? [];
  const comparison = Boolean(compareOrigin && !comparePlace);
  const matching = route === "match";
  const specialPublic = comparison || matching;
  const fromMatch = route?.startsWith("match/place/");
  const place = isWorkspace || specialPublic ? null : fromMatch ? route.slice("match/place/".length) : (comparePlace ?? route);
  const [session, setSession] = useState(null);
  const student = session?.user?.role === "student";
  const curator = session?.user?.role === "curator";
  const [format, setFormat] = useState("");
  const [query, setQuery] = useState("");
  const [tick, reload] = useState(0);
  const [result, setResult] = useState({loading:true});
  useEffect(() => {
    const onHash = () => { setRoute(getRoute()); window.scrollTo(0,0); };
    window.addEventListener("hashchange",onHash);
    return () => window.removeEventListener("hashchange",onHash);
  }, []);
  const url = place ? "/api/placements/" + place + "/" : "/api/placements/" + (format ? "?work_format=" + encodeURIComponent(format) : "");
  useEffect(() => {
    if (isWorkspace || specialPublic) return;
    const controller = new AbortController();
    setResult({loading:true});
    fetch(url,{signal:controller.signal}).then(response => {
      if (!response.ok) throw new Error(response.status === 404 ? "Такое место не найдено." : "Каталог недоступен.");
      return response.json();
    }).then(data => setResult({data,url})).catch(error => {
      if (error.name !== "AbortError") setResult({error: error instanceof TypeError ? "Сервер не отвечает." : error.message, url});
    });
    return () => controller.abort();
  }, [url,tick,isWorkspace,specialPublic]);
  const data = result.url===url ? result.data : null;
  let content = <p role="status">Загружаем данные…</p>;
  if (result.url===url && result.error) content = <div role="alert"><p>{result.error}</p><button onClick={()=>reload(v=>v+1)}>Повторить</button></div>;
  if (place && data) content = <><article className="detail"><span className="tag">{data.reference?.label ?? "Учебное место"}</span>
    <h1>{data.title}</h1><p className="org">{data.organization.name}</p><p>{data.organization.description}</p>
    {data.reference && <section aria-label="Сведения о практике">
      <p>{data.reference.summary}</p><p><strong>Справочная карточка. Открытый набор не подтверждён.</strong></p>
      <ul>{data.reference.sources.map(s=><li key={s.url}><a href={s.url} target="_blank" rel="noopener noreferrer">{s.label}</a>{' · ' + (s.date ? s.date.split('-').reverse().join('.') : 'дата не указана')}</li>)}</ul>
    </section>}
    <dl>{[["Регион практики", data.organization.district],["Направление",data.direction],["Минимальный курс",data.min_course ?? "Не указан"],["Формат",data.format_label || "Не указан"],
      [data.reference ? "Темы практики" : "Навыки",data.skills || "Не указаны"],["Предлагаемая оплата",pay(data.stipend_rub)]].map(([label,value])=><div key={label}><dt>{label}</dt><dd>{value}</dd></div>)}</dl>{!comparePlace && <p><a href={"#compare/"+data.id}>Добавить это место к сравнению →</a></p>}</article>
    {!data.reference && <StudentApplications key={JSON.stringify([session?.user?.username,place])} session={session} placement={data.id}/>}
    <OrganizationFeedback organizationId={data.organization.id} placementId={data.id}/>
    </>;
  if (!place && Array.isArray(data)) {
    const terms = query.toLocaleLowerCase("ru").split(/[\s,]+/u).filter(Boolean);
    const found = terms.length ? data.filter(p => {
      const fields = [p.title, p.organization.name, p.direction, p.skills, p.organization.district]
        .map(value => value.toLocaleLowerCase("ru"));
      return terms.every(term => fields.some(value => value.includes(term)));
    }) : data;
    content=<><p className="counter" role="status">Найдено мест: {found.length}</p><div className="grid">
      {found.map(p=><article className="card" key={p.id}><span className="tag">{p.reference?.label ?? "Учебное место"}{p.format_label && " · " + p.format_label}</span><p className="dir">{p.direction}</p>
      <h2><a href={"#place/"+p.id}>{p.title}</a></h2><p>{p.organization.name}</p><p className="district">{p.organization.district}</p>
      <footer><span>{p.min_course == null ? "Курс не указан" : "от " + p.min_course + " курса"}</span><strong>{pay(p.stipend_rub)}</strong></footer></article>)}</div>
      {!found.length && <div className="empty"><h2>Подходящих мест пока нет</h2><p>Попробуйте другой запрос или формат.</p>
      <button onClick={()=>{setFormat("");setQuery("")}}>Сбросить фильтры</button></div>}</>;
  }
  if (myApplications) content = <StudentApplications key={JSON.stringify([session?.user?.username,route])} session={session}/>;
  if (curatorQueue) content = <CuratorApplications key={session?.user?.username} session={session}/>;
  if (studentReviews) content = student ? <StudentReviews session={session}/> : <p role="status">Войдите как студент, чтобы увидеть свои отзывы.</p>;
  if (curatorReviews) content = curator ? <CuratorReviews session={session}/> : <p role="status">Войдите как куратор для проверки отзывов.</p>;
  return <><header><div className="bar"><a className="brand" href="#catalog"><b>Т</b> TimPractice</a><AuthPanel session={session} setSession={setSession}/></div></header>
    {<nav aria-label="Разделы TimPractice" className="student-nav"><div>
      <a href="#catalog" aria-current={!isWorkspace && !specialPublic && !fromMatch && !comparePlace ? "page" : undefined}>Каталог практики</a>
      <a href="#match" aria-current={matching || fromMatch ? "page" : undefined}>Умный подбор</a>
      <a href={compareOrigin ? "#" + compareOrigin : "#compare"} aria-current={compareOrigin ? "page" : undefined}>Сравнение</a>
      {student && <><a href="#applications" aria-current={myApplications ? "page" : undefined}>Мои заявки</a><a href="#reviews" aria-current={studentReviews ? "page" : undefined}>Мои отзывы</a></>}
      {curator && <><a href="#curator/applications" aria-current={curatorQueue ? "page" : undefined}>Очередь заявок</a><a href="#curator/reviews" aria-current={curatorReviews ? "page" : undefined}>Модерация отзывов</a></>}
    </div></nav>}
    <main>{specialPublic ? null : studentReviews ? <section className="hero"><p className="eyebrow">04 / ЛИЧНЫЙ КАБИНЕТ</p><h1>Отзывы о практике</h1><p>Расскажите о выполненных задачах и условиях после подтверждения практики.</p></section> : curatorReviews ? <section className="hero"><p className="eyebrow">05 / КАБИНЕТ КУРАТОРА</p><h1>Модерация отзывов</h1><p>Проверьте анкеты перед публикацией в каталоге.</p></section> : curatorQueue ? <section className="hero"><p className="eyebrow">03 / КАБИНЕТ КУРАТОРА</p><h1>Очередь заявок</h1>
      <p>Рассмотрите мотивацию студента, согласуйте место или объясните, что нужно исправить.</p></section> : myApplications ? <section className="hero"><p className="eyebrow">02 / ЛИЧНЫЙ КАБИНЕТ</p><h1>Мои заявки</h1>
      <p>Проверяйте решения куратора и дополняйте заявки, которые он вернул на доработку.</p></section> : place ? <a className="back" href={compareOrigin ? "#" + compareOrigin : fromMatch ? "#match" : "#catalog"}>{compareOrigin ? "← К сравнению" : fromMatch ? "← К подбору" : "← Все места практики"}</a> : <><section className="hero"><p className="eyebrow">01 / КАТАЛОГ</p><h1>Где пройти практику?</h1>
      <p>Сравните учебные места и примеры практики из публикаций университета и предприятий. В справочных карточках есть ссылки на источники.</p><p><a href="#match">Подобрать практику под свои навыки</a> · <a href="#compare">Сравнить места</a></p></section>
      <section className="controls" aria-label="Поиск и фильтры"><label>Поиск по каталогу<input type="search" value={query} onChange={e=>setQuery(e.target.value)} placeholder="Название, район или навык"/></label>
      <label>Формат практики<select value={format} onChange={e=>setFormat(e.target.value)}>{formats.map(([k,v])=><option key={k} value={k}>{v}</option>)}</select></label></section></>}
    <Activity key={session?.user?.username} mode={matching ? "visible" : "hidden"}>
      <PlacementMatch/>
    </Activity>
    {compareOrigin && <div hidden={!comparison}>
      <PlacementComparison key={JSON.stringify([session?.user?.username, compareOrigin])} initialId={initialId}/>
    </div>}
    {!matching && !comparison && content}</main><div className="note">Учебный прототип. Заявки на демонстрационные места остаются внутри TimPractice. Справочные карточки не являются вакансиями.</div></>;
}
createRoot(document.getElementById("root")).render(<App/>);
