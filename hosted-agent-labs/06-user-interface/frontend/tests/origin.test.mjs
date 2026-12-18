import assert from "node:assert/strict";
import { test } from "node:test";
import {
  DEFAULT_API_PROXY_TARGET,
  parseWebChatOrigin,
  resolveApiBaseUrl,
  resolveApiProxyTarget,
} from "../src/origin.ts";

test("parses HTTP default and HTTPS opt-in origins", () => {
  const defaultOrigin = parseWebChatOrigin(undefined);
  assert.equal(defaultOrigin.origin, "http://localhost:5173");
  assert.equal(defaultOrigin.hostname, "localhost");
  assert.equal(defaultOrigin.port, 5173);
  assert.equal(defaultOrigin.https, false);

  const httpsOrigin = parseWebChatOrigin("https://localhost:5173/");
  assert.equal(httpsOrigin.origin, "https://localhost:5173");
  assert.equal(httpsOrigin.hostname, "localhost");
  assert.equal(httpsOrigin.port, 5173);
  assert.equal(httpsOrigin.https, true);
});

test("rejects non-local or malformed web chat origins", () => {
  for (const bad of [
    "https://example.com",
    "ftp://localhost:5173",
    "http://localhost:5173/extra",
    "not-a-url",
  ]) {
    assert.throws(() => parseWebChatOrigin(bad), /WEBCHAT_ORIGIN/);
  }
});

test("avoids mixed-content API calls when the page is served over HTTPS", () => {
  assert.equal(
    resolveApiBaseUrl("http://localhost:8000", "http://localhost:5173"),
    "http://localhost:8000",
  );
  assert.equal(
    resolveApiBaseUrl("http://localhost:8000", "https://localhost:5173"),
    "",
  );
  assert.equal(
    resolveApiBaseUrl("", "https://localhost:5173"),
    "",
  );
  assert.equal(
    resolveApiBaseUrl("https://localhost:8000/", "https://localhost:5173"),
    "https://localhost:8000",
  );
});

test("resolves the Vite /api proxy target to IPv4 loopback", () => {
  assert.equal(resolveApiProxyTarget(undefined), DEFAULT_API_PROXY_TARGET);
  assert.equal(resolveApiProxyTarget("http://localhost:8000/"), "http://127.0.0.1:8000");
  assert.equal(resolveApiProxyTarget("http://127.0.0.1:8000"), "http://127.0.0.1:8000");
});
