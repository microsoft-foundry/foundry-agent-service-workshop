import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import path from "node:path";

export default defineConfig({
  plugins: [react()],
  envDir: path.resolve(__dirname, ".."),
  build: { target: "es2022" },
  server: { host: "localhost", port: 5173, strictPort: true },
});
