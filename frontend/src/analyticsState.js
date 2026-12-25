const count = n => Number.isSafeInteger(n) && n >= 0;
const percentage = (n,total) => total ? Math.round(1000*n/total)/10 : null;

function rowsMatch(rows,total,key,labelKey) {
  if (!Array.isArray(rows) || new Set(rows.map(row=>row?.[key])).size !== rows.length) return false;
  return rows.every(row=>row && count(row.count) && row.count<=total &&
    (labelKey === "direction" ? row.direction===null || typeof row.direction==="string" && row.direction.trim().length>0
      : typeof row[key]==="string" && row[key].length>0 && typeof row[labelKey]==="string" && row[labelKey].length>0) &&
    row.percent===percentage(row.count,total)) && rows.reduce((sum,row)=>sum+row.count,0)===total;
}

export function checkedAnalytics(data) {
  if (!data || data.scope!=="all" || !count(data.application_count) || !count(data.completed_count) ||
      data.completed_count>data.application_count || !count(data.review_count) ||
      !rowsMatch(data.statuses,data.application_count,"status","label") ||
      !rowsMatch(data.directions,data.application_count,"direction","direction") ||
      !rowsMatch(data.review_statuses,data.review_count,"status","label") ||
      data.statuses.find(row=>row.status==="completed")?.count!==data.completed_count) {
    throw Error("Сервер вернул неполные показатели. Повторите загрузку.");
  }
  return data;
}

const ru = new Intl.NumberFormat("ru-RU", {maximumFractionDigits:1});
export const percentLabel = value => value === null ? "—" : ru.format(value) + " %";
export const completedShare = snapshot => percentage(snapshot.completed_count,snapshot.application_count);
