import { useQuery } from "@tanstack/react-query";
import { useEffect } from "react";
import { api, ErroDaApi } from "./api/cliente";

/** Pessoa logada, ou nulo. Não ter sessão é resposta normal, não erro. */
export function useEu() {
  return useQuery({
    queryKey: ["eu"],
    queryFn: async () => {
      try {
        return await api.eu();
      } catch (erro) {
        if (erro instanceof ErroDaApi && erro.status === 401) return null;
        throw erro;
      }
    },
    staleTime: 60_000,
  });
}

/** Análise aberta. Enquanto houver arquivo na fila, pergunta de novo a cada 1,5 s. */
export function useAnalise(id: string) {
  return useQuery({
    queryKey: ["analise", id],
    queryFn: () => api.analise(id),
    refetchInterval: (q) =>
      q.state.data?.arquivos.some((a) => a.situacao === "NA_FILA" || a.situacao === "LENDO")
        ? 1_500
        : false,
  });
}

export function useTitulo(titulo: string) {
  useEffect(() => {
    document.title = titulo;
  }, [titulo]);
}
