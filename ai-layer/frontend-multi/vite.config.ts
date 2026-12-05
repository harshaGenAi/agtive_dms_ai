 import react from "@vitejs/plugin-react";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { defineConfig, type Plugin } from "vite";

// The chat service (FastAPI, port 8019) is reached through this proxy so the browser sees one origin.
const API = process.env.VITE_API_TARGET ?? "http://localhost:8019";

// Local test accounts (email + password), kept outside the app. Served only by the dev server, never built in.
const ACCOUNTS = fileURLToPath(new URL("../test_accounts.working.json", import.meta.url));

const savedAccounts = (): Plugin => ({
  name: "saved-accounts",
  apply: "serve",
  configureServer(server) {
    server.middlewares.use("/__saved-accounts", (_req, res) => {
      res.setHeader("Content-Type", "application/json");
      try {
        res.end(readFileSync(ACCOUNTS));
      } catch {
        res.end("[]"); // no file: the page simply hides the button
      }
    });
  },
});

export default defineConfig({
  plugins: [react(), savedAccounts()],
  server: {
    port: 5174,
    proxy: Object.fromEntries(["/auth", "/chat", "/tools", "/health", "/conversations", "/feedback", "/export", "/reports", "/preferences", "/alerts", "/usage"].map((p) => [p, API])),
  },
  build: { outDir: "dist", sourcemap: false },
});
