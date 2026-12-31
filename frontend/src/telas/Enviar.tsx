import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router";
import { api, endereco, type Analise } from "../api/cliente";
import { EscolherArquivos } from "../componentes/EscolherArquivos";
import { Aviso, Carregando, Falha } from "../componentes/Estados";
import { Meses } from "../componentes/Meses";
import { Passos } from "../componentes/Passos";
import { useEnvios } from "../envios";
import { data, dataEHora, mes, plural } from "../texto";
import { useAnalise, useTitulo } from "../usos";

export default function Enviar() {
  const { analiseId = "" } = useParams();
  useTitulo("Enviar contas");
  const analise = useAnalise(analiseId);
  if (analise.isPending) return <Carregando />;
  if (analise.isError) return <Falha erro={analise.error} tentar={() => void analise.refetch()} />;
  return <Conteudo analise={analise.data} />;
}

function Conteudo({ analise }: { analise: Analise }) {
  const { envios, enviar, dispensar } = useEnvios();
  const meus = envios.filter((e) => e.analise === analise.id);
  const andando = meus.filter((e) => e.situacao !== "recusado");
  const recusados = meus.filter((e) => e.situacao === "recusado");
  const lendo = analise.arquivos.filter((a) => a.situacao === "NA_FILA" || a.situacao === "LENDO");
  const falhas = analise.arquivos.filter((a) => a.situacao === "FALHOU");
  const prontas = analise.faturas.filter((f) => f.situacao === "PRONTA");
  const conferir = analise.faturas.filter((f) => f.situacao === "REVISAR");
  const fora = analise.faturas.filter((f) => f.situacao !== "PRONTA" && f.situacao !== "REVISAR");
  const vazia = analise.arquivos.length === 0 && analise.faturas.length === 0 && meus.length === 0;
  const parada = andando.length === 0 && lendo.length === 0;
  return (
    <>
      <Passos analise={analise} atual={1} />
      <section className="coluna">
        <h1>{vazia ? "Envie as contas em PDF" : "Suas contas"}</h1>
        {vazia && (
          <p className="grande">
            Uma conta já dá para conferir. Com 12 meses seguidos, também comparamos contratos.
          </p>
        )}
        <Meses analise={analise} />

        {andando.length > 0 && (
          <p className="carregando" role="status">
            <span className="girando" aria-hidden="true" />
            Enviando {andando[0]?.nome}
            {andando.length > 1 && `. Faltam ${andando.length - 1}`}
          </p>
        )}
        {lendo.length > 0 && (
          <p className="carregando" role="status">
            <span className="girando" aria-hidden="true" />
            Lendo {plural(lendo.length, "conta", "contas")}. Conta digitalizada demora um pouco
            mais.
          </p>
        )}

        {parada && conferir.length > 0 && (
          <div className="proximo">
            <p>
              {conferir.length === 1
                ? "Uma conta tem dados que precisam do seu olho."
                : `${conferir.length} contas têm dados que precisam do seu olho.`}
            </p>
            <Link className="botao" to={`/analises/${analise.id}/conferir`}>
              Conferir dados
            </Link>
            {prontas.length > 0 && (
              <Link to={`/analises/${analise.id}/resultados`}>Ver resultados só das prontas</Link>
            )}
          </div>
        )}
        {parada && conferir.length === 0 && prontas.length > 0 && (
          <div className="proximo">
            <p>Nenhum dado das contas recebidas ficou em dúvida.</p>
            <Link className="botao" to={`/analises/${analise.id}/resultados`}>
              Ver resultados
            </Link>
            <Link to={`/analises/${analise.id}/conferir`}>Conferir os dados lidos</Link>
          </div>
        )}

        {recusados.map((e) => (
          <Aviso key={e.id} tipo="erro">
            <p>
              <strong>{e.nome}</strong> não foi enviado. {e.mensagem}
            </p>
            <button
              type="button"
              className="ligacao"
              onClick={() => {
                dispensar(e.id);
              }}
            >
              Entendi
            </button>
          </Aviso>
        ))}
        {falhas.map((a) => (
          <ArquivoComFalha
            key={a.id}
            analise={analise}
            id={a.id}
            nome={a.nome}
            mensagem={a.mensagem}
          />
        ))}
        {fora.map((f) => (
          <ContaDeFora key={f.id} analise={analise} fatura={f} />
        ))}

        <EscolherArquivos
          solta
          secundario={!vazia}
          rotulo={vazia ? "Enviar faturas" : "Enviar mais contas"}
          aoEscolher={(arquivos) => {
            enviar(analise.id, arquivos);
          }}
        />
        <p>
          Sem o PDF? <Link to={`/analises/${analise.id}/digitar`}>Digite uma conta</Link>.
        </p>
        {!vazia && <Detalhes analise={analise} />}
      </section>
    </>
  );
}

