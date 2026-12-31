import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Link, useParams } from "react-router";
import {
  api,
  endereco,
  type Achado,
  type Analise,
  type Conta,
  type Conteudo,
  type Resultado,
} from "../api/cliente";
import { Trecho } from "../componentes/Documento";
import { Aviso, Carregando, Falha } from "../componentes/Estados";
import { Passos } from "../componentes/Passos";
import {
  comSinal,
  dataEHora,
  ehZero,
  lista,
  mes,
  mesCurto,
  numero,
  plural,
  reais,
  semSinal,
} from "../texto";
import { useAnalise, useTitulo } from "../usos";

export default function Resultados() {
  const { analiseId = "", resultadoId } = useParams();
  useTitulo("Resultados");
  const analise = useAnalise(analiseId);
  const resultado = useQuery({
    // A versão entra na chave: corrigir um dado pede um resultado novo.
    queryKey: ["resultado", analiseId, resultadoId ?? analise.data?.versao],
    queryFn: () => (resultadoId ? api.resultado(resultadoId) : api.calcular(analiseId)),
    enabled:
      Boolean(resultadoId) || analise.data?.faturas.some((f) => f.situacao === "PRONTA") === true,
    staleTime: Infinity,
  });
  if (analise.isPending) return <Carregando />;
  if (analise.isError) return <Falha erro={analise.error} tentar={() => void analise.refetch()} />;
  return (
    <>
      <Passos analise={analise.data} atual={3} />
      {resultado.data ? (
        <Tela analise={analise.data} resultado={resultado.data} />
      ) : resultado.isError ? (
        <Falha erro={resultado.error} tentar={() => void resultado.refetch()} />
      ) : resultado.isFetching ? (
        <Carregando texto="Refazendo a conta, linha por linha" />
      ) : (
        <section className="coluna">
          <h1>Ainda não há conta pronta</h1>
          <p>Termine de conferir os dados de pelo menos uma conta para ver o resultado.</p>
          <Link className="botao" to={`/analises/${analiseId}/conferir`}>
            Conferir dados
          </Link>
        </section>
      )}
    </>
  );
}

function Tela({ analise, resultado }: { analise: Analise; resultado: Resultado }) {
  const c = resultado.conteudo;
  const r = c.resumo;
  const divergem = c.achados.filter((a) => a.divergencia);
  const semDado = c.achados.filter((a) => !a.divergencia);
  return (
    <section className="coluna larga">
      {!resultado.atual && (
        <Aviso tipo="nota">
          <p>
            Este é o resultado {resultado.numero}, de {dataEHora(resultado.criado_em)}. Os dados
            mudaram depois dele.{" "}
            <Link to={`/analises/${analise.id}/resultados`}>Ver o resultado atual</Link>
          </p>
        </Aviso>
      )}
      <div className="resumo">
        <h1>
          {divergem.length === 0
            ? "Nada a conferir no que deu para verificar"
            : `${plural(divergem.length, "cobrança", "cobranças")} para você conferir`}
        </h1>
        {(!ehZero(r.a_mais) || !ehZero(r.a_menos)) && (
          <p className="valor-em-analise">
            {!ehZero(r.a_mais) && (
              <span>
                <strong>{reais(r.a_mais)}</strong> acima do esperado
              </span>
            )}
            {!ehZero(r.a_menos) && (
              <span>
                <strong>{reais(semSinal(r.a_menos))}</strong> abaixo do esperado
              </span>
            )}
          </p>
        )}
        <p className="grande">{r.proximo_passo}</p>
        <div className="acoes">
          <a className="botao" href={endereco.relatorio(resultado.id)} download>
            Baixar relatório em PDF
          </a>
          {resultado.atual && (
            <Link to={`/analises/${analise.id}/cenarios`}>Comparar cenários</Link>
          )}
        </div>
        <Cobertura analise={analise} conteudo={c} />
      </div>

      {divergem.length > 0 && (
        <section>
          <h2>Divergências a conferir</h2>
          <ul className="achados">
            {divergem.map((a, i) => (
              <Item key={a.id} achado={a} conteudo={c} aberto={i === 0} />
            ))}
          </ul>
        </section>
      )}
      {semDado.length > 0 && (
        <section>
          <h2>Não foi possível verificar</h2>
          <p>
            Não são divergências. Falta um documento para saber quanto estas cobranças deveriam
            custar.
          </p>
          <SemVerificacao achados={semDado} />
          {resultado.atual && semDado.some((a) => /reativa/i.test(a.achado.titulo)) && (
            <Medicoes analise={analise} />
          )}
        </section>
      )}
      <section>
        <h2>Conta por conta</h2>
        <p>
          Comparamos três valores: o total impresso, a soma das linhas e o total esperado, que
          calculamos sem olhar para o impresso.
        </p>
        <div className="contas">
          {c.contas.map((conta) => (
            <ContaPorDentro key={conta.fatura_id} conta={conta} />
          ))}
        </div>
      </section>
      <section>
        <h2>Limites desta conferência</h2>
        <ul className="limites">
          {c.limitacoes.map((x) => (
            <li key={x}>{x}</li>
          ))}
        </ul>
        <p className="suave">
          Resultado {resultado.numero}, código {resultado.codigo}, gerado em{" "}
          {dataEHora(resultado.criado_em)}. Regras {c.versao_regras}. Tarifas da ANEEL válidas até{" "}
          {c.tarifas.vigente_ate.split("-").reverse().join("/")}.
        </p>
        {resultado.atual && analise.tarifas_desatualizadas && <TarifasNovas analise={analise} />}
      </section>
    </section>
  );
}

