import React, {useEffect, useLayoutEffect, useRef, useState} from "react";
import {apiErrorMessage} from "./apiErrors.js";

async function authRequest(path, options = {}) {
  const response = await fetch("/api/auth/" + path + "/", {credentials:"same-origin", ...options});
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(apiErrorMessage(data, "Сервис учётных записей недоступен. Попробуйте ещё раз.", {username:"Логин",password:"Пароль"}));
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

export default function AuthPanel({session, setSession, open, onOpen, onRegister, onClose, afterLogin}) {
  const registering=open==="register";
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
    else if (open && node.open) {setError("");node.querySelector('[name="username"]')?.focus();}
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
    if (registering && values.get("password")!==values.get("confirm")) {setError("Пароли не совпадают.");return;}
    authBusy.current=true;authEpoch.current++;
    setBusy(true);
    try {
      const next = await changeSession(registering?"register":"login", {username:values.get("username"), password:values.get("password")});
      if (next?.authenticated!==true || (registering && next?.user?.role!=="student")) throw new Error("Сервер не подтвердил вход. Повторите попытку.");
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

  return <div className="auth auth-guest" role="group" aria-label="Учётная запись">
    <button ref={guestButton} type="button" aria-haspopup="dialog" aria-expanded={open==="login"} onClick={onOpen}>Вход</button>
    <button className="auth-register" type="button" aria-haspopup="dialog" aria-expanded={registering} onClick={onRegister}>Регистрация</button>
    <dialog ref={dialog} className="cat-login-dialog" aria-labelledby="cat-login-title" onCancel={event=>{event.preventDefault(); close();}} onClick={event=>{if(event.target===event.currentTarget) close();}}>
      <div className="cat-login-body">
        <div className="cat-login-head"><p className="cat-kicker">TimPractice</p><button className="cat-dialog-close" type="button" aria-label="Закрыть окно входа" onClick={close}>×</button></div>
        <h2 id="cat-login-title">{registering?"Создайте аккаунт студента":"Вход в учётную запись"}</h2>
        <p>{registering?"Сохраняйте места, отправляйте заявки и следите за их статусом. Кураторские аккаунты выдаются отдельно.":"Введите логин и пароль от своего аккаунта TimPractice."}</p>
        <form key={registering?"register":"login"} className="cat-login-form" onSubmit={submit}>
          <label>Логин<input name="username" required minLength={registering?3:1} maxLength={150} autoComplete="username"/></label>
          <label>Пароль<input name="password" type="password" required minLength={registering?8:1} maxLength={1024} autoComplete={registering?"new-password":"current-password"}/></label>
          {registering && <><small className="auth-help">Не менее 8 символов. Не используйте простой пароль или имя пользователя.</small><label>Повторите пароль<input name="confirm" type="password" required minLength={8} maxLength={1024} autoComplete="new-password"/></label></>}
          {error && <span role="alert">{error}</span>}
          <button className="cat-primary-link" disabled={busy}>{busy ? (registering?"Создаём…":"Входим…") : registering?"Зарегистрироваться":"Войти"}</button>
        </form>
        <button type="button" className="auth-mode" disabled={busy} onClick={registering?onOpen:onRegister}>{registering?"Уже есть аккаунт? Войти":"Нет аккаунта? Зарегистрироваться"}</button>
      </div>
    </dialog>
  </div>;
}