function useMudar(analise: string) {
  const consultas = useQueryClient();
  return () => consultas.invalidateQueries({ queryKey: ["analise", analise] });
}

function ArquivoComFalha(p: {
  analise: Analise;
  id: string;
  nome: string;
  mensagem: string | null;
}) {
  const mudar = useMudar(p.analise.id);
  const acao = useMutation({
    mutationFn: (qual: "reler" | "apagar") =>
      qual === "reler" ? api.reler(p.id) : api.apagarArquivo(p.id),
    onSuccess: mudar,
  });
  return (
    <Aviso tipo="erro">
      <p>
        <strong>{p.nome}</strong>: {p.mensagem ?? "não conseguimos ler este arquivo."} As outras
        contas seguem normalmente.
      </p>
      {acao.isError && <Falha erro={acao.error} />}
      <div className="acoes">
        <button
          type="button"
          className="botao secundario"
          disabled={acao.isPending}
          onClick={() => {
            acao.mutate("reler");
          }}
        >
          Tentar ler de novo
        </button>
        <button
          type="button"
          className="ligacao"
          disabled={acao.isPending}
          onClick={() => {
            acao.mutate("apagar");
          }}
        >
          Tirar da lista
        </button>
      </div>
    </Aviso>
  );
}

function ContaDeFora({
  analise,
  fatura,
}: {
  analise: Analise;
  fatura: Analise["faturas"][number];
}) {
  const mudar = useMudar(analise.id);
  const apagar = useMutation({ mutationFn: () => api.apagarFatura(fatura.id), onSuccess: mudar });
  const incluir = useMutation({ mutationFn: () => api.mesmaUnidade(fatura.id), onSuccess: mudar });
  const arquivo = analise.arquivos.find((a) => a.id === fatura.arquivo_id);
  return (
    <Aviso tipo="atencao">
      <p>
        <strong>
          {arquivo?.nome ?? "Conta digitada"}
          {fatura.competencia && ` (${mes(fatura.competencia)})`}
        </strong>{" "}
        ficou de fora. {fatura.motivo}
      </p>
      {apagar.isError && <Falha erro={apagar.error} />}
      {incluir.isError && <Falha erro={incluir.error} />}
      <div className="acoes">
        {fatura.situacao === "OUTRA_UNIDADE" && (
          <button
            type="button"
            className="botao secundario"
            disabled={incluir.isPending}
            onClick={() => {
              incluir.mutate();
            }}
          >
            É da mesma unidade
          </button>
        )}
        {fatura.situacao === "FORA_DO_ESCOPO" && (
          <Link to={`/analises/${analise.id}/conferir/${fatura.id}`}>Ver o que foi lido</Link>
        )}
        <button
          type="button"
          className="ligacao"
          disabled={apagar.isPending}
          onClick={() => {
            apagar.mutate();
          }}
        >
          Tirar da análise
        </button>
      </div>
    </Aviso>
  );
}

