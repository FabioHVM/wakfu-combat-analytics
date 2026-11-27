from typing import Iterable, List, Mapping

from services.class_detector import classificar_tipo_combate


def filtrar_historico_perfil(
    historico: Iterable[Mapping],
    nomes_proprios: Iterable[str],
    filtro_modo: str = "Todas",
) -> List[dict]:
    """Keep the account's own, reportable matches in newest-first order."""
    nomes_validos = {str(nome).strip().casefold() for nome in nomes_proprios if nome}
    modo_pedido = filtro_modo.replace("🌐", "").replace("⚔️", "").replace("🐉", "").strip()
    partidas_validas = []

    for registro in historico:
        if not isinstance(registro, Mapping):
            continue
        nome_jogador = str(registro.get("nome_personagem") or "").strip()
        if not nome_jogador or nome_jogador.casefold() not in nomes_validos:
            continue

        combate = registro.get("combates")
        if not isinstance(combate, Mapping) or not combate:
            continue
        classes = combate.get("classes_json") or {}
        if not classes:
            classes = {
                str(participante.get("nome_personagem")): participante.get("classe", "Desconhecida")
                for participante in (combate.get("combate_participantes") or [])
                if participante.get("nome_personagem")
            }
        modo_detectado = classificar_tipo_combate(classes) if classes else combate.get("modo", "")
        if modo_detectado == "Ignorado":
            continue
        if modo_pedido in {"PvP", "PvM"} and modo_detectado != modo_pedido:
            continue

        registro_copia = dict(registro)
        registro_copia["_modo_detectado"] = modo_detectado
        partidas_validas.append(registro_copia)

    partidas_validas.sort(
        key=lambda registro: (
            (registro.get("combates") or {}).get("criado_em")
            or (registro.get("combates") or {}).get("created_at")
            or registro.get("created_at")
            or str(registro.get("id", ""))
        ),
        reverse=True,
    )
    return partidas_validas