import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useNavigate } from "react-router";
import { api } from "../api/cliente";
import { Falha } from "../componentes/Estados";
import { useEu, useTitulo } from "../usos";

export default function MeuAcesso() {
  useTitulo("Seu acesso");
  const eu = useEu();
  const consultas = useQueryClient();
  const ir = useNavigate();
  const [senha, setSenha] = useState("");
  const encerrar = async () => {
    await ir("/", { replace: true });
    consultas.removeQueries();
    consultas.setQueryData(["eu"], null);
  };
  const sair = useMutation({ mutationFn: api.sair, onSuccess: encerrar });
  const excluir = useMutation({ mutationFn: () => api.excluirAcesso(senha), onSuccess: encerrar });
  return (
    <section className="coluna estreita">
      <h1>Seu acesso</h1>
      <p>Você entrou como {eu.data?.email}.</p>
      <button
        type="button"
        className="botao"
        disabled={sair.isPending}
        onClick={() => {
          sair.mutate();
        }}
      >
        Sair
      </button>
      {sair.isError && <Falha erro={sair.error} />}
      <details className="separado">
        <summary>Excluir meu acesso e todos os dados</summary>
        <p>
          Apagamos seu e-mail, os PDFs, os dados lidos, os resultados e os relatórios. Não dá para
          desfazer. Se precisar dos relatórios, baixe antes.
        </p>
        <form
          className="formulario"
          onSubmit={(e) => {
            e.preventDefault();
            excluir.mutate();
          }}
        >
          <div className="campo">
            <label htmlFor="senha-exclusao">Digite sua senha para confirmar</label>
            <div className="caixa">
              <input
                id="senha-exclusao"
                type="password"
                required
                autoComplete="current-password"
                value={senha}
                onChange={(e) => {
                  setSenha(e.target.value);
                }}
              />
            </div>
          </div>
          {excluir.isError && <Falha erro={excluir.error} />}
          <button type="submit" className="botao perigo" disabled={excluir.isPending}>
            Excluir tudo
          </button>
        </form>
      </details>
    </section>
  );
}
