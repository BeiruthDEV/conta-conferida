import { useEffect, useRef, useState } from "react";
import { endereco } from "../api/cliente";

type Caixa = readonly number[];

/** Volta de caneta em torno do trecho. Posição em frações da página. */
function Caneta({ caixa }: { caixa: Caixa }) {
  const [x0 = 0, y0 = 0, x1 = 0, y1 = 0] = caixa;
  const folga = 0.009;
  const respiro = 0.0015; // As linhas da conta são muito próximas.
  return (
    <svg
      className="volta"
      viewBox="0 0 100 100"
      preserveAspectRatio="none"
      aria-hidden="true"
      style={{
        left: `${(x0 - folga * 2) * 100}%`,
        top: `${(y0 - respiro) * 100}%`,
        width: `${(x1 - x0 + folga * 4) * 100}%`,
        height: `${(y1 - y0 + respiro * 2) * 100}%`,
      }}
    >
      <path d="M2 66C0 22 4 7 28 4c30-3 67-2 70 36 3 44-8 55-40 57C26 99 1 99 3 48" />
    </svg>
  );
}

/** Página inteira, com o trecho marcado e trazido para a vista. */
export function Pagina({
  arquivo,
  pagina,
  caixa,
}: {
  arquivo: string;
  pagina: number;
  caixa: Caixa | null;
}) {
  const quadro = useRef<HTMLDivElement>(null);
  const [falhou, setFalhou] = useState(false);
  const [pronta, setPronta] = useState(false);
  const alvo = caixa?.join();
  useEffect(() => {
    const el = quadro.current;
    if (!el || !pronta || !alvo) return;
    const [x0 = 0, y0 = 0, , y1 = 0] = alvo.split(",").map((v) => +v);
    const folha = el.firstElementChild;
    if (!folha) return;
    el.scrollTo({
      top: ((y0 + y1) / 2) * folha.clientHeight - el.clientHeight / 2,
      left: x0 * folha.clientWidth - 24,
    });
  }, [alvo, pronta]);
  if (falhou) {
    return (
      <p className="aviso nota">
        Não foi possível mostrar esta página. <a href={endereco.original(arquivo)}>Baixe o PDF</a>{" "}
        para conferir.
      </p>
    );
  }
  return (
    // A área rola sozinha; o foco permite rolar pelo teclado.
    // eslint-disable-next-line jsx-a11y/no-noninteractive-tabindex
    <div className="quadro" ref={quadro} tabIndex={0} role="region" aria-label="Página da conta">
      <div className="folha">
        <img
          src={endereco.pagina(arquivo, pagina)}
          alt={`Página ${pagina} da conta enviada`}
          onLoad={() => {
            setPronta(true);
          }}
          onError={() => {
            setFalhou(true);
          }}
        />
        {caixa && pronta && <Caneta key={alvo} caixa={caixa} />}
      </div>
    </div>
  );
}

/** Só o pedaço da página onde está a linha, ampliado. */
export function Trecho({
  arquivo,
  pagina,
  caixas,
  texto,
}: {
  arquivo: string;
  pagina: number;
  caixas: Caixa[];
  texto: string;
}) {
  const [proporcao, setProporcao] = useState<number>();
  const [falhou, setFalhou] = useState(false);
  if (falhou || caixas.length === 0) return null;
  const x0 = Math.max(0, Math.min(...caixas.map((c) => c[0] ?? 0)) - 0.03);
  const x1 = Math.min(1, Math.max(...caixas.map((c) => c[2] ?? 1)) + 0.03);
  const y0 = Math.max(0, Math.min(...caixas.map((c) => c[1] ?? 0)) - 0.022);
  const y1 = Math.min(1, Math.max(...caixas.map((c) => c[3] ?? 1)) + 0.022);
  const largura = Math.max(x1 - x0, 0.4);
  const inicio = Math.min(x0, 1 - largura);
  const altura = y1 - y0;
  return (
    // No celular o recorte rola de lado; o foco permite rolar pelo teclado.
    // eslint-disable-next-line jsx-a11y/no-noninteractive-tabindex
    <figure className="trecho rola" tabIndex={0}>
      <div
        className="recorte"
        style={{ aspectRatio: proporcao ? String((largura * proporcao) / altura) : "8" }}
      >
        <div
          className="folha"
          style={{
            width: `${100 / largura}%`,
            left: `${(-inicio / largura) * 100}%`,
            top: `${(-y0 / altura) * 100}%`,
          }}
        >
          <img
            src={endereco.pagina(arquivo, pagina)}
            alt={`Trecho da conta: ${texto}`}
            onLoad={(e) => {
              setProporcao(e.currentTarget.naturalWidth / e.currentTarget.naturalHeight);
            }}
            onError={() => {
              setFalhou(true);
            }}
          />
          {proporcao && caixas.map((c) => <Caneta key={c.join()} caixa={c} />)}
        </div>
      </div>
    </figure>
  );
}
