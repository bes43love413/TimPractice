import {defineConfig} from "vite";

export default defineConfig({
  server: {
    port: 5173,
    strictPort: true,
    proxy: {
      // Preserve the browser's Host; Django compares it to Origin for CSRF.
      "/api": {target: "http://127.0.0.1:8000", changeOrigin: false},
    },
  },
});
