import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Navigate, useNavigate, useSearchParams } from "react-router";
import { api } from "../api/cliente";
import { Falha } from "../componentes/Estados";
import { useEnvios } from "../envios";
import { useEu, useTitulo } from "../usos";

/** Só caminhos desta aplicação: um endereço de fora viraria redirecionamento aberto. */
function caminhoSeguro(volta: string | null): string {
  return volta && /^\/(?![/\\])/.test(volta) ? volta : "/";
}

export function Acesso() {
  const [parametros] = useSearchParams();
  const depois = parametros.get("depois");
  const [novo, setNovo] = useState(depois !== null);
  const [email, setEmail] = useState("");
  const [senha, setSenha] = useState("");
  const [ver, setVer] = useState(false);
  const { enviar, retirar } = useEnvios();
  const consultas = useQueryClient();
  const ir = useNavigate();
  const eu = useEu();
  useTitulo(novo ? "Criar acesso" : "Entrar");
  const acesso = useMutation({
    mutationFn: async () => {
      const pessoa = await (novo ? api.cadastrar : api.entrar)({ email, senha });
      const arquivos = depois === "enviar" ? retirar() : [];
      let destino = caminhoSeguro(parametros.get("volta"));
      if (arquivos.length > 0 || depois === "digitar") {
        const analise = await api.criarAnalise();
        if (arquivos.length > 0) enviar(analise.id, arquivos);
        destino = `/analises/${analise.id}${arquivos.length > 0 ? "" : "/digitar"}`;
      }
      return { pessoa, destino };
    },
    onSuccess: async ({ pessoa, destino }) => {
      consultas.removeQueries();
      consultas.setQueryData(["eu"], pessoa);
      await ir(destino, { replace: true });
    },
  });
  if (eu.data && acesso.isIdle)
    return <Navigate to={caminhoSeguro(parametros.get("volta"))} replace />;
  return (
    <section className="coluna estreita">
      <h1>{novo ? "Crie seu acesso" : "Entre no seu acesso"}</h1>
      <p>
        {novo
          ? "Suas contas ficam guardadas só para você, e você pode apagar tudo quando quiser."
          : "Suas contas e resultados estão guardados aqui."}
      </p>
      <form
        className="formulario"
        onSubmit={(e) => {
          e.preventDefault();
          acesso.mutate();
        }}
      >
        <div className="campo">
          <label htmlFor="email">E-mail</label>
          <div className="caixa">
            <input
              id="email"
              type="email"
              required
              autoComplete="username"
              value={email}
              onChange={(e) => {
                setEmail(e.target.value);
              }}
            />
          </div>
        </div>
        <div className="campo">
          <label htmlFor="senha">Senha</label>
          <div className="caixa">
            <input
              id="senha"
              type={ver ? "text" : "password"}
              required
              minLength={novo ? 12 : undefined}
              autoComplete={novo ? "new-password" : "current-password"}
              aria-describedby="ajuda-senha"
              value={senha}
              onChange={(e) => {
                setSenha(e.target.value);
              }}
            />
            <button
              type="button"
              className="ligacao"
              aria-pressed={ver}
              onClick={() => {
                setVer(!ver);
              }}
            >
              {ver ? "Esconder" : "Mostrar"}
            </button>
          </div>
          <p id="ajuda-senha" className="ajuda">
            {novo && "Use 12 letras ou mais. Uma frase curta funciona bem."}
          </p>
        </div>
        {acesso.isError && <Falha erro={acesso.error} />}
        <button type="submit" className="botao" disabled={acesso.isPending}>
          {acesso.isPending ? "Aguarde" : novo ? "Criar acesso" : "Entrar"}
        </button>
      </form>
      <button
        type="button"
        className="ligacao"
        onClick={() => {
          setNovo(!novo);
          acesso.reset();
        }}
      >
        {novo ? "Já tenho acesso" : "Criar um acesso"}
      </button>
    </section>
  );
}
