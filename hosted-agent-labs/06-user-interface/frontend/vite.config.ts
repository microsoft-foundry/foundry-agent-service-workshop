import fs from "node:fs";
import path from "node:path";
import { defineConfig, loadEnv } from "vite";
import react from "@vitejs/plugin-react";
import { parseWebChatOrigin, resolveApiProxyTarget } from "./src/origin.ts";

const labRoot = path.resolve(import.meta.dirname, "..");

function resolveTlsFiles(env: Record<string, string>) {
  const certPath = path.resolve(
    labRoot,
    env.WEBCHAT_TLS_CERT?.trim() || path.join(".certs", "localhost.pem"),
  );
  const keyPath = path.resolve(
    labRoot,
    env.WEBCHAT_TLS_KEY?.trim() || path.join(".certs", "localhost-key.pem"),
  );
  const missing = [certPath, keyPath].filter((file) => !fs.existsSync(file));
  if (missing.length > 0) {
    throw new Error(
      `HTTPS mode requires local TLS certificate files (${missing.join(", ")}). ` +
        "Generate a local development certificate as described in hosted-agent-labs/06-user-interface/README.md.",
    );
  }
  return {
    cert: fs.readFileSync(certPath),
    key: fs.readFileSync(keyPath),
  };
}

export default defineConfig(({ command, mode }) => {
  const env = loadEnv(mode, labRoot, "");
  const origin = parseWebChatOrigin(env.WEBCHAT_ORIGIN);
  const https =
    command === "serve" && origin.https ? resolveTlsFiles(env) : undefined;
  const apiTarget = resolveApiProxyTarget(env.VITE_API_BASE_URL);

  return {
    plugins: [react()],
    envDir: labRoot,
    build: { target: "es2022" },
    server: {
      host: origin.hostname,
      port: origin.port,
      strictPort: true,
      https,
      proxy: {
        "/api": {
          target: apiTarget,
          changeOrigin: false,
        },
      },
    },
  };
});
