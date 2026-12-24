import React, {useEffect, useLayoutEffect, useRef, useState} from "react";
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

export default function AuthPanel({session, setSession, open, onOpen, onClose, afterLogin}) {
  const [busy, setBusy] = useState(false);
  const dialog = useRef(null);
  const guestButton = useRef(null);
  const focusAfterSignOut = useRef(false);
  const [error,setError] = useState("");
  const authBusy=useRef(false), authEpoch=useRef(0);
  useEffect(() => {
    let controller;
    function refresh() {
      if(authBusy.current) return;
      controller?.abort();
      const request=new AbortController();controller=request;
      const epoch=authEpoch.current;
      authRequest("session",{signal:request.signal}).then(next=>{
        if(!request.signal.aborted&&epoch===authEpoch.current) setSession(previous=>
          previous?.authenticated===next.authenticated&&previous?.user?.username===next.user?.username
            &&previous?.user?.role===next.user?.role?previous:next);
      }).catch(error=>{
        if(error.name!=="AbortError"&&!request.signal.aborted&&epoch===authEpoch.current)
          setSession(previous=>previous||{authenticated:false});
      });
    }
    refresh();
    window.addEventListener("focus",refresh);
    return ()=>{controller?.abort();window.removeEventListener("focus",refresh);};
  }, [setSession]);
  useEffect(() => {
    const node = dialog.current;
    if (!node) return;
    if (open && !node.open) {
      setError("");
      node.showModal();
      node.querySelector('[name="username"]')?.focus();
    } else if (!open && node.open) node.close();
  }, [open, session?.authenticated]);
  useLayoutEffect(() => {
    if (!session?.authenticated && focusAfterSignOut.current && guestButton.current) {
      focusAfterSignOut.current = false;
      guestButton.current.focus({preventScroll:true});
    }
  }, [session?.authenticated]);
  function close() {
    dialog.current?.close();
    onClose();
  }
  if (!session) return <p className="auth-loading" role="status">Проверяем вход…</p>;

  async function submit(event) {
    event.preventDefault();
    const form = event.currentTarget;
    const values = new FormData(form);
    setError("");
    authBusy.current=true;authEpoch.current++;
    setBusy(true);
    try {
      const next = await changeSession("login", {username:values.get("username"), password:values.get("password")});
      form.reset();
      close();
      setSession(next);
      afterLogin();
    } catch (error) {
      setError(error instanceof TypeError ? "Сервер не отвечает." : error.message);
    } finally {
      authBusy.current=false;authEpoch.current++;
      setBusy(false);
    }
  }

  async function signOut() {
    setError("");
    authBusy.current=true;authEpoch.current++;
    setBusy(true);
    try {
      const next = await changeSession("logout");
      focusAfterSignOut.current = !next.authenticated;
      setSession(next);
    } catch (error) {
      setError(error instanceof TypeError ? "Сервер не отвечает." : error.message);
    } finally {
      authBusy.current=false;authEpoch.current++;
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
    <button ref={guestButton} type="button" aria-haspopup="dialog" aria-expanded={open} onClick={onOpen}>Вход</button>
    <dialog ref={dialog} className="cat-login-dialog" aria-labelledby="cat-login-title" onCancel={event=>{event.preventDefault(); close();}} onClick={event=>{if(event.target===event.currentTarget) close();}}>
      <div className="cat-login-body">
        <div className="cat-login-head"><p className="cat-kicker">TimPractice</p><button className="cat-dialog-close" type="button" aria-label="Закрыть окно входа" onClick={close}>×</button></div>
        <h2 id="cat-login-title">Вход в учётную запись</h2><p>Введите данные своего учебного аккаунта.</p>
        <form className="cat-login-form" onSubmit={submit}>
          <label>Логин<input name="username" required maxLength={150} autoComplete="username"/></label>
          <label>Пароль<input name="password" type="password" required maxLength={1024} autoComplete="current-password"/></label>
          {error && <span role="alert">{error}</span>}
          <button className="cat-primary-link" disabled={busy}>{busy ? "Входим…" : "Войти"}</button>
        </form>
      </div>
    </dialog>
  </div>;
}
