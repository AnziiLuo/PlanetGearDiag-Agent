import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import path from "node:path";

// FastAPI 跑在 :8000, Vite dev server 跑 :5173, /api/* proxy 过去.
// SSE 长连接需要 changeOrigin + ws: false (Vite 默认透传 EventSource OK).
export default defineConfig({
  plugins: [react()],
  resolve: {
    alias: { "@": path.resolve(__dirname, "src") },
  },
  server: {
    host: true,
    port: 5173,
    proxy: {
      "/api": {
        target: "http://127.0.0.1:8000",
        changeOrigin: true,
        // SSE: 关闭 vite proxy 的 buffer, 让 stream 实时透传
        configure: (proxy) => {
          proxy.on("proxyReq", (proxyReq) => {
            proxyReq.setHeader("X-Accel-Buffering", "no");
          });
        },
      },
    },
  },
  build: {
    outDir: "dist",
    sourcemap: true,
  },
});
