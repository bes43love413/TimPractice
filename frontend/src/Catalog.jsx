import React, {useEffect, useId, useRef, useState} from "react";
import {admissionLabel, cardTypeLabel, compareHash, courseLabel, emptyFilters, money, ratingLabel, sourceUrl, toggleId} from "./catalogState.js";

import {catalogSelection, getIds, markVisited, putIds, readEntry, writeEntry} from "./selectionTools.js";
import {applicationAvailability, catalogPage, facetOptions, facetValue} from "./catalogExperience.js";
import {officialDirectionOptions} from "./officialDirections.js";

const formats = [["","Все форматы"],["onsite","На площадке"],["hybrid","Гибридный"],["remote","Удалённый"]];
const payments = [["","Любая оплата"],["paid","С оплатой"],["unpaid","Без оплаты"],["unknown","Не указана"]];
const order = [["catalog","По умолчанию"],["payment","Сначала выше оплата"],["rating","Сначала выше оценка"],["title","По названию"]];
const courses = [["","Любой курс"], ...Array.from({length:6}, (_, i) => [String(i+1),(i+1)+" курс"])];
const iconPaths = {
  star:<><path d="m12 2.8 2.9 5.9 6.5 1-4.7 4.5 1.1 6.5-5.8-3.1-5.8 3.1 1.1-6.5-4.7-4.5 6.5-1Z"/></>,
  bookmark:<path d="M6.5 4.5h11v15.3L12 16l-5.5 3.8Z"/>,
  pin:<><path d="M19.5 10c0 5.2-7.5 11.4-7.5 11.4S4.5 15.2 4.5 10a7.5 7.5 0 1 1 15 0Z"/><circle cx="12" cy="10" r="2.2"/></>,
  search:<><circle cx="10.5" cy="10.5" r="6.8"/><path d="m16 16 4.3 4.3"/></>,
  arrow:<path d="M4 12h15m-5.5-5.5L19 12l-5.5 5.5"/>,
  reset:<><path d="M5 10a7.2 7.2 0 1 1 .8 6M5 4.9V10h5.2"/></>,
  compare:<><rect x="3" y="6" width="7" height="13" rx="1"/><rect x="14" y="3" width="7" height="16" rx="1"/></>,
  leaf:<><path d="M4 19c0-11 5.6-15 16-15 .1 10.1-4.1 16.4-14.4 15.6M5 19l9.1-9.1"/></>,
};
function Icon({name, size=18}) {
  return <svg className="cat-icon" aria-hidden="true" focusable="false" width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round">{iconPaths[name]}</svg>;
}

