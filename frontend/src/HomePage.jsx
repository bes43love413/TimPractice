import React, {useState} from "react";
import HomeDiscovery, {MarketPanel,useHomeData} from "./HomeDiscovery.jsx";

function Arrow({size=20}) {
  return <svg width={size} height={size} viewBox="0 0 24 24" aria-hidden="true" focusable="false" className="home-arrow" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round"><path d="M4 12h15m-6-6 6 6-6 6"/></svg>;
}

const steps=[
  {number:"01",title:"Выберите место",description:"Уточните направление, курс, формат и оплату. Сравните условия и почитайте опубликованные отзывы.",href:"#catalog",link:"Смотреть каталог"},
  {number:"02",title:"Отправьте заявку",description:"Войдите как студент и опишите, какие задачи вам интересны. Куратор рассмотрит заявку или вернёт её с пояснением."},
  {number:"03",title:"Завершите практику",description:"После подтверждения прохождения можно оставить отзыв. Он станет доступен другим студентам только после модерации."},
];

export default function HomePage({session,onLogin,onRegister,onSearch,onDirection,favoritesCount=0}) {
  const [query,setQuery]=useState("");
  const data=useHomeData();
  const role=session?.user?.role;
  const student=role==="student", curator=role==="curator";
  return <div className="home-page">
    <section className="home-hero" aria-labelledby="home-title">
      <div className="home-intro"><p className="home-overline"><span/>TimPractice · Учебная практика в АПК</p>
        <h1 id="home-title">Найдите место<span> для своей практики.</span></h1>
        <p className="home-lead">Сравнивайте условия, находите задачи по интересам и следите за своей заявкой от первого шага до отзыва.</p>
        <form className="portal-search" role="search" aria-label="Быстрый поиск практики" onSubmit={event=>{event.preventDefault();onSearch(query.trim());}}>
          <label className="portal-sr" htmlFor="home-search">Поиск места, организации или навыка</label>
          <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" aria-hidden="true"><circle cx="10.5" cy="10.5" r="6.5"/><path d="m16 16 5 5"/></svg>
          <input id="home-search" type="search" maxLength={250} placeholder="Например, SQL или лаборатория" value={query} onChange={event=>setQuery(event.target.value)}/>
          <button type="submit">Найти</button>
        </form>
        <div className="home-actions">
          <a className="home-button primary" href="#catalog">Открыть каталог <Arrow/></a>
          <a className="home-button secondary" href="#match">Подобрать по навыкам <Arrow/></a>
        </div>
        <p className="home-soft">Каталог открыт всем. Для заявки нужен аккаунт студента.</p>
      </div><MarketPanel data={data}/>
    </section>
    <HomeDiscovery data={data} onDirection={onDirection} session={session} onRegister={onRegister}/>
    <section className="home-steps" aria-labelledby="home-steps-title">
      <div className="home-section-heading"><p className="home-overline"><span/>Порядок работы</p><h2 id="home-steps-title">Как устроена практика</h2></div>
      <ol className="home-step-list">{steps.map(step=><li key={step.number}>
        <span className="home-step-index">{step.number}</span><div><h3>{step.title}</h3><p>{step.description}</p>
          {step.href&&<a href={step.href} className="home-small-link">{step.link}<Arrow size={16}/></a>}</div>
      </li>)}</ol>
    </section>
    <section className="home-tools" aria-labelledby="home-tools-title">
      <div><p className="home-overline"><span/>Помощь с выбором</p><h2 id="home-tools-title">Не спешите принимать решение</h2><p>Соберите интересные места в один список, затем сопоставьте условия и отзывы.</p></div>
      <div className="home-tools-links">
        <a href="#favorites"><div><strong>Сохранённые места</strong><span>{favoritesCount?("Сохранено в этом браузере: "+favoritesCount):"Сохраняйте интересные места в этом браузере."}</span></div><Arrow/></a>
        <a href="#compare"><div><strong>Сравнение предложений</strong><span>До трёх мест по одним критериям.</span></div><Arrow/></a>
      </div>
    </section>
    <section className="home-workspace" aria-labelledby="home-account-title">
      <div><p className="home-overline"><span/>Личный кабинет</p><h2 id="home-account-title">{student?"Ваши заявки и отзывы":curator?"Рабочее место куратора":"Один процесс, две роли"}</h2>
      <p>{student?"Проверьте решение куратора, доработайте мотивацию или оставьте отзыв после подтверждения практики.":curator?"Рассматривайте заявки, согласовывайте места, подтверждайте прохождение практики и проверяйте отзывы.":"Студент выбирает место и отправляет заявку. Куратор согласовывает прохождение и проверяет отзывы."}</p></div>
      {student?<div className="home-role-actions"><a className="home-button primary" href="#applications">Перейти к заявкам <Arrow/></a><a className="home-small-link" href="#reviews">Посмотреть свои отзывы <Arrow size={16}/></a></div>
      :curator?<div className="home-role-actions"><a className="home-button primary" href="#curator/applications">Рассмотреть заявки <Arrow/></a><a className="home-small-link" href="#curator/reviews">Перейти к модерации <Arrow size={16}/></a></div>
      :session&&!session.authenticated?<div className="home-role-actions"><button type="button" className="home-button primary" onClick={onLogin}>Войти в кабинет <Arrow/></button><button type="button" className="home-button secondary" onClick={onRegister}>Зарегистрироваться <Arrow/></button><small>Кураторские аккаунты выдаются отдельно.</small></div>
      :<p className="home-soft" role="status">{!session?"Проверяем вход…":"Для кабинета нужна роль студента или куратора."}</p>}
    </section>
  </div>;
}
