"use client";
import {useCallback, useEffect, useRef, useState} from "react";
import {api, evidenceAnswer, validPipeline, scenarioBody, type Snapshot, type Health, type Quality, type Intelligence, type Twin, type Fault} from "../lib/atlas";

const initial: Snapshot = {health: null, quality: null, intelligence: null, twin: null};
const display = (status: string) => status.replaceAll("_", " ");
const ms = (value: number) => value.toLocaleString("en-US", {maximumFractionDigits: 1}) + " ms";
function Status({value}: {value: string}) {
  const kind = /^(up|normal|recovered|ready|no_action)$/.test(value) ? "good" : /^(down|anomaly|denied|rolled_back)$/.test(value) ? "bad" : "neutral";
  return <span className={"status "+kind}><span aria-hidden="true" className="dot"/>{display(value)}</span>;
}

export default function Dashboard() {
  const [snapshot, setSnapshot] = useState<Snapshot>(initial);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [pipeline, setPipeline] = useState("orders");
  const [selected, setSelected] = useState("orders");
  const [question, setQuestion] = useState("");
  const [asked, setAsked] = useState("");
  const [answer, setAnswer] = useState("");
  const [busy, setBusy] = useState(false);
  const [simBusy, setSimBusy] = useState(false);
  const [fault, setFault] = useState<Fault>("outage");
  const [lastRefresh, setLastRefresh] = useState<string | null>(null);
  const request = useRef(0);

  const refresh = useCallback(async (name: string) => {
    const id = ++request.current;
    setBusy(true);
    const outcomes = await Promise.allSettled([
      api<Health>("health"), api<Quality>("quality"), api<Intelligence>("intelligence/"+encodeURIComponent(name)),
    ]);
    if (id !== request.current) return;
    const err: Record<string, string> = {};
    ["health", "quality", "intelligence"].forEach((key, index) => {
      const result = outcomes[index];
      if (result.status === "rejected") err[key] = result.reason instanceof Error ? result.reason.message : "Request failed";
    });
    setSnapshot(old => ({...old, health: outcomes[0].status === "fulfilled" ? outcomes[0].value : null,
      quality: outcomes[1].status === "fulfilled" ? outcomes[1].value : null,
      intelligence: outcomes[2].status === "fulfilled" ? outcomes[2].value : null}));
    setErrors(old => ({...old, health: "", quality: "", intelligence: "", ...err}));
    setLastRefresh(new Date().toLocaleTimeString());
    setBusy(false);
  }, []);

  useEffect(() => { void refresh(selected); }, [refresh, selected]);

  async function simulate(approved = false) {
    setSimBusy(true);
    setErrors(old => ({...old,twin:""}));
    setSnapshot(old => ({...old,twin:null}));
    try {
      const twin = await api<Twin>("twin", {method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify(scenarioBody(fault, approved))});
      setSnapshot(old => ({...old,twin}));
    } catch (error) {
      setErrors(old => ({...old,twin: error instanceof Error ? error.message : "Simulation failed"}));
    } finally {setSimBusy(false);}
  }
  function ask(value: string) {
    if (!value.trim()) return;
    setAsked(value.trim());
    setAnswer(evidenceAnswer(value, snapshot));
    setQuestion("");
  }
  const {health, quality, intelligence, twin} = snapshot;
  const values = intelligence?.forecast.predictions ?? [];
  const max = Math.max(1, intelligence?.forecast.threshold ?? 0, ...values);
  return (
    <div className="shell">
      <aside className="sidebar">
        <a className="brand" href="#overview" aria-label="ATLAS AI home"><span className="brand-mark">A</span><span>ATLAS<span className="brand-ai"> AI</span><small>COMMAND CENTER</small></span></a>
        <nav aria-label="Dashboard sections">
          <a href="#overview"><span>◫</span> Overview</a>
          <a href="#intelligence"><span>↗</span> Intelligence</a>
          <a href="#digital-twin"><span>◇</span> Digital twin</a>
          <a href="#copilot"><span>✦</span> Copilot</a>
        </nav>
        <div className="sidebar-footer"><span className="dot accent"/><div>Local development<small>Simulation only</small></div></div>
      </aside>
      <main>
        <header className="top"><div><p className="eyebrow">Infrastructure operations</p><h1>Command center</h1></div><div className="header-actions"><Status value={health?.status ?? "unknown"}/><button className="button secondary" onClick={()=>void refresh(selected)} disabled={busy}>{busy ? "Refreshing…" : "Refresh"}</button></div></header>
        <p className="subtle">Readiness, data quality, predictive signals and safe recovery simulation.</p>
        <div className="meta"><span className="dot accent"/> {lastRefresh ? "Last checked "+lastRefresh : "Connecting to ATLAS API"} <span className="sim-label">No production actions</span></div>

        <section id="overview" aria-labelledby="overview-title">
          <div className="section-title"><h2 id="overview-title">Infrastructure overview</h2><span className="muted">Live API</span></div>
          {errors.health && <p className="error" role="alert">Readiness: {errors.health}</p>}
          {errors.quality && <p className="error" role="alert">Quality: {errors.quality}</p>}
          <div className="kpis">{[["Accepted events", quality?.accepted, "good"],["Rejected events", quality?.rejected, "bad"],["Quarantined", quality?.quarantined, "neutral"]].map(([label,value,tone])=><article className="panel kpi" key={label}><p>{label}</p><strong className={String(tone)}>{typeof value === "number" ? value.toLocaleString() : "—"}</strong><small>Durable ledger</small></article>)}
          <article className="panel kpi"><p>Dependency checks</p><strong>{health ? Object.values(health.checks).filter(v=>v==="up").length+" / "+Object.keys(health.checks).length : "—"}</strong><small>Healthy / configured</small></article></div>
          <article className="panel dependencies"><h3>Service readiness</h3>{health ? <div className="dependency-grid">{Object.entries(health.checks).map(([name,value])=><div key={name}><span>{name}</span><Status value={value}/></div>)}</div> : <p className="muted">No readiness data available.</p>}</article>
        </section>

        <section id="intelligence" aria-labelledby="intelligence-title">
          <div className="section-title"><h2 id="intelligence-title">Pipeline intelligence</h2><span className="muted">Read-only analysis</span></div>
          <article className="panel">
            <form className="query" onSubmit={event=>{event.preventDefault();if(validPipeline(pipeline)){if(pipeline===selected)void refresh(selected);else setSelected(pipeline);}}}>
              <label htmlFor="pipeline">Pipeline identifier</label><div className="input-row"><input id="pipeline" value={pipeline} maxLength={64} onChange={event=>setPipeline(event.target.value)} placeholder="orders" /><button className="button primary" disabled={!validPipeline(pipeline)||busy}>Analyze</button></div>
            </form>
            {errors.intelligence && <p className="error" role="alert">{errors.intelligence}</p>}
            {intelligence ? <>
              <div className="metric-row"><div><p>Observations</p><strong>{intelligence.observations}</strong></div><div><p>Detection</p><Status value={intelligence.detection.status}/></div><div><p>Baseline</p><strong>{intelligence.detection.baseline === undefined ? "—" : ms(intelligence.detection.baseline)}</strong></div><div><p>Forecast MAE</p><strong>{intelligence.forecast.residual_mae === undefined ? "—" : ms(intelligence.forecast.residual_mae)}</strong></div></div>
              <h3>Latency forecast <span className="muted">· next observation indices</span></h3>
              {values.length ? <><div className="chart" role="img" aria-label={"Predicted latency "+values.map(ms).join(", ")}>{values.map((v,i)=><div className="bar-col" key={i}><span>{ms(v)}</span><div className="bar-track"><div className="bar" style={{height:Math.max(1,v/max*100)+"%"}}/></div><small>+{i+1}</small></div>)}</div><p className="muted">Threshold {intelligence.forecast.threshold === undefined ? "—" : ms(intelligence.forecast.threshold)} · crossing {intelligence.forecast.threshold_crossing ? "predicted" : "not predicted"}. Linear trend, not probability.</p></> : <div className="empty">Not enough accepted events to forecast. Add observations through the ingestion API.</div>}
            </> : <div className="empty">Pipeline analysis unavailable.</div>}
          </article>
        </section>

        <section id="digital-twin" aria-labelledby="twin-title">
          <div className="section-title"><h2 id="twin-title">Digital twin</h2><span className="sim-label">Synthetic scenario</span></div>
          <article className="panel">
            <div className="sim-controls"><div><label htmlFor="fault">Controlled fault</label><select id="fault" value={fault} disabled={simBusy} onChange={e=>{setFault(e.target.value as Fault);setSnapshot(old=>({...old,twin:null}));}}><option value="outage">Database outage</option><option value="surge">Database load surge</option></select></div><button className="button primary" disabled={simBusy} onClick={()=>void simulate()}>{simBusy ? "Simulating…" : "Run scenario"}</button></div>
            <p className="muted">Database → ingestion. The recovery graph acts only on this synthetic state.</p>
            {errors.twin && <p className="error" role="alert">{errors.twin}</p>}
            {twin && <><div className="metric-row"><div><p>Hypothesis</p><strong>{twin.candidates[0]?.candidate ?? "None"}</strong></div><div><p>Proposed action</p><strong>{display(twin.proposal.action)}</strong></div><div><p>Outcome</p><Status value={twin.recovery.status}/></div></div>
            <div className="comparison">{Object.entries(twin.before).map(([name,before])=><div className="comparison-card" key={name}><h3>{name}</h3><div><small>Before</small><Status value={before.available?"up":"down"}/><strong>{ms(before.latency_ms)}</strong></div><div><small>After</small><Status value={twin.after[name].available?"up":"down"}/><strong>{ms(twin.after[name].latency_ms)}</strong></div></div>)}</div>
            {twin.recovery.status==="approval_required" && <button className="button secondary" onClick={()=>void simulate(true)} disabled={simBusy||fault!=="surge"}>Approve simulated scaling and rerun</button>}</>}
          </article>
        </section>

        <section id="copilot" aria-labelledby="copilot-title">
          <div className="section-title"><h2 id="copilot-title">Operations copilot</h2><span className="muted">Local evidence assistant</span></div>
          <article className="panel copilot"><p>Ask about the latest API responses. The assistant uses deterministic evidence summaries, not a hosted language model.</p>
          <div className="suggestions">{["Is the system healthy?","Explain the latency forecast","Summarize data quality","Explain recovery"].map(q=><button className="button secondary" key={q} onClick={()=>ask(q)}>{q}</button>)}</div>
          {asked && <div className="answer" aria-live="polite"><strong>{asked}</strong><p>{answer}</p><small>Based on data available at the time of this answer.</small></div>}
          <form onSubmit={e=>{e.preventDefault();ask(question);}}><label htmlFor="question">Ask a question</label><div className="input-row"><input id="question" value={question} onChange={e=>setQuestion(e.target.value)} maxLength={300} placeholder="What does the recovery status mean?" /><button className="button primary" disabled={!question.trim()}>Ask</button></div></form></article>
        </section>
        <footer>ATLAS AI · Development environment · No live recovery or production authentication</footer>
      </main>
    </div>
  );
}
