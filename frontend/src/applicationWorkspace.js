/** Status labels reflect the server-side application lifecycle. */
export const APPLICATION_STAGES = [
  {value: "submitted", label: "На рассмотрении", summary: "Ожидают решения"},
  {value: "returned", label: "На доработке", summary: "Нужны исправления"},
  {value: "approved", label: "Согласована", summary: "Место согласовано"},
  {value: "completed", label: "Практика подтверждена", summary: "Практика пройдена"},
];

export const STATUS_LABELS = Object.fromEntries(APPLICATION_STAGES.map(item => [item.value, item.label]));

const journeys = new Map([
  ["submitted", {steps: ["Заявка подана", "Проверка куратором", "Итог практики"], current: 1,
    next: "Заявка у куратора. Дополнять её сейчас не нужно."}],
  ["returned", {steps: ["Исправление заявки", "Повторная проверка", "Итог практики"], current: 0,
    next: "Прочитайте замечание, уточните мотивацию и отправьте эту же заявку повторно."}],
  ["approved", {steps: ["Заявка подана", "Место согласовано", "Итог практики"], current: 2,
    next: "Место согласовано. После практики куратор может подтвердить её прохождение."}],
  ["completed", {steps: ["Заявка подана", "Место согласовано", "Практика пройдена"], current: null,
    next: "Практика подтверждена. Свою анкету можно заполнить или посмотреть в разделе отзывов."}],
]);

export function getApplicationJourney(status) {
  return journeys.get(status) ?? null;
}

export function countApplications(rows) {
  const counts = Object.fromEntries(APPLICATION_STAGES.map(({value}) => [value, 0]));
  for (const row of rows) {
    if (Object.hasOwn(counts, row.status)) counts[row.status]++;
  }
  return {total: rows.length, counts};
}

const normalize = value => String(value ?? "").toLocaleLowerCase("ru").replace(/ё/g, "е");
const byStudent = new Intl.Collator("ru", {sensitivity: "base", numeric: true});

function compareTime(a, b, newestFirst) {
  const da = Date.parse(a.created_at), db = Date.parse(b.created_at);
  if (Number.isNaN(da) !== Number.isNaN(db)) return Number.isNaN(da) ? 1 : -1;
  return ((da - db || a.id - b.id) * (newestFirst ? -1 : 1));
}

/** Receives the complete authenticated curator snapshot, never a status-page subset. */
export function selectQueueRows(rows, {status = "", query = "", sort = "oldest"} = {}) {
  const term = normalize(query).trim();
  const id = term.match(/^[№#]\s*(\d+)$/u);
  const words = term.split(/\s+/u).filter(Boolean);
  return rows.filter(row => {
    if (status && row.status !== status) return false;
    if (id) return String(row.id) === id[1];
    const fields = [normalize(row.student_username), normalize(row.placement_title), String(row.id)];
    return words.every(word => fields.some(field => field.includes(word)));
  }).sort((a, b) => sort === "student"
    ? byStudent.compare(a.student_username ?? "", b.student_username ?? "") || compareTime(a, b, false)
    : compareTime(a, b, sort === "newest"));
}

/** A decision response omits the private username returned by the curator's authenticated GET. */
export function replaceQueueRow(rows, updated) {
  return rows.map(row => row.id === updated.id ? {...row, ...updated} : row);
}

// Include a version only when the server provided a real history array.
export function applicationVersion(row) {
  if (!Array.isArray(row?.history) || row.history.some(event=>!Number.isSafeInteger(event?.id) || event.id<=0)) return {};
  return {expected_event_id:row.history.length ? Math.max(...row.history.map(event=>event.id)) : null};
}