// An illustrative field plan, not a map of the organizations.
function FieldPlan() {
  return <svg className="cat-field-plan" aria-hidden="true" focusable="false" viewBox="0 0 400 230" fill="none">
    <defs>
      <pattern id="cat-furrows-a" width="10" height="10" patternUnits="userSpaceOnUse" patternTransform="rotate(36)"><path d="M0 0V10" stroke="#71917b" strokeWidth="2"/></pattern>
      <pattern id="cat-furrows-b" width="9" height="9" patternUnits="userSpaceOnUse" patternTransform="rotate(-47)"><path d="M0 0V9" stroke="#9fb371" strokeWidth="1.6"/></pattern>
      <pattern id="cat-dots" width="11" height="11" patternUnits="userSpaceOnUse"><circle cx="2" cy="2" r="1.1" fill="#809b77"/></pattern>
    </defs>
    <g stroke="#86a186" strokeWidth="1.3">
      <path d="M-25 32 77-25 138 42 65 93Z" fill="url(#cat-furrows-a)"/>
      <path d="m81-28 92-17 42 65-72 19Z" fill="url(#cat-dots)"/>
      <path d="m151 47 67-19 64 70-61 47Z" fill="url(#cat-furrows-b)"/>
      <path d="m233 20 94-66 89 65-64 61-65 11Z" fill="url(#cat-furrows-a)"/>
      <path d="m291 104 66-13 67 54-66 56-55-29-44-44Z" fill="url(#cat-dots)"/>
      <path d="m69 102 73-51 27 33-78 90-52-43Z" fill="url(#cat-furrows-b)"/>
      <path d="m-20 45 76 56-30 27-48 18Z" fill="url(#cat-dots)"/>
      <path d="m99 179 78-89 40 62-45 82Z" fill="url(#cat-furrows-a)"/>
      <path d="m188 235 43-83 25-16 46 45-22 60Z" fill="url(#cat-furrows-b)"/>
      <path d="m-14 158 46-19 52 43-35 63-74 7Z" fill="url(#cat-furrows-a)"/>
    </g>
    <path d="M-9 206q66-1 116-62t96-46q63 24 92-22t112-39" stroke="#214c3c" strokeWidth="9"/>
    <path d="M-9 206q66-1 116-62t96-46q63 24 92-22t112-39" stroke="#d6ed8b" strokeWidth="1.8" strokeDasharray="3 5"/>
    <circle cx="167" cy="96" r="7" fill="#d6ed8b" stroke="#173f32" strokeWidth="3"/>
  </svg>;
}
export function CatalogHero() {
  return <section className="cat-hero" aria-labelledby="catalog-title"><div className="cat-hero-copy">
    <p className="cat-kicker"><span className="cat-rule"/>Каталог мест</p><h1 id="catalog-title">Где пройти практику?</h1>
    <p>Найдите места по задачам, курсу и условиям. Справочные примеры не означают открытый набор. Сохраните варианты для сравнения.</p>
    <a className="cat-hero-link" href="#match">Подобрать практику под свои навыки <Icon name="arrow" size={16}/></a>
  </div><FieldPlan/></section>;
}

