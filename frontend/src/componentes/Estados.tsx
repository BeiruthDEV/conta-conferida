import type { ReactNode } from "react";
import { ErroDaApi } from "../api/cliente";

export function Carregando({ texto = "Carregando" }: { texto?: string }) {
  return (
    <p className="carregando" role="status">
      <span className="girando" aria-hidden="true" />
      {texto}
    </p>
  );
}

export function Falha({ erro, tentar }: { erro: unknown; tentar?: () => void }) {
  const pedido = erro instanceof ErroDaApi ? erro.pedido : undefined;
  return (
    <Aviso tipo="erro">
      <p>{erro instanceof Error ? erro.message : "Algo não funcionou. Tente de novo."}</p>
      {pedido && <p className="miudo">Número do pedido, para o suporte: {pedido}</p>}
      {tentar && (
        <button type="button" className="botao secundario" onClick={tentar}>
          Tentar de novo
        </button>
      )}
    </Aviso>
  );
}

export function Aviso({
  tipo,
  children,
}: {
  tipo: "erro" | "atencao" | "certo" | "nota";
  children: ReactNode;
}) {
  return (
    <div className={`aviso ${tipo}`} role={tipo === "erro" ? "alert" : "status"}>
      {children}
    </div>
  );
}
