/** Nome, tipo e explicação de cada campo da conta, em palavras de quem não é da área. */

import type { Campo, Mudanca } from "./api/cliente";
import { data, mesCurto, numero, paraDecimal } from "./texto";

type Tipo = "numero" | "inteiro" | "data" | "mes" | "texto" | "sim_nao" | "escolha";

interface Descricao {
  rotulo: string;
  tipo: Tipo;
  ajuda?: string;
  unidade?: string;
  opcoes?: Record<string, string>;
}

const POSTOS = { UNICO: "Dia todo", PONTA: "Na ponta", FORA_PONTA: "Fora de ponta" };

export const TIPOS: Record<string, string> = {
  CONSUMO: "Consumo de energia",
  DEMANDA: "Demanda",
  ULTRAPASSAGEM: "Ultrapassagem de demanda",
  ENERGIA_REATIVA: "Energia reativa excedente",
  DEMANDA_REATIVA: "Demanda reativa excedente",
  BANDEIRA: "Bandeira tarifária",
  TRIBUTO: "Tributo",
  ILUMINACAO_PUBLICA: "Iluminação pública",
  MULTA: "Multa",
  JUROS: "Juros",
  ATUALIZACAO: "Atualização monetária",
  CREDITO: "Crédito ou devolução",
  RETENCAO: "Retenção de tributo",
  OUTRO: "Outra cobrança",
};

const CONTA: Record<string, Descricao> = {
  competencia: { rotulo: "Mês da conta", tipo: "mes" },
  leitura_anterior: { rotulo: "Data da leitura anterior", tipo: "data" },
  leitura_atual: { rotulo: "Data da leitura atual", tipo: "data" },
  proxima_leitura: { rotulo: "Próxima leitura", tipo: "data" },
  vencimento: { rotulo: "Vencimento", tipo: "data" },
  dias: { rotulo: "Dias do período", tipo: "inteiro" },
  municipio: {
    rotulo: "Município",
    tipo: "texto",
    ajuda: "Define a cobrança de iluminação pública.",
  },
  total_impresso: { rotulo: "Total a pagar", tipo: "numero", unidade: "R$" },
  total_nota: { rotulo: "Total da nota fiscal", tipo: "numero", unidade: "R$" },
  subgrupo: {
    rotulo: "Subgrupo",
    tipo: "escolha",
    ajuda: "Depende da tensão que chega ao imóvel. Aparece perto do nome, como “Grupo A4”.",
    opcoes: { A4: "A4", AS: "AS", A3a: "A3a", A3: "A3", A2: "A2", A1: "A1" },
  },
  modalidade: {
    rotulo: "Modalidade",
    tipo: "escolha",
    ajuda: "É o tipo de contrato: Verde tem uma demanda só; Azul tem uma para cada horário.",
    opcoes: { VERDE: "Verde", AZUL: "Azul" },
  },
  medicao_no_secundario: {
    rotulo: "A conta avisa “Perda de transformação”?",
    tipo: "sim_nao",
    ajuda: "O aviso fica no quadro de mensagens da conta. Com ele, a Light soma 2,5% às medições.",
  },
  // Na conta digitada, vale para todas as linhas de energia e demanda.
  aliquota_icms: { rotulo: "Alíquota do ICMS", tipo: "numero", unidade: "%" },
  // Não é campo da conta: aparece só no histórico, quando a pessoa inclui uma conta de fora.
  mesma_unidade: { rotulo: "É da mesma unidade", tipo: "sim_nao" },
  periodo_de_testes: { rotulo: "Conta em período de testes", tipo: "sim_nao" },
  rural_ou_sazonal: { rotulo: "Unidade rural ou sazonal", tipo: "sim_nao" },
  base_pis: { rotulo: "Base do PIS", tipo: "numero", unidade: "R$" },
  aliquota_pis: { rotulo: "Alíquota do PIS", tipo: "numero", unidade: "%" },
  valor_pis: { rotulo: "Valor do PIS", tipo: "numero", unidade: "R$" },
  base_cof: { rotulo: "Base da Cofins", tipo: "numero", unidade: "R$" },
  aliquota_cofins: { rotulo: "Alíquota da Cofins", tipo: "numero", unidade: "%" },
  valor_cofins: { rotulo: "Valor da Cofins", tipo: "numero", unidade: "R$" },
  valor_icms: { rotulo: "Valor do ICMS", tipo: "numero", unidade: "R$" },
  soma_pis_cofins: { rotulo: "Soma de PIS e Cofins", tipo: "numero", unidade: "R$" },
};