function SelectField({label, value, options, onChange}) {
  const id = useId();
  return <div className="cat-field"><label htmlFor={id}>{label}</label><select id={id} value={value} onChange={event => onChange(event.target.value)}>{options.map(([key,text]) => <option key={key} value={key}>{text}</option>)}</select></div>;
}
const facetLabels = {direction:"Направление", district:"Район", city:"Город"};
const labelFor = (choices,key) => choices.find(([value])=>value===key)?.[1];
function activeChips(filters) {
  return [
    ["query", filters.query.trim() && "Поиск: "+filters.query.trim()],
    ["format", filters.format && labelFor(formats,filters.format)], ["course",filters.course && "Курс: "+filters.course],
    ["payment",filters.payment && "Оплата: "+labelFor(payments,filters.payment)],
    ["minPay",filters.minPay!=="" && "Оплата от: "+filters.minPay+" ₽"],
    ...Object.entries(facetLabels).map(([key,label])=>[key,filters[key] && label+": "+filters[key]]),
  ].filter(([,label])=>Boolean(label));
}
export function CatalogFilters({filters, setFilters}) {
  function field(key) { return value => setFilters(prev => ({...prev, [key]:value})); }
  const chips=activeChips(filters);
  return <section className="cat-filters" aria-label="Поиск и фильтры">
    <label className="cat-field cat-search"><span>Поиск по каталогу</span><span className="cat-search-wrap"><Icon name="search"/><input type="search" value={filters.query} onChange={event => field("query")(event.target.value)} maxLength={250} placeholder="Название, район или навык"/></span></label>
    <SelectField label="Формат практики" value={filters.format} options={formats} onChange={field("format")}/>
    <SelectField label="Мой курс" value={filters.course} options={courses} onChange={field("course")}/>
    <SelectField label="Оплата" value={filters.payment} options={payments} onChange={field("payment")}/>
    <label className="cat-field"><span>Оплата от, ₽</span><input type="text" inputMode="numeric" maxLength={10}
      value={filters.minPay} placeholder="Любая" onChange={event=>{
        const value=event.target.value;
        if (/^\d{0,10}$/.test(value) && Number(value)<=2147483647) field("minPay")(value);
      }}/></label>
    <button className="cat-reset" type="button" onClick={()=>setFilters({...emptyFilters})}><Icon name="reset" size={16}/>Сбросить фильтры</button>
    {chips.length>0 && <div className="cat-chips" aria-label="Активные фильтры"><span>Вы выбрали:</span>{chips.map(([key,label])=>
      <button key={key} type="button" aria-label={"Убрать фильтр: "+label} onClick={()=>field(key)("")}>{label}<b aria-hidden="true">×</b></button>)}</div>}
  </section>;
}
function Bookmark({place, favorites, full=false}) {
  const active = favorites.ids.includes(place.id);
  const label = (active ? "Убрать из избранного: " : "Добавить в избранное: ")+place.title;
  return <button className={"cat-bookmark"+(full?" cat-bookmark-full":"")} type="button" aria-pressed={active} aria-label={label} title={label} disabled={favorites.loading||favorites.mode==="disabled"||Boolean(favorites.error)||favorites.pending?.includes(place.id)} onClick={() => favorites.toggle(place.id)}>
    <Icon name="bookmark" size={19}/>{full && (active ? "В избранном" : "В избранное")}
  </button>;
}
function Category({place}) {
  return <span className="cat-tag">{cardTypeLabel(place)}</span>;
}
function PlacementCard({place, favorites, fromSaved=false, comparison}) {
  const rating = ratingLabel(place.average_rating, place.review_count);
  return <article className="card cat-card"><div className="cat-card-top"><Category place={place}/><Bookmark place={place} favorites={favorites}/></div>
    {place.direction && <p className="cat-direction">{place.direction}</p>}
    <h2><a href={(fromSaved ? "#favorites/place/" : "#place/")+place.id}>{place.title}</a></h2>
    <p className="cat-org">{place.organization?.name}</p>
    {(place.organization?.city || place.organization?.district) && <p className="cat-location"><Icon name="pin" size={15}/>{place.organization.city || place.organization.district}</p>}
    <div className="cat-card-tail">{rating && <p className="cat-rating"><Icon name="star" size={14}/>{rating}</p>}
    <p className="cat-ref-hint">{admissionLabel(place)}</p><p>{place.format_label || "Формат не указан"}</p>
    <footer><span>{courseLabel(place.min_course)}</span><strong>{money(place.stipend_rub)}</strong></footer>
    {comparison && <label className="cat-choice"><input type="checkbox" aria-label={"Сравнить: "+place.title} checked={comparison.checked} disabled={comparison.disabled} onChange={comparison.onChange}/>Сравнить</label>}</div>
  </article>;
}
export function CatalogResults({data, filters, setFilters, favorites}) {
  const result = catalogPage(data,filters);
  // Keep the basket across filter changes: hidden items are not deleted selections.
  const [picked,setPicked] = useState(()=>getIds("catalog-pick").slice(0,3));
  useEffect(()=>{
    // A paginated response never proves that an ID on another page is stale.
    // The comparison screen still validates the selected IDs against its full list.
    if(!Array.isArray(data) || filters.format || filters.course || filters.payment || filters.minPay) return;
    const valid=catalogSelection(picked,data);
    if(valid.length!==picked.length){putIds("catalog-pick",valid);setPicked(valid);}
  },[data,filters.format,filters.course,filters.payment,filters.minPay,picked]);
  function choose(id) {
    const next=toggleId(picked,id).slice(0,3);putIds("catalog-pick",next);setPicked(next);
  }
  const compareLink=compareHash(picked);
  const fields = Object.entries(facetLabels).map(([key,label])=>({key,label,options:key==="direction" ?
    officialDirectionOptions(filters[key]) : facetOptions(data,key,filters[key]).map(value=>[value,value])})).filter(f=>f.options.length>0);
  const setField = (key,value) => setFilters(prev=>({...prev,[key]:value}));
  return <>{fields.length>0 && <div className="cat-extra" role="group" aria-label="Расположение и направление">{fields.map(({key,label,options})=>
    <SelectField key={key} label={label} value={filters[key]} options={[["","Все варианты"],...options]} onChange={v=>setField(key,v)}/>)}</div>}
    <div className="cat-result-bar"><p role="status" aria-atomic="true">Найдено мест: {result.total}{result.pages>1 && <small> · Показаны {result.start}–{result.end}</small>}</p>
    <SelectField label="Порядок" value={filters.sort} options={order} onChange={sort=>setField("sort",sort)}/></div>
    {result.items.length ? <div className="cat-grid">{result.items.map(place=><PlacementCard key={place.id} place={place} favorites={favorites} comparison={{
      checked:picked.includes(place.id),disabled:picked.length>=3&&!picked.includes(place.id),onChange:()=>choose(place.id),
    }}/>)}</div> :
      <section className="cat-empty"><Icon name="search" size={25}/><h2>Подходящих мест пока нет</h2><p>Попробуйте убрать одно из условий или сократить запрос. Кнопка сброса вернёт все места.</p></section>}
    {picked.length>0 && <aside className="cat-picked" aria-label="Выбрано для сравнения"><div><strong>В сравнении: {picked.length} из 3</strong>
      <p>{compareLink?"Выбор сохранится, даже если изменить фильтр.":"Отметьте ещё одно место, чтобы сравнить условия."}</p></div>
      {compareLink && <a className="cat-primary-link" href={compareLink}>Открыть сравнение</a>}
      <button type="button" className="cat-utility" onClick={()=>{putIds("catalog-pick",[]);setPicked([]);}}>Очистить выбор</button>
    </aside>}
    {result.pages>1 && <nav className="cat-pages" aria-label="Страницы каталога">
      <button type="button" disabled={result.page===1} onClick={()=>setField("page",result.page-1)}>Назад</button>
      <span aria-live="polite">Страница {result.page} из {result.pages}</span>
      <button type="button" disabled={result.page===result.pages} onClick={()=>setField("page",result.page+1)}>Дальше</button>
    </nav>}
  </>;
}

