import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useNavigate, useParams } from "react-router";
import { api, type Mudanca } from "../api/cliente";
import { chave } from "../campos";
import { Carregando, Falha } from "../componentes/Estados";
import { Formulario } from "../componentes/Formulario";
import { Passos } from "../componentes/Passos";
import { useAnalise, useTitulo } from "../usos";

// O começo mais comum: demanda, consumo nos dois horários e iluminação pública.
const VAZIA = Object.fromEntries(
  (
    [
      [1, "DEMANDA", "UNICO"],
      [2, "CONSUMO", "PONTA"],
      [3, "CONSUMO", "FORA_PONTA"],
      [4, "ILUMINACAO_PUBLICA", "UNICO"],
    ] as const
  ).flatMap(([n, tipo, posto]) => [
    [chave(n, "tipo"), tipo],
    [chave(n, "posto"), posto],
  ]),
) as Record<string, string>;

const COM_ICMS = new Set([
  "DEMANDA", "CONSUMO", "ULTRAPASSAGEM", "ENERGIA_REATIVA", "DEMANDA_REATIVA",
]); // prettier-ignore

/** A pessoa digita a alíquota uma vez; ela entra em cada linha de energia e demanda. */
function repetirIcms(campos: Mudanca[]): Mudanca[] {
  const geral = campos.find((c) => c.linha === 0 && c.nome === "aliquota_icms");
  const resto = campos.filter((c) => c !== geral);
  if (!geral) return resto;
  const ja = new Set(resto.filter((c) => c.nome === "aliquota_icms").map((c) => c.linha));
  const linhas = resto.filter(
    (c) => c.nome === "tipo" && COM_ICMS.has(c.valor ?? "") && !ja.has(c.linha),
  );
  return [...resto, ...linhas.map((c) => ({ ...geral, linha: c.linha }))];
}

export default function Digitar() {
  const { analiseId = "" } = useParams();
  useTitulo("Digitar uma conta");
  const analise = useAnalise(analiseId);
  const consultas = useQueryClient();
  const ir = useNavigate();
  const criar = useMutation({
    mutationFn: (digitados: Mudanca[]) => {
      // As escolhas que já vieram prontas também vão, só nas linhas com valor.
      const comValor = new Set(digitados.filter((c) => c.nome === "valor").map((c) => c.linha));
      const vistos = new Set(digitados.map((c) => chave(c.linha, c.nome)));
      const prontos = Object.entries(VAZIA).flatMap(([k, valor]) => {
        const [linha = "0", nome = ""] = k.split("|");
        return comValor.has(+linha) && !vistos.has(k) ? [{ linha: +linha, nome, valor }] : [];
      });
      return api.digitar(analiseId, repetirIcms([...digitados, ...prontos]));
    },
    onSuccess: async (fatura) => {
      consultas.setQueryData(["fatura", fatura.id], fatura);
      await consultas.invalidateQueries({ queryKey: ["analise", analiseId] });
      await ir(`/analises/${analiseId}/conferir/${fatura.id}`);
    },
  });
  if (analise.isPending) return <Carregando />;
  if (analise.isError) return <Falha erro={analise.error} tentar={() => void analise.refetch()} />;
  return (
    <>
      <Passos analise={analise.data} atual={1} />
      <section className="coluna">
        <h1>Digite os dados da conta</h1>
        <p className="grande">
          Copie da conta impressa. Você pode salvar incompleta e terminar depois.
        </p>
        <Formulario
          iniciais={VAZIA}
          acao="Salvar conta"
          ocupado={criar.isPending}
          salvar={(campos) => {
            criar.mutate(campos);
          }}
        />
        {criar.isError && <Falha erro={criar.error} />}
      </section>
    </>
  );
}
