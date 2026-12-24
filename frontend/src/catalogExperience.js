import {emptyFilters, searchAndSort} from "./catalogState.js";

export const CATALOG_KEY = "timpractice.catalogFilters.v2";
export const PAGE_SIZE = 6;
const names = new Intl.Collator("ru", {sensitivity:"base", numeric:true});
const trimmed = value => typeof value === "string" ? value.trim() : "";
const input = (value, limit=160) => typeof value === "string" ? value.slice(0, limit) : "";

export function sanitizeFilters(value) {
  const v = value && typeof value === "object" ? value : {};
  const pick = (k, options) => options.includes(v[k]) ? v[k] : emptyFilters[k];
  return {query:input(v.query,250), format:pick("format",["onsite","hybrid","remote"]),
    course:pick("course",["1","2","3","4","5","6"]), payment:pick("payment",["paid","unpaid","unknown"]),
    sort:pick("sort",["catalog","rating","payment","title"]), direction:input(v.direction),
    district:input(v.district), city:input(v.city), page:Number.isSafeInteger(v.page)&&v.page>0?v.page:1};
}
export function readCatalogFilters(storage) {
  try {return sanitizeFilters(JSON.parse(storage().getItem(CATALOG_KEY)));} catch {return sanitizeFilters(null);}
}
export function saveCatalogFilters(storage, filters) {
  try {storage().setItem(CATALOG_KEY, JSON.stringify(sanitizeFilters(filters)));} catch { /* still available in the active app */ }
}
export function nextFilters(previous, update) {
  const next = sanitizeFilters(typeof update === "function" ? update(previous) : update);
  if (Object.keys(next).some(key=>key!=="page" && next[key]!==previous[key])) next.page=1;
  return next;
}
export function facetValue(place, key) {
  if (key === "direction") return trimmed(place.direction);
  if (key === "district") return trimmed(place.organization?.district);
  if (key === "city") return trimmed(place.organization?.city) || trimmed(place.city);
  return "";
}
export function facetOptions(places, key, current="") {
  return [...new Set([current,...places.map(place=>facetValue(place,key))].filter(Boolean))].sort(names.compare);
}
export function catalogPage(places, filters, size=PAGE_SIZE) {
  const matches = searchAndSort(places,filters.query,filters.sort).filter(place =>
    ["city","district","direction"].every(key=>!filters[key] || filters[key]===facetValue(place,key)));
  const total=matches.length, pages=Math.max(1,Math.ceil(total/size));
  const page=Math.min(pages, Math.max(1, Number.isSafeInteger(filters.page)?filters.page:1));
  const start=(page-1)*size;
  return {items:matches.slice(start,start+size),total,page,pages,start:total?start+1:0,end:Math.min(start+size,total)};
}
export function catalogPayload(url, payload) {
  const valid = row => row && Number.isSafeInteger(row.id) && row.id>0 && typeof row.title==="string"
    && row.organization && Number.isSafeInteger(row.organization.id) && row.organization.id>0 && typeof row.organization.name==="string";
  const detail = /^\/api\/placements\/\d+\/$/.test(url);
  if (detail ? !valid(payload) : !Array.isArray(payload) || !payload.every(valid))
    throw new Error("Сервер вернул неполные данные каталога. Попробуйте загрузить их ещё раз.");
  return payload;
}
export function applicationAvailability(place) {
  if (place.reference || place.card_type === "reference") return "reference";
  // The current server explicitly supplies can_apply. Do not show a form for closed listings.
  if ("can_apply" in place) return place.can_apply === true && place.accepts_applications !== false ? "application" : "closed";
  return place.accepts_applications === false || place.card_type ? "closed" : "application";
}
