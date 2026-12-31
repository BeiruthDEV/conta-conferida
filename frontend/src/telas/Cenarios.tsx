import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Link, useParams } from "react-router";
import {
  api,
  type Alternativa,
  type Analise,
  type Conta,
  type Demandas,
  type PedidoDeSimulacao,
  type Posto,
  type Resultado,
  type Simulacao,
} from "../api/cliente";
import { Aviso, Carregando, Falha } from "../componentes/Estados";
import { Passos } from "../componentes/Passos";
import { Picos } from "../componentes/Picos";
import {
  ehNegativo,
  ehZero,
  enxuto,
  lista,
  mes,
  mesCurto,
  numero,
  paraDecimal,
  reais,
  semSinal,
} from "../texto";
import { useAnalise, useTitulo } from "../usos";

type Modalidade = "VERDE" | "AZUL";
const POSTOS: Record<Modalidade, Posto[]> = { VERDE: ["UNICO"], AZUL: ["PONTA", "FORA_PONTA"] };
const HORARIO: Record<Posto, string> = {
  UNICO: "",
  PONTA: " na ponta",
  FORA_PONTA: " fora de ponta",
};

export default function Cenarios() {
  const { analiseId = "" } = useParams();
  useTitulo("Comparar cenários");
  const analise = useAnalise(analiseId);
  const resultado = useQuery({
    queryKey: ["resultado", analiseId, analise.data?.versao],
    queryFn: () => api.calcular(analiseId),
    enabled: analise.data?.faturas.some((f) => f.situacao === "PRONTA") === true,
    staleTime: Infinity,
  });
  if (analise.isPending) return <Carregando />;
  if (analise.isError) return <Falha erro={analise.error} tentar={() => void analise.refetch()} />;
  const r = resultado.data;
  return (
    <>
      <Passos analise={analise.data} atual={4} />
      {resultado.isError ? (
        <Falha erro={resultado.error} tentar={() => void resultado.refetch()} />
      ) : resultado.isFetching ? (
        <Carregando texto="Refazendo o ano com outros contratos" />
      ) : r?.conteudo.simulacao ? (
        <Tela key={r.id} analise={analise.data} resultado={r} inicial={r.conteudo.simulacao} />
      ) : (
        <section className="coluna">
          <h1>Ainda não dá para comparar</h1>
          <p className="grande">
            {r?.conteudo.simulacao_indisponivel ?? "Confira pelo menos uma conta para começar."}
          </p>
          <div className="acoes">
            <Link className="botao" to={`/analises/${analiseId}`}>
              Enviar mais contas
            </Link>
            {r && <Link to={`/analises/${analiseId}/resultados`}>Voltar aos resultados</Link>}
          </div>
        </section>
      )}
    </>
  );
}

function descreverContrato(a: Alternativa): string {
  const kw = Object.entries(a.contrato.demanda).map(
    ([p, v]) => `${enxuto(v)}\u00a0kW${HORARIO[p as Posto]}`,
  );
  return `${a.contrato.modalidade === "AZUL" ? "Azul" : "Verde"}, ${lista(kw)}`;
}

function igual(a: Alternativa, b: Alternativa): boolean {
  return descreverContrato(a) === descreverContrato(b);
}

