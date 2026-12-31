/** Formato brasileiro. Valores são texto do começo ao fim: nada aqui vira ponto flutuante. */

const MESES = [
  "janeiro", "fevereiro", "março", "abril", "maio", "junho",
  "julho", "agosto", "setembro", "outubro", "novembro", "dezembro",
]; // prettier-ignore

export function ehZero(valor: string): boolean {
  return /^-?0*(\.0*)?$/.test(valor);
}

export function ehNegativo(valor: string): boolean {
  return valor.startsWith("-") && !ehZero(valor);
}

export function semSinal(valor: string): string {
  return valor.replace(/^-/, "");
}

/** "7888.9" → "7.888,9". Sem arredondar. */
export function numero(valor: string): string {
  const [inteiro = "0", decimais = ""] = semSinal(valor).split(".");
  const grupos = inteiro.replace(/\B(?=(\d{3})+$)/g, ".");
  return (ehNegativo(valor) ? "-" : "") + grupos + (decimais ? `,${decimais}` : "");
}

/** Como `numero`, sem os zeros à direita: "200.00" → "200". */
export function enxuto(valor: string): string {
  return numero(valor.includes(".") ? valor.replace(/\.?0+$/, "") : valor);
}

export function reais(valor: string): string {
  const [inteiro = "0", decimais = ""] = semSinal(valor).split(".");
  return `${ehNegativo(valor) ? "-" : ""}R$\u00a0${numero(`${inteiro}.${decimais.padEnd(2, "0")}`)}`;
}

export function comSinal(valor: string): string {
  return ehZero(valor) || ehNegativo(valor) ? reais(valor) : `+${reais(valor)}`;
}

/** O que a pessoa digitou → texto decimal. Nulo quando não é número. */
export function paraDecimal(digitado: string): string | null {
  let limpo = digitado.replace(/R\$|%|\s/g, "");
  if (limpo.includes(",")) {
    if (!/^-?(\d+|\d{1,3}(\.\d{3})+)?,\d+$/.test(limpo)) return null;
    limpo = limpo
      .replaceAll(".", "")
      .replace(",", ".")
      .replace(/^(-?)\./, "$10.");
  } else if (/^-?[1-9]\d{0,2}(\.\d{3})+$/.test(limpo)) {
    limpo = limpo.replaceAll(".", "");
  }
  return /^-?\d+(\.\d+)?$/.test(limpo) ? limpo : null;
}

export function mes(competencia: string): string {
  const [ano = "", m = "1"] = competencia.split("-");
  return `${MESES[+m - 1] ?? ""} de ${ano}`;
}

export function mesCurto(competencia: string): string {
  const [ano = "", m = "1"] = competencia.split("-");
  return `${(MESES[+m - 1] ?? "").slice(0, 3)}/${ano}`;
}

export function data(iso: string): string {
  return iso.slice(0, 10).split("-").reverse().join("/");
}

export function dataEHora(iso: string): string {
  return new Date(iso).toLocaleString("pt-BR", { dateStyle: "short", timeStyle: "short" });
}

export function plural(quantos: number, um: string, varios: string): string {
  return `${quantos} ${quantos === 1 ? um : varios}`;
}

export function lista(itens: string[]): string {
  return itens.length < 2
    ? (itens[0] ?? "")
    : `${itens.slice(0, -1).join(", ")} e ${itens.at(-1) ?? ""}`;
}

/** Soma `quantos` meses a uma competência: ("2025-01", -1) → "2024-12". */
export function somarMeses(competencia: string, quantos: number): string {
  const [ano = "0", m = "1"] = competencia.split("-");
  const total = +ano * 12 + +m - 1 + quantos;
  return `${Math.floor(total / 12)}-${String((total % 12) + 1).padStart(2, "0")}`;
}
