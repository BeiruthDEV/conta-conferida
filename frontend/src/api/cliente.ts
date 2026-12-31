import type { components } from "./esquema";

type Modelos = components["schemas"];
export type Analise = Modelos["AnaliseNaTela"];
export type PaginaDeAnalises = Modelos["PaginaDeAnalises"];
export type Arquivo = Modelos["ArquivoNaTela"];
export type FaturaNaLista = Modelos["FaturaNaLista"];
export type Fatura = Modelos["FaturaNaTela"];
export type Campo = Modelos["CampoNaTela"];
export type Mudanca = Modelos["Mudanca"];
export type Revisao = Modelos["RevisaoNaTela"];
export type Resultado = Modelos["ResultadoNaTela"];
export type Conteudo = Modelos["Conteudo"];
export type Conta = Modelos["ContaConferida"];
export type Achado = Modelos["AchadoNaConta"];
export type Evidencia = Modelos["Evidencia"];
export type Simulacao = Modelos["Simulacao"];
export type Alternativa = Modelos["Alternativa"];
export type PedidoDeSimulacao = Modelos["PedidoDeSimulacao"];
export type Demandas = Modelos["Demandas"];
export type Posto = Modelos["Posto"];

export class ErroDaApi extends Error {
  constructor(
    mensagem: string,
    readonly codigo: string,
    readonly status: number,
    readonly pedido?: string,
  ) {
    super(mensagem);
  }
}

interface CorpoDeErro {
  erro: { codigo: string; mensagem: string; request_id: string };
}

async function pedir<T>(metodo: string, caminho: string, corpo?: unknown): Promise<T> {
  const arquivo = corpo instanceof FormData;
  let resposta: Response;
  try {
    resposta = await fetch(`/api${caminho}`, {
      method: metodo,
      credentials: "same-origin",
      headers: corpo === undefined || arquivo ? {} : { "Content-Type": "application/json" },
      body: corpo === undefined ? undefined : arquivo ? corpo : JSON.stringify(corpo),
    });
  } catch {
    throw new ErroDaApi(
      "Não conseguimos falar com o servidor. Confira sua conexão e tente de novo.",
      "sem_conexao",
      0,
    );
  }
  if (!resposta.ok) {
    const lido = (await resposta.json().catch(() => null)) as CorpoDeErro | null;
    throw new ErroDaApi(
      lido?.erro.mensagem ?? "O servidor não respondeu como esperado. Tente de novo.",
      lido?.erro.codigo ?? "desconhecido",
      resposta.status,
      lido?.erro.request_id,
    );
  }
  const texto = await resposta.text();
  return (texto ? JSON.parse(texto) : undefined) as T;
}

function comArquivo(arquivo: File): FormData {
  const dados = new FormData();
  dados.append("arquivo", arquivo);
  return dados;
}

interface Credenciais {
  email: string;
  senha: string;
}

export const api = {
  eu: () => pedir<{ email: string }>("GET", "/eu"),
  cadastrar: (c: Credenciais) => pedir<{ email: string }>("POST", "/usuarios", c),
  entrar: (c: Credenciais) => pedir<{ email: string }>("POST", "/sessoes", c),
  sair: () => pedir<undefined>("DELETE", "/sessoes/atual"),
  excluirAcesso: (senha: string) => pedir<undefined>("POST", "/eu/exclusao", { senha }),

  analises: (cursor?: string) =>
    pedir<PaginaDeAnalises>(
      "GET",
      cursor ? `/analises?cursor=${encodeURIComponent(cursor)}` : "/analises",
    ),
  criarAnalise: (nome?: string) => pedir<Analise>("POST", "/analises", nome ? { nome } : {}),
  analise: (id: string) => pedir<Analise>("GET", `/analises/${id}`),
  renomear: (id: string, nome: string) => pedir<Analise>("PATCH", `/analises/${id}`, { nome }),
  apagarAnalise: (id: string) => pedir<undefined>("DELETE", `/analises/${id}`),
  usarTarifasNovas: (id: string) => pedir<Analise>("POST", `/analises/${id}/tarifas`),

  enviar: (analise: string, arquivo: File) =>
    pedir<Arquivo>("POST", `/analises/${analise}/arquivos`, comArquivo(arquivo)),
  reler: (arquivo: string) => pedir<undefined>("POST", `/arquivos/${arquivo}/reprocessar`),
  apagarArquivo: (arquivo: string) => pedir<undefined>("DELETE", `/arquivos/${arquivo}`),

  digitar: (analise: string, campos: Mudanca[]) =>
    pedir<Fatura>("POST", `/analises/${analise}/faturas`, { campos }),
  fatura: (id: string) => pedir<Fatura>("GET", `/faturas/${id}`),
  corrigir: (id: string, versao: number, campos: Mudanca[]) =>
    pedir<Fatura>("PATCH", `/faturas/${id}`, { versao, campos }),
  mesmaUnidade: (id: string) => pedir<Fatura>("POST", `/faturas/${id}/mesma-unidade`),
  apagarFatura: (id: string) => pedir<undefined>("DELETE", `/faturas/${id}`),
  apagarLinha: (id: string, linha: number, versao: number) =>
    pedir<Fatura>("DELETE", `/faturas/${id}/linhas/${linha}?versao=${versao}`),
  revisoes: (id: string) => pedir<Revisao[]>("GET", `/faturas/${id}/revisoes`),

  enviarMedicoes: (analise: string, arquivo: File) =>
    pedir<{ horas: number }>("PUT", `/analises/${analise}/medicoes`, comArquivo(arquivo)),
  enviarDemandas: (analise: string, meses: Demandas["meses"]) =>
    pedir<undefined>("PUT", `/analises/${analise}/demandas`, { meses }),

  calcular: (analise: string) => pedir<Resultado>("POST", `/analises/${analise}/resultados`),
  resultado: (id: string) => pedir<Resultado>("GET", `/resultados/${id}`),
  simular: (resultado: string, pedido: PedidoDeSimulacao) =>
    pedir<Simulacao>("POST", `/resultados/${resultado}/simulacoes`, pedido),
};

export const endereco = {
  pagina: (arquivo: string, pagina: number) => `/api/arquivos/${arquivo}/paginas/${pagina}`,
  original: (arquivo: string) => `/api/arquivos/${arquivo}/original`,
  relatorio: (resultado: string) => `/api/resultados/${resultado}/relatorio.pdf`,
};
