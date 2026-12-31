import { useRef, useState } from "react";

/** Botão que abre a escolha de PDFs. Também aceita arrastar e soltar. */
export function EscolherArquivos({
  rotulo,
  aoEscolher,
  solta = false,
  secundario = false,
}: {
  rotulo: string;
  aoEscolher: (arquivos: File[]) => void;
  solta?: boolean;
  secundario?: boolean;
}) {
  const entrada = useRef<HTMLInputElement>(null);
  const [sobre, setSobre] = useState(false);
  const entregar = (lista: FileList | null) => {
    const arquivos = [...(lista ?? [])];
    if (arquivos.length > 0) aoEscolher(arquivos);
  };
  const botao = (
    <>
      <button
        type="button"
        className={secundario ? "botao secundario" : "botao"}
        onClick={() => entrada.current?.click()}
      >
        {rotulo}
      </button>
      <input
        ref={entrada}
        type="file"
        accept="application/pdf,.pdf"
        multiple
        hidden
        aria-label={rotulo}
        onChange={(e) => {
          entregar(e.target.files);
          e.target.value = "";
        }}
      />
    </>
  );
  if (!solta) return botao;
  return (
    // Soltar aqui é atalho do mouse; o botão dentro faz o mesmo pelo teclado.
    // eslint-disable-next-line jsx-a11y/no-static-element-interactions
    <div
      className="solta"
      data-sobre={sobre}
      onDragOver={(e) => {
        e.preventDefault();
        setSobre(true);
      }}
      onDragLeave={() => {
        setSobre(false);
      }}
      onDrop={(e) => {
        e.preventDefault();
        setSobre(false);
        entregar(e.dataTransfer.files);
      }}
    >
      {botao}
      <p>
        <span className="so-largo">Ou arraste os PDFs para cá. </span>Pode mandar todos de uma vez,
        em qualquer ordem.
      </p>
    </div>
  );
}
