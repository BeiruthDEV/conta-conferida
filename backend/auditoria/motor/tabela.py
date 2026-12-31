"""Consulta à tabela tarifária oficial. Lacuna ou sobreposição nunca é resolvida por palpite."""

from collections import Counter
from datetime import date, timedelta
from decimal import Decimal

from auditoria.motor.numeros import ZERO, Numero
from auditoria.motor.tipos import Bandeira, Modelo, Tarifa


class TarifaIndisponivel(Exception):
    """A tabela oficial não cobre o período, ou cobre com mais de um valor."""


class Trecho(Modelo):
    """Parte do ciclo em que vigorou uma mesma tarifa."""

    resolucao: str
    inicio: date
    dias: int
    tusd: Numero
    te: Numero


class TarifaMedia(Modelo):
    tusd: Numero
    te: Numero
    trechos: tuple[Trecho, ...]


class BandeiraMedia(Modelo):
    adicional: Numero
    nomes: tuple[str, ...]
    # Dias seguidos sob cada bandeira.
    dias: tuple[int, ...]


class TabelaTarifaria(Modelo):
    distribuidora: str
    versao: str
    tarifas: tuple[Tarifa, ...]
    bandeiras: tuple[Bandeira, ...]

    def media(
        self, subgrupo: str, modalidade: str, posto: str, unidade: str, inicio: date, fim: date
    ) -> TarifaMedia:
        """Tarifa proporcional aos dias de vigência (REN 1.000, art. 173, § 2º)."""
        candidatas = [
            t
            for t in self.tarifas
            if (t.subgrupo, t.modalidade, t.posto, t.unidade)
            == (subgrupo, modalidade, posto, unidade)
        ]
        trechos: list[Trecho] = []
        dia = inicio
        while dia <= fim:
            vigentes = {
                (t.tusd, t.te, t.resolucao, t.fim) for t in candidatas if t.inicio <= dia <= t.fim
            }
            nome = f"{subgrupo} {modalidade} {posto} em {dia:%d/%m/%Y}"
            if not vigentes:
                raise TarifaIndisponivel(f"Sem tarifa oficial para {nome}.")
            if len({(tusd, te) for tusd, te, _, _ in vigentes}) > 1:
                raise TarifaIndisponivel(f"Mais de uma tarifa oficial para {nome}.")
            tusd, te, resolucao, ate = min(vigentes, key=lambda v: v[3])
            ultimo = min(ate, fim)
            trechos.append(
                Trecho(
                    resolucao=resolucao,
                    inicio=dia,
                    dias=(ultimo - dia).days + 1,
                    tusd=tusd,
                    te=te,
                )
            )
            dia = ultimo + timedelta(days=1)
        total = sum(t.dias for t in trechos)
        return TarifaMedia(
            tusd=sum((t.tusd * t.dias for t in trechos), ZERO) / total,
            te=sum((t.te * t.dias for t in trechos), ZERO) / total,
            trechos=tuple(trechos),
        )

    def bandeira(self, inicio: date, fim: date) -> BandeiraMedia:
        """Adicional proporcional aos dias de cada bandeira (REN 1.000, art. 307)."""
        dias: Counter[str] = Counter()
        dia = inicio
        while dia <= fim:
            dias[f"{dia:%Y-%m}"] += 1
            dia += timedelta(days=1)
        soma = Decimal(0)
        trechos: list[tuple[str, int]] = []
        for competencia, quantos in sorted(dias.items()):
            achadas = {
                (b.nome, b.adicional) for b in self.bandeiras if b.competencia == competencia
            }
            if len(achadas) != 1:
                raise TarifaIndisponivel(f"Bandeira de {competencia} ausente ou ambígua.")
            nome, adicional = achadas.pop()
            soma += adicional * quantos
            if trechos and trechos[-1][0] == nome:
                quantos += trechos.pop()[1]
            trechos.append((nome, quantos))
        return BandeiraMedia(
            adicional=soma / sum(dias.values()),
            nomes=tuple(dict.fromkeys(nome for nome, _ in trechos)),
            dias=tuple(quantos for _, quantos in trechos),
        )
