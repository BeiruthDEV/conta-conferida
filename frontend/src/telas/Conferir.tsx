import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { Link, useNavigate, useParams } from "react-router";
import {
  api,
  ErroDaApi,
  type Analise,
  type Campo,
  type Fatura,
  type Mudanca,
} from "../api/cliente";
import {
  chave,
  descrever,
  paraApi,
  paraLer,
  paraTela,
  valoresNaTela,
  porImportancia,
} from "../campos";
import { CampoDaConta } from "../componentes/Campo";
import { Pagina } from "../componentes/Documento";
import { Aviso, Carregando, Falha } from "../componentes/Estados";
import { Formulario } from "../componentes/Formulario";
import { Passos } from "../componentes/Passos";
import { comSinal, dataEHora, ehZero, mes, plural, reais } from "../texto";
import { useAnalise, useTitulo } from "../usos";

export default function Conferir() {
  const { analiseId = "", faturaId } = useParams();
  useTitulo("Conferir dados");
  const analise = useAnalise(analiseId);
  if (analise.isPending) return <Carregando />;
  if (analise.isError) return <Falha erro={analise.error} tentar={() => void analise.refetch()} />;
  const contas = analise.data.faturas.filter(
    (f) => f.situacao === "REVISAR" || f.situacao === "PRONTA" || f.id === faturaId,
  );
  const atual =
    contas.find((f) => f.id === faturaId) ??
    contas.find((f) => f.situacao === "REVISAR") ??
    contas[0];
  return (
    <>
      <Passos analise={analise.data} atual={2} />
      {atual ? (
        <Conta key={atual.id} analise={analise.data} contas={contas} id={atual.id} />
      ) : (
        <section className="coluna">
          <h1>Nenhuma conta para conferir</h1>
          <p>
            <Link to={`/analises/${analiseId}`}>Envie um PDF</Link> ou{" "}
            <Link to={`/analises/${analiseId}/digitar`}>digite uma conta</Link>.
          </p>
        </section>
      )}
    </>
  );
}

