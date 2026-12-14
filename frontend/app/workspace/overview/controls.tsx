"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { ArrowRight, ChevronRight, Download, Play, ShieldCheck } from "lucide-react";
import { planStatus, statusLabels } from "@/lib/demo-plans";
import { useDemoRows } from "../plan-queue";
import s from "./desk.module.css";

export function Reviews() {
  const {rows}=useDemoRows();
  const [filter,setFilter]=useState("all");
  const shown=rows.filter(({progress})=>filter==="all"||planStatus(progress)===filter);
  return <section className={s.queue}>
    <header><h2>Plan reviews</h2><span>Demo</span>
      <select aria-label="Filter plans" value={filter} onChange={e=>setFilter(e.target.value)}>
        <option value="all">All statuses</option>
        {Object.entries(statusLabels).map(([id,label])=><option key={id} value={id}>{label}</option>)}
      </select>
    </header>
    <div className={s.cols}><span>Research plan</span><span>Instrument</span><span>Status</span></div>
    {shown.map(({plan,progress})=>{
      const status=planStatus(progress);
      return <Link key={plan.id} href={"/workspace?plan="+plan.id} className={s.plan}>
        <strong>{plan.title}</strong><span>{plan.evidence.symbol}</span>
        <div><span className={s[status]}><i/>{statusLabels[status]}</span></div><ChevronRight size={16}/>
      </Link>;
    })}
    {!shown.length&&<p className={s.empty}>No plans with this status in this tab.</p>}
    <footer><Link href="/workspace">Open review queue <ArrowRight size={15}/></Link></footer>
  </section>;
}

type Job={job_id:string;state:"queued"|"running"|"failed"|"completed";attempt:number;fixture:string;
  error?:string;result?:{slope:number;intercept:number;model:string}};
function failure(status:number) {
  if (status===403) return "Your workspace has not granted permission for this action.";
  if (status===401) return "Your session expired. Sign in again.";
  if (status===404) return "This run or workspace is no longer available.";
  if (status===429) return "This workspace has reached its run allowance. Wait for a running job to finish, then try again.";
  return "The worker could not be reached. Try again.";
}

export function PrivateRun({workspace,name,role}:{workspace:string;name:string;role:string}) {
  const endpoint="/api/v1/workspaces/"+encodeURIComponent(workspace)+"/pair-runs";
  const key="pair-run:"+workspace;
  const [fixture,setFixture]=useState("synthetic-pair-success");
  const [id,setId]=useState("");
  const [job,setJob]=useState<Job>();
  const [error,setError]=useState("");
  const [saving,setSaving]=useState(false);
  const [refresh,setRefresh]=useState(0);
  const busy=saving||Boolean(id&&!error&&(!job||job.state==="queued"||job.state==="running"));

  useEffect(()=>{
    const controller=new AbortController();
    let timer:number;
    const start=Date.now();
    async function poll(){
      const current=id||sessionStorage.getItem(key);
      if (!current) return;
      try {
        const res=await fetch(endpoint+"/"+encodeURIComponent(current),{cache:"no-store",signal:controller.signal});
        if(!res.ok) throw new Error(failure(res.status));
        const data:Job=await res.json();
        if(controller.signal.aborted) return;
        setJob(data);
        setFixture(data.fixture);
        if(data.state==="queued"||data.state==="running"){
          if(Date.now()-start>60000) setError("Still waiting for the worker. Check the run again later.");
          else timer=window.setTimeout(poll,1200);
        }
      } catch(e) {
        if(!controller.signal.aborted){setJob(undefined);setError((e as Error).message);}
      }
    }
    void poll();
    return ()=>{controller.abort();window.clearTimeout(timer);};
  },[endpoint,id,key,refresh]);

  async function submit(){
    setSaving(true);setError("");setJob(undefined);
    try {
      const pending=key+":"+fixture;
      const requestKey=sessionStorage.getItem(pending)||crypto.randomUUID();
      sessionStorage.setItem(pending,requestKey);
      const res=await fetch(endpoint,{method:"POST",headers:{"Content-Type":"application/json"},
        body:JSON.stringify({fixture,request_key:requestKey})});
      if(!res.ok) throw new Error(failure(res.status));
      const data=await res.json();
      sessionStorage.setItem(key,data.job_id);
      sessionStorage.removeItem(pending);
      setId(data.job_id);
      setRefresh(v=>v+1);
    }catch(e){setError((e as Error).message);}
    finally{setSaving(false);}
  }

  async function download(){
    if(!job) return;
    setError("");
    try {
      const res=await fetch(endpoint+"/"+encodeURIComponent(job.job_id)+"/evidence",{cache:"no-store"});
      if(!res.ok) throw new Error(failure(res.status));
      const url=URL.createObjectURL(await res.blob());
      const a=document.createElement("a");a.href=url;a.download="pair-evidence.json";a.click();
      setTimeout(()=>URL.revokeObjectURL(url),1000);
    }catch(e){setError((e as Error).message);}
  }

  return <section className={s.box}>
    <div className={s.kicker}><ShieldCheck size={16}/>{name} · {role}</div>
    <h2>BTC / ETH regression</h2>
    <p>Verify the archive and fit BTC prices against ETH at three matching times. These synthetic results require human review.</p>
    <div className={s.form}>
      <select disabled={busy} aria-label="Replay input" value={fixture} onChange={e=>setFixture(e.target.value)}>
        <option value="synthetic-pair-success">Verified archive</option>
        <option value="synthetic-replay-failure">Divergent archive · failure test</option>
      </select>
      <button disabled={busy} className={s.action} onClick={submit}><Play size={14}/>{busy?"Waiting for worker…":"Run model"}</button>
    </div>
    <div aria-live="polite">
      {error&&<p role="alert">{error} <button onClick={()=>{setError("");setRefresh(v=>v+1);}}>Refresh status</button></p>}
      {job&&<div className={s.result}>
        <strong>{job.state.toUpperCase()} · Attempt {job.attempt}</strong>
        <p>{job.fixture} · {job.job_id}</p>
        {job.error&&<p>{job.error.replaceAll("_"," ")}</p>}
        {job.result&&<><h2>Slope {job.result.slope.toFixed(4)} · Intercept {job.result.intercept.toFixed(2)}</h2>
          <p>{job.result.model}</p>
          <button className={s.action} onClick={download}><Download size={15}/>Download evidence</button></>}
      </div>}
    </div>
    <Link className={s.row} href={"/workspaces/"+encodeURIComponent(workspace)+"/reviews"}>Workspace review queue <ArrowRight size={16}/></Link>
  </section>;
}
