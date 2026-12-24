import {countApplications, selectQueueRows} from "./applicationWorkspace.js";

const priorities = {returned:0, submitted:1, approved:2, completed:3};

export function selectStudentRows(rows, {status = "", query = "", sort = "newest"} = {}) {
  // Student endpoint contains only the owner's records, with no student profile field.
  const selected = selectQueueRows(rows, {status, query, sort:sort === "oldest" ? "oldest" : "newest"});
  return sort === "attention" ? selected.sort((a,b)=>(priorities[a.status] ?? 4)-(priorities[b.status] ?? 4)) : selected;
}

export function studentNextAction(rows) {
  const {counts} = countApplications(rows);
  if (counts.returned) return {status:"returned", count:counts.returned, title:"Есть заявки, требующие исправлений", text:"Посмотрите замечания куратора и отправьте уточнённую мотивацию.", action:"К исправлениям"};
  if (counts.completed) return {status:"completed", count:counts.completed, title:"Практика подтверждена", text:"Проверьте свои отзывы или заполните анкеты по пройденным практикам.", action:"К отзывам", href:"#reviews"};
  if (counts.approved) return {status:"approved", count:counts.approved, title:"Есть согласованные места", text:"После прохождения практики её результат подтвердит куратор.", action:"К согласованным"};
  if (counts.submitted) return {status:"submitted", count:counts.submitted, title:"Решение за куратором", text:"Следите за текущим статусом. Повторно подавать эти заявки не требуется.", action:"Посмотреть заявки"};
  return null;
}

// A response without the expected identity/state is not enough to claim a write succeeded.
export function confirmedSubmission(saved, {placement, application, motivation}) {
  const expectedPlacement = application?.placement ?? placement;
  return Boolean(saved && Number.isInteger(saved.id) && saved.id > 0 && saved.placement === expectedPlacement &&
    (!application || saved.id === application.id) && saved.status === "submitted" && saved.return_reason === "" &&
    typeof saved.motivation === "string" && saved.motivation === motivation && typeof saved.created_at === "string" && Number.isFinite(Date.parse(saved.created_at)));
}

// Undefined/null is not an authoritative empty history; only an explicit array is.
export function readHistory(events) {
  if (!Array.isArray(events)) return null;
  const seen = new Set();
  const statuses = Object.keys(priorities);
  if (!events.every(event=>event && (Number.isInteger(event.id) || typeof event.id === "string") &&
      !seen.has(event.id) && seen.add(event.id) && statuses.includes(event.status) &&
      typeof event.occurred_at === "string" && Number.isFinite(Date.parse(event.occurred_at)) &&
      (event.reason == null || typeof event.reason === "string") &&
      (event.previous_status == null || event.previous_status === "" || statuses.includes(event.previous_status)) &&
      (event.new_status == null || event.new_status === event.status) &&
      ["comment","motivation","previous_motivation","previous_return_reason"].every(key=>event[key]==null || typeof event[key]==="string"))) return null;
  return [...events].sort((a,b)=>Date.parse(a.occurred_at)-Date.parse(b.occurred_at) || String(a.id).localeCompare(String(b.id),undefined,{numeric:true}));
}