const LINHA: Record<string, Descricao> = {
  descricao: { rotulo: "Texto da linha", tipo: "texto" },
  tipo: { rotulo: "O que esta linha cobra", tipo: "escolha", opcoes: TIPOS },
  posto: { rotulo: "Horário", tipo: "escolha", opcoes: POSTOS },
  unidade: { rotulo: "Unidade", tipo: "escolha", opcoes: { kW: "kW", kWh: "kWh" } },
  quantidade: { rotulo: "Quantidade", tipo: "numero" },
  preco: { rotulo: "Preço com tributos", tipo: "numero", unidade: "R$" },
  tarifa: { rotulo: "Tarifa sem tributos", tipo: "numero", unidade: "R$" },
  valor: { rotulo: "Valor cobrado", tipo: "numero", unidade: "R$" },
  pis_cofins: { rotulo: "PIS e Cofins da linha", tipo: "numero", unidade: "R$" },
  base_icms: { rotulo: "Base do ICMS", tipo: "numero", unidade: "R$" },
  aliquota_icms: { rotulo: "Alíquota do ICMS", tipo: "numero", unidade: "%" },
  icms: { rotulo: "ICMS da linha", tipo: "numero", unidade: "R$" },
  referencia: {
    rotulo: "Valor de referência",
    tipo: "numero",
    unidade: "R$",
    ajuda: "Em multa e juros, é o total da conta que atrasou.",
  },
  dias: { rotulo: "Dias", tipo: "inteiro" },
  composicao: {
    rotulo: "Entra na soma da conta?",
    tipo: "escolha",
    opcoes: { SOMA: "Sim, soma no total", INFORMATIVO: "Não, é só informação" },
  },
};

const GRANDEZAS: Record<string, [string, string, string?]> = {
  ENERGIA_ATIVA: ["Energia medida", "kWh", "É a energia usada ao longo do mês."],
  DEMANDA_ATIVA: [
    "Demanda medida",
    "kW",
    "É o maior pico de potência do mês, em intervalos de 15 minutos.",
  ],
  ENERGIA_REATIVA: ["Energia reativa medida", "kWh"],
  DEMANDA_REATIVA: ["Demanda reativa medida", "kW"],
};
const NO_HORARIO: Record<string, string> = {
  UNICO: "",
  PONTA: " na ponta",
  FORA_PONTA: " fora de ponta",
};
const LEITURA: Record<string, string> = {
  _anterior: ", leitura anterior",
  _atual: ", leitura atual",
  _constante: ", constante do medidor",
};

export function descrever(linha: number, nome: string): Descricao {
  const direta = (linha ? LINHA : CONTA)[nome];
  if (direta) return direta;
  const contratada = /^demanda_contratada_(\w+)$/.exec(nome);
  if (contratada) {
    return {
      rotulo: `Demanda contratada${NO_HORARIO[contratada[1] ?? ""] ?? ""}`,
      tipo: "numero",
      unidade: "kW",
      ajuda: "É a potência reservada no contrato. Você paga por ela mesmo sem usar tudo.",
    };
  }
  const medicao = /^medicao_([A-Z]+_[A-Z]+)_(PONTA|FORA_PONTA|UNICO)(_\w+)?$/.exec(nome);
  const grandeza = medicao && GRANDEZAS[medicao[1] ?? ""];
  if (medicao && grandeza) {
    const parte = medicao[3] ?? "";
    return {
      rotulo: grandeza[0] + (NO_HORARIO[medicao[2] ?? ""] ?? "") + (LEITURA[parte] ?? ""),
      tipo: "numero",
      ...(parte ? {} : { unidade: grandeza[1], ...(grandeza[2] ? { ajuda: grandeza[2] } : {}) }),
    };
  }
  return { rotulo: nome.replaceAll("_", " "), tipo: "texto" };
}

