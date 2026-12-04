export function agentTracesUrl(
  portalUrl: string,
  projectId: string,
  agentName: string,
  tenantId: string,
): string {
  const project = projectId?.match(
    /^\/subscriptions\/([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})\/resourceGroups\/([^/]+)\/providers\/Microsoft\.CognitiveServices\/accounts\/([^/]+)\/projects\/([^/]+)\/?$/i,
  );
  if (!project || !agentName || !tenantId) {
    throw new Error("Trace links need VITE_FOUNDRY_PROJECT_ID, VITE_FOUNDRY_AGENT_NAME, and VITE_ENTRA_TENANT_ID. Repeat the local settings step and restart Vite.");
  }
  const [, subscriptionId, resourceGroup, account, projectName] = project;
  const bytes = subscriptionId.replaceAll("-", "").match(/../g)!;
  const subscription = btoa(String.fromCharCode(...bytes.map((byte) => parseInt(byte, 16))))
    .replaceAll("+", "-").replaceAll("/", "_").replaceAll("=", "");
  const resource = [subscription, resourceGroup, "", account, projectName]
    .map(encodeURIComponent).join(",");
  const url = new URL(`/nextgen/r/${resource}/build/agents/${encodeURIComponent(agentName)}/traces`, portalUrl);
  url.searchParams.set("tid", tenantId);
  return url.href;
}

export function responseTracesUrl(agentUrl: string, timestamp: number): string {
  const start = new Date(timestamp);
  start.setHours(0, 0, 0, 0);
  const end = new Date(timestamp);
  end.setHours(23, 59, 59, 999);
  const url = new URL(agentUrl);
  url.searchParams.set("startDate", start.toISOString());
  url.searchParams.set("endDate", end.toISOString());
  return url.href;
}
