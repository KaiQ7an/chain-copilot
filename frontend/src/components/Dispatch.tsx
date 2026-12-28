import { useState } from "react";

type Decision = {id:string; original:string; selected:string; promise_days:number; fee:number; risk:number; base_risk:number; support:number};
type Wave = {end:number; orders:number; reserved:number; budget_before:number; budget_after?:number; slots_before:Record<string,number>; slots_after?:Record<string,number>; reason?:string[]; decisions:Decision[]; status:string};
type Plan = {complete:boolean; waves:Wave[]; loss_cents:number|null; committed_cents:number; mean_risk:number|null};
const keys = ["cp","greedy","protected","protected_greedy","oracle"] as const;
type Key = typeof keys[number];
type Report = Record<Key,Plan> & {day:string; orders:number; config:{budget_cents:number; tiers:Record<string,{slots:number}>}};
const money=(c?:number|null)=> c==null ? "—" : "$"+(c/100).toFixed(2);
const pct=(p:number|null)=>p==null?"—":(p*100).toFixed(2)+"%";

export function Dispatch({zh}:{zh:boolean}){
  const [day,setDay]=useState("2017-10-24");
  const [slots,setSlots]=useState("8");
  const [budget,setBudget]=useState("250");
  const [key,setKey]=useState<Key>("cp");
  const [result,setResult]=useState<Report>();
  const [busy,setBusy]=useState(false);
  const [error,setError]=useState("");
  const labels=zh ? ["按班 CP-SAT","按班贪心","预留 CP-SAT","预留贪心","全天已知 · 参考"] : ["Wave CP-SAT","Wave greedy","Reserve CP-SAT","Reserve greedy","Full day · hindsight"];
  async function run(){
    setBusy(true);setError("");setResult(undefined);
    try{
      const response=await fetch("/api/dispatch/"+day+"?budget="+budget+"&slots="+slots);
      const body=await response.json();
      if(!response.ok) throw Error(String(body.detail));
      setResult(body);setKey("cp");
    } catch(e){setError(String(e))} finally{setBusy(false)}
  }
  const input="rounded-md bg-slate-950 px-2 py-1.5 text-sky-200 border border-slate-700";
  return <section className="rounded-2xl border border-sky-900 bg-slate-900 p-5 text-sm text-slate-200" data-testid="dispatch">
    <h2 className="font-semibold text-lg text-white">{zh?"分班订舱 · 固定原始承诺":"Shift planning · Original deadline held fixed"}</h2>
    <p className="my-2 text-xs leading-relaxed text-slate-300">{zh?"独立实验 · 公开 DataCo，示例费率。风险指发货超出原承诺天数或取消，无法验证签收。每班结束锁定决策，预留量取训练期后续 Same Day 需求的第 90 百分位。":"Independent public DataCo experiment with illustrative rates. Risk means shipping beyond the original promised days or cancellation. Receipt dates are unavailable. Each shift locks its bookings. Reserves use the training 90th percentile of remaining Same Day demand."}</p>
    <form className="flex flex-wrap items-end gap-3 text-xs" onSubmit={e=>{e.preventDefault();void run()}}>
      <label>{zh?"日期":"Day"}<br/><select className={input} value={day} onChange={e=>setDay(e.target.value)}>
        {["2017-10-24","2017-09-11","2017-09-26","2018-01-28"].map(d=><option key={d}>{d}</option>)}
      </select></label>
      <label>{zh?"日预算 USD":"Daily USD"}<br/><input required className={input} type="number" min="0" max="5000" value={budget} onChange={e=>setBudget(e.target.value)}/></label>
      <label>Same Day {zh?"舱位":"slots"}<br/><input required className={input} type="number" min="0" max="100" value={slots} onChange={e=>setSlots(e.target.value)}/></label>
      <button disabled={busy} className="rounded-lg bg-sky-400 px-4 py-2 font-semibold text-slate-950">{busy?"…":zh?"回放三个班次":"Replay shifts"}</button>
    </form>
    {error&&<p role="alert">{error}</p>}
    {result&&<div className="mt-4 text-xs">
      <p className="text-sky-200">{result.day} · {result.orders} {zh?"单":"orders"} · {money(result.config.budget_cents)} · Same Day × {result.config.tiers["Same Day"].slots} · 15% × Sales · 3 / market</p>
      <div className="overflow-x-auto"><table className="my-3 w-full whitespace-nowrap text-left tabular-nums">
        <thead className="text-slate-400"><tr>{(zh?["选择策略","完成情况","已承诺费用","风险","模型损失"]:["Inspect policy","Coverage","Committed","Risk","Model loss"]).map(h=><th className="pr-3" key={h}>{h}</th>)}</tr></thead>
        <tbody>{keys.map((k,i)=>{const p=result[k];return <tr key={k} className={k===key?"bg-sky-950":"border-t border-slate-800"}>
          <td><button className="p-2 text-sky-200 underline" aria-pressed={key===k} data-testid={"plan-"+k} onClick={()=>setKey(k)}>{labels[i]}</button></td>
          <td className={p.complete?"text-emerald-300":"text-amber-200"}>{p.complete?(zh?"完成":"Complete"):(zh?"中止":"Stopped")}</td>
          <td>{money(p.committed_cents)}</td><td>{pct(p.mean_risk)}</td><td>{money(p.loss_cents)}</td>
        </tr>})}</tbody>
      </table></div>
      <div className="grid gap-3 md:grid-cols-3" data-testid="waves">{result[key].waves.map(w=><div key={w.end} className="rounded-lg bg-slate-950 p-3 leading-6">
        <b>{key==="oracle"?"24h":String(w.end).padStart(2,"0")+":59"} · {w.orders} · {w.status}</b>
        <div>{money(w.budget_before)} → {money(w.budget_after)}</div>
        <div>Same Day {w.slots_before["Same Day"]} → {w.slots_after?.["Same Day"]??"—"} · {zh?"预留":"Held"} {w.reserved}</div>
        {w.reason?.map(r=><p className="text-amber-200" key={r}>{r}</p>)}
        {w.decisions.length>0&&<details><summary className="cursor-pointer text-sky-300">{zh?"逐单核对":"Inspect bookings"}</summary>
          <div className="max-h-64 overflow-auto">{w.decisions.map(a=><p className="border-t border-slate-800 py-1" key={a.id}>{a.id} · SLA {a.promise_days}d · {money(a.fee)}<br/>{a.original} → {a.selected}<br/>{pct(a.base_risk)} → {pct(a.risk)} · n={a.support}</p>)}</div>
        </details>}
      </div>)}</div>
    </div>}
  </section>
}
