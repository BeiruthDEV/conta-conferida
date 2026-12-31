import { lazy, Suspense, useEffect } from "react";
import { Link, Navigate, Outlet, Route, Routes, useLocation } from "react-router";
import { Carregando, Falha } from "./componentes/Estados";
import { Acesso } from "./telas/Acesso";
import { Inicio } from "./telas/Inicio";
import { useEu } from "./usos";

const Enviar = lazy(() => import("./telas/Enviar"));
const Conferir = lazy(() => import("./telas/Conferir"));
const Digitar = lazy(() => import("./telas/Digitar"));
const Resultados = lazy(() => import("./telas/Resultados"));
const Cenarios = lazy(() => import("./telas/Cenarios"));
const MeuAcesso = lazy(() => import("./telas/MeuAcesso"));

function Moldura() {
  const eu = useEu();
  const { pathname } = useLocation();
  useEffect(() => {
    window.scrollTo({ top: 0, behavior: "instant" });
  }, [pathname]);
  return (
    <>
      <a className="pular" href="#conteudo">
        Ir para o conteúdo
      </a>
      <header className="topo">
        <Link to="/" className="marca">
          <svg viewBox="0 0 32 32" aria-hidden="true">
            <path d="M3 8h20M3 16h11M3 24h15" />
            <path className="caneta" d="M15 17c1-6 15-6 15 0s-15 6-15-1" />
          </svg>
          Conta conferida
        </Link>
        {eu.data ? (
          <Link to="/acesso">Seu acesso</Link>
        ) : (
          pathname !== "/entrar" && <Link to="/entrar">Entrar</Link>
        )}
      </header>
      <main id="conteudo" tabIndex={-1}>
        <Suspense fallback={<Carregando />}>
          <Outlet />
        </Suspense>
      </main>
    </>
  );
}

function SoComAcesso() {
  const eu = useEu();
  const { pathname, search } = useLocation();
  if (eu.isPending) return <Carregando />;
  if (eu.isError) return <Falha erro={eu.error} tentar={() => void eu.refetch()} />;
  if (!eu.data)
    return <Navigate to={`/entrar?volta=${encodeURIComponent(pathname + search)}`} replace />;
  return <Outlet />;
}

export function App() {
  return (
    <Routes>
      <Route element={<Moldura />}>
        <Route index element={<Inicio />} />
        <Route path="entrar" element={<Acesso />} />
        <Route element={<SoComAcesso />}>
          <Route path="acesso" element={<MeuAcesso />} />
          <Route path="analises/:analiseId" element={<Enviar />} />
          <Route path="analises/:analiseId/digitar" element={<Digitar />} />
          <Route path="analises/:analiseId/conferir/:faturaId?" element={<Conferir />} />
          <Route path="analises/:analiseId/resultados/:resultadoId?" element={<Resultados />} />
          <Route path="analises/:analiseId/cenarios" element={<Cenarios />} />
        </Route>
        <Route
          path="*"
          element={
            <section className="coluna">
              <h1>Esta página não existe</h1>
              <p>
                <Link to="/">Voltar para o início</Link>
              </p>
            </section>
          }
        />
      </Route>
    </Routes>
  );
}
