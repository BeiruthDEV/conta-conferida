import { useInfiniteQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { Link, useNavigate } from "react-router";
import { api } from "../api/cliente";
import { EscolherArquivos } from "../componentes/EscolherArquivos";
import { Carregando, Falha } from "../componentes/Estados";
import { useEnvios } from "../envios";
import { data, plural } from "../texto";
import { useEu, useTitulo } from "../usos";

export function Inicio() {
  useTitulo("Confira sua conta de energia");
  const eu = useEu();
  const ir = useNavigate();
  const consultas = useQueryClient();
  const { enviar, guardar } = useEnvios();
  const criar = useMutation({
    mutationFn: async (arquivos: File[]) => ({ analise: await api.criarAnalise(), arquivos }),
    onSuccess: async ({ analise, arquivos }) => {
      consultas.setQueryData(["analise", analise.id], analise);
      void consultas.invalidateQueries({ queryKey: ["analises"] });
      if (arquivos.length > 0) enviar(analise.id, arquivos);
      await ir(`/analises/${analise.id}${arquivos.length > 0 ? "" : "/digitar"}`);
    },
  });
  return (
    <>
      <section className="abertura">
        <div>
          <h1>Confira sua conta de energia</h1>
          <p className="grande">
            Para empresas do Rio com contas da Light no Grupo A, modalidades Verde e Azul.
          </p>
          <div className="acoes">
            <EscolherArquivos
              rotulo={criar.isPending ? "Abrindo" : "Enviar faturas"}
              aoEscolher={(arquivos) => {
                if (eu.data) {
                  criar.mutate(arquivos);
                } else {
                  guardar(arquivos);
                  void ir("/entrar?depois=enviar");
                }
              }}
            />
            {eu.data ? (
              <button
                type="button"
                className="ligacao"
                disabled={criar.isPending}
                onClick={() => {
                  criar.mutate([]);
                }}
              >
                Digitar uma conta
              </button>
            ) : (
              <Link to="/entrar?depois=digitar">Digitar uma conta</Link>
            )}
          </div>
          {criar.isError && <Falha erro={criar.error} />}
        </div>
        <Exemplo />
      </section>
      {eu.data && <Historico />}
    </>
  );
}

/** Mostra o que o produto faz: refaz a linha e marca onde o valor não bate. */
function Exemplo() {
  return (
    <figure className="exemplo">
      <div className="papel">
        <p className="cabecalho-do-papel">
          <strong>Maio de 2025</strong>
          <span>Conta fictícia</span>
        </p>
        <dl>
          <div className="marcada">
            <dt>Demanda, 200 kW</dt>
            <dd>7.888,89</dd>
            <svg viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true">
              <path d="M2 66C0 22 4 7 28 4c30-3 67-2 70 36 3 44-8 55-40 57C26 99 1 99 3 48" />
            </svg>
          </div>
          <div>
            <dt>Consumo na ponta, 2.100{"\u00a0"}kWh</dt>
            <dd>4.804,88</dd>
          </div>
          <div>
            <dt>Consumo fora de ponta, 28.100{"\u00a0"}kWh</dt>
            <dd>20.120,62</dd>
          </div>
          <div>
            <dt>Iluminação pública</dt>
            <dd>1.090,63</dd>
          </div>
          <div className="total-do-papel">
            <dt>Total</dt>
            <dd>33.905,02</dd>
          </div>
        </dl>
      </div>
      <figcaption>
        Refazemos cada linha com a tarifa oficial. Aqui, 200 kW deveriam custar R${"\u00a0"}
        7.576,49: são R${"\u00a0"}312,40 a conferir.
      </figcaption>
    </figure>
  );
}

function Historico() {
  const paginas = useInfiniteQuery({
    queryKey: ["analises"],
    queryFn: ({ pageParam }) => api.analises(pageParam),
    initialPageParam: undefined as string | undefined,
    getNextPageParam: (ultima) => ultima.proximo ?? undefined,
  });
  if (paginas.isPending) return <Carregando texto="Buscando suas análises" />;
  if (paginas.isError) return <Falha erro={paginas.error} tentar={() => void paginas.refetch()} />;
  const itens = paginas.data.pages.flatMap((p) => p.itens);
  if (itens.length === 0) return null;
  return (
    <section className="historico">
      <h2>Continuar de onde parou</h2>
      <ul>
        {itens.map((a) => (
          <li key={a.id}>
            <Link to={`/analises/${a.id}`}>{a.nome}</Link>
            <span className="suave">
              {a.meses > 0 ? plural(a.meses, "conta", "contas") : "Sem contas ainda"}, criada em{" "}
              {data(a.criada_em)}
            </span>
          </li>
        ))}
      </ul>
      {paginas.hasNextPage && (
        <button
          type="button"
          className="botao secundario"
          disabled={paginas.isFetchingNextPage}
          onClick={() => void paginas.fetchNextPage()}
        >
          Mostrar mais
        </button>
      )}
    </section>
  );
}