function Conta({
  analise,
  contas,
  id,
}: {
  analise: Analise;
  contas: Analise["faturas"];
  id: string;
}) {
  const consultas = useQueryClient();
  const ir = useNavigate();
  const fatura = useQuery({ queryKey: ["fatura", id], queryFn: () => api.fatura(id) });
  const [foco, setFoco] = useState<Campo>();
  const [lado, setLado] = useState<"campo" | "documento">("campo");
  const alturas = useRef({ campo: 0, documento: 0 });

  // No celular, cada lado volta exatamente para onde estava.
  useLayoutEffect(() => {
    window.scrollTo({ top: alturas.current[lado], behavior: "instant" });
  }, [lado]);

  const aoMudar = async (nova: Fatura) => {
    consultas.setQueryData(["fatura", id], nova);
    await Promise.all([
      consultas.invalidateQueries({ queryKey: ["analise", analise.id] }),
      consultas.invalidateQueries({ queryKey: ["revisoes", id] }),
    ]);
  };
  const aoFalhar = (erro: unknown) => {
    if (erro instanceof ErroDaApi && erro.codigo === "versao_antiga") void fatura.refetch();
  };
  const corrigir = useMutation({
    mutationFn: (campos: Mudanca[]) => api.corrigir(id, fatura.data?.versao ?? 1, campos),
    onSuccess: aoMudar,
    onError: aoFalhar,
  });
  const apagarLinha = useMutation({
    mutationFn: (linha: number) => api.apagarLinha(id, linha, fatura.data?.versao ?? 1),
    onSuccess: aoMudar,
    onError: aoFalhar,
  });

  if (fatura.isPending) return <Carregando texto="Abrindo a conta" />;
  if (fatura.isError) return <Falha erro={fatura.error} tentar={() => void fatura.refetch()} />;
  const f = fatura.data;
  const duvidas = porImportancia(f.campos.filter((c) => c.revisar));
  const visto = foco ?? duvidas[0];
  const pagina = visto?.pagina ?? f.pagina ?? 1;
  const nome = f.competencia ? mes(f.competencia) : "Conta sem mês";
  const seguinte = contas.find((c) => c.id !== id && c.situacao === "REVISAR");

  return (
    <div className={f.arquivo_id ? "conferencia" : "coluna"} data-lado={lado}>
      {f.arquivo_id && (
        <div className="troca" role="group" aria-label="O que mostrar">
          {(["campo", "documento"] as const).map((qual) => (
            <button
              key={qual}
              type="button"
              aria-pressed={lado === qual}
              onClick={() => {
                alturas.current[lado] = window.scrollY;
                setLado(qual);
              }}
            >
              {qual === "campo" ? "Dados" : "Documento"}
            </button>
          ))}
        </div>
      )}
      <div className="lado-campos">
        <div className="campo escolha-da-conta">
          <label htmlFor="conta">Conta</label>
          <div className="caixa">
            <select
              id="conta"
              value={id}
              onChange={(e) => void ir(`/analises/${analise.id}/conferir/${e.target.value}`)}
            >
              {contas.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.competencia ? mes(c.competencia) : "Sem mês"}
                  {c.a_conferir > 0
                    ? `, ${c.a_conferir} a conferir`
                    : c.situacao === "REVISAR"
                      ? ", falta dado"
                      : ""}
                </option>
              ))}
            </select>
          </div>
        </div>

        {duvidas.length > 0 ? (
          <UmPorVez
            fatura={f}
            duvidas={duvidas}
            ocupado={corrigir.isPending}
            salvar={(m) => {
              corrigir.mutate([m]);
            }}
            aoVer={setFoco}
          />
        ) : (
          <section>
            <h1>
              {f.problemas.length > 0
                ? `Falta dado em ${nome}`
                : `A conta de ${nome} está conferida`}
            </h1>
            {f.situacao === "FORA_DO_ESCOPO" && (
              <Aviso tipo="atencao">
                <p>Esta conta não entra no resultado. {f.motivo}</p>
              </Aviso>
            )}
            {f.problemas.length > 0 ? (
              <Aviso tipo="atencao">
                <ul>
                  {f.problemas.map((p) => (
                    <li key={p}>{p}</li>
                  ))}
                </ul>
                <p>Preencha em “Todos os dados desta conta”, logo abaixo.</p>
              </Aviso>
            ) : (
              <div className="acoes">
                {seguinte ? (
                  <Link className="botao" to={`/analises/${analise.id}/conferir/${seguinte.id}`}>
                    Conferir {seguinte.competencia ? mes(seguinte.competencia) : "a próxima conta"}
                  </Link>
                ) : (
                  <Link className="botao" to={`/analises/${analise.id}/resultados`}>
                    Ver resultados
                  </Link>
                )}
              </div>
            )}
          </section>
        )}
        {corrigir.isError && <Falha erro={corrigir.error} />}
        {apagarLinha.isError && <Falha erro={apagarLinha.error} />}

        <p className="soma">
          As cobranças somam <strong>{f.soma ? reais(f.soma) : "R$ 0,00"}</strong>
          {f.total ? (
            <>
              {" "}
              e o total impresso é <strong>{reais(f.total)}</strong>.{" "}
              {f.diferenca && !ehZero(f.diferenca)
                ? `Diferença de ${comSinal(f.diferenca)}: confira os valores das linhas.`
                : "Os dois batem."}
            </>
          ) : (
            "."
          )}
        </p>

        <details
          key={f.problemas.length > 0 && duvidas.length === 0 ? "falta" : "ok"}
          open={f.problemas.length > 0 && duvidas.length === 0}
          className="separado"
        >
          <summary>Todos os dados desta conta</summary>
          <Formulario
            key={f.versao}
            iniciais={valoresNaTela(f.campos)}
            campos={f.campos}
            acao="Salvar correções"
            ocupado={corrigir.isPending || apagarLinha.isPending}
            salvar={(campos) => {
              corrigir.mutate(campos);
            }}
            aoFocar={setFoco}
            apagarLinha={(n) => {
              apagarLinha.mutate(n);
            }}
          />
        </details>
        <Correcoes id={id} />
      </div>
      {f.arquivo_id && (
        <div className="lado-documento">
          <Pagina
            key={pagina}
            arquivo={f.arquivo_id}
            pagina={pagina}
            caixa={visto?.caixa ?? null}
          />
        </div>
      )}
    </div>
  );
}

