import {parseIds} from "./catalogState.js";

export const RECENT_LIMIT=8;
const memory=new Map();
const storage=()=>window.sessionStorage;
const prefix="timpractice.shortcuts.v1.";
const integer=id=>Number.isSafeInteger(id) && id>0;

export function readEntry(key,get=storage) {
  try {
    const raw = get().getItem(prefix+key);
    return raw===null ? memory.get(key)??null : raw;
  } catch {return memory.get(key)??null;}
}
export function writeEntry(key,value,get=storage) {
  memory.set(key,value);
  try {get().setItem(prefix+key,value);} catch { /* same-page fallback */ }
}
export function putIds(key,ids,get=storage) {
  writeEntry(key,JSON.stringify([...new Set(ids.filter(integer))]),get);
}
export function getIds(key,get=storage) {return parseIds(readEntry(key,get));}
export function withVisit(ids,id) {
  return integer(id)?[id,...ids.filter(item=>item!==id && integer(item))].slice(0,RECENT_LIMIT):ids;
}
export function markVisited(id) {putIds("recent",withVisit(getIds("recent"),id));}
export function catalogSelection(ids,data) {
  const valid=new Set(data.map(row=>row.id)); return [...new Set(ids.filter(id=>valid.has(id)))].slice(0,3);
}

const norm=value=>value.trim().normalize("NFC").toLocaleLowerCase("ru").replaceAll("ё","е").replace(/\s+/gu," ");
function skillMap(raw) {
  const values=new Map();
  for(const item of String(raw??"").split(/[,;\n]+/u)) {
    const key=norm(item);
    if(key && !values.has(key)) values.set(key,item.trim());
  }
  return values;
}
export function compareSkills(raw,offered) {
  const wanted=skillMap(raw),have=skillMap(offered);
  if (!wanted.size) return null;
  if (!have.size) return "Навыки не указаны";
  const common=[...wanted.keys()].filter(k=>have.has(k)).map(k=>have.get(k));
  return common.length+" из "+wanted.size+(common.length?": "+common.join(", "):"");
}
export function comparisonCsv(places,groups) {
  // Always quote text. Protect spreadsheet applications from treating text as a formula.
  const cell=value=>{
    let text=String(value??"");
    if (/^(?:\s*[=+@-]|[\t\r\n])/.test(text)) text="'"+text;
    return '"'+text.replaceAll('"','""')+'"';
  };
  const rows=[["Группа","Показатель",...places.map(p=>p.title)]];
  for (const [group,items] of groups) for(const {label,values} of items) rows.push([group,label,...values]);
  return "\uFEFF"+rows.map(row=>row.map(cell).join(";")).join("\r\n")+"\r\n";
}
export function downloadComparison(places,groups) {
  const blob=new Blob([comparisonCsv(places,groups)],{type:"text/csv;charset=utf-8"});
  const url=URL.createObjectURL(blob), link=document.createElement("a");
  link.href=url;link.download="timpractice-comparison-"+places.map(p=>p.id).join("-")+".csv";
  document.body.append(link);link.click();link.remove();setTimeout(()=>URL.revokeObjectURL(url),2000);
}
export function printComparison() {
  const root=document.documentElement;
  const done=()=>root.classList.remove("pc-print");
  root.classList.add("pc-print");
  window.addEventListener("afterprint",done,{once:true});
  try {window.print();} catch (error) {window.removeEventListener("afterprint",done);done();throw error;}
}
