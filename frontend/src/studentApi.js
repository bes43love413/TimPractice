import {apiErrorMessage} from "./apiErrors.js";

async function payload(response, fallback) {
  const data = await response.json().catch(()=>null);
  if (!response.ok) {
    const message = response.status===409 ? "Учётная запись изменилась. Обновите страницу."
      : apiErrorMessage(data, fallback);
    throw Object.assign(new Error(message), {status: response.status});
  }
  if (data===null) throw Error("Сервер вернул неполные данные.");
  return data;
}

export async function studentRequest(username, path, {method="GET", body, signal}={}) {
  const headers = {"X-Student-Account": encodeURIComponent(username)};
  if (method !== "GET") {
    const csrf = await payload(await fetch("/api/auth/csrf/", {credentials:"same-origin", signal}),
      "Не удалось подтвердить безопасность запроса.");
    if (!csrf.csrf_token) throw Error("Обновите страницу и повторите.");
    if (signal?.aborted) throw new DOMException("Aborted","AbortError");
    headers["X-CSRFToken"] = csrf.csrf_token;
    if (body !== undefined) headers["Content-Type"]="application/json";
  }
  return payload(await fetch(path,{credentials:"same-origin", method, headers, signal,
    ...(body===undefined?{}:{body:JSON.stringify(body)})}),"Не удалось сохранить данные. Повторите запрос.");
}
