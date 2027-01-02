import {validPipeline} from "./atlas";
export function backendPath(parts: string[], method: string): string | null {
  if (method === "GET" && parts.length === 1 && parts[0] === "health") return "/health/ready";
  if (method === "GET" && parts.length === 1 && parts[0] === "quality") return "/v1/quality/summary";
  if (method === "GET" && parts.length === 2 && parts[0] === "intelligence" && validPipeline(parts[1])) return "/v1/intelligence/pipelines/" + encodeURIComponent(parts[1]);
  if (method === "POST" && parts.length === 1 && parts[0] === "twin") return "/v1/twin/scenarios";
  return null;
}