export function FavoritesPage({data,favorites}) {
  const guest=favorites.mode==="guest";
  const [picked, setPicked] = useState(()=>guest&&readEntry("favorites-pick")!==null
    ?getIds("favorites-pick"):(favorites.ids.length<=3?favorites.ids:[]));
  const initialized=useRef(!favorites.loading);
  useEffect(()=>{
    if(!initialized.current&&!favorites.loading&&!favorites.error) {
      initialized.current=true;
      if(favorites.ids.length<=3) setPicked(favorites.ids);
    }
  },[favorites.loading,favorites.error,favorites.ids]);
  const [pane,setPane] = useState(()=>readEntry("list-pane")==="recent"?"recent":"saved");
  const [recent,setRecent] = useState(()=>getIds("recent"));
  function changePane(value) {setPane(value);writeEntry("list-pane",value);}
  function choose(id) {const next=toggleId(selection,id);if(guest)putIds("favorites-pick",next);setPicked(next);}
  const byId = new Map(data.map(p=>[p.id,p]));
  const found = favorites.ids.flatMap(id=>byId.has(id)?[byId.get(id)]:[]);
  const missing = favorites.ids.filter(id=>!byId.has(id));
  const selection = picked.filter(id=>byId.has(id) && favorites.ids.includes(id));
  const href = compareHash(selection);
  return <section className="cat-favorites"><div className="cat-page-top"><p className="cat-kicker"><span className="cat-rule"/>Личная подборка</p>
    <h1>Избранное</h1><p>{favorites.mode==="student" ? "Места сохранены в вашем профиле студента. Они доступны после входа с другого устройства."
      : favorites.mode==="disabled" ? "Избранное в профиле доступно студентам."
      : guest && favorites.persistent ? "Места сохранены в этом браузере, а не в профиле. На другом устройстве список будет отдельным."
      : favorites.persistent ? "Гостевой список доступен в этом браузере." : "Гостевой список сохранится только до обновления страницы: браузер не разрешил постоянное хранение."}</p></div>
    <div className="cat-collection-tabs" role="group" aria-label="Списки мест">
      <button type="button" aria-pressed={pane==="saved"} onClick={()=>changePane("saved")}>Сохранённые <span>{found.length}</span></button>
      <button type="button" aria-pressed={pane==="recent"} onClick={()=>changePane("recent")}>Недавно просмотренные <span>{recent.filter(id=>byId.has(id)).length}</span></button>
    </div>
    {pane==="recent" ? <section className="cat-recent" aria-label="Последние просмотры">
      <div className="cat-recent-head"><div><h2>Последние просмотры</h2><p>До восьми последних карточек в этой вкладке. История не отправляется в профиль.</p></div>
        {recent.length>0 && <button className="cat-utility" type="button" onClick={()=>{putIds("recent",[]);setRecent([]);}}>Очистить историю</button>}</div>
      {recent.some(id=>byId.has(id)) ? <div className="cat-grid">{recent.filter(id=>byId.has(id)).map(id=><PlacementCard key={id} place={byId.get(id)} favorites={favorites} fromSaved/>)}</div>
        : <div className="cat-empty"><h2>Пока нет просмотренных мест</h2><p>Откройте карточку из каталога, подбора или сравнения.</p><a className="cat-primary-link" href="#catalog">Перейти в каталог</a></div>}
    </section> : <> {favorites.loading ? <p role="status">Загружаем избранное…</p> : favorites.error ? <p role="status">Не удалось загрузить список избранного.</p> : !found.length ? <div className="cat-empty"><Icon name="bookmark" size={28}/><h2>{missing.length ? "Сохранённые места больше не видны в каталоге" : "Пока нет сохранённых мест"}</h2><p>Нажмите на закладку в карточке места, и оно появится здесь.</p><a className="cat-primary-link" href="#catalog">Перейти в каталог <Icon name="arrow" size={16}/></a></div> : <>
      <div className="cat-compare-tray"><div><strong>Сравнение мест</strong><p>Отметьте два или три варианта. Выбрано: {selection.length} из 3.</p></div>
        {href ? <a className="cat-primary-link" href={href}><Icon name="compare" size={16}/>Сравнить выбранные</a> : <button className="cat-primary-link" disabled><Icon name="compare" size={16}/>Сравнить выбранные</button>}</div>
      <div className="cat-grid">{found.map(place=><PlacementCard key={place.id} place={place} favorites={favorites} fromSaved comparison={{
        checked:selection.includes(place.id), disabled:selection.length>=3&&!selection.includes(place.id), onChange:()=>choose(place.id),
      }}/>)}</div></>}
    {missing.length>0 && <div className="cat-missing"><h2>Недоступные места</h2><p>Эти записи больше не выдаются каталогом. Их можно убрать из списка.</p>{missing.map(id=><button key={id} disabled={favorites.pending?.includes(id)||Boolean(favorites.error)} onClick={()=>favorites.toggle(id)}>Убрать место №{id}</button>)}</div>}</>}
  </section>;
}

