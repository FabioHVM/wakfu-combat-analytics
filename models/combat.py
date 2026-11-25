from dataclasses import dataclass
from typing import Dict, List, Set, Optional
import pandas as pd

@dataclass
class Combat:
    titulo: str
    df: pd.DataFrame
    classes: Dict[str, str]
    nocauteados: Set[str]
    nocautes_turnos: Dict[str, int]
    match_id: Optional[str] = None
    mode: str = "unknown"
    source: str = "wakfu_chat.log"
    started_at: Optional[str] = None
    ended_at: Optional[str] = None
    parser_version: str = "1.0"

    @property
    def participantes(self) -> List[str]:
        return [p for p in self.classes.keys() if p != "Sistema"]

    @property
    def total_turnos(self) -> int:
        return int(self.df["Turno"].max()) if not self.df.empty else 1