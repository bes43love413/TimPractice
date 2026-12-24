import {canApply} from "./catalogState.js";

const count = value => Number.isSafeInteger(value) && value>=0 ? value : 0;
const reference = p => Boolean(p.reference || p.card_type==="reference");
const active = p => !reference(p) && canApply(p);
const reviewed = p => count(p.review_count)>0;

export function homeOverview(places, recentIds=[]) {
  const sources = Array.isArray(places) ? places : [];
  const byId = new Map(sources.filter(p => p && Number.isSafeInteger(p.id)).map(p=>[p.id,p]));
  const rows = [...byId.values()];
  const organizations = new Set(rows.map(p=>p.organization?.id).filter(id=>Number.isSafeInteger(id)));
  const directions = new Map();
  for (const p of rows) {
    if (typeof p.direction==="string" && p.direction.trim()) {
      const direction=p.direction.trim();
      directions.set(direction,(directions.get(direction)||0)+1);
    }
  }
  const seen=new Set();
  const referenceHighlights=rows.filter(p=>reference(p)&&!seen.has(p.organization?.id)&&seen.add(p.organization?.id)).slice(0,3);
  return {
    referenceHighlights, total:rows.length, organizations:organizations.size,
    referenceCount:rows.filter(reference).length, openCount:rows.filter(active).length,
    reviews:rows.reduce((sum,p)=>sum+count(p.review_count),0),
    directions:[...directions.entries()].sort((a,b)=>b[1]-a[1]||a[0].localeCompare(b[0],"ru")).slice(0,6),
    featured:[...rows].sort((a,b)=>Number(active(b))-Number(active(a)) || count(b.review_count)-count(a.review_count) || a.id-b.id).slice(0,3),
    reviewed:[...rows].filter(reviewed).sort((a,b)=>count(b.review_count)-count(a.review_count)||a.id-b.id).slice(0,3),
    recent:[...new Set(recentIds)].flatMap(id=>byId.has(id)?[byId.get(id)]:[]).slice(0,3),
  };
}