function Cobertura({ analise, conteudo: c }: { analise: Analise; conteudo: Conteudo }) {
  const r = c.resumo;
  return (
    <div className="cobertura">
      <p>
        Verificamos por completo {numero(r.verificado_percentual)}% do valor de{" "}
        {plural(c.meses_conferidos.length, "conta", "contas")}.
        {r.sem_verificacao > 0 &&
          ` Outros ${reais(r.valor_sem_verificacao)} dependem de documentos que não temos.`}
      </p>
      {c.meses_ausentes.length > 0 && (
        <p>
          {c.meses_ausentes.length === 1 ? "Falta a conta de " : "Faltam as contas de "}
          {lista(c.meses_ausentes.map(mes))}. <Link to={`/analises/${analise.id}`}>Enviar</Link>
        </p>
      )}
      {c.pendentes.length > 0 && (
        <p>
          {plural(c.pendentes.length, "conta ficou", "contas ficaram")} fora deste resultado.{" "}
          <Link to={`/analises/${analise.id}`}>Ver o motivo</Link>
        </p>
      )}
    </div>
  );
}

const CERTEZA = { ALTA: "Certeza alta", MEDIA: "Certeza média", BAIXA: "Certeza baixa" };

function explicacao(titulo: string): string | null {
  if (/demanda|ultrapassagem/i.test(titulo))
    return "Demanda é a potência que a empresa puxa da rede em um intervalo de 15 minutos. O contrato reserva uma quantidade, em kW.";
  if (/consum|energia/i.test(titulo)) return "Consumo é a energia usada ao longo do mês, em kWh.";
  return null;
}

