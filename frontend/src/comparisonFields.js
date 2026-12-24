import {numberRu} from "./reviewFields.js";

export function defaultSelection(places, initialId) {
  const first = places.find(p => p.id === Number(initialId)) ?? places[0];
  if (!first) return [];
  const second = places.find(p => p.organization.id !== first.organization.id)
    ?? places.find(p => p.id !== first.id);
  return second ? [first.id, second.id] : [first.id];
}

export function remainingOptions(places, selected, index) {
  return places.filter(p => p.id === selected[index] || !selected.includes(p.id));
}

const missing = value => value === null || value === undefined;
const text = value => value || "Не указано";
export const terms = [
  ["Тип карточки", p => p.reference?.label ?? "Учебное место"],
  ["Организация", p => text(p.organization.name)],
  ["Район", p => text(p.organization.district)],
  ["Направление", p => text(p.direction)],
  ["Минимальный курс", p => missing(p.min_course) ? "Не указан" : String(p.min_course)],
  ["Формат", p => text(p.format_label)],
  ["Навыки и темы практики", p => text(p.skills)],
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
