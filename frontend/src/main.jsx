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
import {apiErrorMessage} from "./apiErrors.js";
import {catalogPayload, pagedCatalogUrl} from "./catalogExperience.js";
import useCatalogFilters from "./useCatalogFilters.js";
import useFavorites from "./useFavorites.js";
import HomePage from "./HomePage.jsx";
import SiteNavigation from "./SiteNavigation.jsx";
import NotificationsPage from "./NotificationsPage.jsx";
import useNotificationCount from "./useNotificationCount.js";
import {comparisonRoute, detailRoute, workspace, resolveRoute} from "./navigation.js";
import "./style.css";
import "./catalog.css";

import "./home.css";
import "./brand.css";
import timPracticeLogo from "./assets/timpractice-logo.png";

function getRoute() {return resolveRoute(window.location.hash);}
const areas = {
  notifications:["ЛИЧНЫЙ КАБИНЕТ","Уведомления","События по заявкам. Управляйте прочитанными и непрочитанными сообщениями."],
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
    fetch(url,{signal:controller.signal}).then(async response => {
      if (!response.ok) {
        const payload = await response.json().catch(()=>null);
        throw new Error(response.status===404 ? "Такое место не найдено."
          : apiErrorMessage(payload,"Каталог недоступен.",{q:"Поиск", min_stipend_rub:"Минимальная оплата"}));
      }
      return catalogPayload(url,await response.json());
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
  const [filters,setFilters]=useCatalogFilters();
  const [authOpen,setAuthOpen]=useState(false);
  const returnToApplication=useRef(false);
  const favorites=useFavorites(session);
  const notifications=useNotificationCount(session,route);
  const [,compareOrigin,initialId,comparePlace]=route.match(comparisonRoute) ?? [];
  const [,detailOrigin,ordinaryPlace]=route.match(detailRoute) ?? [];
  const place=comparePlace ?? ordinaryPlace;
  const matching=route==="match", comparison=Boolean(compareOrigin && !comparePlace), isSaved=route==="favorites";
  const isWorkspace=workspace.has(route), area=areas[route];
  const student=session?.user?.role==="student", curator=session?.user?.role==="curator";
  const url=place ? "/api/placements/"+place+"/" : route==="catalog" ? pagedCatalogUrl(filters) : isSaved ? listUrl({}) : null;
  const {data,error,retry}=usePublicData(url);

  useEffect(()=>{
    function changed() { setRoute(getRoute()); setAuthOpen(false); returnToApplication.current=false; window.scrollTo(0,0); requestAnimationFrame(()=>document.getElementById("main-content")?.focus({preventScroll:true})); }
    window.addEventListener("hashchange",changed);
    return ()=>window.removeEventListener("hashchange",changed);
  }, []);
  useEffect(()=>{
    const name=place ? data?.title : area?.[1] || (route==="home" ? "Главная" : isSaved ? "Избранное" : matching ? "Умный подбор" : comparison ? "Сравнение мест" : "Каталог практики");
    if (name) document.title = name + " · TimPractice";
  },[route,data,area,place,isSaved,matching,comparison]);
  function openLogin(forApplication=false) {returnToApplication.current=forApplication;setAuthOpen("login");}
  function openRegistration(forApplication=false) {returnToApplication.current=forApplication;setAuthOpen("register");}
  function homeSearch(query) {setFilters({...emptyFilters,query});window.location.hash="#catalog";}
  function homeDirection(direction) {setFilters({...emptyFilters,direction});window.location.hash="#catalog";}
  function afterLogin() {
    const target=returnToApplication.current?"placement-application":"main-content";
    requestAnimationFrame(()=>document.getElementById(target)?.focus({preventScroll:target==="main-content"}));
    returnToApplication.current=false;
  }
  const back=compareOrigin ? ["#"+compareOrigin,"← К сравнению"] : detailOrigin==="match" ? ["#match","← К подбору"] : detailOrigin==="favorites" ? ["#favorites","← В избранное"] : ["#catalog","← Все места практики"];

  let content = null;
  if (route==="home") content=<HomePage session={session} onLogin={()=>openLogin()} onRegister={()=>openRegistration()} onSearch={homeSearch} onDirection={homeDirection} favoritesCount={favorites.ids.length}/>;
  else if (url && error) content=<div className="cat-status" role="alert"><p>{error}</p><button onClick={retry}>Повторить</button></div>;
  else if (url && data===undefined) content=<p className="cat-status" role="status">Загружаем данные…</p>;
  else if (place && data) content=<PlacementDetail place={data} favorites={favorites} insideComparison={Boolean(comparePlace)}
    application={<div id="placement-application" tabIndex="-1">{session && !session.authenticated ?
      <GuestApplication onLogin={()=>openLogin(true)} onRegister={()=>openRegistration(true)}/> :
      <StudentApplications key={JSON.stringify([session?.user?.username,place])} session={session} placement={data.id}/>}</div>}
    feedback={<OrganizationFeedback key={data.id} organizationId={data.organization.id} placementId={data.id}/>}/>;
  else if (isSaved && Array.isArray(data)) content=<FavoritesPage key={favorites.scope} data={data} favorites={favorites}/>;
  else if (route==="catalog" && data) content=<CatalogResults data={data} filters={filters} setFilters={setFilters} favorites={favorites}/>;
  else if (route==="notifications") content=<NotificationsPage session={session} onChanged={notifications.refresh}/>;
  else if (route==="applications") content=<StudentApplications key={JSON.stringify([session?.user?.username,route])} session={session}/>;
  else if (route==="curator/applications") content=<CuratorApplications key={session?.user?.username} session={session}/>;
  else if (route==="reviews") content=student ? <StudentReviews session={session}/> : <p role="status">Войдите как студент, чтобы увидеть свои отзывы.</p>;
  else if (route==="curator/reviews") content=curator ? <CuratorReviews session={session}/> : <p role="status">Войдите как куратор для проверки отзывов.</p>;
  return <><a className="cat-skip" href="#main-content" onClick={event=>{event.preventDefault();document.getElementById("main-content")?.focus();}}>Перейти к содержанию</a>
    <header><div className="bar"><a className="brand" href="#home" aria-label="TimPractice, главная"><img className="brand-logo" src={timPracticeLogo} alt="TimPractice"/></a>
      <AuthPanel session={session} setSession={setSession} open={authOpen} onOpen={()=>{if(!authOpen)returnToApplication.current=false;setAuthOpen("login");}} onRegister={()=>{if(!authOpen)returnToApplication.current=false;setAuthOpen("register");}} onClose={()=>setAuthOpen(false)} afterLogin={afterLogin}/></div></header>
    <SiteNavigation route={route} role={session?.user?.role} favoritesCount={favorites.ids.length} notificationsCount={notifications.count}/>
    <main id="main-content" tabIndex="-1">
      {route==="catalog" && <><CatalogHero/><CatalogFilters filters={filters} setFilters={setFilters}/></>}
      {place && <a className="back" href={back[0]}>{back[1]}</a>}
      {isWorkspace && <section className="hero"><p className="eyebrow">{area[0]}</p><h1>{area[1]}</h1><p>{area[2]}</p></section>}
      <Activity key={"match:"+(session?.user?.role??"guest")+":"+(session?.user?.username??"")} mode={matching?"visible":"hidden"}>
        <PlacementMatch studentUsername={student?session.user.username:null} guestMode={Boolean(session&&!session.authenticated)}/></Activity>
      {compareOrigin && <div hidden={!comparison}><PlacementComparison key={JSON.stringify([session?.user?.username,compareOrigin])} initialId={initialId} scope={session?.user?.username ? "account:"+session.user.username : "guest"}/></div>}
      {content}
      {favorites.mode==="student" && favorites.error && <div className="cat-status" role="alert">
        <p>{favorites.error}</p><button type="button" onClick={favorites.retry}>Обновить избранное</button></div>}
      {!isSaved && favorites.mode==="guest" && !favorites.persistent && favorites.ids.length>0 && <p className="cat-storage-note" role="status">Избранное доступно до закрытия страницы: браузер не разрешил постоянное сохранение.</p>}
    </main><footer className="site-footer"><div className="footer-inner">
      <div><a className="footer-brand" href="#home"><img className="brand-logo" src={timPracticeLogo} alt="TimPractice"/></a><p>Сервис выбора и сопровождения учебной практики.</p></div>
      <nav aria-label="Ссылки в подвале"><a href="#catalog">Каталог</a><a href="#match">Подбор</a><a href="#favorites">Ваш список</a></nav>
      <div className="footer-note">Учебный прототип. Демонстрационные организации, места и условия вымышлены. Заявки остаются внутри TimPractice. Справочные карточки не подтверждают набор.</div>
    </div></footer>
  </>;
}
createRoot(document.getElementById("root")).render(<App/>);
