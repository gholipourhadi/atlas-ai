import assert from "node:assert/strict";
import {randomUUID} from "node:crypto";

// Run only against an isolated loopback demo backend/database.
const backend = "http://127.0.0.1:18000";
const dashboard = "http://127.0.0.1:13000";
const pipeline = "smoke-" + randomUUID();
async function request(url, body, expected = 200) {
  const response = await fetch(url, body === undefined ? {} : {method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(body)});
  assert.equal(response.status, expected, url);
  return response.json();
}
const page = await fetch(dashboard);
assert.equal(page.status, 200);
assert.match(await page.text(), /Command center/);
assert.equal((await request(dashboard+"/api/atlas/health")).status,"up");
const before = await request(dashboard+"/api/atlas/quality");
for(let i=0;i<9;i++) await request(backend+"/v1/events", {event_id:randomUUID(),pipeline,occurred_at:new Date(Date.now()+i).toISOString(),records:100,invalid_records:0,latency_ms:40+i},201);
const after = await request(dashboard+"/api/atlas/quality");
assert.equal(after.accepted,before.accepted+9);
const intelligence = await request(dashboard+"/api/atlas/intelligence/"+pipeline);
assert.equal(intelligence.observations,9);
assert.equal(intelligence.forecast.status,"ready");
assert.equal(intelligence.forecast.predictions.length,3);
const scenario = (fault,approve_simulated_scale=false)=>({services:{database:{history:Array(8).fill(36)},ingestion:{history:Array(8).fill(36)}},dependencies:{ingestion:["database"]},fault,target:"database",surge:200,approve_simulated_scale});
const outage = await request(dashboard+"/api/atlas/twin", scenario("outage"));
assert.equal(outage.recovery.status,"recovered");
assert.equal(outage.before.ingestion.available,false);
assert.equal(outage.after.ingestion.available,true);
assert.equal((await request(dashboard+"/api/atlas/twin",scenario("surge"))).recovery.status,"approval_required");
assert.equal((await request(dashboard+"/api/atlas/twin",scenario("surge",true))).recovery.status,"recovered");
await request(dashboard+"/api/atlas/unknown",undefined,404);
await request(dashboard+"/api/atlas/twin",{invalid:true},422);
console.log("PASS: page, health, quality, forecast, outage, scale approval, recovery, proxy rejection and schema validation.");