/** O que define a conta vem antes: mês, datas, contrato, medições e só depois os tributos. */
export function porImportancia(campos: Campo[]): Campo[] {
  const ordem = Object.keys(CONTA);
  const peso = (c: Campo) => {
    if (c.linha > 0) return 1000 + c.linha;
    if (c.nome.startsWith("demanda_contratada")) return ordem.indexOf("modalidade") + 0.5;
    if (c.nome.startsWith("medicao_") && !(c.nome in CONTA))
      return ordem.indexOf("modalidade") + 0.6;
    return ordem.indexOf(c.nome);
  };
  return [...campos].sort((a, b) => peso(a) - peso(b));
}

export const chave = (linha: number, nome: string) => `${linha}|${nome}`;

/** Valor canônico da API → como aparece na caixa de texto. */
export function paraTela(linha: number, nome: string, valor: string | null): string {
  if (valor === null) return "";
  switch (descrever(linha, nome).tipo) {
    case "numero":
    case "inteiro":
      return numero(valor);
    case "mes":
      return valor.split("-").reverse().join("/");
    default:
      return valor;
  }
}

/** Igual a `paraTela`, para leitura: datas e opções por extenso. */
export function paraLer(linha: number, nome: string, valor: string | null): string {
  if (valor === null) return "vazio";
  const d = descrever(linha, nome);
  if (d.tipo === "data") return data(valor);
  if (d.tipo === "mes") return mesCurto(valor);
  if (d.tipo === "escolha") return d.opcoes?.[valor] ?? valor;
  if (d.tipo === "sim_nao") return valor === "true" ? "Sim" : "Não";
  return paraTela(linha, nome, valor);
}

export type Convertido = { valor: string | null } | { erro: string };

/** O que está na caixa → valor canônico da API, ou o motivo de não servir. */
export function paraApi(linha: number, nome: string, digitado: string): Convertido {
  const texto = digitado.trim();
  if (!texto) return { valor: null };
  const { tipo } = descrever(linha, nome);
  if (tipo === "numero" || tipo === "inteiro") {
    const valor = paraDecimal(texto);
    if (valor === null) return { erro: "Digite só o número, como 1.234,56." };
    if (tipo === "inteiro" && valor.includes(".")) return { erro: "Digite um número inteiro." };
    return { valor };
  }
  if (tipo === "mes") {
    const partes = /^(\d{1,2})\s*[/-]\s*(\d{4})$/.exec(texto);
    const m = partes?.[1] ?? "0";
    if (!partes || +m < 1 || +m > 12) return { erro: "Digite mês e ano, como 03/2025." };
    return { valor: `${partes[2] ?? ""}-${m.padStart(2, "0")}` };
  }
  return { valor: texto };
}

/** Só o que mudou, já convertido. `erros` usa a mesma chave dos campos. */
export function mudancas(
  digitados: Record<string, string>,
  originais: Record<string, string>,
): { campos: Mudanca[]; erros: Record<string, string> } {
  const campos: Mudanca[] = [];
  const erros: Record<string, string> = {};
  for (const [k, texto] of Object.entries(digitados)) {
    if (texto === (originais[k] ?? "")) continue;
    const [linha = "0", nome = ""] = k.split("|");
    const lido = paraApi(+linha, nome, texto);
    if ("erro" in lido) erros[k] = lido.erro;
    else campos.push({ linha: +linha, nome, valor: lido.valor });
  }
  return { campos, erros };
}

export function valoresNaTela(campos: Campo[]): Record<string, string> {
  return Object.fromEntries(
    campos.map((c) => [chave(c.linha, c.nome), paraTela(c.linha, c.nome, c.valor)]),
  );
}
