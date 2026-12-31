import { useQueryClient } from "@tanstack/react-query";
import { createContext, use, useCallback, useMemo, useRef, useState, type ReactNode } from "react";
import { api } from "./api/cliente";

export interface Envio {
  id: number;
  analise: string;
  nome: string;
  situacao: "esperando" | "enviando" | "recusado";
  mensagem?: string;
}

interface Contexto {
  envios: Envio[];
  enviar: (analise: string, arquivos: File[]) => void;
  dispensar: (id: number) => void;
  /** Arquivos escolhidos antes de entrar; seguem viagem depois do acesso. */
  guardar: (arquivos: File[]) => void;
  retirar: () => File[];
}

const ContextoDeEnvios = createContext<Contexto | null>(null);

/** Fila de envio. Vive acima das telas: trocar de passo não interrompe nada. */
export function Envios({ children }: { children: ReactNode }) {
  const consultas = useQueryClient();
  const [envios, setEnvios] = useState<Envio[]>([]);
  const fila = useRef<{ envio: Envio; arquivo: File }[]>([]);
  const guardados = useRef<File[]>([]);
  const proximo = useRef(1);
  const ocupado = useRef(false);

  const andar = useCallback(async () => {
    if (ocupado.current) return;
    ocupado.current = true;
    // Um por vez: um arquivo ruim não afeta os outros.
    for (let item = fila.current.shift(); item; item = fila.current.shift()) {
      const { envio, arquivo } = item;
      const mudar = (parte: Partial<Envio>) => {
        setEnvios((antes) => antes.map((e) => (e.id === envio.id ? { ...e, ...parte } : e)));
      };
      mudar({ situacao: "enviando" });
      try {
        await api.enviar(envio.analise, arquivo);
        setEnvios((antes) => antes.filter((e) => e.id !== envio.id));
      } catch (erro) {
        mudar({
          situacao: "recusado",
          mensagem: erro instanceof Error ? erro.message : "Não foi possível enviar.",
        });
      }
      await consultas.invalidateQueries({ queryKey: ["analise", envio.analise] });
    }
    ocupado.current = false;
  }, [consultas]);

  const valor = useMemo<Contexto>(
    () => ({
      envios,
      enviar: (analise, arquivos) => {
        const novos = arquivos.map((arquivo) => ({
          arquivo,
          envio: {
            id: proximo.current++,
            analise,
            nome: arquivo.name,
            situacao: "esperando" as const,
          },
        }));
        fila.current.push(...novos);
        setEnvios((antes) => [...antes, ...novos.map((n) => n.envio)]);
        void andar();
      },
      dispensar: (id) => {
        setEnvios((antes) => antes.filter((e) => e.id !== id));
      },
      guardar: (arquivos) => {
        guardados.current = arquivos;
      },
      retirar: () => guardados.current.splice(0),
    }),
    [envios, andar],
  );
  return <ContextoDeEnvios value={valor}>{children}</ContextoDeEnvios>;
}

export function useEnvios(): Contexto {
  const contexto = use(ContextoDeEnvios);
  if (!contexto) throw new Error("useEnvios precisa estar dentro de <Envios>.");
  return contexto;
}
