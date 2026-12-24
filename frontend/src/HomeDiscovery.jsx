import React, {useEffect, useState} from "react";
import {catalogPayload} from "./catalogExperience.js";
import {homeOverview} from "./homeActivity.js";
import {admissionLabel, cardTypeLabel, money, ratingLabel} from "./catalogState.js";
import {getIds} from "./selectionTools.js";

export function useHomeData() {
  const [result,setResult]=useState({loading:true});
  const [tick,retry]=useState(0);
  useEffect(()=>{
    const controller=new AbortController();
    setResult({loading:true});
    fetch("/api/placements/",{signal:controller.signal}).then(response=>{
      if(!response.ok) throw new Error("Каталог недоступен.");
      return response.json();
    }).then(payload=>{
      if(!controller.signal.aborted) setResult({places:catalogPayload("/api/placements/",payload)});
    }).catch(error=>{
      if(!controller.signal.aborted) setResult({error: true});
    });
    return ()=>controller.abort();
  },[tick]);
  return {...result, retry:()=>retry(v=>v+1)};
}

const initials = name => (String(name || "Место").match(/[\p{L}\p{N}]+/gu)||["М"]).slice(0,2).map(word=>word[0]||"").join("").toUpperCase();
function PlaceTile({place}) {
  const rating=ratingLabel(place.average_rating,place.review_count);
  return <article className="portal-place">
    <div className="portal-place-head"><span className="portal-org-icon" aria-hidden="true">{initials(place.organization?.name)}</span><div><span className="portal-org">{place.organization?.name}</span><small>{place.organization?.city||place.organization?.district||"Расположение не указано"}</small></div></div>
    <p className="portal-card-type">{cardTypeLabel(place)}</p>
    <h3><a href={"#place/"+place.id}>{place.title}</a></h3>
    <p className="portal-place-meta">{place.format_label||"Формат не указан"} · {money(place.stipend_rub)}</p>
    <div className="portal-place-foot"><span>{admissionLabel(place)}</span>{rating&&<span className="portal-rating">★ {rating}</span>}</div>
  </article>;
}

export function MarketPanel({data}) {
  const overview=data.places?homeOverview(data.places):null;
  return <aside className="portal-market" aria-labelledby="market-heading">
    <div className="portal-market-head"><span className="portal-live-dot" aria-hidden="true"/><p>Обзор каталога</p></div>
    <h2 id="market-heading">Возможности практики</h2>
    {data.loading?<p role="status">Загружаем данные каталога…</p>:data.error?<div role="status"><p>Каталог временно недоступен. Главное меню и вход остаются доступны.</p><button className="portal-retry" onClick={data.retry}>Повторить обновление</button></div>:<>
      <div className="portal-market-stats">
        <div><strong>{overview.total}</strong><span>мест в каталоге</span></div>
        <div><strong>{overview.organizations}</strong><span>организаций</span></div>
        <div><strong>{overview.openCount}</strong><span>доступно для заявки</span></div>
        <div><strong>{overview.reviews}</strong><span>опубликованных отзывов</span></div>
      </div>
      <p className="portal-market-caption">Данные загружены из каталога. Справочные и учебные места отмечены отдельно.</p>
    </>}
    <a className="portal-market-link" href="#catalog">Посмотреть условия <span aria-hidden="true">↗</span></a>
  </aside>;
}

function ReviewHighlights({places}) {
  const [rows,setRows]=useState([]);
  const [loading,setLoading]=useState(true);
  const [failed,setFailed]=useState(false);
  const ids=places.map(p=>p.id).join(",");
  useEffect(()=>{
    if(!ids) {setRows([]);setLoading(false);setFailed(false);return;}
    const controller=new AbortController();setLoading(true);setFailed(false);
    Promise.allSettled(ids.split(",").map(async id=>{
      const response=await fetch("/api/placements/"+id+"/reviews/",{signal:controller.signal});
      if(!response.ok) throw new Error("Недоступно");
      const data=await response.json();
      if(!Array.isArray(data)) throw new Error("Некорректный ответ");
      const review=data.find(row=>typeof row?.tasks==="string"&&row.tasks.trim()&&Number.isInteger(row.rating)&&row.rating>=1&&row.rating<=5);
      return review?{id:Number(id),tasks:review.tasks,rating:review.rating}:null;
    })).then(results=>{
      if(controller.signal.aborted)return;
      setRows(results.flatMap(result=>result.status==="fulfilled"&&result.value?[result.value]:[]));
      setFailed(results.some(result=>result.status==="rejected"));setLoading(false);
    });
    return ()=>controller.abort();
  },[ids]);
  return <>{loading?<p role="status">Загружаем опубликованные отзывы…</p>:null}
    {rows.length>0&&<div className="portal-reviews">{rows.map(row=>{
      const place=places.find(p=>p.id===row.id);
      if(!place)return null;
      const excerpt=row.tasks.length>240?row.tasks.slice(0,237)+"…":row.tasks;
      return <article key={row.id} className="portal-review"><div className="portal-review-meta"><span className="portal-rating">★ {row.rating} / 5</span><span>{place.card_type==="demo"?"Учебное место":"Опубликованный отзыв"}</span></div>
        <blockquote>{excerpt}</blockquote><a href={"#place/"+place.id}>{place.title} <span aria-hidden="true">↗</span></a></article>;
    })}</div>}
    {!loading&&!rows.length&&<p className="portal-empty">Тексты опубликованных отзывов сейчас недоступны. Откройте карточку места, чтобы проверить отзывы.</p>}
    {failed&&<p className="portal-muted" role="status">Часть отзывов не загрузилась; их можно открыть в карточке места.</p>}</>;
}

