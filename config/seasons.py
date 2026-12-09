"""Definição oficial das temporadas competitivas do TickTatics."""

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Dict, Iterable, List, Optional


@dataclass(frozen=True)
class Season:
    id: str
    name: str
    start_at: Optional[str] = None
    end_at: Optional[str] = None
    is_active: bool = False


SEASONS: Dict[str, Season] = {
    "season_0": Season(
        id="season_0",
        name="Temporada 0 (Beta)",
        start_at="2026-11-01T00:00:00+00:00",
        end_at=None,
        is_active=True,
    ),
    "all_time": Season(
        id="all_time",
        name="Histórico Geral (All-Time)",
        start_at=None,
        end_at=None,
        is_active=False,
    ),
}

DEFAULT_SEASON_ID = "season_0"


def listar_temporadas() -> List[Season]:
    return list(SEASONS.values())


def obter_temporada(season_id: Optional[str] = None) -> Season:
    chave = (season_id or DEFAULT_SEASON_ID).strip()
    return SEASONS.get(chave, SEASONS[DEFAULT_SEASON_ID])


def _parse_iso_datetime(valor: Optional[str]) -> Optional[datetime]:
    if not valor:
        return None
    texto = str(valor).strip()
    if not texto:
        return None
    if texto.endswith("Z"):
        texto = texto[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(texto)
    except ValueError:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def partida_pertence_a_temporada(
    partida: dict,
    season_id: Optional[str] = None,
    campo_timestamp: str = "match_timestamp",
) -> bool:
    temporada = obter_temporada(season_id)
    inicio = _parse_iso_datetime(temporada.start_at)
    fim = _parse_iso_datetime(temporada.end_at)
    if inicio is None and fim is None:
        return True

    ts_bruto = (
        partida.get(campo_timestamp)
        or partida.get("created_at")
        or partida.get("criado_em")
    )
    dt_partida = _parse_iso_datetime(ts_bruto)
    if dt_partida is None:
        return False

    if inicio is not None and dt_partida < inicio:
        return False
    if fim is not None and dt_partida > fim:
        return False
    return True


def filtrar_por_temporada(
    partidas: Iterable[dict],
    season_id: Optional[str] = None,
    campo_timestamp: str = "match_timestamp",
) -> List[dict]:
    return [
        p for p in partidas
        if partida_pertence_a_temporada(p, season_id=season_id, campo_timestamp=campo_timestamp)
    ]