function Item({
  achado: x,
  conteudo,
  aberto,
}: {
  achado: Achado;
  conteudo: Conteudo;
  aberto: boolean;
}) {
  // O conteúdo só é montado quando abre: cada item traz a imagem do trecho.
  const [visto, setVisto] = useState(aberto);
  const a = x.achado;
  const conta = conteudo.contas.find((c) => c.fatura_id === x.fatura_id);
  const noPdf = x.evidencias.filter((e) => e.pagina !== null && e.caixa !== null);
  const pagina = noPdf[0]?.pagina;
  const sobre = explicacao(a.titulo);
  return (
    <li>
      <details
        open={aberto}
        onToggle={(e) => {
          if (e.currentTarget.open) setVisto(true);
        }}
      >
        <summary>
          <span className="quando">{mesCurto(x.competencia)}</span>
          <span className="oque">{a.titulo}</span>
          <span className="quanto">{a.diferenca && comSinal(a.diferenca)}</span>
        </summary>
        {visto && (
          <div className="dentro">
            <p>{a.explicacao}</p>
            {conta?.arquivo_id && pagina && (
              <Trecho
                arquivo={conta.arquivo_id}
                pagina={pagina}
                caixas={noPdf.filter((e) => e.pagina === pagina).map((e) => e.caixa ?? [])}
                texto={noPdf.map((e) => e.trecho ?? "").join("; ")}
              />
            )}
            <p className="suave">
              {conta?.arquivo
                ? `${conta.arquivo}, página ${pagina ?? 1}, ${a.linhas.length === 1 ? "linha" : "linhas"} ${lista(a.linhas.map(String))}.`
                : `Conta digitada${a.linhas.length > 0 ? `, ${a.linhas.length === 1 ? "linha" : "linhas"} ${lista(a.linhas.map(String))}` : ""}.`}
            </p>
            <dl className="comparacao">
              <div>
                <dt>Cobrado</dt>
                <dd>{a.cobrado ? reais(a.cobrado) : "sem valor"}</dd>
              </div>
              <div>
                <dt>Esperado</dt>
                <dd>{a.esperado ? reais(a.esperado) : "sem valor"}</dd>
              </div>
              <div className="diferenca">
                <dt>Diferença</dt>
                <dd>{a.diferenca ? comSinal(a.diferenca) : "sem valor"}</dd>
              </div>
            </dl>
            <p>
              <strong>O que fazer:</strong> {a.proximo_passo}
            </p>
            <p>
              <strong>{CERTEZA[a.certeza]}.</strong> {a.por_que}
            </p>
            {sobre && <p>{sobre}</p>}
            <details className="calculo">
              <summary>Ver o cálculo e a regra</summary>
              <ol>
                {a.memoria.map((m) => (
                  <li key={m}>{m}</li>
                ))}
              </ol>
              {a.fontes.length > 0 && <p className="suave">Base: {a.fontes.join("; ")}.</p>}
            </details>
          </div>
        )}
      </details>
    </li>
  );
}

/** O mesmo motivo em vários meses vira uma linha só. */
function SemVerificacao({ achados }: { achados: Achado[] }) {
  const grupos = new Map<string, Achado[]>();
  for (const a of achados) {
    const k = a.achado.titulo + a.achado.explicacao + a.achado.proximo_passo;
    grupos.set(k, [...(grupos.get(k) ?? []), a]);
  }
  return (
    <ul className="sem-verificacao">
      {[...grupos.entries()].map(([k, itens]) => {
        const a = itens[0]?.achado;
        if (!a) return null;
        return (
          <li key={k}>
            <h3>{a.titulo.split(":")[0]}</h3>
            <p>
              {a.explicacao} {a.proximo_passo}
            </p>
            <p className="suave">
              {itens
                .map(
                  (i) =>
                    `${mesCurto(i.competencia)}${i.achado.cobrado ? `, ${reais(i.achado.cobrado)}` : ""}`,
                )
                .join("; ")}
            </p>
          </li>
        );
      })}
    </ul>
  );
}

function Medicoes({ analise }: { analise: Analise }) {
  const consultas = useQueryClient();
  const enviar = useMutation({
    mutationFn: (arquivo: File) => api.enviarMedicoes(analise.id, arquivo),
    onSuccess: () => consultas.invalidateQueries({ queryKey: ["analise", analise.id] }),
  });
  return (
    <details className="separado">
      <summary>Enviar as medições por hora</summary>
      <p>
        Peça à Light a “memória de massa” do medidor e salve em CSV, uma linha por hora, com esta
        primeira linha:
      </p>
      <p className="codigo">fim;posto;janela_capacitiva;ativa_kwh;reativa_kvarh;demanda_kw</p>
      <p className="codigo">2025-03-01T01:00;fora_ponta;sim;40,5;3,2;45</p>
      <p>
        O posto é “ponta” ou “fora_ponta”. A janela capacitiva é “sim” nas 6 horas da madrugada
        definidas pela Light. O arquivo precisa cobrir o período inteiro da conta.
      </p>
      <div className="campo">
        <label htmlFor="medicoes">Arquivo CSV</label>
        <input
          id="medicoes"
          type="file"
          accept=".csv,text/csv"
          onChange={(e) => {
            const arquivo = e.target.files?.[0];
            if (arquivo) enviar.mutate(arquivo);
            e.target.value = "";
          }}
        />
      </div>
      {enviar.isPending && <Carregando texto="Lendo as medições" />}
      {analise.horas_de_medicao > 0 && (
        <p role="status">
          {numero(String(analise.horas_de_medicao))} horas guardadas. Enviar outro arquivo troca
          estas.
        </p>
      )}
      {enviar.isError && <Falha erro={enviar.error} />}
    </details>
  );
}

