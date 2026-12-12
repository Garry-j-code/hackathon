import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// The Python dashboard (python -m ar.dashboard) owns the API on 127.0.0.1:8765 and only accepts requests that
// look local: its own Host and Origin. The dev proxy rewrites both, so that check keeps protecting the real server.
const API = "http://127.0.0.1:8765";

export default defineConfig({
  plugins: [react()],
  // 5180, not Vite's default 5173: Munder Difflin's dev server already uses that one.
  server: {
    port: 5180,
    strictPort: true,
    proxy: {
      "/api": {
        target: API,
        changeOrigin: true,
        configure: (proxy) => {
          proxy.on("proxyReq", (req) => {
            if (req.getHeader("origin")) req.setHeader("origin", API);
          });
        },
      },
    },
  },
  test: { environment: "node" },
});
