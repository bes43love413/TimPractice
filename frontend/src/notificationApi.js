import {object} from "./reviewsApi.js";
import {apiErrorMessage} from "./apiErrors.js";

export const notificationLimit = 30;
const base = "/api/notifications/";
const isCount = value => Number.isSafeInteger(value) && value >= 0;
const kinds = ["status_changed", "application_submitted", "application_resubmitted"];

export function notificationScope(session) {
  const role = session?.user?.role;
  const username = session?.user?.username;
  return session?.authenticated && typeof username === "string" && username && ["student", "curator"].includes(role)
    ? JSON.stringify([username, role]) : null;
}

function readRow(row) {
  if (!row || !Number.isSafeInteger(row.id) || row.id <= 0 ||
      !Number.isSafeInteger(row.application) || row.application <= 0 ||
      !kinds.includes(row.kind) || typeof row.placement_title !== "string" ||
      typeof row.message !== "string" || typeof row.reason !== "string" ||
      typeof row.is_read !== "boolean" || typeof row.created_at !== "string" ||
      !Number.isFinite(Date.parse(row.created_at)) ||
      (row.is_read ? typeof row.read_at !== "string" || !Number.isFinite(Date.parse(row.read_at)) : row.read_at !== null)) {
    throw Error("Сервер вернул некорректное уведомление.");
  }
  return row;
}

export function readUnreadCount(payload) {
  if (!isCount(payload?.unread_count)) throw Error("Сервер не вернул число непрочитанных.");
  return payload.unread_count;
}

export function readInbox(payload) {
  if (!isCount(payload?.count) || !Array.isArray(payload?.results)) throw Error("Сервер не вернул список уведомлений.");
  return {count: payload.count, unread_count: readUnreadCount(payload), results: payload.results.map(readRow)};
}

export async function notificationCount(signal) {
  return readUnreadCount(await object(base + "unread-count/", signal));
}

export async function listNotifications({unreadOnly=false, offset=0}, signal) {
  const query = new URLSearchParams({limit: String(notificationLimit), offset: String(offset)});
  if (unreadOnly) query.set("unread", "true");
  return readInbox(await object(base + "?" + query, signal));
}

export async function changeNotificationReadState(id, isRead, signal) {
  if (!Number.isSafeInteger(id) || id <= 0 || typeof isRead !== "boolean") {
    throw Error("Неверное уведомление.");
  }
  const {csrf_token} = await object("/api/auth/csrf/", signal);
  if (!csrf_token) throw Error("Не удалось подтвердить сессию. Обновите страницу.");
  const response = await fetch(base + id + "/", {
    credentials: "same-origin", signal, method: "PATCH",
    headers: {"Content-Type": "application/json", "X-CSRFToken": csrf_token},
    body: JSON.stringify({is_read: isRead}),
  });
  const payload = await response.json().catch(() => null);
  if (!response.ok) throw Error(apiErrorMessage(payload, "Не удалось изменить уведомление."));
  const row = readRow(payload);
  if (row.id !== id || row.is_read !== isRead) throw Error("Состояние не подтверждено сервером. Обновите список.");
  return row;
}