const SITUACAO = {
  VERIFICADO: "Verificado",
  PARCIAL: "Quantidade não verificada",
  TRANSCRITO: "Só copiado da conta",
  NAO_VERIFICAVEL: "Só copiado da conta",
};

function ContaPorDentro({ conta: c }: { conta: Conta }) {
  const difere = c.linhas.some((l) => !ehZero(l.diferenca)) || !ehZero(c.diferenca_soma);
  return (
    <details>
      <summary>
        <span className="quando">{mesCurto(c.competencia)}</span>
        <span className="oque">
          {difere ? "Tem divergência" : c.parcial ? "Verificada em parte" : "Verificada"}
        </span>
        <span className="quanto">{reais(c.total_impresso)}</span>
      </summary>
      <div className="dentro">
        <dl className="comparacao">
          <div>
            <dt>Total impresso</dt>
            <dd>{reais(c.total_impresso)}</dd>
          </div>
          <div>
            <dt>Soma das linhas</dt>
            <dd>{reais(c.soma_lancamentos)}</dd>
          </div>
          <div>
            <dt>Total esperado{c.parcial && " (parcial)"}</dt>
            <dd>{reais(c.total_esperado)}</dd>
          </div>
        </dl>
        {c.parcial && (
          <p>
            No esperado, {reais(c.transcrito)} foram copiados da conta, porque faltou dado para
            calcular. Essa parte não foi verificada.
          </p>
        )}
        <div className="rola em-blocos">
          <table>
            <thead>
              <tr>
                <th scope="col">Item</th>
                <th scope="col">Cobrado</th>
                <th scope="col">Esperado</th>
                <th scope="col">Diferença</th>
              </tr>
            </thead>
            <tbody>
              {c.linhas.map((l, i) => (
                <tr key={`${l.linha ?? "x"}-${i}`}>
                  <th scope="row">
                    {l.nome}
                    <span className="suave">{SITUACAO[l.situacao]}</span>
                  </th>
                  <td data-rotulo="Cobrado">{reais(l.cobrado)}</td>
                  <td data-rotulo="Esperado">{reais(l.esperado)}</td>
                  <td data-rotulo="Diferença">{comSinal(l.diferenca)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <details className="calculo">
          <summary>Ver o cálculo de cada linha</summary>
          {c.linhas
            .filter((l) => l.memoria.length > 0)
            .map((l, i) => (
              <div key={`${l.linha ?? "x"}-${i}`}>
                <h3>{l.nome}</h3>
                <ol>
                  {l.memoria.map((m) => (
                    <li key={m}>{m}</li>
                  ))}
                </ol>
                <p className="suave">Base: {l.fontes.join("; ")}.</p>
              </div>
            ))}
        </details>
      </div>
    </details>
  );
}

function TarifasNovas({ analise }: { analise: Analise }) {
  const consultas = useQueryClient();
  const usar = useMutation({
    mutationFn: () => api.usarTarifasNovas(analise.id),
    onSuccess: (nova) => {
      consultas.setQueryData(["analise", analise.id], nova);
    },
  });
  return (
    <Aviso tipo="nota">
      <p>
        Há uma tabela de tarifas mais nova. Se você usar, criamos outro resultado e guardamos este.
      </p>
      <button
        type="button"
        className="botao secundario"
        disabled={usar.isPending}
        onClick={() => {
          usar.mutate();
        }}
      >
        Usar a tabela nova
      </button>
      {usar.isError && <Falha erro={usar.error} />}
    </Aviso>
  );
}
