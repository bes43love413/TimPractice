import {useEffect, useRef, useState} from "react";
import {favoriteKey, readFavorites, toggleId, writeFavorites} from "./catalogState.js";
import {studentRequest} from "./studentApi.js";

const getStore = () => window.localStorage;
const initialServer = scope => ({scope, ids:[], loading:true, error:"", pending:[]});
const validId = id => Number.isSafeInteger(id) && id > 0;
const scopeFor = session => !session ? "pending" : !session.authenticated ? "guest"
  : session.user?.role==="student" ? "student:"+session.user.username : "disabled";

// Guest storage is never uploaded or merged into an account's favorites.
export default function useFavorites(session) {
  const scope = scopeFor(session);
  const scopeRef = useRef(scope);
  scopeRef.current = scope;
  const username = session?.user?.username;
  const student = scope.startsWith("student:");
  const [guest,setGuest] = useState(()=>readFavorites(getStore));
  const latestGuest = useRef(guest);
  const [server,setServer] = useState(()=>initialServer(""));
  const latestServer = useRef(server);
  const pending = useRef(new Map());
  const [reload,setReload] = useState(0);

  function acceptGuest(next) {latestGuest.current=next;setGuest(next);}
  function acceptServer(update) {
    const next=typeof update==="function"?update(latestServer.current):update;
    latestServer.current=next;setServer(next);
  }
  useEffect(()=>{
    const sync=event=>{
      if (event.key===favoriteKey || event.key==null) {
        const updated=readFavorites(getStore);
        if(updated.persistent) acceptGuest(updated);
      }
    };
    window.addEventListener("storage",sync);
    return ()=>window.removeEventListener("storage",sync);
  },[]);

  useEffect(()=>{
    if (!student) return;
    const controller=new AbortController();
    const previous=latestServer.current.scope===scope ? latestServer.current.ids : [];
    acceptServer({...initialServer(scope),ids:previous});
    studentRequest(username,"/api/student/favorites/",{signal:controller.signal}).then(data=>{
      if(controller.signal.aborted || scopeRef.current!==scope) return;
      if(!Array.isArray(data.ids) || !data.ids.every(validId)) throw Error("Список избранного не получен.");
      acceptServer({scope,ids:[...new Set(data.ids)],loading:false,error:"",pending:[]});
    }).catch(error=>{
      if(controller.signal.aborted || scopeRef.current!==scope) return;
      acceptServer(state=>({...state,loading:false,error:error.message}));
    });
    const refresh=()=>{if(!pending.current.size) setReload(n=>n+1);};
    window.addEventListener("focus",refresh);
    return ()=>{
      controller.abort();
      pending.current.forEach(request=>request.abort());
      pending.current.clear();
      window.removeEventListener("focus",refresh);
    };
  },[scope,reload]);

  async function toggle(id) {
    if(!validId(id)) return;
    if(scope==="guest") {
      const current=latestGuest.current, disk=current.persistent?readFavorites(getStore):current;
      const ids=toggleId(disk.persistent?disk.ids:current.ids,id);
      acceptGuest({ids,persistent:writeFavorites(getStore,ids)});
      return;
    }
    const current=latestServer.current;
    if(!student || current.scope!==scope || current.loading || current.error || pending.current.has(id)) return;
    const saved=!current.ids.includes(id), controller=new AbortController();
    pending.current.set(id,controller);
    acceptServer(state=>({...state,pending:[...pending.current.keys()]}));
    try {
      const data=await studentRequest(username,"/api/student/favorites/"+id+"/",
        {method:saved?"PUT":"DELETE",body:saved?{}:undefined,signal:controller.signal});
      if(controller.signal.aborted || scopeRef.current!==scope) return;
      if(data.placement!==id || data.saved!==saved) throw Error("Сервер не подтвердил изменение избранного.");
      acceptServer(state=>({...state,ids:saved?[...new Set([...state.ids,id])]:state.ids.filter(item=>item!==id),error:""}));
    } catch(error) {
      if(!controller.signal.aborted && scopeRef.current===scope) acceptServer(state=>({...state,error:error.message}));
    } finally {
      if(pending.current.get(id)===controller) {
        pending.current.delete(id);
        if(scopeRef.current===scope) acceptServer(state=>({...state,pending:[...pending.current.keys()]}));
      }
    }
  }

  if(scope==="guest") return {...guest,mode:"guest",scope,loading:false,error:"",pending:[],toggle};
  if(!student) return {ids:[],persistent:true,mode:scope,scope,loading:scope==="pending",error:"",pending:[],toggle};
  const visible=server.scope===scope?server:initialServer(scope);
  return {...visible,persistent:true,mode:"student",scope,toggle,retry:()=>setReload(n=>n+1)};
}
