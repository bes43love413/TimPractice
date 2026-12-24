import {numberRu} from "./reviewFields.js";
import {admissionLabel, cardTypeLabel} from "./catalogState.js";

export function defaultSelection(places, initialId) {
  const requested = String(initialId ?? "").split(",")
    .filter(value => /^\d+$/.test(value))
    .map(Number);
  const valid = [...new Set(requested)].filter(id => places.some(p => p.id === id)).slice(0, 3);
  if (valid.length >= 2) return valid;
  const first = places.find(p => p.id === valid[0]) ?? places[0];
  if (!first) return [];
  const second = places.find(p => p.id !== first.id && p.organization.id !== first.organization.id)
    ?? places.find(p => p.id !== first.id);
  return second ? [first.id, second.id] : [first.id];
}

export function remainingOptions(places, selected, index) {
  return places.filter(p => p.id === selected[index] || !selected.includes(p.id));
}

// Missing or pending data must stay visible; comparing known display values is safe
// only when every selected place has actually provided its value.
export function shouldShowComparisonRow(values, onlyDifferences, pending = false) {
  return !onlyDifferences || pending || new Set(values).size > 1;
}

const missing = value => value === null || value === undefined;
const text = value => value || "Не указано";
export const terms = [
  ["Тип карточки", cardTypeLabel],
  ["Приём заявок", admissionLabel],
  ["Организация", p => text(p.organization.name)],
  ["Город / населённый пункт", p => text(p.organization.city)],
  ["Район", p => text(p.organization.district)],
  ["Направление", p => text(p.direction)],
  ["Минимальный курс", p => missing(p.min_course) ? "Не указан" : String(p.min_course)],
  ["Формат", p => text(p.format_label)],
  ["Навыки и темы практики", p => text(p.skills)],
  ["Дополнительные требования", p => text(p.requirements)],
  ["Предлагаемая оплата в месяц", p => missing(p.stipend_rub) ? "Не указана"
    : p.stipend_rub === 0 ? "Без оплаты (0 ₽)" : numberRu(p.stipend_rub) + " ₽"],
];

function percentage(counts) {
  if (!counts || !counts.answered || missing(counts.percent)) return "Нет ответов";
  return numberRu(counts.percent) + " % (" + counts.yes + " из " + counts.answered + ")";
}

export const metrics = [
  ["Опубликовано отзывов", s => String(s.review_count)],
  ["Средняя оценка", s => missing(s.average_rating) ? "Нет оценок" : numberRu(s.average_rating) + " из 5"],
  ["Средняя оплата по отзывам", s => !s.pay_answer_count || missing(s.average_pay_rub) ? "Нет ответов"
    : numberRu(s.average_pay_rub) + " ₽ (ответов: " + s.pay_answer_count + ")"],
  ["Был наставник", s => percentage(s.had_mentor)],
  ["Помогли с отчётом", s => percentage(s.helped_with_report)],
  ["Предложили работу", s => percentage(s.offered_employment)],
  ["Остались работать", s => percentage(s.stayed_employed)],
];
