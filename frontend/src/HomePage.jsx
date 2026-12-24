import React from "react";

function Arrow({size=20}) {
  return <svg width={size} height={size} viewBox="0 0 24 24" aria-hidden="true" focusable="false" className="home-arrow" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round"><path d="M4 12h15m-6-6 6 6-6 6"/></svg>;
}

// Abstract field plan, not a geographical map or real partner location.
function JourneyGraphic() {
  const bands=Array.from({length:13},(_,i)=>i);
  return <figure className="home-map" aria-hidden="true">
    <svg viewBox="0 0 476 382" preserveAspectRatio="xMidYMid slice" fill="none" focusable="false" role="presentation">
      <defs>
        <pattern id="home-plot-hatch" width="9" height="9" patternUnits="userSpaceOnUse" patternTransform="rotate(-36)"><path d="M0 0V9" stroke="#79927d" strokeWidth="1.1"/></pattern>
        <pattern id="home-plot-dots" width="12" height="12" patternUnits="userSpaceOnUse"><circle cx="3" cy="3" r="1.2" fill="#809d80"/></pattern>
        <clipPath id="home-upper"><path d="m0 0 225 0-22 115L0 212Z"/></clipPath>
        <clipPath id="home-lower"><path d="m315 201 161 33v148H171l21-98Z"/></clipPath>
      </defs>
      <rect width="476" height="382" fill="#1e4838"/>
      <path d="m0 0 225 0-22 115L0 212Z" fill="#315744"/>
      <g clipPath="url(#home-upper)" stroke="#75947a" strokeWidth="1.25">{bands.map(i=><path key={i} d={`M-28 ${i*19-10} Q130 ${i*19+74} 262 ${i*19-37}`}/>)}</g>
      <path d="m239 0 237 0v144l-89 16-169-48Z" fill="#284e3d" stroke="#729278" strokeWidth="1.2"/>
      <path d="m246 15 215 4v107l-72 19-155-44Z" fill="url(#home-plot-hatch)"/>
      <path d="m0 225 206-97 171 43-63 16-139 86L0 366Z" fill="url(#home-plot-dots)" stroke="#78947c" strokeWidth="1.2"/>
      <path d="m389 176 87-18v62l-138-29Z" fill="#476b49" stroke="#87a177"/>
      <path d="m315 201 161 33v148H171l21-98Z" fill="#2c533f" stroke="#75947a"/>
      <g clipPath="url(#home-lower)" stroke="#799678" strokeWidth="1.4">{bands.map(i=><path key={i} d={`M${165+i*23} 405 Q${177+i*23} 267 ${283+i*23} 182`}/>)}</g>
      <path d="m0 379 177-94-24 97H0Z" fill="#56764d" stroke="#8da77e"/>
      <path d="M67 332 153 300 135 360H22Z" fill="url(#home-plot-hatch)"/>
      <path d="M49 293c43-5 60-27 90-58s72-48 109-35 64-11 84-26S397 99 425 79" fill="none" stroke="#173f32" strokeWidth="10" strokeLinecap="round"/>
      <path d="M49 293c43-5 60-27 90-58s72-48 109-35 64-11 84-26S397 99 425 79" fill="none" stroke="#d6ed8b" strokeWidth="2.8" strokeLinecap="round" strokeDasharray="4 6"/>
      <g fill="#d6ed8b" stroke="#173f32" strokeWidth="3"><circle cx="49" cy="293" r="9"/><circle cx="229" cy="197" r="10"/><circle cx="425" cy="79" r="11"/></g>
      <circle cx="425" cy="79" r="19" stroke="#d6ed8b" strokeWidth="1.2" opacity=".8"/>
    </svg>
    <figcaption><span>МАРШРУТ ПРАКТИКАНТА</span><strong>От выбора до отзыва</strong></figcaption>
  </figure>;
}

const steps=[
  {number:"01",title:"Выберите место",description:"Уточните направление, курс, формат и оплату. Сравните условия и почитайте опубликованные отзывы.",href:"#catalog",link:"Смотреть каталог"},
  {number:"02",title:"Отправьте заявку",description:"Войдите как студент и опишите, какие задачи вам интересны. Куратор рассмотрит заявку или вернёт её с пояснением."},
  {number:"03",title:"Завершите практику",description:"После подтверждения прохождения можно оставить отзыв. Он станет доступен другим студентам только после модерации."},
];

export default function HomePage({session,onLogin}) {
  const role=session?.user?.role;
  const student=role==="student", curator=role==="curator";
  return <div className="home-page">
    <section className="home-hero" aria-labelledby="home-title">
      <div className="home-intro"><p className="home-overline"><span/>Учебная практика · АПК</p>
        <h1 id="home-title">Найдите место<span> для своей практики.</span></h1>
        <p className="home-lead">TimPractice помогает выбрать организацию, согласовать место с куратором и поделиться опытом после прохождения практики.</p>
        <div className="home-actions">
          <a className="home-button primary" href="#catalog">Открыть каталог <Arrow/></a>
          <a className="home-button secondary" href="#match">Подобрать по навыкам <Arrow/></a>
        </div>
        <p className="home-soft">Каталог и подбор доступны без входа.</p>
      </div><JourneyGraphic/>
    </section>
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
        <a href="#favorites"><div><strong>Сохранённые места</strong><span>Избранное хранится в этом браузере.</span></div><Arrow/></a>
        <a href="#compare"><div><strong>Сравнение предложений</strong><span>До трёх мест по одним критериям.</span></div><Arrow/></a>
      </div>
    </section>
    <section className="home-workspace" aria-labelledby="home-account-title">
      <div><p className="home-overline"><span/>Личный кабинет</p><h2 id="home-account-title">{student?"Ваши заявки и отзывы":curator?"Рабочее место куратора":"Один процесс, две роли"}</h2>
      <p>{student?"Проверьте решение куратора, доработайте мотивацию или оставьте отзыв после подтверждения практики.":curator?"Рассматривайте заявки, согласовывайте места, подтверждайте прохождение практики и проверяйте отзывы.":"Студент выбирает место и отправляет заявку. Куратор согласовывает прохождение и проверяет отзывы."}</p></div>
      {student?<div className="home-role-actions"><a className="home-button primary" href="#applications">Перейти к заявкам <Arrow/></a><a className="home-small-link" href="#reviews">Посмотреть свои отзывы <Arrow size={16}/></a></div>
      :curator?<div className="home-role-actions"><a className="home-button primary" href="#curator/applications">Рассмотреть заявки <Arrow/></a><a className="home-small-link" href="#curator/reviews">Перейти к модерации <Arrow size={16}/></a></div>
      :session&&!session.authenticated?<div className="home-role-actions"><button type="button" className="home-button primary" onClick={onLogin}>Войти в кабинет <Arrow/></button><small>Используйте учебный аккаунт студента или куратора.</small></div>
      :<p className="home-soft" role="status">{!session?"Проверяем вход…":"Для кабинета нужна роль студента или куратора."}</p>}
    </section>
  </div>;
}
