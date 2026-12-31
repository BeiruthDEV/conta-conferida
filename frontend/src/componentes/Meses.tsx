import type { Analise } from "../api/cliente";
import { lista, mes, plural, somarMeses } from "../texto";

/** O ano como um carnê: cada canhoto é um mês. */
export function Meses({ analise }: { analise: Analise }) {
  const { recebidos, necessarios, ausentes, ano_completo } = analise.progresso;
  const validas = analise.faturas.filter(
    (f) => f.competencia && (f.situacao === "PRONTA" || f.situacao === "REVISAR"),
  );
  const situacoes = new Map(validas.map((f) => [f.competencia ?? "", f.situacao]));
  const ordenados = [...situacoes.keys()].sort();
  const primeiro = ordenados[0];
  const ultimo = ordenados.at(-1);
  if (!primeiro || !ultimo) return null;
  // Mais de um ano: mostra os 12 mais recentes. Menos: do primeiro mês em diante.
  const inicio = primeiro < somarMeses(ultimo, -11) ? somarMeses(ultimo, -11) : primeiro;
  const doze = Array.from({ length: necessarios }, (_, i) => somarMeses(inicio, i));
  return (
    <section aria-label="Meses recebidos" className="ano">
      <p className="contagem">
        {recebidos <= necessarios
          ? `${recebidos} de ${necessarios} meses recebidos`
          : plural(recebidos, "mês recebido", "meses recebidos")}
      </p>
      <ol className="carne">
        {doze.map((c) => {
          const situacao = situacoes.get(c);
          const estado = situacao === "PRONTA" ? "pronta" : situacao ? "conferir" : "falta";
          const [nome, ano] = [mes(c).slice(0, 3), c.slice(0, 4)];
          return (
            <li key={c} data-estado={estado}>
              <strong>{nome}</strong>
              <span className="ano-do-mes">{ano}</span>
              {estado === "pronta" ? (
                <svg viewBox="0 0 24 24" aria-hidden="true">
                  <path d="M4 13l5 6L20 5" />
                </svg>
              ) : null}
              <span className="estado">
                {estado === "pronta" ? "pronta" : estado === "conferir" ? "conferir" : "falta"}
              </span>
            </li>
          );
        })}
      </ol>
      {ausentes.length > 0 ? (
        <p>
          {ausentes.length === 1
            ? `Faltou a conta de ${mes(ausentes[0] ?? "")}.`
            : `Faltaram as contas de ${lista(ausentes.map(mes))}.`}{" "}
          Envie {ausentes.length === 1 ? "o PDF" : "os PDFs"} para comparar o ano inteiro.
        </p>
      ) : (
        !ano_completo && (
          <p>
            Você já pode conferir {recebidos === 1 ? "esta conta" : "estas contas"}. Com 12 meses
            seguidos, também dá para comparar contratos.
          </p>
        )
      )}
    </section>
  );
}
