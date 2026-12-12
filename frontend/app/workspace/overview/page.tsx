import Link from "next/link";
import { cookies } from "next/headers";
import { Activity, ArrowUpRight, ChevronRight, CircleUserRound, ClipboardCheck, FlaskConical, Layers3, LayoutDashboard, LockKeyhole, PanelLeft, SquareKanban } from "lucide-react";
import { readAccess } from "@/lib/server-access";
import { backendOrigin } from "@/lib/backend-origin.mjs";
import { workerReplayEnabled, workerRunFixtureDirectory } from "@/lib/worker-run-fixture";
import { SessionRefresh } from "../../session-refresh";
import { Reviews, PrivateRun } from "./controls";
import s from "./desk.module.css";

export const metadata = { title: "Research desk | Trade Analysis" };
const root = "/workspace/overview";
const issue = "https://github.com/vitrixLab/trade/issues/51";
const stages = [
  ["Workspace access", "Local preview", "Sign in, open your workspace and check the member role. Production sign-in still needs verification.", "/account"],
  ["Plan reviews", "Demo", "Submit a draft, inspect its source and record a decision. Demo changes stay in this tab.", "/workspace"],
  ["Private worker", "Local preview", "Replay three aligned observations, fit a regression and export evidence with a separate permission. Hosted execution and billing remain open.", root + "?view=private"],
  ["Order costs", "In review", "400,000 local checks passed for both strategies. Independent arithmetic and persistence reviews remain open.", issue],
  ["Historical evaluation", "On hold", "Provider rights, point-in-time data, cutoff checks and independent approval are still required.", issue],
];

function Surface() {
  const point = (x: number, i: number) => {
    const t = i / 32;
    const y = 171 + t * 76 - (92 + 57 * t) * Math.exp(-(((x - 222 - t * 136) / 82) ** 2))
      - 66 * Math.exp(-(((x - 445 + t * 42) / 96) ** 2)) + 18 * Math.sin(x / 42 + t * 5);
    return x + "," + y.toFixed(1);
  };
  return <svg aria-hidden="true" className={s.surface} viewBox="0 0 490 250" preserveAspectRatio="none">
    <defs>
      <linearGradient id="silk"><stop stopColor="#64cc98" stopOpacity="0"/><stop offset=".45" stopColor="#89ecc0"/><stop offset="1" stopColor="#e3f98b"/></linearGradient>
      <pattern id="dots" width="19" height="19" patternUnits="userSpaceOnUse"><circle cx="1" cy="1" r=".9" fill="#d4feca" opacity=".28"/></pattern>
    </defs>
    <rect width="490" height="250" fill="url(#dots)"/>
    {Array.from({length:33}, (_,i) => <polyline key={i} points={Array.from({length:100},(_,j)=>point(j*5,i)).join(" ")}
      stroke="url(#silk)" strokeWidth=".95" opacity={0.36+i/65} fill="none"/>)}
    {[165,285,414].map((x,i) => {
      const y=Number(point(x, i*10+3).split(",")[1]);
      return <g key={x}><path d={`M${x} ${y} V250`} stroke="#cef1b7" opacity=".44" strokeDasharray="3 5"/>
        <circle cx={x} cy={y} r="10" fill="#daff98" opacity=".18"/><circle cx={x} cy={y} r="4" fill="#edffac"/></g>;
    })}
  </svg>;
}

async function memberships() {
  const cookie = (await cookies()).get("trade_web_session");
  if (!cookie) return [];
  const response = await fetch(backendOrigin().origin + "/api/v1/auth/session", {
    headers: { Cookie: "trade_web_session=" + cookie.value }, cache: "no-store", redirect: "error",
    signal: AbortSignal.timeout(6000),
  });
  if (!response.ok) return [];
  return (await response.json()).workspaces as {workspace_id:string;name:string;role:string}[];
}