/** Um campo em dúvida por vez, com o motivo e o trecho lido. */
function UmPorVez({
  fatura,
  duvidas,
  ocupado,
  salvar,
  aoVer,
}: {
  fatura: Fatura;
  duvidas: Campo[];
  ocupado: boolean;
  salvar: (m: Mudanca) => void;
  aoVer: (c: Campo) => void;
}) {
  const [posicao, setPosicao] = useState(0);
  const [texto, setTexto] = useState<{ de: string; valor: string }>();
  const [erro, setErro] = useState<{ de: string; mensagem: string }>();
  const entrada = useRef<HTMLInputElement & HTMLSelectElement>(null);
  const mexeu = useRef(false);
  const campo = duvidas[posicao % duvidas.length];
  const k = campo ? chave(campo.linha, campo.nome) : "";
  useEffect(() => {
    if (campo) aoVer(campo);
    // Só depois da primeira resposta: na chegada, o foco fica no começo da página.
    if (mexeu.current) entrada.current?.focus({ preventScroll: true });
    // Troca de campo, e não cada nova leitura dos dados.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [k]);
  if (!campo) return null;
  const valor = texto?.de === k ? texto.valor : paraTela(campo.linha, campo.nome, campo.valor);
  const daLinha = fatura.campos.find(
    (c) => c.linha === campo.linha && c.nome === "descricao",
  )?.valor;
  const mudou = valor !== paraTela(campo.linha, campo.nome, campo.valor);
  return (
    <section className="um-por-vez">
      <h1>
        {duvidas.length === 1 ? "Falta conferir 1 dado" : `Faltam conferir ${duvidas.length} dados`}
      </h1>
      {duvidas.length > 15 && (
        <Aviso tipo="atencao">
          <p>
            Esta cópia está difícil de ler. O PDF baixado no site da Light costuma dispensar esta
            conferência. <Link to={`/analises/${fatura.analise_id}`}>Enviar outra cópia</Link>
          </p>
        </Aviso>
      )}
      <form
        noValidate
        onSubmit={(e) => {
          e.preventDefault();
          const lido = paraApi(campo.linha, campo.nome, valor);
          if ("erro" in lido) {
            setErro({ de: k, mensagem: lido.erro });
            return;
          }
          mexeu.current = true;
          salvar({ linha: campo.linha, nome: campo.nome, valor: lido.valor });
        }}
      >
        {campo.linha > 0 && (
          <p>
            Linha {campo.linha} da conta{daLinha && `: “${daLinha}”`}
          </p>
        )}
        <p>{campo.motivo ?? "Não tivemos certeza na leitura."}</p>
        <CampoDaConta
          ref={entrada}
          linha={campo.linha}
          nome={campo.nome}
          valor={valor}
          erro={erro?.de === k ? erro.mensagem : undefined}
          mudar={(v) => {
            setTexto({ de: k, valor: v });
            setErro(undefined);
          }}
        />
        {campo.trecho && <p className="ajuda">O PDF diz: “{campo.trecho}”</p>}
        <div className="acoes">
          <button type="submit" className={valor ? "botao" : "botao secundario"} disabled={ocupado}>
            {ocupado
              ? "Salvando"
              : mudou
                ? "Corrigir"
                : valor
                  ? "Está certo"
                  : "Não consta na conta"}
          </button>
          {duvidas.length > 1 && (
            <button
              type="button"
              className="ligacao"
              onClick={() => {
                mexeu.current = true;
                setPosicao((posicao + 1) % duvidas.length);
              }}
            >
              Deixar para depois
            </button>
          )}
        </div>
      </form>
    </section>
  );
}

function Correcoes({ id }: { id: string }) {
  const [aberto, setAberto] = useState(false);
  const revisoes = useQuery({
    queryKey: ["revisoes", id],
    queryFn: () => api.revisoes(id),
    enabled: aberto,
  });
  return (
    <details
      onToggle={(e) => {
        setAberto(e.currentTarget.open);
      }}
    >
      <summary>Histórico de correções</summary>
      {revisoes.isError && <Falha erro={revisoes.error} />}
      {revisoes.data?.length === 0 && <p>Nenhuma correção feita nesta conta.</p>}
      {revisoes.data && revisoes.data.length > 0 && (
        <>
          <p className="suave">
            {plural(revisoes.data.length, "registro feito", "registros feitos")} por você.
          </p>
          <ul className="arquivos">
            {revisoes.data.map((r) => (
              <li key={`${r.feita_em}${r.linha}${r.nome}`}>
                <span>
                  {descrever(r.linha, r.nome).rotulo}
                  {r.linha > 0 && `, linha ${r.linha}`}:{" "}
                  {r.valor_anterior === r.valor_novo
                    ? `confirmado (${paraLer(r.linha, r.nome, r.valor_novo)})`
                    : `de ${paraLer(r.linha, r.nome, r.valor_anterior)} para ${paraLer(r.linha, r.nome, r.valor_novo)}`}
                </span>
                <span className="suave">{dataEHora(r.feita_em)}</span>
              </li>
            ))}
          </ul>
        </>
      )}
    </details>
  );
}
