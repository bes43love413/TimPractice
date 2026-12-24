import {APPLICATION_STAGES,countApplications,selectQueueRows} from "./applicationWorkspace.js";

const actions={return:"returned",approve:"approved",complete:"completed"};

export function confirmedDecision(saved,row,action,reason="") {
  return Boolean(saved && saved.id === row.id && saved.placement === row.placement && saved.status === actions[action] &&
    saved.return_reason === (action === "return" ? reason.trim() : "") && typeof saved.motivation === "string" &&
    typeof saved.created_at === "string" && Number.isFinite(Date.parse(saved.created_at)));
}

export function queueDistribution(rows) {
  const {total,counts}=countApplications(rows);
  const known=Object.values(counts).reduce((a,b)=>a+b,0);
  const groups=APPLICATION_STAGES.map(({value,label})=>({value,label,count:counts[value]}));
  if(total>known) groups.push({value:"other",label:"Другие статусы",count:total-known});
  return {total,groups:groups.map(group=>({...group,percent:total ? group.count/total*100 : 0})),
    reviewing:counts.submitted, waiting:counts.returned, readyToConfirm:counts.approved};
}

export function selectCuratorRows(rows,{period="",query="",status="",sort="oldest"}={},now=new Date()) {
  // Use calendar days in the browser's own timezone, not estimated wait times.
  const days={today:1,week:7,month:30}[period];
  const end=new Date(now); end.setHours(0,0,0,0);end.setDate(end.getDate()+1);
  const from=new Date(end);if(days)from.setDate(from.getDate()-days);
  const scoped=days ? rows.filter(row=>{
    const date=Date.parse(row.created_at);return date>=from.getTime() && date<end.getTime();
  }) : rows;
  const normalized=value=>String(value??"").toLocaleLowerCase("ru").replace(/ё/g,"е");
  const term=normalized(query).trim();
  const exactId=/^[№#]\s*\d+$/.test(term);
  const words=term.split(/\s+/).filter(Boolean);
  const matching=exactId ? scoped : scoped.filter(row=>{
    const fields=[row.student_username,row.placement_title,row.id,row.motivation].map(normalized);
    return words.every(word=>fields.some(field=>field.includes(word)));
  });
  const priority={submitted:0,approved:1,returned:2,completed:3};
  const result=selectQueueRows(matching,{status,query:exactId?term:"",sort:sort==="attention"?"oldest":sort});
  return sort==="attention"?result.sort((a,b)=>(priority[a.status]??4)-(priority[b.status]??4)):result;
}
