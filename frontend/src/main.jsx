import React, {Activity, useEffect, useRef, useState} from "react";
import {createRoot} from "react-dom/client";
import AuthPanel from "./AuthPanel.jsx";
import StudentApplications from "./StudentApplications.jsx";
import CuratorApplications from "./CuratorApplications.jsx";
import {StudentReviews, CuratorReviews, OrganizationFeedback} from "./PracticeReviews.jsx";
import PlacementComparison from "./PlacementComparison.jsx";
import PlacementMatch from "./PlacementMatch.jsx";
import {CatalogFilters, CatalogHero, CatalogResults, FavoritesPage, GuestApplication, PlacementDetail} from "./Catalog.jsx";
import {emptyFilters, listUrl} from "./catalogState.js";
import useFavorites from "./useFavorites.js";
import "./style.css";
import "./catalog.css";

const comparisonRoute = /^(compare(?:\/(\d+(?:,\d+){0,2}))?)(?:\/place\/(\d+))?$/;
const detailRoute = /^(?:(match|favorites)\/)?place\/(\d+)$/;
const workspace = new Set(["applications", "curator/applications", "reviews", "curator/reviews"]);
function getRoute() {
  const hash = window.location.hash.slice(1);
  return workspace.has(hash) || ["match","favorites"].includes(hash) || comparisonRoute.test(hash) || detailRoute.test(hash) ? hash : "catalog";
}
const areas = {
  applications:["02 / ЛИЧНЫЙ КАБИНЕТ","Мои заявки","Проверяйте решения куратора и дополняйте заявки, которые он вернул на доработку."],
  "curator/applications":["03 / КАБИНЕТ КУРАТОРА","Очередь заявок","Рассмотрите мотивацию студента, согласуйте место или объясните, что нужно исправить."],
  reviews:["04 / ЛИЧНЫЙ КАБИНЕТ","Отзывы о практике","Расскажите о выполненных задачах и условиях после подтверждения практики."],
  "curator/reviews":["05 / КАБИНЕТ КУРАТОРА","Модерация отзывов","Проверьте анкеты перед публикацией в каталоге."],
};
function usePublicData(url) {
  const [tick,retry] = useState(0);
  const [result,setResult] = useState({});
  useEffect(() => {
    if (!url) return;
    const controller = new AbortController();
    let active = true;
    setResult({});
    fetch(url,{signal:controller.signal}).then(response => {
      if (!response.ok) throw new Error(response.status === 404 ? "Такое место не найдено." : "Каталог недоступен.");
      return response.json();
    }).then(data => {if (active) setResult({url,data});}).catch(error => {
      if (active && error.name !== "AbortError") setResult({url,error:error instanceof TypeError ? "Сервер не отвечает." : error.message});
    });
    return () => {active=false;controller.abort();};
  }, [url,tick]);
  return {...(result.url===url?result:{}), retry:()=>retry(v=>v+1)};
}

