const fieldNames = {
  rating: "Оценка", tasks: "Задачи", actual_pay_rub: "Оплата", application: "Заявка",
  reason: "Причина возврата", had_mentor: "Наставник", helped_with_report: "Помощь с отчётом",
  offered_employment: "Предложение работы", stayed_employed: "Трудоустройство",
};

async function json(path, options) {
  let res;
  try { res = await fetch(path, {credentials: "same-origin", ...options}); }
  catch (e) {
    if (e.name === "AbortError") throw e;
    throw Error("Нет связи с сервером. Проверьте соединение и попробуйте ещё раз.");
  }
  const data = await res.json().catch(() => null);
  if (!res.ok) {
    const field = data && Object.keys(fieldNames).find(k => data[k]);
    const msg = typeof data?.detail === "string" ? data.detail
      : field ? fieldNames[field] + ": " + [].concat(data[field]).join(" ")
      : res.status === 403 ? "У этой учётной записи нет доступа. Проверьте, под кем вы вошли."
      : "Запрос не выполнен. Обновите список и попробуйте ещё раз.";
    throw Object.assign(Error(msg), {status: res.status});
  }
  if (data === null) throw Error("Сервер вернул неполный ответ. Обновите список.");
  return data;
}

export async function list(path, signal) {
  const data = await json(path, {signal});
  if (!Array.isArray(data)) throw Error("Не удалось прочитать список. Повторите загрузку.");
  return data;
}
export const object = (path, signal) => json(path, {signal});
export async function post(path, body, signal) {
  const session = await json("/api/auth/csrf/", {signal});
  if (!session.csrf_token) throw Error("Не удалось подтвердить сеанс. Обновите страницу.");
  return json(path, {signal, method: "POST", headers: {
    "Content-Type": "application/json", "X-CSRFToken": session.csrf_token,
  }, body: JSON.stringify(body)});
}
