from typing import List, Optional

from services.repositories._shared import get_supabase_client


def carregar_historico_usuario(
    user_id: str,
    limite: int = 40,
    nomes_personagens: Optional[List[str]] = None,
) -> List[dict]:
    sb = get_supabase_client()
    if not sb or not user_id:
        return []
    try:
        consulta = (
            sb.table("combate_participantes")
            .select(
                "*, combates(id, match_id, hash_luta, titulo, modo, turnos, time_vencedor, criado_em, "
                "created_at, is_ranked_pvm, adjusted_level, stasis_level, dungeon_name, "
                "eventos_json, classes_json, nocautes_json, "
                "combate_participantes(*))"
            )
            .eq("user_id", user_id)
            .order("id", desc=True)
            .limit(limite)
        )
        if nomes_personagens:
            consulta = consulta.in_("nome_personagem", nomes_personagens)
        res = consulta.execute()
        dados = res.data or []
        dados.sort(
            key=lambda r: (
                (r.get("combates") or {}).get("criado_em") or
                (r.get("combates") or {}).get("created_at") or
                str(r.get("id", ""))
            ),
            reverse=True
        )
        return dados
    except Exception:
        return []


def carregar_combate_por_id(combate_id: str) -> Optional[dict]:
    sb = get_supabase_client()
    if not sb or not combate_id:
        return None
    try:
        res = (
            sb.table("combates")
            .select(
                "id, titulo, modo, turnos, time_vencedor, criado_em, "
                "is_ranked_pvm, adjusted_level, stasis_level, dungeon_name, "
                "eventos_json, classes_json, nocautes_json"
            )
            .eq("id", str(combate_id).strip())
            .execute()
        )
        return res.data[0] if res.data else None
    except Exception:
        return None