export function PlacementDetail({place, favorites, insideComparison, application, feedback}) {
  useEffect(()=>{markVisited(place.id);},[place.id]);
  const reference = place.reference;
  const availability = applicationAvailability(place);
  const official = sourceUrl(place.organization?.official_url);
  const sourceList = Array.isArray(reference?.sources) ? reference.sources : [];
  const website = sourceUrl(place.organization?.website);
  const infoSource = sourceUrl(place.organization?.info_source);
  const admissionSource = sourceUrl(place.admission_source);
  return <><article className="cat-detail"><div className="cat-detail-title"><div><Category place={place}/>
      <h1>{place.title}</h1><p className="cat-detail-org">{place.organization?.name}</p></div><Bookmark place={place} favorites={favorites} full/></div>
    <div className="cat-detail-layout"><section><h2>О месте практики</h2>{place.organization?.description && <p>{place.organization.description}</p>}
      <h3>{reference ? "Темы практики по источнику" : "Навыки"}</h3>{typeof place.skills==="string" && place.skills.trim()
      ? <ul className="cat-skills">{place.skills.split(",").map(skill=>skill.trim()).filter(Boolean).map((skill,i)=><li key={i}>{skill}</li>)}</ul>
      : <p>Навыки не указаны.</p>}
      <h3>Дополнительные требования</h3><p>{place.requirements || "Не указаны."}</p>
      {(website || official) ? <p><a href={website || official}>Официальная страница организации</a></p> : !reference && <p className="cat-data-source">Условия из каталога TimPractice. Официальная ссылка организации не указана.</p>}
      {infoSource && <p><a href={infoSource}>Источник сведений об организации</a>{place.organization.info_checked_on
        ? " · проверено " + place.organization.info_checked_on : " · дата проверки не указана"}</p>}
      <h3>Доступность</h3><p>{admissionLabel(place)}</p>
      {admissionSource && <p><a href={admissionSource}>Источник подтверждения приёма</a></p>}
      {place.admission_checked_on && <p>Подтверждение проверено: {place.admission_checked_on}</p>}
      {place.admission_valid_until && <p>Срок приёма: {place.admission_valid_until}</p>}
      {reference && <section className="cat-ref" aria-label="Сведения о практике"><h3>Справочная карточка</h3><p>Открытый набор не подтверждён. Подать заявку через TimPractice нельзя.</p>
        {reference.summary && <p>{reference.summary}</p>}<p>Дата проверки: {reference.checked_on || "Не указана"}</p>
        {!sourceList.length && <p>Ссылки на источники не указаны.</p>}{sourceList.length>0 && <ul>{sourceList.map((source,i) => {const url=sourceUrl(source.url);return <li key={i}>{url?<a href={url}>{source.label || "Источник"}</a>:(source.label || "Источник")}{source.date && " · "+source.date}</li>;})}</ul>}</section>}
    </section><aside><h2>Условия</h2><dl className="cat-facts">{[["Город / населённый пункт",facetValue(place,"city") || "Не указан"],["Район / регион",place.organization?.district || "Не указан"],["Направление",place.direction || "Не указано"],["Минимальный курс",place.min_course == null ? "Не указан" : place.min_course+" курс"],["Формат",place.format_label || "Не указан"],["Оплата",money(place.stipend_rub)]].map(([label,value])=><div key={label}><dt>{label}</dt><dd>{value}</dd></div>)}</dl></aside></div>
    {!insideComparison && <div className="cat-detail-actions"><a className="cat-text-link" href={"#compare/"+place.id}><Icon name="compare" size={16}/>Добавить это место к сравнению <Icon name="arrow" size={16}/></a></div>}
  </article>{availability==="application" ? application : <section className="cat-guest"><div>
    <h2>{availability==="closed" ? "Заявки на это место не принимаются" : "Заявка на практику"}</h2><p>{admissionLabel(place)}. Подать заявку через TimPractice нельзя.</p></div>
    <button className="cat-primary-link" type="button" disabled>Подача заявки недоступна</button><a href="#catalog">Перейти в каталог</a></section>}{feedback}</>;
}
export function GuestApplication({onLogin,onRegister}) {
  return <section className="cat-guest"><div><p className="cat-kicker"><span className="cat-rule"/>Следующий шаг</p><h2>Заявка на практику</h2><p>Войдите как студент. Форма откроется здесь, и искать место заново не придётся.</p></div>
    <div className="guest-actions"><button className="cat-primary-link" onClick={onLogin}>Войти и подать заявку <Icon name="arrow" size={16}/></button><button type="button" className="cat-utility" onClick={onRegister}>Создать аккаунт студента</button></div>
  </section>;
}
