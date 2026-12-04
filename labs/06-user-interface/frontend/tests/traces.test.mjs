import assert from "node:assert/strict";
import { test } from "node:test";
import { agentTracesUrl, responseTracesUrl } from "../src/traces.ts";

const projectId = "/subscriptions/00112233-4455-6677-8899-aabbccddeeff/resourceGroups/workshop-rg/providers/Microsoft.CognitiveServices/accounts/workshop-account/projects/workshop-project";

test("builds the portal resource route and tenant from configuration", () => {
  const url = new URL(agentTracesUrl("https://ai.azure.com", projectId, "shopping-assistant-test", "workshop-tenant"));
  assert.equal(url.pathname, "/nextgen/r/ABEiM0RVZneImaq7zN3u_w,workshop-rg,,workshop-account,workshop-project/build/agents/shopping-assistant-test/traces");
  assert.equal(url.searchParams.get("tid"), "workshop-tenant");
});

test("escapes resource and agent names as individual route components", () => {
  const url = new URL(agentTracesUrl("https://ai.azure.com", projectId.replace("workshop-rg", "workshop rg"), "assistant/test", "tenant"));
  assert.ok(url.pathname.includes(",workshop%20rg,,"));
  assert.ok(url.pathname.endsWith("/agents/assistant%2Ftest/traces"));
});

test("reports missing or malformed configuration instead of linking to the home page", () => {
  for (const id of ["", "/not-a-project"]) {
    assert.throws(() => agentTracesUrl("https://ai.azure.com", id, "assistant", "tenant"), /VITE_FOUNDRY_PROJECT_ID/);
  }
  assert.throws(() => agentTracesUrl("https://ai.azure.com", projectId, "", "tenant"), /VITE_FOUNDRY_AGENT_NAME/);
});

test("uses the response day, including the correct timezone offset across DST", () => {
  process.env.TZ = "America/New_York";
  const base = agentTracesUrl("https://ai.azure.com", projectId, "assistant", "tenant");
  const url = new URL(responseTracesUrl(base, Date.parse("2026-11-01T18:00:00Z")));
  assert.equal(url.searchParams.get("startDate"), "2026-11-01T04:00:00.000Z");
  assert.equal(url.searchParams.get("endDate"), "2026-11-02T04:59:59.999Z");
  assert.equal(url.searchParams.get("tid"), "tenant");
  assert.equal(new URL(base).searchParams.has("startDate"), false);
});
