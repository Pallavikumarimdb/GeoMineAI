import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

const API_TARGET = "http://localhost:8000";

export default defineConfig({
  plugins: [react()],
  build: {
    rollupOptions: {
      output: {
        manualChunks: {
          leaflet: ["leaflet", "react-leaflet"],
        },
      },
    },
  },
  server: {
    port: 5173,
    proxy: {
      "/health": API_TARGET,
      "/meta": API_TARGET,
      "/cell": API_TARGET,
      "/explain": API_TARGET,
      "/targets": API_TARGET,
      "/compare": API_TARGET,
      "/places": API_TARGET,
      "/deposits": API_TARGET,
      "/layers": API_TARGET,
      "/ask": API_TARGET,
    },
  },
  test: {
    environment: "jsdom",
    setupFiles: ["./tests/setup.ts"],
    globals: true,
    include: ["tests/**/*.test.{ts,tsx}"],
  },
});
