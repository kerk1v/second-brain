import type { CapacitorConfig } from "@capacitor/cli";

const serverUrl = process.env.CAPACITOR_SERVER_URL || "https://sb-test.kerkhoff.es";

const config: CapacitorConfig = {
  appId: "es.kerkhoff.secondbrain",
  appName: "Second Brain",
  webDir: "public",
  server: {
    url: serverUrl,
    cleartext: false,
  },
};

export default config;
