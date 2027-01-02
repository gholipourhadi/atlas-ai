export type Health = { status: string; checks: Record<string, string> };
export type Quality = { accepted: number; rejected: number; quarantined: number };
export type Forecast = { status: string; predictions: number[]; slope?: number; residual_mae?: number; threshold?: number; threshold_crossing?: boolean };
export type Intelligence = {pipeline: string; observations: number; detection: {status: string; score: number | null; baseline?: number}; forecast: Forecast};
export type Reading = {available: boolean; latency_ms: number};
export type Twin = {
  mode: string; engine: string; before: Record<string, Reading>; after: Record<string, Reading>;
  candidates: {candidate: string; affected_downstream: string[]; interpretation: string}[];
  proposal: {action: string; target: string | null; risk: string};
  recovery: {status: string};
};
export type Fault = "outage" | "surge";
export type Snapshot = {health: Health | null; quality: Quality | null; intelligence: Intelligence | null; twin: Twin | null};

export const validPipeline = (value: string) => /^[a-zA-Z0-9][a-zA-Z0-9_.-]{0,63}$/.test(value);

export function scenarioBody(fault: Fault, approved = false) {
  return {
    services: { database: {history: Array(8).fill(36)}, ingestion: {history: Array(8).fill(36)} },
    dependencies: {ingestion: ["database"]},
    fault, target: "database", surge: 200, approve_simulated_scale: approved && fault === "surge",
  };
}

export function evidenceAnswer(question: string, snapshot: Snapshot): string {
  const q = question.toLowerCase();
  const {health, quality, intelligence: data, twin} = snapshot;
  if (/recover|\bheal(?:ing)?\b|root|fault|simulat|twin|approval|rollback/.test(q)) {
    if (!twin) return "No scenario result yet. Run an outage or surge in the digital twin to inspect the diagnosis and recovery decision. No real services will be changed.";
    const candidate = twin.candidates[0]?.candidate ?? "none";
    return `Simulation evidence: top root-cause hypothesis: ${candidate}; proposed action: ${twin.proposal.action}; recovery: ${twin.recovery.status}. This is synthetic state, not proof of cause or authorization to change production.`;
  }
  if (/predict|forecast|latency|anomal|trend/.test(q)) {
    if (!data) return "No pipeline intelligence response is available. Query an existing pipeline before interpreting forecasts.";
    if (data.forecast.status !== "ready") return `${data.pipeline}: ${data.observations} accepted observations. Forecast unavailable until eight observations are present; detection needs eight prior observations plus the latest sample.`;
    return `${data.pipeline}: detection is ${data.detection.status}; predicted latency is ${data.forecast.predictions.map(x=>x.toFixed(1)).join(", ")} ms over successive observation indices. Threshold crossing: ${data.forecast.threshold_crossing ? "yes" : "no"}. This is a linear trend, not a calibrated probability.`;
  }
  if (/quality|event|reject|quarantin/.test(q)) {
    return quality ? `Ledger: ${quality.accepted} accepted, ${quality.rejected} rejected, ${quality.quarantined} quarantined. Review validation and source retention before recovery.` : "No quality summary is available; verify the API connection.";
  }
  if (!health) return "No readiness response is available. Check the local API and refresh. I cannot infer system health without evidence.";
  return `Readiness: ${health.status}. ${Object.entries(health.checks).map(([name,status])=>`${name}: ${status}`).join("; ") || "No dependency checks reported"}. I can also explain quality, forecast, root cause, and simulated recovery.`;
}

export async function api<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`/api/atlas/${path}`, {cache: "no-store", ...init});
  const result = await response.json();
  if (!response.ok) {
    // Readiness deliberately returns HTTP 503 with its useful dependency status.
    if (path === "health" && response.status === 503 && result.checks) return result as T;
    throw new Error(typeof result.detail === "string" ? result.detail : `API returned ${response.status}`);
  }
  return result as T;
}
