import { defineConfig } from "cf/config";

// A plain static site. Deploy it with: npx cf deploy ./public
export default defineConfig({
  worker: {
    name: "claudebot-site",
    compatibilityDate: "2026-12-01",
    domains: ["claudebot.polarisnet.xyz"],
    workersDev: false,
    assets: { notFoundHandling: "404-page" },
  },
});