function Detalhes({ analise }: { analise: Analise }) {
  const mudar = useMudar(analise.id);
  const consultas = useQueryClient();
  const ir = useNavigate();
  const [nome, setNome] = useState(analise.nome);
  const renomear = useMutation({
    mutationFn: () => api.renomear(analise.id, nome),
    onSuccess: async () => {
      await consultas.invalidateQueries({ queryKey: ["analises"] });
      await mudar();
    },
  });
  const apagarArquivo = useMutation({ mutationFn: api.apagarArquivo, onSuccess: mudar });
  const apagar = useMutation({
    mutationFn: () => api.apagarAnalise(analise.id),
    onSuccess: async () => {
      await ir("/", { replace: true });
      consultas.removeQueries({ queryKey: ["analise", analise.id] });
      await consultas.invalidateQueries({ queryKey: ["analises"] });
    },
  });
  return (
    <div className="separado">
      <details>
        <summary>Arquivos enviados ({analise.arquivos.length})</summary>
        <ul className="arquivos">
          {analise.arquivos.map((a) => {
            const lidas = analise.faturas.filter((f) => f.arquivo_id === a.id);
            return (
              <li key={a.id}>
                <span>
                  <a href={endereco.original(a.id)}>{a.nome}</a>
                  <span className="suave">
                    {lidas.map((f) => (f.competencia ? mes(f.competencia) : "sem mês")).join(", ")}
                  </span>
                </span>
                <button
                  type="button"
                  className="ligacao"
                  disabled={apagarArquivo.isPending || a.situacao === "LENDO"}
                  onClick={() => {
                    if (
                      window.confirm(
                        `Apagar ${a.nome}? O PDF, os dados lidos dele e os resultados que o usaram somem.`,
                      )
                    )
                      apagarArquivo.mutate(a.id);
                  }}
                >
                  Apagar<span className="so-leitor"> {a.nome}</span>
                </button>
              </li>
            );
          })}
        </ul>
        {apagarArquivo.isError && <Falha erro={apagarArquivo.error} />}
      </details>
      {analise.resultados.length > 0 && (
        <details>
          <summary>Resultados anteriores ({analise.resultados.length})</summary>
          <ul className="arquivos">
            {analise.resultados.map((r) => (
              <li key={r.id}>
                <Link to={`/analises/${analise.id}/resultados/${r.id}`}>Resultado {r.numero}</Link>
                <span className="suave">
                  {dataEHora(r.criado_em)}
                  {r.atual && ", é o atual"}
                </span>
              </li>
            ))}
          </ul>
        </details>
      )}
      <details>
        <summary>Nome e exclusão desta análise</summary>
        <form
          className="em-linha"
          onSubmit={(e) => {
            e.preventDefault();
            renomear.mutate();
          }}
        >
          <div className="campo">
            <label htmlFor="nome-da-analise">Nome</label>
            <div className="caixa">
              <input
                id="nome-da-analise"
                value={nome}
                maxLength={80}
                required
                onChange={(e) => {
                  setNome(e.target.value);
                }}
              />
            </div>
          </div>
          <button type="submit" className="botao secundario" disabled={renomear.isPending}>
            Salvar nome
          </button>
        </form>
        {renomear.isSuccess && <p role="status">Nome salvo.</p>}
        {renomear.isError && <Falha erro={renomear.error} />}
        <p>
          Criada em {data(analise.criada_em)}. Excluir apaga os PDFs, os dados, os resultados e os
          relatórios desta análise.
        </p>
        <button
          type="button"
          className="botao perigo"
          disabled={apagar.isPending}
          onClick={() => {
            if (
              window.confirm(
                `Excluir “${analise.nome}” e tudo o que há nela? Não dá para desfazer.`,
              )
            )
              apagar.mutate();
          }}
        >
          Excluir esta análise
        </button>
        {apagar.isError && <Falha erro={apagar.error} />}
      </details>
    </div>
  );
}
