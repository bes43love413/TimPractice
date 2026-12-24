export const favoriteKey = "timpractice.favorites.v1";
export const emptyFilters = {query:"", format:"", course:"", payment:"", minPay:"", sort:"catalog", direction:"", district:"", city:"", page:1};
const collator = new Intl.Collator("ru", {sensitivity:"base", numeric:true});
const rubles = new Intl.NumberFormat("ru-RU");
const stars = new Intl.NumberFormat("ru-RU", {maximumFractionDigits:1});

export function money(value) {
  return value == null ? "Оплата не указана" : value === 0 ? "Без оплаты" : rubles.format(value) + " ₽ / мес.";
}
export function canApply(place) {
  return place?.can_apply === true;
}
export function cardTypeLabel(place) {
  if (place?.reference || place?.card_type === "reference") return place.reference?.label || "Справочная карточка";
  if (place?.card_type === "demo") return "Учебное место";
  if (place?.card_type === "vacancy") return "Реальное место";
  return "Тип места не уточнён";
}
export function admissionLabel(place) {
  return place?.admission_label || "Приём не подтверждён";
}
export function courseLabel(value) {
  return value == null ? "Курс не указан" : "С " + value + " курса";
}
export function ratingLabel(average, count) {
  if (average == null || !count) return null;
  const ending = count % 10, tens = count % 100;
  const noun = ending === 1 && tens !== 11 ? "отзыв" : ending >= 2 && ending <= 4 && (tens < 12 || tens > 14) ? "отзыва" : "отзывов";
  return stars.format(average) + " / 5 · " + count + " " + noun;
}
export function listUrl({format, course, payment}) {
  const values = new URLSearchParams();
  if (format) values.set("work_format", format);
  if (course) values.set("course", course);
  if (payment) values.set("payment", payment);
  const query = values.toString();
  return "/api/placements/" + (query ? "?" + query : "");
}
const normalize = text => String(text ?? "").toLocaleLowerCase("ru").replaceAll("ё","е");
function descendingKnown(a, b) {
  return a == null ? (b == null ? 0 : 1) : b == null ? -1 : b - a;
}
export function searchAndSort(places, query, sort) {
  const words = normalize(query).split(/[\s,]+/u).filter(Boolean);
  const result = places.filter(place => {
    const fields = [place.title, place.organization?.name, place.organization?.district, place.organization?.city, place.city, place.direction, place.skills, place.requirements].map(normalize);
    return words.every(word => fields.some(field => field.includes(word)));
  });
  if (sort === "title") result.sort((a,b) => collator.compare(a.title, b.title));
  if (sort === "payment") result.sort((a,b) => descendingKnown(a.stipend_rub, b.stipend_rub));
  if (sort === "rating") result.sort((a,b) => descendingKnown(a.average_rating,b.average_rating) || (b.review_count ?? 0)-(a.review_count ?? 0));
  return result;
}
const isId = n => Number.isSafeInteger(n) && n > 0;
export function parseIds(raw) {
  try {
    const data = JSON.parse(raw);
    return Array.isArray(data) ? [...new Set(data.filter(isId))] : [];
  } catch { return []; }
}
export function readFavorites(getStorage) {
  try { return {ids:parseIds(getStorage().getItem(favoriteKey)), persistent:true}; }
  catch { return {ids:[], persistent:false}; }
}
export function writeFavorites(getStorage, ids) {
  try { getStorage().setItem(favoriteKey, JSON.stringify(ids)); return true; }
  catch { return false; }
}
export function toggleId(ids, id) {
  if (!isId(id)) return ids;
  return ids.includes(id) ? ids.filter(n => n !== id) : [...ids, id];
}
export function compareHash(ids) {
  return (ids.length === 2 || ids.length === 3) && ids.every(isId) && new Set(ids).size === ids.length
    ? "#compare/" + ids.join(",") : null;
}
export function sourceUrl(raw) {
  try {
    const url = new URL(raw);
    return ["https:","http:"].includes(url.protocol) ? url.href : null;
  } catch { return null; }
}
