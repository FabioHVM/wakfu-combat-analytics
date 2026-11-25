from typing import Dict, List, Optional, Set, Tuple
import pandas as pd


def detectar_time_vencedor(
    participantes: List[str],
    config_times: Dict[str, str],
    nocauteados: Set[str],
    opcao_manual: str
) -> Optional[str]:
    if opcao_manual in ["Azul", "Vermelho"]:
        return opcao_manual

    azuis = [p for p in participantes if config_times.get(p) == "Azul"]
    vermelhos = [p for p in participantes if config_times.get(p) == "Vermelho"]

    if not azuis or not vermelhos:
        return None

    azuis_vivos = [p for p in azuis if p not in nocauteados]
    vermelhos_vivos = [p for p in vermelhos if p not in nocauteados]

    if not azuis_vivos and vermelhos_vivos:
        return "Vermelho"
    if not vermelhos_vivos and azuis_vivos:
        return "Azul"
    return None


def calcular_pontuacao_mvp(
    df: pd.DataFrame,
    participantes: List[str],
    nocauteados: Set[str],
    pesos: Dict[str, float],
    config_times: Dict[str, str] = None,
) -> Tuple[Dict[str, float], Dict[str, str]]:
    """Alias legado para calcular_pontuacao_score_tt."""
    return calcular_pontuacao_score_tt(df, participantes, nocauteados, pesos, config_times)


def calcular_pontuacao_score_tt(
    df: pd.DataFrame,
    participantes: List[str],
    nocauteados: Set[str],
    pesos: Dict[str, float],
    config_times: Dict[str, str] = None,
) -> Tuple[Dict[str, float], Dict[str, str]]:
    """API pública do Score TT; mantém nomenclatura compatível com a UI atual."""
    from services.score_tt import calcular_score_tt
    notas, papeis, _ = calcular_score_tt(df, participantes, nocauteados, pesos, config_times)
    return notas, papeis


def identificar_mvp_e_svp(
    participantes: List[str],
    config_times: Dict[str, str],
    scores_mvp: Dict[str, float],
    time_vencedor: Optional[str],
    nocauteados: Optional[Set[str]] = None,
) -> Tuple[Optional[str], Optional[str]]:
    if not scores_mvp:
        return None, None

    nocauteados = nocauteados or set()

    if time_vencedor in ["Azul", "Vermelho"]:
        time_perdedor = "Vermelho" if time_vencedor == "Azul" else "Azul"
        jogadores_venc = [
            p for p in participantes
            if config_times.get(p) == time_vencedor and p not in nocauteados
        ]
        jogadores_perd = [
            p for p in participantes
            if config_times.get(p) == time_perdedor
        ]

        if not jogadores_venc:
            jogadores_venc = [
                p for p in participantes
                if config_times.get(p) == time_vencedor
            ]

        mvp = max(jogadores_venc, key=lambda p: scores_mvp.get(p, 0)) if jogadores_venc else None
        svp = max(jogadores_perd, key=lambda p: scores_mvp.get(p, 0)) if jogadores_perd else None
        return mvp, svp

    return None, None