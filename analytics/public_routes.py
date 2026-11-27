from typing import Mapping, Optional


def resolve_public_route(query_params: Mapping[str, object]) -> Optional[dict]:
    """Resolve public deep-link parameters without depending on Streamlit."""
    match_id = str(query_params.get("match", "") or "").strip()
    if match_id:
        return {"type": "match", "match_id": match_id}

    player = str(query_params.get("player", "") or "").strip()
    if player:
        server = str(query_params.get("server", "") or "").strip()
        return {"type": "player", "player": player, "server": server}

    return None