import React, {useEffect, useRef, useState} from "react";
import {navigationFor} from "./navigation.js";

export default function SiteNavigation({route, role, favoritesCount, notificationsCount}) {
  const sections=navigationFor(route,role,favoritesCount,notificationsCount);
  const current=sections.flatMap(section=>section.items).find(item=>item.active);
  const [disclosure,setDisclosure]=useState(false);
  const toggle=useRef(null),nav=useRef(null);
  useEffect(()=>{
    // Close the disclosure on Back/Forward, deep-link navigation and account changes.
    setDisclosure(false);
  },[route,role]);
  useEffect(()=>{
    const breakpoint=window.matchMedia("(max-width: 760px)");
    const reset=event=>{if(!event.matches) setDisclosure(false);};
    breakpoint.addEventListener("change",reset);
    return ()=>breakpoint.removeEventListener("change",reset);
  },[]);
  useEffect(()=>{
    if(!disclosure) return;
    function outside(event){
      if(nav.current && !nav.current.contains(event.target)) setDisclosure(false);
    }
    function escape(event){
      if(event.key==="Escape" && window.matchMedia("(max-width: 760px)").matches) {
        setDisclosure(false);toggle.current?.focus();
      }
    }
    document.addEventListener("pointerdown",outside);
    document.addEventListener("keydown",escape);
    return ()=>{
      document.removeEventListener("pointerdown",outside);
      document.removeEventListener("keydown",escape);
    };
  },[disclosure]);
  return <nav className="student-nav site-nav" ref={nav} aria-label="Разделы TimPractice">
    <div className="site-mobile-bar"><span className="site-current">{current?.label || "Личный кабинет"}</span>
      <button ref={toggle} type="button" className="site-menu-toggle" aria-expanded={disclosure} aria-controls="site-nav-links" onClick={()=>setDisclosure(value=>!value)}>
       <svg aria-hidden="true" focusable="false" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round">{disclosure?<path d="m6 6 12 12M6 18 18 6"/>:<path d="M4 6h16M4 12h16M4 18h16"/>}</svg><span>{disclosure?"Закрыть меню":"Разделы"}</span>
      </button></div>
    <div id="site-nav-links" className={"site-nav-links"+(disclosure?" is-open":"")}>
      {sections.map((section,index)=><div key={index} className="site-link-group" role="group" aria-label={section.title||"Открытые разделы"}>
        {section.title&&<p className="site-group-title">{section.title}</p>}
        {section.items.map(item=><a key={item.href} href={item.href} aria-current={item.active?"page":undefined} onClick={()=>{
          if(disclosure && item.active) document.getElementById("main-content")?.focus({preventScroll:true});
          setDisclosure(false);
        }}>{item.label}{item.count>0&&<span className="cat-nav-count">{item.count}</span>}</a>)}
      </div>)}
    </div>
  </nav>;
}