export default async function Desk({searchParams}:{searchParams:Promise<{workspace?:string;view?:string}>}) {
  const {workspace,view}=await searchParams;
  const access=await readAccess();
  const privateView=Boolean(workspace)||view==="private";
  const progress=view==="progress"&&!privateView;
  const available=Boolean(workerRunFixtureDirectory());
  const teams=privateView && access.role==="user" ? await memberships() : [];
  const team=teams.find(t=>t.workspace_id===workspace);
  const title=privateView?"Private runs":progress?"Development status":"Workspace overview";
  const nav=[
    [LayoutDashboard,"Overview",root,!privateView&&!progress],
    [ClipboardCheck,"Plan reviews","/workspace",false],
    [FlaskConical,"AI research","/research",false],
    [LockKeyhole,"Private runs",root+"?view=private",privateView],
    [SquareKanban,"Development",root+"?view=progress",progress],
  ] as const;
  return <div className={s.shell}>
    <SessionRefresh validFor={access.validFor}/>
    <aside className={s.side}>
      <Link className={s.brand} href="/"><span className="brand-mark"><i/><i/><i/></span>Trade Analysis</Link>
      <div className={s.label}>Workspace</div>
      <nav aria-label="Research desk" className={s.nav}>{nav.map(([Icon,label,href,active])=>
        <Link key={label} href={href} aria-current={active?"page":undefined}><Icon size={18}/>{label}</Link>)}</nav>
      <div className={s.bottom}><Link href={access.role==="user"?"/account":"/login"}><CircleUserRound size={20}/>{access.role==="user"?"My account":"Sign in"}<ArrowUpRight size={15}/></Link></div>
    </aside>
    <div className={s.body}>
      <div className={s.bar}><PanelLeft size={17}/><Link href={root}>Research desk</Link><ChevronRight size={14}/><b>{privateView?"Private runs":progress?"Development":"Overview"}</b>
        <span className={s.tag}><i/>Synthetic data</span></div>
      <main id="main" className={s.main}>
        <div className={s.heading}><h1>{title}</h1>{!privateView&&<Link className={s.action} href={root+"?view=private"}><LockKeyhole size={15}/>Private runs</Link>}</div>
        {privateView ? team ? <PrivateRun key={team.workspace_id} workspace={team.workspace_id} name={team.name} role={team.role}/> :
          <section className={s.box}><h2>{workspace?"Workspace unavailable":"Choose a workspace"}</h2>
            <p>Private jobs use your signed-in membership. Running the model and exporting its evidence require workspace permissions.</p>
            {teams.map(t=><Link key={t.workspace_id} className={s.row} href={root+"?workspace="+encodeURIComponent(t.workspace_id)}>{t.name} · {t.role}<ChevronRight size={16}/></Link>)}
            {!teams.length&&<Link className={s.action} href={access.role==="user"?"/account":"/login"}>Open account <ArrowUpRight size={16}/></Link>}
          </section> : progress ? <section className={s.box}>
            <h2>Week 2 of 4</h2><p>Development snapshot · 12 December 2026 · <a href={issue}>Issue #51 ↗</a></p>
            {stages.map(([name,state,detail,href])=><Link key={name} className={s.row} href={href}>
              <div><strong>{name}</strong><p>{detail}</p></div><span className={s.badge}>{state}</span><ArrowUpRight size={16}/></Link>)}
          </section> : <>
          <div className={s.grid}>
            <section className={s.hero}>
              <Surface/>
              <div className={s.kicker}><Activity size={17}/>Research worker</div>
              <h2>BTC / ETH replay</h2>
              <p>Compare two synthetic price histories at three matching UTC timestamps.</p>
              <Link href={available?"/workspace/worker-runs":root+"?view=private"}>{available?(workerReplayEnabled()?"Open replay":"View example"):"Open private runs"} <ArrowUpRight size={17}/></Link>
            </section>
            <section className={s.sprint}><div><Layers3 size={18}/> Development</div>
              <h2>Week 2 <span>of 4</span></h2><div className={s.track}><i/><i/><i/><i/></div>
              <p>Private worker in local testing. Historical evaluation on hold.</p>
              <Link href={root+"?view=progress"}>View development status <ChevronRight size={16}/></Link>
            </section>
          </div>
          <Reviews/>
          </>}
      </main>
    </div>
  </div>;
}
