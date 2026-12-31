import { Link } from "react-router";
import type { Analise } from "../api/cliente";

const PASSOS = [
  ["", "Enviar contas"],
  ["conferir", "Conferir dados"],
  ["resultados", "Ver resultados"],
  ["cenarios", "Comparar cenários"],
] as const;

export function Passos({ analise, atual }: { analise: Analise; atual: 1 | 2 | 3 | 4 }) {
  const prontas = analise.faturas.some((f) => f.situacao === "PRONTA");
  const abertos = [true, analise.faturas.length > 0, prontas, prontas];
  return (
    <nav aria-label="Passos" className="passos">
      <ol>
        {PASSOS.map(([caminho, nome], i) => {
          const n = i + 1;
          const conteudo = (
            <>
              <span className="numero">{n}</span>
              <span>{nome}</span>
            </>
          );
          return (
            <li key={nome} data-situacao={n === atual ? "atual" : n < atual ? "feito" : "depois"}>
              {n === atual ? (
                <span aria-current="step">{conteudo}</span>
              ) : abertos[i] ? (
                <Link to={`/analises/${analise.id}${caminho && `/${caminho}`}`}>{conteudo}</Link>
              ) : (
                <span aria-disabled="true">{conteudo}</span>
              )}
            </li>
          );
        })}
      </ol>
    </nav>
  );
}
