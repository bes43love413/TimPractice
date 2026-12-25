import {canApply, emptyFilters, listUrl, searchAndSort} from "./catalogState.js";
import {matchesCatalogueDirection, normalizeDirectionSelection} from "./officialDirections.js";

export const CATALOG_KEY = "timpractice.catalogFilters.v2";
export const PAGE_SIZE = 6;
const names = new Intl.Collator("ru", {sensitivity:"base", numeric:true});
const trimmed = value => typeof value === "string" ? value.trim() : "";
const input = (value, limit=160) => typeof value === "string" ? value.slice(0, limit) : "";
const amount = value => typeof value === "string" && /^\d{0,10}$/.test(value) && Number(value) <= 2147483647 ? value : "";

export function pagedCatalogUrl(filters) {
  const values = new URLSearchParams(listUrl(filters).split("?")[1] || "");
  for (const [parameter, value] of [["q",trimmed(filters.query)],["direction",filters.direction],
      ["district",filters.district],["city",filters.city],["sort",filters.sort],["min_stipend_rub",filters.minPay]]) {
    if (value) values.set(parameter,value);
  }
  values.set("page", String(filters.page));
  values.set("page_size", String(PAGE_SIZE));
  return "/api/placements/?" + values.toString();
}

export function sanitizeFilters(value) {
  const v = value && typeof value === "object" ? value : {};
  const pick = (k, options) => options.includes(v[k]) ? v[k] : emptyFilters[k];
  return {query:input(v.query,250), format:pick("format",["onsite","hybrid","remote"]),
    course:pick("course",["1","2","3","4","5","6"]), payment:pick("payment",["paid","unpaid","unknown"]),
    sort:pick("sort",["catalog","rating","payment","title"]), minPay:amount(v.minPay), direction:normalizeDirectionSelection(input(v.direction,120)),
    district:input(v.district,100), city:input(v.city,120), page:Number.isSafeInteger(v.page)&&v.page>0&&v.page<=2147483647?v.page:1};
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
  const values = Array.isArray(places) ? places.map(place=>facetValue(place,key)) : places.facets[key];
  return [...new Set([current,...values].filter(Boolean))].sort(names.compare);
}
export function catalogPage(places, filters, size=PAGE_SIZE) {
  if (!Array.isArray(places)) {
    const {results, count, page, pages, page_size} = places;
    const offset = (page-1)*page_size;
    // The server already filtered and sorted the full result set.
    return {items:results,total:count,page,pages,start:results.length?offset+1:0,end:offset+results.length};
  }
  const matches = searchAndSort(places,filters.query,filters.sort).filter(place =>
    ["city","district"].every(key=>!filters[key] || filters[key]===facetValue(place,key)) &&
    (!filters.direction || matchesCatalogueDirection(filters.direction,facetValue(place,"direction"))));
  const total=matches.length, pages=Math.max(1,Math.ceil(total/size));
  const page=Math.min(pages, Math.max(1, Number.isSafeInteger(filters.page)?filters.page:1));
  const start=(page-1)*size;
  return {items:matches.slice(start,start+size),total,page,pages,start:total?start+1:0,end:Math.min(start+size,total)};
}
export function catalogPayload(url, payload) {
  const valid = row => row && Number.isSafeInteger(row.id) && row.id>0 && typeof row.title==="string"
    && row.organization && Number.isSafeInteger(row.organization.id) && row.organization.id>0 && typeof row.organization.name==="string";
  const detail = /^\/api\/placements\/\d+\/$/.test(url);
  const query = new URLSearchParams(url.split("?")[1] || "");
  const paged = !detail && (query.has("page") || query.has("page_size"));
  const integer = (value, min) => Number.isSafeInteger(value) && value>=min;
  const validPage = data => data && integer(data.count,0) && integer(data.page,1)
    && integer(data.pages,1) && integer(data.page_size,1) && data.page<=data.pages
    && Array.isArray(data.results) && data.results.length<=data.page_size && data.results.every(valid)
    && data.facets && ["direction","district","city"].every(key=>Array.isArray(data.facets[key])
      && data.facets[key].every(value=>typeof value==="string"));
  if (detail ? !valid(payload) : paged ? !validPage(payload) : !Array.isArray(payload) || !payload.every(valid))
    throw new Error("Сервер вернул неполные данные каталога. Попробуйте загрузить их ещё раз.");
  return payload;
}
export function applicationAvailability(place) {
  if (place?.reference || place?.card_type === "reference") return "reference";
  // Only an explicit positive decision from the current API opens a form.
  return canApply(place) ? "application" : "closed";
}