export default function HomeDiscovery({data,onDirection,session,onRegister}) {
  if(!data.places)return null;
  const overview=homeOverview(data.places,getIds("recent"));
  return <div className="portal-discovery">
    {overview.directions.length>0&&<section aria-labelledby="directions-heading" className="portal-section">
      <div className="portal-section-title"><div><p className="home-overline"><span/>Поиск по интересам</p><h2 id="directions-heading">Выберите направление</h2></div><a href="#catalog" className="home-small-link">Весь каталог →</a></div>
      <div className="portal-directions">{overview.directions.map(([name,total],i)=><button key={name} onClick={()=>onDirection(name)} className="portal-direction"><span aria-hidden="true" className="portal-direction-index">{String(i+1).padStart(2,"0")}</span><strong>{name}</strong><small>Мест: {total}</small><span className="portal-direction-arrow" aria-hidden="true">↗</span></button>)}</div>
    </section>}
    <section aria-labelledby="featured-heading" className="portal-section">
      <div className="portal-section-title"><div><p className="home-overline"><span/>Места практики</p><h2 id="featured-heading">Начните знакомство с каталогом</h2><p>Сначала места, где доступна подача заявки; остальные отмечены по типу.</p></div><a href="#catalog" className="home-small-link">Все предложения →</a></div>
      {overview.featured.length?<div className="portal-places">{overview.featured.map(place=><PlaceTile key={place.id} place={place}/>)}</div>:<p className="portal-empty">Каталог пока пуст. Когда появятся места, они будут показаны здесь.</p>}
    </section>
    {overview.referenceHighlights.length>0&&<section aria-labelledby="partners-heading" className="portal-section">
      <div className="portal-section-title"><div><p className="home-overline"><span/>Организации АПК</p><h2 id="partners-heading">Изучите опыт предприятий</h2><p>Карточки по открытым публикациям помогают выбрать направление. Набор на практику не подтверждён.</p></div><span className="portal-count">Справочных мест: {overview.referenceCount}</span></div>
      <div className="portal-places">{overview.referenceHighlights.map(place=><PlaceTile key={place.id} place={place}/>)}</div>
    </section>}
    <section className="portal-section" aria-labelledby="activity-heading">
      <div className="portal-section-title"><div><p className="home-overline"><span/>Сообщество</p><h2 id="activity-heading">Опыт студентов</h2><p>Оценки и тексты только из опубликованных отзывов. Учебные примеры отмечены.</p></div><span className="portal-count">Отзывов: {overview.reviews}</span></div>
      {overview.reviewed.length?<ReviewHighlights places={overview.reviewed}/>:<div className="portal-empty"><strong>Здесь появятся первые отзывы</strong><p>После подтверждения практики студент может поделиться опытом, а куратор проверит отзыв перед публикацией.</p>{session?.user?.role==="student"?<a href="#reviews" className="home-small-link">Мои отзывы →</a>:!session?.authenticated?<button className="home-button secondary" onClick={onRegister}>Создать аккаунт студента</button>:null}</div>}
    </section>
    {overview.recent.length>0&&<section className="portal-section" aria-labelledby="recent-heading"><div className="portal-section-title"><div><p className="home-overline"><span/>Для вас</p><h2 id="recent-heading">Недавно просмотренные</h2></div><a href="#favorites" className="home-small-link">Ваши списки →</a></div><div className="portal-places">{overview.recent.map(place=><PlaceTile key={place.id} place={place}/>)}</div></section>}
  </div>;
}
