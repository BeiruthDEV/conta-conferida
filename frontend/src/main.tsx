import "@fontsource-variable/bricolage-grotesque";
import "@fontsource-variable/public-sans";
import { QueryCache, QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter } from "react-router";
import { ErroDaApi } from "./api/cliente";
import { App } from "./App";
import { Envios } from "./envios";
import "./estilo.css";

const consultas: QueryClient = new QueryClient({
  queryCache: new QueryCache({
    onError: (erro) => {
      // Sessão encerrada no meio do uso: a tela de acesso assume.
      if (erro instanceof ErroDaApi && erro.status === 401) consultas.setQueryData(["eu"], null);
    },
  }),
  defaultOptions: {
    queries: {
      staleTime: 5_000,
      retry: (vezes, erro) => vezes < 2 && !(erro instanceof ErroDaApi && erro.status >= 400),
    },
  },
});

const raiz = document.getElementById("raiz");
if (!raiz) throw new Error("Página sem o elemento raiz.");
createRoot(raiz).render(
  <StrictMode>
    <QueryClientProvider client={consultas}>
      <BrowserRouter>
        <Envios>
          <App />
        </Envios>
      </BrowserRouter>
    </QueryClientProvider>
  </StrictMode>,
);
