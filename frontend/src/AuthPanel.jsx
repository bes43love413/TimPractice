import React, {useEffect, useState} from "react";
import {apiErrorMessage} from "./apiErrors.js";

async function authRequest(path, options = {}) {
  const response = await fetch("/api/auth/" + path + "/", {credentials:"same-origin", ...options});
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(apiErrorMessage(data, "Сервис входа недоступен. Попробуйте ещё раз."));
  return data;
}

async function changeSession(action, credentials) {
  const {csrf_token} = await authRequest("csrf");
  const headers = {"X-CSRFToken": csrf_token};
  const options = {method:"POST", headers};
  if (credentials) {
    headers["Content-Type"] = "application/json";
    options.body = JSON.stringify(credentials);
  }
  return authRequest(action, options);
}

const roleNames = {student:"Студент", curator:"Куратор"};

export default function AuthPanel({session, setSession}) {
  const [busy, setBusy] = useState(false);
  const [open, setOpen] = useState(false);
  const [error,setError] = useState("");
  useEffect(() => {
    const controller = new AbortController();
    authRequest("session", {signal:controller.signal}).then(setSession).catch(error => {
      if (error.name !== "AbortError") setSession({authenticated:false});
    });
    return () => controller.abort();
  }, [setSession]);
  if (!session) return <p className="auth-loading" role="status">Проверяем вход…</p>;

  async function submit(event) {
    event.preventDefault();
    const form = event.currentTarget;
    const values = new FormData(form);
    setError("");
    setBusy(true);
    try {
      setSession(await changeSession("login", {username:values.get("username"), password:values.get("password")}));
      form.reset();
      setOpen(false);
    } catch (error) {
      setError(error instanceof TypeError ? "Сервер не отвечает." : error.message);
    } finally {
      setBusy(false);
    }
  }

  async function signOut() {
    setError("");
    setBusy(true);
    try {
      setSession(await changeSession("logout"));
    } catch (error) {
      setError(error instanceof TypeError ? "Сервер не отвечает." : error.message);
    } finally {
      setBusy(false);
    }
  }

  if (session.authenticated) return <div className="auth" role="group" aria-label="Учётная запись">
    <span className="role">{roleNames[session.user.role] || "Роль не назначена"}</span>
    <span className="username">{session.user.username}</span>
    <button type="button" disabled={busy} onClick={signOut}>Выйти</button>
    {error && <span role="alert">{error}</span>}
  </div>;

  return <div className="auth" role="group" aria-label="Учётная запись">
    <button type="button" aria-expanded={open} onClick={() => {setOpen(v=>!v); setError("");}}>Вход</button>
    {open && <form className="login" onSubmit={submit}>
      <label>Логин<input name="username" required maxLength={150} autoComplete="username"/></label>
      <label>Пароль<input name="password" type="password" required maxLength={1024} autoComplete="current-password"/></label>
      <button disabled={busy}>Войти</button>
      {error && <span role="alert">{error}</span>}
    </form>}
  </div>;
}
