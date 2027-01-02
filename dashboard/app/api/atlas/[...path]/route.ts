import {NextRequest, NextResponse} from "next/server";
import {backendPath} from "../../../../lib/proxy";

export const dynamic = "force-dynamic";
type Context = {params: Promise<{path: string[]}>};

async function proxy(request: NextRequest, context: Context) {
  const {path} = await context.params;
  const route = backendPath(path, request.method);
  if (!route) return NextResponse.json({detail: "Not an allowed dashboard endpoint"}, {status: 404});
  const base = (process.env.ATLAS_API_URL ?? "http://127.0.0.1:8000").replace(/\/$/, "");
  try {
    let body: string | undefined;
    if (request.method === "POST") {
      const reader = request.body?.getReader();
      if (!reader) return NextResponse.json({detail: "Request body required"}, {status: 400});
      const chunks: Uint8Array[] = [];
      let size = 0;
      for (;;) {
        const {done, value} = await reader.read();
        if (done) break;
        size += value.byteLength;
        if (size > 65536) {
          await reader.cancel();
          return NextResponse.json({detail: "Request body too large"}, {status: 413});
        }
        chunks.push(value);
      }
      body = Buffer.concat(chunks).toString("utf8");
      try { JSON.parse(body); } catch { return NextResponse.json({detail: "Invalid JSON"}, {status: 400}); }
    }
    const url = new URL(base + route);
    // Expose only documented query parameters, not arbitrary proxy destinations.
    for (const key of ["limit", "horizon", "threshold"]) {
      const value = request.nextUrl.searchParams.get(key);
      if (value !== null && path[0] === "intelligence") url.searchParams.set(key, value);
    }
    const result = await fetch(url, {
      method: request.method, cache: "no-store", redirect: "error", signal: AbortSignal.timeout(10000),
      headers: {"Content-Type": "application/json"}, body,
    });
    const data = await result.json();
    return NextResponse.json(data, {status: result.status});
  } catch {
    return NextResponse.json({detail: "ATLAS backend unavailable or returned an invalid response"}, {status: 502});
  }
}
export const GET = proxy;
export const POST = proxy;
