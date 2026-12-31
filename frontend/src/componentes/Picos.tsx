import { useEffect, useRef, useState } from "react";
import type { Conta, Posto } from "../api/cliente";
import { enxuto, mes } from "../texto";

const A = 250;

/**
 * Picos medidos em cada mês contra a demanda reservada.
 * Aqui, e só aqui, valores viram número: servem para posicionar o desenho, nunca para calcular.
 */
export function Picos({
  contas,
  posto,
  titulo,
  atual,
  testada,
}: {
  contas: Conta[];
  posto: Posto;
  titulo: string;
  atual: string | undefined;
  testada: string | undefined;
}) {
  const [aceso, setAceso] = useState<number>();
  const figura = useRef<HTMLElement>(null);
  // Desenha na largura real: a letra fica do mesmo tamanho no celular e no computador.
  const [L, setLargura] = useState(720);
  useEffect(() => {
    const el = figura.current;
    if (!el) return;
    const observador = new ResizeObserver(() => {
      setLargura(Math.max(el.clientWidth, 280));
    });
    observador.observe(el);
    return () => {
      observador.disconnect();
    };
  }, []);
  const estreito = L < 560;
  const M = { topo: 18, direita: estreito ? 4 : 140, base: 34, esquerda: 4 };
  const picos = contas.map((c) => ({ mes: c.competencia, kw: c.demanda_medida[posto] }));
  const altura = (v: string | undefined) => (v ? +v : 0);
  const maximo = Math.max(...picos.map((p) => altura(p.kw)), altura(atual), altura(testada)) * 1.08;
  if (maximo <= 0 || picos.some((p) => p.kw === undefined)) return null;
  const y = (v: number) => M.topo + (A - M.topo - M.base) * (1 - v / maximo);
  const passo = (L - M.esquerda - M.direita) / picos.length;
  const base = A - M.base;
  const linhas = [
    { nome: "Contrato atual", kw: atual, classe: "linha-atual" },
    {
      nome: "Contrato testado",
      kw: testada === atual ? undefined : testada,
      classe: "linha-testada",
    },
  ].filter((l) => l.kw !== undefined);
  // Rótulos próximos demais se afastam; o traço fica no lugar certo.
  const rotulos = linhas.map((l) => ({ ...l, y: y(altura(l.kw)) })).sort((a, b) => a.y - b.y);
  const [um, dois] = rotulos;
  const segundo = um && dois ? Math.max(dois.y, um.y + 36) : 0;
  const escolhido = aceso === undefined ? undefined : picos[aceso];
  return (
    <figure className="picos" ref={figura}>
      <figcaption>
        <strong>{titulo}</strong>
        <span aria-live="polite">
          {escolhido
            ? `Em ${mes(escolhido.mes)}, ${enxuto(escolhido.kw ?? "0")} kW`
            : "Toque em um mês para ver o valor"}
        </span>
      </figcaption>
      {estreito && (
        <ul className="legenda">
          {linhas.map((l) => (
            <li key={l.nome}>
              <svg className={l.classe} aria-hidden="true">
                <line x1="0" x2="28" y1="2" y2="2" />
              </svg>
              {l.nome}, {enxuto(l.kw ?? "0")} kW
            </li>
          ))}
        </ul>
      )}
      <svg
        viewBox={`0 0 ${L} ${A}`}
        role="group"
        aria-label={`${titulo}, mês a mês. Os valores estão na tabela “Mês a mês”.`}
        onPointerLeave={() => {
          setAceso(undefined);
        }}
      >
        <line className="chao" x1={M.esquerda} x2={L - M.direita} y1={base} y2={base} />
        {picos.map((p, i) => {
          const x = M.esquerda + passo * i;
          const topo = y(altura(p.kw));
          const largura = Math.min(24, passo - 6);
          const esquerda = x + (passo - largura) / 2;
          return (
            <g
              key={p.mes}
              role="button"
              tabIndex={0}
              aria-label={`${mes(p.mes)}: ${enxuto(p.kw ?? "0")} kW`}
              data-aceso={aceso === i}
              onPointerEnter={() => {
                setAceso(i);
              }}
              onFocus={() => {
                setAceso(i);
              }}
              onClick={() => {
                setAceso(i);
              }}
              onKeyDown={(e) => {
                if (e.key === "Enter" || e.key === " ") {
                  e.preventDefault();
                  setAceso(i);
                }
              }}
            >
              <rect className="alvo" x={x} y={M.topo} width={passo} height={A - M.topo} />
              <path
                className="barra"
                d={`M${esquerda} ${base}V${topo + 4}q0-4 4-4h${largura - 8}q4 0 4 4V${base}z`}
              />
              <text x={x + passo / 2} y={A - 10} textAnchor="middle">
                {mes(p.mes).slice(0, 3)}
              </text>
            </g>
          );
        })}
        {rotulos.map((l, i) => {
          const altura_do_rotulo = i === 0 ? l.y : segundo;
          return (
            <g key={l.nome} className={l.classe}>
              <line x1={M.esquerda} x2={L - M.direita + 6} y1={l.y} y2={l.y} />
              {!estreito && (
                <>
                  <text x={L - M.direita + 12} y={altura_do_rotulo - 2}>
                    {l.nome}
                  </text>
                  <text className="kw" x={L - M.direita + 12} y={altura_do_rotulo + 15}>
                    {enxuto(l.kw ?? "0")} kW
                  </text>
                </>
              )}
            </g>
          );
        })}
      </svg>
    </figure>
  );
}