function Tela({
  analise,
  resultado,
  inicial,
}: {
  analise: Analise;
  resultado: Resultado;
  inicial: Simulacao;
}) {
  const [s, setSimulacao] = useState(inicial);
  const simular = useMutation({
    mutationFn: (pedido: PedidoDeSimulacao) => api.simular(resultado.id, pedido),
    onSuccess: setSimulacao,
  });
  const alvo = s.comparada ?? undefined;
  const testado = simular.isSuccess;
  const ano = s.referencia.meses.map((m) => m.competencia);
  const contas = resultado.conteudo.contas.filter((c) => ano.includes(c.competencia));
  return (
    <section className="coluna larga">
      <Resposta simulacao={s} alvo={alvo} testado={testado} />
      <GraficoDosPicos contas={contas} atual={s.referencia} alvo={alvo} />

      <section>
        <h2>Contratos comparados</h2>
        <div className="rola em-blocos">
          <table>
            <thead>
              <tr>
                <th scope="col">Contrato</th>
                <th scope="col">Custo em 12 meses</th>
                <th scope="col">Diferença no ano</th>
                <th scope="col">Meses com cobrança extra</th>
                <th scope="col">Mês mais caro</th>
              </tr>
            </thead>
            <tbody>
              {[s.referencia, ...s.alternativas].map((a, i) => (
                <tr
                  key={`${i}${descreverContrato(a)}`}
                  data-destaque={alvo !== undefined && i > 0 && igual(a, alvo)}
                >
                  <th scope="row">
                    {descreverContrato(a)}
                    {i === 0 && <span className="suave">Contrato atual</span>}
                  </th>
                  <td data-rotulo="Custo em 12 meses">{reais(a.custo_anual)}</td>
                  <td data-rotulo="No ano">{i === 0 ? "igual" : economia(a)}</td>
                  <td data-rotulo="Meses com cobrança extra">
                    {a.meses_com_ultrapassagem.length === 0
                      ? "Nenhum"
                      : a.meses_com_ultrapassagem.map(mesCurto).join(", ")}
                  </td>
                  <td data-rotulo="Mês mais caro">{mesCurto(a.pior_mes)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      <Testar
        key={inicial.referencia.custo_anual}
        analise={analise}
        referencia={s.referencia}
        ocupado={simular.isPending}
        testar={(p) => {
          simular.mutate(p);
        }}
      />
      {simular.isError && <Falha erro={simular.error} />}

      {alvo && (
        <section>
          <h2>E se o uso aumentar?</h2>
          <p>
            Refizemos os 12 meses com mais consumo e com picos maiores, para o contrato{" "}
            {descreverContrato(alvo)}.
          </p>
          <TabelaDeAumentos simulacao={s} alvo={alvo} />
        </section>
      )}
      {alvo && (
        <details className="separado">
          <summary>Mês a mês</summary>
          <TabelaDosMeses atual={s.referencia} alvo={alvo} contas={contas} />
        </details>
      )}
      <section>
        <h2>O que esta estimativa considera</h2>
        <ul className="limites">
          {[...s.modalidades_nao_simuladas, ...s.premissas].map((x) => (
            <li key={x}>{x}</li>
          ))}
        </ul>
        <MaximasPorHorario analise={analise} meses={ano} />
      </section>
    </section>
  );
}

function economia(a: Alternativa): string {
  if (ehZero(a.diferenca_anual)) return "igual";
  const valor = `${reais(semSinal(a.diferenca_anual))} ${ehNegativo(a.diferenca_anual) ? "a mais" : "a menos"}`;
  return a.diferenca_percentual ? `${valor} (${numero(semSinal(a.diferenca_percentual))}%)` : valor;
}

function Resposta({
  simulacao: s,
  alvo,
  testado,
}: {
  simulacao: Simulacao;
  alvo: Alternativa | undefined;
  testado: boolean;
}) {
  if (!alvo || (!testado && !s.melhor)) {
    return (
      <div className="resumo">
        <h1>O contrato atual é o mais barato</h1>
        <p className="grande">
          {descreverContrato(s.referencia)} custou {reais(s.referencia.custo_anual)} nos 12 meses.
          Nenhum outro contrato que testamos sairia por menos.
        </p>
      </div>
    );
  }
  const melhora = !ehNegativo(alvo.diferenca_anual) && !ehZero(alvo.diferenca_anual);
  return (
    <div className="resumo">
      <h1>
        {melhora
          ? `Com ${descreverContrato(alvo)}, o ano custaria menos`
          : `${descreverContrato(alvo)} não compensa`}
      </h1>
      <p className="valor-em-analise">
        <span>
          <strong>{reais(semSinal(alvo.diferenca_anual))}</strong>{" "}
          {melhora ? "a menos em 12 meses" : "a mais em 12 meses"}, estimativa
        </span>
      </p>
      <p className="grande">
        {melhora
          ? alvo.deixa_de_compensar_em
            ? `Deixa de compensar se o maior uso de potência crescer ${numero(alvo.deixa_de_compensar_em)}%. As cobranças em conferência não entram nesta conta.`
            : "Continua compensando mesmo com o dobro do pico de potência. As cobranças em conferência não entram nesta conta."
          : `O contrato atual, ${descreverContrato(s.referencia)}, sai por menos com o uso destes 12 meses.`}
      </p>
    </div>
  );
}

function GraficoDosPicos({
  contas,
  atual,
  alvo,
}: {
  contas: Conta[];
  atual: Alternativa;
  alvo: Alternativa | undefined;
}) {
  const postos = Object.keys(atual.contrato.demanda) as Posto[];
  const mesma = alvo?.contrato.modalidade === atual.contrato.modalidade;
  return (
    <section>
      <h2>Quanto você reserva e quanto usa</h2>
      <p>
        Demanda contratada é a potência que a empresa reserva. Ela é paga inteira, mesmo quando o
        maior uso do mês fica abaixo. Se o uso passar de 5% acima do contrato, há uma cobrança
        extra.
      </p>
      {postos.map((p) => (
        <Picos
          key={p}
          contas={contas}
          posto={p}
          titulo={`Maior uso de potência${HORARIO[p]}`}
          atual={atual.contrato.demanda[p]}
          testada={mesma ? alvo.contrato.demanda[p] : undefined}
        />
      ))}
    </section>
  );
}

function Testar({
  analise,
  referencia,
  ocupado,
  testar,
}: {
  analise: Analise;
  referencia: Alternativa;
  ocupado: boolean;
  testar: (p: PedidoDeSimulacao) => void;
}) {
  const atual: Modalidade = referencia.contrato.modalidade;
  const [modalidade, setModalidade] = useState<Modalidade>(atual);
  const [kw, setKw] = useState<Record<string, string>>({});
  const [aumento, setAumento] = useState("");
  const [erro, setErro] = useState<string>();
  // Verde não informa o pico de cada horário; sem ele, a Azul seria um chute.
  const azulLivre = atual === "AZUL" || Object.keys(analise.demandas_por_posto).length > 0;
  return (
    <section>
      <h2>Testar outro contrato</h2>
      <form
        noValidate
        className="em-linha"
        onSubmit={(e) => {
          e.preventDefault();
          const demanda: Record<string, string> = {};
          for (const p of POSTOS[modalidade]) {
            const v = paraDecimal(kw[p] ?? "");
            if (!v || ehNegativo(v) || ehZero(v)) {
              setErro(`Digite a demanda${HORARIO[p]}, em kW.`);
              return;
            }
            demanda[p] = v;
          }
          const extra = aumento.trim() ? paraDecimal(aumento) : undefined;
          if (extra === null) {
            setErro("Digite o aumento só com número, como 7,5.");
            return;
          }
          setErro(undefined);
          testar({
            modalidade,
            demanda,
            aumentos: [...new Set(["5", "10", "20", ...(extra ? [extra] : [])])],
          });
        }}
      >
        <div className="campo">
          <label htmlFor="modalidade">Modalidade</label>
          <div className="caixa">
            <select
              id="modalidade"
              value={modalidade}
              onChange={(e) => {
                setModalidade(e.target.value as Modalidade);
              }}
            >
              <option value="VERDE">Verde</option>
              <option value="AZUL" disabled={!azulLivre}>
                Azul{azulLivre ? "" : " (faltam os picos por horário)"}
              </option>
            </select>
          </div>
        </div>
        {POSTOS[modalidade].map((p) => (
          <div className="campo" key={p}>
            <label htmlFor={`kw-${p}`}>Demanda{HORARIO[p]}</label>
            <div className="caixa">
              <input
                id={`kw-${p}`}
                inputMode="decimal"
                autoComplete="off"
                value={kw[p] ?? ""}
                onChange={(e) => {
                  setKw({ ...kw, [p]: e.target.value });
                }}
              />
              <span aria-hidden="true">kW</span>
            </div>
          </div>
        ))}
        <div className="campo">
          <label htmlFor="aumento">
            Outro aumento de uso <span className="suave">(se quiser)</span>
          </label>
          <div className="caixa">
            <input
              id="aumento"
              inputMode="decimal"
              autoComplete="off"
              value={aumento}
              onChange={(e) => {
                setAumento(e.target.value);
              }}
            />
            <span aria-hidden="true">%</span>
          </div>
        </div>
        <button type="submit" className="botao" disabled={ocupado}>
          {ocupado ? "Calculando" : "Testar"}
        </button>
      </form>
      {erro && (
        <p className="erro-do-campo" role="alert">
          {erro}
        </p>
      )}
    </section>
  );
}

function TabelaDeAumentos({ simulacao: s, alvo }: { simulacao: Simulacao; alvo: Alternativa }) {
  const sobe = (v: string) => (ehZero(v) ? "igual" : `+${numero(v)}%`);
  return (
    <div className="rola em-blocos">
      <table>
        <thead>
          <tr>
            <th scope="col">Consumo</th>
            <th scope="col">Pico de potência</th>
            <th scope="col">Contrato atual</th>
            <th scope="col">{descreverContrato(alvo)}</th>
            <th scope="col">Diferença no ano</th>
          </tr>
        </thead>
        <tbody>
          {s.cenarios.map((c) => (
            <tr key={`${c.aumento_consumo}|${c.aumento_demanda}`}>
              <th scope="row" data-rotulo="Consumo">
                {sobe(c.aumento_consumo)}
              </th>
              <td className="texto" data-rotulo="Pico de potência">
                {sobe(c.aumento_demanda)}
              </td>
              <td data-rotulo="Contrato atual">{reais(c.custo_atual)}</td>
              <td data-rotulo={descreverContrato(alvo)}>{reais(c.custo_alternativa)}</td>
              <td data-rotulo="No ano" className="total-da-linha">
                {ehZero(c.diferenca)
                  ? "igual"
                  : `${reais(semSinal(c.diferenca))} ${ehNegativo(c.diferenca) ? "a mais" : "a menos"}`}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function TabelaDosMeses({
  atual,
  alvo,
  contas,
}: {
  atual: Alternativa;
  alvo: Alternativa;
  contas: Conta[];
}) {
  return (
    <div className="rola em-blocos">
      <table>
        <thead>
          <tr>
            <th scope="col">Mês</th>
            <th scope="col">Maior uso</th>
            <th scope="col">Contrato atual</th>
            <th scope="col">{descreverContrato(alvo)}</th>
            <th scope="col">Cobrança extra no testado</th>
          </tr>
        </thead>
        <tbody>
          {atual.meses.map((m, i) => {
            const medida =
              contas.find((c) => c.competencia === m.competencia)?.demanda_medida ?? {};
            const outro = alvo.meses[i];
            return (
              <tr key={m.competencia}>
                <th scope="row">{mesCurto(m.competencia)}</th>
                <td data-rotulo="Maior uso">
                  {Object.entries(medida)
                    .map(([p, v]) => `${enxuto(v)} kW${HORARIO[p as Posto]}`)
                    .join(", ") || "sem dado"}
                </td>
                <td data-rotulo="Contrato atual">{reais(m.custo)}</td>
                <td data-rotulo={descreverContrato(alvo)}>{outro && reais(outro.custo)}</td>
                <td data-rotulo="Cobrança extra no testado">
                  {outro && (ehZero(outro.ultrapassagem) ? "Nenhuma" : reais(outro.ultrapassagem))}
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

/** Quem está na Verde só simula a Azul com o pico de cada horário. */
function MaximasPorHorario({ analise, meses }: { analise: Analise; meses: string[] }) {
  const consultas = useQueryClient();
  const [valores, setValores] = useState<Record<string, string>>(() =>
    Object.fromEntries(
      Object.entries(analise.demandas_por_posto).flatMap(([m, d]) =>
        Object.entries(d).map(([p, v]) => [`${m}|${p}`, numero(v)]),
      ),
    ),
  );
  const [erro, setErro] = useState<string>();
  const salvar = useMutation({
    mutationFn: (d: Demandas["meses"]) => api.enviarDemandas(analise.id, d),
    onSuccess: () => consultas.invalidateQueries({ queryKey: ["analise", analise.id] }),
  });
  if (analise.modalidade !== "VERDE") return null;
  return (
    <details className="separado">
      <summary>Informar os picos por horário para testar a Azul</summary>
      <p>
        A memória de massa do medidor traz esses valores. Peça à Light o maior pico na ponta e fora
        de ponta de cada mês.
      </p>
      {analise.progresso.ano_completo ? null : (
        <Aviso tipo="nota">
          <p>Preencha os 12 meses.</p>
        </Aviso>
      )}
      <form
        noValidate
        className="formulario"
        onSubmit={(e) => {
          e.preventDefault();
          const pronto: Demandas["meses"] = {};
          for (const m of meses) {
            const ponta = paraDecimal(valores[`${m}|PONTA`] ?? "");
            const fora = paraDecimal(valores[`${m}|FORA_PONTA`] ?? "");
            if (!ponta || !fora || ehNegativo(ponta) || ehNegativo(fora)) {
              setErro(`Faltam os dois picos de ${mes(m)}, em kW.`);
              return;
            }
            pronto[m] = { PONTA: ponta, FORA_PONTA: fora };
          }
          setErro(undefined);
          salvar.mutate(pronto);
        }}
      >
        <div className="rola">
          <table className="de-preencher">
            <thead>
              <tr>
                <th scope="col">Mês</th>
                <th scope="col">Na ponta, kW</th>
                <th scope="col">Fora de ponta, kW</th>
              </tr>
            </thead>
            <tbody>
              {meses.map((m) => (
                <tr key={m}>
                  <th scope="row">{mesCurto(m)}</th>
                  {(["PONTA", "FORA_PONTA"] as const).map((p) => (
                    <td key={p}>
                      <input
                        inputMode="decimal"
                        autoComplete="off"
                        aria-label={`Pico${HORARIO[p]} em ${mes(m)}, em kW`}
                        value={valores[`${m}|${p}`] ?? ""}
                        onChange={(e) => {
                          setValores({ ...valores, [`${m}|${p}`]: e.target.value });
                        }}
                      />
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {erro && (
          <p className="erro-do-campo" role="alert">
            {erro}
          </p>
        )}
        {salvar.isError && <Falha erro={salvar.error} />}
        <button type="submit" className="botao secundario" disabled={salvar.isPending}>
          {salvar.isPending ? "Calculando" : "Salvar picos e comparar com a Azul"}
        </button>
      </form>
    </details>
  );
}
