import {test} from "node:test";
import assert from "node:assert/strict";
import {validPipeline, scenarioBody, evidenceAnswer, type Snapshot} from "../lib/atlas";
import {backendPath} from "../lib/proxy";
const empty: Snapshot = {health:null,quality:null,intelligence:null,twin:null};
test("validation and proxy path allowlist",()=>{
 assert.equal(validPipeline("orders.v2"),true);
 for(const bad of ["../health","/evil","http://host","", "a".repeat(65)]) assert.equal(validPipeline(bad),false);
 assert.equal(backendPath(["health"],"GET"),"/health/ready");
 assert.equal(backendPath(["intelligence","orders.v2"],"GET"),"/v1/intelligence/pipelines/orders.v2");
 assert.equal(backendPath(["intelligence","../admin"],"GET"),null);
 assert.equal(backendPath(["health"],"POST"),null);
 assert.equal(backendPath(["twin"],"POST"),"/v1/twin/scenarios");
});
test("scenario is synthetic and scale approval is opt in",()=>{
 assert.equal(scenarioBody("surge").approve_simulated_scale,false);
 assert.equal(scenarioBody("surge",true).approve_simulated_scale,true);
 assert.equal(scenarioBody("outage",true).approve_simulated_scale,false);
});
test("copilot does not fabricate unavailable metrics",()=>{
 assert.match(evidenceAnswer("forecast",empty),/No pipeline/);
 assert.match(evidenceAnswer("health",empty),/No readiness/);
 assert.match(evidenceAnswer("quality",empty),/No quality/);
 assert.match(evidenceAnswer("recovery",empty),/No scenario/);
});
test("copilot reports actual quality, health, forecast and uncertainty",()=>{
 const data: Snapshot = {...empty,quality:{accepted:7,rejected:2,quarantined:1},health:{status:"down",checks:{database:"down"}},intelligence:{pipeline:"orders",observations:9,detection:{status:"anomaly",score:5},forecast:{status:"ready",predictions:[200,300],threshold_crossing:true}}};
 assert.match(evidenceAnswer("quality",data),/7 accepted, 2 rejected, 1 quarantined/);
 assert.match(evidenceAnswer("health",data),/database: down/);
 assert.match(evidenceAnswer("Is the system healthy?",data),/database: down/);
 assert.match(evidenceAnswer("forecast",data),/200.0, 300.0 ms/);
 assert.match(evidenceAnswer("forecast",data),/not a calibrated probability/);
});
test("copilot clearly labels simulated outcome",()=>{
 const data: Snapshot = {...empty,twin:{mode:"simulation_only",engine:"langgraph",before:{},after:{},candidates:[{candidate:"db",affected_downstream:["worker"],interpretation:"hypothesis_only"}],proposal:{action:"restart_simulated",target:"db",risk:"low"},recovery:{status:"recovered"}}};
 assert.match(evidenceAnswer("root cause",data),/hypothesis: db/);
 assert.match(evidenceAnswer("recovery",data),/synthetic state/);
});