function App() {
  const [route,setRoute]=useState(getRoute);
  const [session,setSession]=useState(null);
  const [filters,setFilters]=useState({...emptyFilters});
  const [authOpen,setAuthOpen]=useState(false);
  const returnToApplication=useRef(false);
  const favorites=useFavorites();
  const [,compareOrigin,initialId,comparePlace]=route.match(comparisonRoute) ?? [];
  const [,detailOrigin,ordinaryPlace]=route.match(detailRoute) ?? [];
  const place=comparePlace ?? ordinaryPlace;
  const matching=route==="match", comparison=Boolean(compareOrigin && !comparePlace), isSaved=route==="favorites";
  const isWorkspace=workspace.has(route), area=areas[route];
  const student=session?.user?.role==="student", curator=session?.user?.role==="curator";
  const url=place ? "/api/placements/"+place+"/" : route==="catalog" ? listUrl(filters) : isSaved ? listUrl({}) : null;
  const {data,error,retry}=usePublicData(url);

  useEffect(()=>{
    function changed() { setRoute(getRoute()); setAuthOpen(false); returnToApplication.current=false; window.scrollTo(0,0); requestAnimationFrame(()=>document.getElementById("main-content")?.focus({preventScroll:true})); }
    window.addEventListener("hashchange",changed);
    return ()=>window.removeEventListener("hashchange",changed);
  }, []);
  useEffect(()=>{
    const name=place ? data?.title : area?.[1] || (isSaved ? "Избранное" : matching ? "Умный подбор" : comparison ? "Сравнение мест" : "Каталог практики");
    if (name) document.title = name + " · TimPractice";
  },[route,data,area,place,isSaved,matching,comparison]);
  function openLogin(forApplication=false) {returnToApplication.current=forApplication;setAuthOpen(true);}
  function afterLogin() {
    if (returnToApplication.current) requestAnimationFrame(()=>document.getElementById("placement-application")?.focus());
    returnToApplication.current=false;
  }
  const link=(href,current,text)=><a href={href} aria-current={current?"page":undefined}>{text}</a>;
  const back=compareOrigin ? ["#"+compareOrigin,"← К сравнению"] : detailOrigin==="match" ? ["#match","← К подбору"] : detailOrigin==="favorites" ? ["#favorites","← В избранное"] : ["#catalog","← Все места практики"];

  let content = null;
  if (url && error) content=<div className="cat-status" role="alert"><p>{error}</p><button onClick={retry}>Повторить</button></div>;
  else if (url && data===undefined) content=<p className="cat-status" role="status">Загружаем данные…</p>;
  else if (place && data) content=<PlacementDetail place={data} favorites={favorites} insideComparison={Boolean(comparePlace)}
    application={<div id="placement-application" tabIndex="-1">{session && !session.authenticated ?
      <GuestApplication onLogin={()=>openLogin(true)}/> :
      <StudentApplications key={JSON.stringify([session?.user?.username,place])} session={session} placement={data.id}/>}</div>}
    feedback={<OrganizationFeedback key={data.id} organizationId={data.organization.id} placementId={data.id}/>}/>;
  else if (isSaved && Array.isArray(data)) content=<FavoritesPage data={data} favorites={favorites}/>;
  else if (route==="catalog" && Array.isArray(data)) content=<CatalogResults data={data} filters={filters} setFilters={setFilters} favorites={favorites}/>;
  else if (route==="applications") content=<StudentApplications key={JSON.stringify([session?.user?.username,route])} session={session}/>;
  else if (route==="curator/applications") content=<CuratorApplications key={session?.user?.username} session={session}/>;
  else if (route==="reviews") content=student ? <StudentReviews session={session}/> : <p role="status">Войдите как студент, чтобы увидеть свои отзывы.</p>;
  else if (route==="curator/reviews") content=curator ? <CuratorReviews session={session}/> : <p role="status">Войдите как куратор для проверки отзывов.</p>;
  return <><a className="cat-skip" href="#main-content" onClick={event=>{event.preventDefault();document.getElementById("main-content")?.focus();}}>Перейти к содержанию</a>
    <header><div className="bar"><a className="brand" href="#catalog"><b>Т</b> TimPractice</a>
      <AuthPanel session={session} setSession={setSession} open={authOpen} onOpen={()=>openLogin()} onClose={()=>setAuthOpen(false)} afterLogin={afterLogin}/></div></header>
    <nav aria-label="Разделы TimPractice" className="student-nav"><div>
      {link("#catalog",route==="catalog"||Boolean(ordinaryPlace&&!detailOrigin),"Каталог практики")}
      {link("#match",matching||detailOrigin==="match","Умный подбор")}
      {link(compareOrigin ? "#"+compareOrigin : "#compare",Boolean(compareOrigin),"Сравнение")}
      {link("#favorites",isSaved||detailOrigin==="favorites",<>Избранное{favorites.ids.length>0&&<span className="cat-nav-count"> {favorites.ids.length}</span>}</>)}
      {student && <>{link("#applications",route==="applications","Мои заявки")}{link("#reviews",route==="reviews","Мои отзывы")}</>}
      {curator && <>{link("#curator/applications",route==="curator/applications","Очередь заявок")}{link("#curator/reviews",route==="curator/reviews","Модерация отзывов")}</>}
    </div></nav>
    <main id="main-content" tabIndex="-1">
      {route==="catalog" && <><CatalogHero/><CatalogFilters filters={filters} setFilters={setFilters}/></>}
      {place && <a className="back" href={back[0]}>{back[1]}</a>}
      {isWorkspace && <section className="hero"><p className="eyebrow">{area[0]}</p><h1>{area[1]}</h1><p>{area[2]}</p></section>}
      <Activity key={session?.user?.username} mode={matching?"visible":"hidden"}><PlacementMatch/></Activity>
      {compareOrigin && <div hidden={!comparison}><PlacementComparison key={JSON.stringify([session?.user?.username,compareOrigin])} initialId={initialId}/></div>}
      {content}
      {!isSaved && !favorites.persistent && favorites.ids.length>0 && <p className="cat-storage-note" role="status">Избранное доступно до закрытия страницы: браузер не разрешил постоянное сохранение.</p>}
    </main><div className="note">Учебный прототип. Демонстрационные организации, места и условия вымышлены. Заявки остаются внутри TimPractice. Справочные карточки не подтверждают набор.</div>
  </>;
}
createRoot(document.getElementById("root")).render(<App/>);
