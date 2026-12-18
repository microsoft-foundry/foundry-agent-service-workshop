export const DEFAULT_WEBCHAT_ORIGIN = "http://localhost:5173";
export const DEFAULT_API_PROXY_TARGET = "http://127.0.0.1:8000";

const LOCAL_HOSTS = new Set(["localhost", "127.0.0.1"]);

export interface ParsedWebChatOrigin {
  origin: string;
  protocol: "http:" | "https:";
  hostname: string;
  port: number;
  https: boolean;
}

export function parseWebChatOrigin(raw?: string): ParsedWebChatOrigin {
  const candidate = (raw ?? "").trim().replace(/\/+$/, "") || DEFAULT_WEBCHAT_ORIGIN;
  let parsed: URL;
  try {
    parsed = new URL(candidate);
  } catch {
    throw new Error(
      "WEBCHAT_ORIGIN must be a local http:// or https:// localhost origin " +
        "(for example http://localhost:5173 or https://localhost:5173).",
    );
  }
  if (
    (parsed.protocol !== "http:" && parsed.protocol !== "https:") ||
    !LOCAL_HOSTS.has(parsed.hostname) ||
    parsed.username !== "" ||
    parsed.password !== "" ||
    parsed.pathname !== "/" ||
    parsed.search !== "" ||
    parsed.hash !== ""
  ) {
    throw new Error(
      "WEBCHAT_ORIGIN must be a local http:// or https:// localhost origin " +
        "(for example http://localhost:5173 or https://localhost:5173).",
    );
  }
  const port = parsed.port ? Number(parsed.port) : parsed.protocol === "https:" ? 443 : 80;
  return {
    origin: parsed.origin,
    protocol: parsed.protocol,
    hostname: parsed.hostname,
    port,
    https: parsed.protocol === "https:",
  };
}

export function resolveApiBaseUrl(configuredBaseUrl: string | undefined, pageOrigin: string): string {
  const configured = (configuredBaseUrl ?? "").trim().replace(/\/+$/, "");
  if (!configured) {
    return "";
  }
  // Avoid mixed-content requests when the page is served over HTTPS and the API
  // URL points to plain HTTP; fall back to the same-origin Vite /api proxy.
  if (pageOrigin.startsWith("https://") && configured.startsWith("http://")) {
    return "";
  }
  return configured;
}

export function resolveApiProxyTarget(configuredBaseUrl?: string): string {
  const configured = (configuredBaseUrl ?? "").trim().replace(/\/+$/, "");
  if (!configured) {
    return DEFAULT_API_PROXY_TARGET;
  }
  let parsed: URL;
  try {
    parsed = new URL(configured);
  } catch {
    return DEFAULT_API_PROXY_TARGET;
  }
  if (parsed.hostname === "localhost") {
    parsed.hostname = "127.0.0.1";
  }
  return parsed.origin;
}
