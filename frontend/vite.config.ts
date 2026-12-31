import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// Em desenvolvimento, a porta é a mesma de ORIGEM_PUBLICA, para a API aceitar os pedidos.
export default defineConfig({
  plugins: [react()],
  server: {
    port: 8080,
    strictPort: true,
    proxy: { "/api": "http://127.0.0.1:8000" },
  },
  // Nada de imagem ou fonte embutida: a política de segurança só aceita arquivos do servidor.
  build: { assetsInlineLimit: 0 },
});
