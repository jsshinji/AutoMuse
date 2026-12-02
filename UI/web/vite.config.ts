import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// In development the UI server (UI/server, 17870) answers /ui/*; in production it
// also serves the built files, so the app always talks to its own origin.
export default defineConfig({
  plugins: [react()],
  server: {
    host: "127.0.0.1",
    port: 5173,
    proxy: {
      "/ui": { target: "http://127.0.0.1:17870", changeOrigin: false },
    },
  },
});
