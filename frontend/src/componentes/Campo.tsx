import { useId, type Ref } from "react";
import { descrever } from "../campos";

/** Uma caixa de texto, data ou escolha, conforme o campo da conta. */
export function CampoDaConta({
  linha,
  nome,
  valor,
  erro,
  obrigatorio,
  mudar,
  aoFocar,
  ref,
}: {
  linha: number;
  nome: string;
  valor: string;
  erro?: string | undefined;
  obrigatorio?: boolean;
  mudar: (valor: string) => void;
  aoFocar?: () => void;
  ref?: Ref<HTMLInputElement & HTMLSelectElement>;
}) {
  const id = useId();
  const d = descrever(linha, nome);
  const opcoes = d.tipo === "sim_nao" ? { true: "Sim", false: "Não" } : d.opcoes;
  const comuns = {
    id,
    value: valor,
    onFocus: aoFocar,
    ref,
    "aria-invalid": Boolean(erro),
    "aria-describedby": `${id}-ajuda`,
    "aria-required": obrigatorio,
  };
  return (
    <div className="campo" data-tipo={d.tipo}>
      <label htmlFor={id}>
        {d.rotulo}
        {obrigatorio === false && <span className="suave"> (se houver)</span>}
      </label>
      <div className="caixa">
        {d.unidade === "R$" && <span aria-hidden="true">R$</span>}
        {opcoes ? (
          <select
            {...comuns}
            onChange={(e) => {
              mudar(e.target.value);
            }}
          >
            <option value="">Escolha</option>
            {Object.entries(opcoes).map(([v, texto]) => (
              <option key={v} value={v}>
                {texto}
              </option>
            ))}
          </select>
        ) : (
          <input
            {...comuns}
            type={d.tipo === "data" ? "date" : "text"}
            inputMode={
              d.tipo === "numero" ? "decimal" : d.tipo === "inteiro" ? "numeric" : undefined
            }
            placeholder={d.tipo === "mes" ? "mm/aaaa" : undefined}
            autoComplete="off"
            onChange={(e) => {
              mudar(e.target.value);
            }}
          />
        )}
        {d.unidade && d.unidade !== "R$" && <span aria-hidden="true">{d.unidade}</span>}
      </div>
      <p id={`${id}-ajuda`} className={erro ? "erro-do-campo" : "ajuda"}>
        {erro ?? d.ajuda}
      </p>
    </div>
  );
}
