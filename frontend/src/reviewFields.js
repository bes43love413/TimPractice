export const questions = [
  ["had_mentor", "Был наставник"],
  ["helped_with_report", "Помогли с отчётом"],
  ["offered_employment", "Предложили работу"],
  ["stayed_employed", "Остался работать"],
];

export const statuses = {pending: "На проверке", returned: "На доработке", published: "Опубликован"};
export const blanks = row => ({
  rating: String(row?.rating ?? ""),
  tasks: row?.tasks ?? "",
  actual_pay_rub: String(row?.actual_pay_rub ?? ""),
  ...Object.fromEntries(questions.map(([key]) => [key, row?.[key] == null ? "" : row[key] ? "yes" : "no"])),
});

export function reviewPayload(form) {
  const rating = Number(form.rating);
  const tasks = form.tasks.trim();
  const raw = form.actual_pay_rub.trim();
  if (!Number.isInteger(rating) || rating < 1 || rating > 5)
    throw Error("Выберите оценку от 1 до 5.");
  if (!tasks || tasks.length > 2000)
    throw Error("Опишите задачи: от 1 до 2000 символов.");
  if (raw && (!/^\d+$/.test(raw) || Number(raw) > 2147483647))
    throw Error("Введите целую сумму от 0 до 2 147 483 647 ₽ или оставьте поле пустым.");
  if (form.stayed_employed === "yes" && form.offered_employment === "no")
    throw Error("Проверьте ответы о предложении работы и трудоустройстве: они противоречат друг другу.");
  const answer = {rating, tasks, actual_pay_rub: raw === "" ? null : Number(raw)};
  for (const [k] of questions) {
    if (!["", "yes", "no"].includes(form[k])) throw Error("Проверьте ответы анкеты.");
    answer[k] = form[k] === "" ? null : form[k] === "yes";
  }
  return answer;
}

export const numberRu = n => new Intl.NumberFormat("ru-RU", {maximumFractionDigits: 2}).format(n);
export const validId = n => Number.isInteger(n) && n > 0;

export const ratingChoices = [
  [1, "Очень плохо", "Практика не оправдала ожиданий."],
  [2, "Скорее плохо", "Было больше сложностей, чем пользы."],
  [3, "Удовлетворительно", "Опыт оказался неоднозначным."],
  [4, "Хорошо", "Практика в основном оправдала ожидания."],
  [5, "Отлично", "Практика полностью оправдала ожидания."],
];
export const ratingDescription = rating => ratingChoices.find(([n]) => String(n) === String(rating))?.[2]
  ?? "Оцените свой опыт в целом. 1 — самая низкая оценка, 5 — самая высокая.";
export const reviewStatusHelp = {
  pending: "Куратор проверяет анкету. До публикации её текст не виден в каталоге.",
  returned: "Исправьте замечания куратора и отправьте анкету повторно.",
  published: "Текст анкеты и оценка уже доступны в каталоге без имени автора.",
};
