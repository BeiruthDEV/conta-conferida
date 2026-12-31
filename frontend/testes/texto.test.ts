import { describe, expect, it } from "vitest";
import { descrever, mudancas, paraApi } from "../src/campos";
import {
  comSinal, ehZero, enxuto, lista, mesCurto, numero, paraDecimal, reais, somarMeses,
} from "../src/texto"; // prettier-ignore

describe("valores", () => {
  it("escreve em reais sem arredondar", () => {
    expect(reais("7888.89")).toBe("R$\u00a07.888,89");
    expect(reais("0")).toBe("R$\u00a00,00");
    expect(reais("-1234567.8")).toBe("-R$\u00a01.234.567,80");
    expect(reais("99999999999999999.01")).toBe("R$\u00a099.999.999.999.999.999,01");
    expect(comSinal("312.40")).toBe("+R$\u00a0312,40");
    expect(comSinal("0.00")).toBe("R$\u00a00,00");
    expect(numero("0.51072000")).toBe("0,51072000");
    expect(enxuto("200.00")).toBe("200");
    expect(enxuto("100")).toBe("100");
    expect(ehZero("-0.00")).toBe(true);
  });

  it("lê o que a pessoa digita", () => {
    const casos: [string, string | null][] = [
      ["1.234,56", "1234.56"], ["R$ 7.888,89", "7888.89"], ["1.234", "1234"], ["27.02", "27.02"],
      ["0.123", "0.123"], ["-10,5", "-10.5"], ["24%", "24"], [",5", "0.5"], ["1,2,3", null],
      ["1.23,4", null], ["abc", null], ["12.34,5", null], ["1e5", null],
    ]; // prettier-ignore
    for (const [digitado, esperado] of casos)
      expect(paraDecimal(digitado), digitado).toBe(esperado);
  });
});

describe("campos", () => {
  it("converte e aponta o erro do campo certo", () => {
    expect(paraApi(0, "competencia", "3/2025")).toEqual({ valor: "2025-03" });
    expect(paraApi(0, "competencia", "13/2025")).toHaveProperty("erro");
    expect(paraApi(0, "dias", "30,5")).toHaveProperty("erro");
    expect(paraApi(1, "valor", " ")).toEqual({ valor: null });
    expect(
      mudancas(
        { "1|valor": "10,00", "0|dias": "x", "0|municipio": "Rio" },
        { "0|municipio": "Rio" },
      ),
    ).toEqual({
      campos: [{ linha: 1, nome: "valor", valor: "10.00" }],
      erros: { "0|dias": "Digite só o número, como 1.234,56." },
    });
  });

  it("dá nome às medições e às demandas", () => {
    expect(descrever(0, "medicao_DEMANDA_ATIVA_FORA_PONTA").rotulo).toBe(
      "Demanda medida fora de ponta",
    );
    expect(descrever(0, "medicao_ENERGIA_ATIVA_PONTA_anterior").rotulo).toBe(
      "Energia medida na ponta, leitura anterior",
    );
    expect(descrever(0, "demanda_contratada_UNICO").rotulo).toBe("Demanda contratada");
  });
});

it("trata meses", () => {
  expect(somarMeses("2025-01", -1)).toBe("2024-12");
  expect(somarMeses("2024-12", 1)).toBe("2025-01");
  expect(mesCurto("2025-03")).toBe("mar/2025");
  expect(lista(["março", "abril", "maio"])).toBe("março, abril e maio");
});
