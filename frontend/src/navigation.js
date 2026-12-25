export const comparisonRoute = /^(compare(?:\/(\d+(?:,\d+){0,2}))?)(?:\/place\/(\d+))?$/;
export const detailRoute = /^(?:(match|favorites)\/)?place\/(\d+)$/;
export const workspace = new Set(["applications", "curator/applications", "reviews", "curator/reviews", "notifications"]);

export function resolveRoute(hash) {
  const route=hash.startsWith("#") ? hash.slice(1) : hash;
  if (!route || route==="home") return "home";
  return workspace.has(route) || ["catalog","match","favorites"].includes(route) || comparisonRoute.test(route) || detailRoute.test(route) ? route : "catalog";
}

export function navigationFor(route, role, count=0, notificationsCount=null) {
  const [,compareOrigin]=route.match(comparisonRoute) ?? [];
  const [,detailOrigin,ordinaryPlace]=route.match(detailRoute) ?? [];
  const sections = [
    {items:[
      {label:"Главная", href:"#home", active:route==="home"},
      {label:"Каталог практики", href:"#catalog", active:route==="catalog"||Boolean(ordinaryPlace&&!detailOrigin)},
      {label:"Умный подбор", href:"#match", active:route==="match"||detailOrigin==="match"},
      {label:"Сравнение", href:compareOrigin?"#"+compareOrigin:"#compare", active:Boolean(compareOrigin)},
      {label:"Избранное", href:"#favorites", active:route==="favorites"||detailOrigin==="favorites", count},
    ]},
  ];
  if (role==="student") sections.push({title:"Кабинет студента",items:[
    {label:"Мои заявки",href:"#applications",active:route==="applications"},
    {label:"Мои отзывы",href:"#reviews",active:route==="reviews"},
  ]});
  if (role==="curator") sections.push({title:"Кабинет куратора",items:[
    {label:"Очередь заявок",href:"#curator/applications",active:route==="curator/applications"},
    {label:"Модерация отзывов",href:"#curator/reviews",active:route==="curator/reviews"},
  ]});
  if (role==="student" || role==="curator") sections[sections.length-1].items.push(
    {label:"Уведомления",href:"#notifications",active:route==="notifications",count:notificationsCount});
  return sections;
}
