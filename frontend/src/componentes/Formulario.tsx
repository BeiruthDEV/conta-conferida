import { useState } from "react";
import { chave, mudancas, TIPOS } from "../campos";
import type { Campo, Mudanca } from "../api/cliente";
import { CampoDaConta } from "./Campo";

const CONTA = ["competencia", "leitura_anterior", "leitura_atual", "municipio", "total_impresso"];
const TRIBUTOS = ["aliquota_pis", "aliquota_cofins"];
const LINHA = ["tipo", "posto", "quantidade", "valor"];
const MAIS_DA_LINHA = [
  "descricao", "unidade", "tarifa", "preco", "aliquota_icms", "base_icms", "icms", "pis_cofins",
  "referencia", "dias", "composicao",
]; // prettier-ignore
const MAIS_DA_CONTA = [
  "dias", "proxima_leitura", "vencimento", "total_nota", "valor_icms", "base_pis", "valor_pis",
  "base_cof", "valor_cofins", "soma_pis_cofins", "periodo_de_testes",
  "rural_ou_sazonal",
]; // prettier-ignore
const OPCIONAIS = new Set(["municipio", "posto", "quantidade"]);

/** Todos os campos de uma conta. Serve para corrigir uma lida e para digitar uma nova. */
export function Formulario({
  iniciais,
  campos,
  acao,
  ocupado,
  salvar,
  aoFocar,
  apagarLinha,
}: {
  iniciais: Record<string, string>;
  campos?: Campo[];
  acao: string;
  ocupado: boolean;
  salvar: (campos: Mudanca[]) => void;
  aoFocar?: (campo: Campo) => void;
  apagarLinha?: (linha: number) => void;
}) {
  const [valores, setValores] = useState<Record<string, string>>({});
  const [erros, setErros] = useState<Record<string, string>>({});
  const [novas, setNovas] = useState<number[]>([]);
  const [parado, setParado] = useState(false);
  const tudo = { ...iniciais, ...valores };
  const azul = tudo["0|modalidade"] === "AZUL";
  const postos = azul ? ["PONTA", "FORA_PONTA"] : ["UNICO"];
  const contrato = ["subgrupo", "modalidade", ...postos.map((p) => `demanda_contratada_${p}`)];
  const medidor = [
    "medicao_ENERGIA_ATIVA_PONTA",
    "medicao_ENERGIA_ATIVA_FORA_PONTA",
    ...postos.map((p) => `medicao_DEMANDA_ATIVA_${p}`),
    "medicao_no_secundario",
  ];
  const mostrados = new Set([...CONTA, ...TRIBUTOS, ...contrato, ...medidor]);
  const resto = [
    ...new Set([
      ...MAIS_DA_CONTA,
      ...Object.keys(iniciais).flatMap((k) => (k.startsWith("0|") ? [k.slice(2)] : [])),
    ]),
  ].filter((n) => !mostrados.has(n));
  const linhas = [
    ...new Set([...Object.keys(iniciais).map((k) => +(k.split("|")[0] ?? "0")), ...novas]),
  ]
    .filter((n) => n > 0)
    .sort((a, b) => a - b);

  const caixa = (linha: number, nome: string) => {
    const k = chave(linha, nome);
    const origem = campos?.find((c) => c.linha === linha && c.nome === nome);
    return (
      <CampoDaConta
        key={k}
        linha={linha}
        nome={nome}
        valor={tudo[k] ?? ""}
        erro={erros[k]}
        {...(campos
          ? {}
          : {
              obrigatorio:
                !OPCIONAIS.has(nome) &&
                !MAIS_DA_CONTA.includes(nome) &&
                !MAIS_DA_LINHA.includes(nome),
            })}
        {...(origem && aoFocar
          ? {
              aoFocar: () => {
                aoFocar(origem);
              },
            }
          : {})}
        mudar={(v) => {
          setValores((antes) => ({ ...antes, [k]: v }));
          setParado(false);
        }}
      />
    );
  };

  return (
    <form
      noValidate
      className="formulario"
      onSubmit={(e) => {
        e.preventDefault();
        const lido = mudancas(valores, iniciais);
        setErros(lido.erros);
        if (Object.keys(lido.erros).length > 0) return;
        if (lido.campos.length === 0) setParado(true);
        else salvar(lido.campos);
      }}
    >
      <fieldset>
        <legend>
          <h2>A conta</h2>
        </legend>
        <div className="grade">{CONTA.map((n) => caixa(0, n))}</div>
      </fieldset>
      <fieldset>
        <legend>
          <h2>O contrato</h2>
        </legend>
        <div className="grade">{contrato.map((n) => caixa(0, n))}</div>
      </fieldset>
      <fieldset>
        <legend>
          <h2>O medidor</h2>
        </legend>
        <p className="suave">
          Ponta é o horário mais caro, de 3 horas seguidas nos dias úteis. O resto do dia é fora de
          ponta.
        </p>
        <div className="grade">{medidor.map((n) => caixa(0, n))}</div>
      </fieldset>
      <fieldset>
        <legend>
          <h2>Os impostos</h2>
        </legend>
        <div className="grade">
          {(campos ? TRIBUTOS : ["aliquota_icms", ...TRIBUTOS]).map((n) => caixa(0, n))}
        </div>
        <details>
          <summary>Outros dados da conta</summary>
          <div className="grade">{resto.map((n) => caixa(0, n))}</div>
        </details>
      </fieldset>
      <fieldset>
        <legend>
          <h2>As cobranças</h2>
        </legend>
        <p className="suave">
          Uma para cada linha da conta. Crédito e devolução levam sinal de menos.
        </p>
        {linhas.map((n) => (
          <section key={n} className="linha-da-conta" aria-label={`Linha ${n}`}>
            <h3>
              Linha {n}
              {tudo[chave(n, "tipo")] ? `: ${TIPOS[tudo[chave(n, "tipo")] ?? ""] ?? ""}` : ""}
            </h3>
            <div className="grade">{LINHA.map((nome) => caixa(n, nome))}</div>
            <details>
              <summary>Mais dados da linha {n}</summary>
              <div className="grade">{MAIS_DA_LINHA.map((nome) => caixa(n, nome))}</div>
              {apagarLinha && Object.keys(iniciais).some((k) => k.startsWith(`${n}|`)) && (
                <button
                  type="button"
                  className="botao perigo"
                  disabled={ocupado}
                  onClick={() => {
                    if (window.confirm(`Apagar a linha ${n} desta conta?`)) apagarLinha(n);
                  }}
                >
                  Apagar a linha {n}
                </button>
              )}
            </details>
          </section>
        ))}
        <button
          type="button"
          className="botao secundario"
          onClick={() => {
            setNovas((antes) => [...antes, (linhas.at(-1) ?? 0) + 1]);
          }}
        >
          Incluir outra linha
        </button>
      </fieldset>
      {Object.keys(erros).length > 0 && (
        <p className="erro-do-campo" role="alert">
          Confira os campos marcados em vermelho antes de salvar.
        </p>
      )}
      {parado && <p role="status">Nada mudou. Altere um campo para salvar.</p>}
      <button type="submit" className="botao" disabled={ocupado}>
        {ocupado ? "Salvando" : acao}
      </button>
    </form>
  );
}
