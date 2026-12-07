"""Compatibility facade for the split Supabase repositories."""

from config.constants import SERVIDORES_DISPONIVEIS

from services.supabase_client import get_supabase_client

from services.repositories.auth_profile_repo import (
    atualizar_privacidade_usuario,
    excluir_dados_usuario,
    login_usuario,
    registrar_evento_telemetria,
    registrar_usuario,
    restaurar_sessao_por_user_id,
)

from services.repositories.combat_write_repo import (
    _carregar_historico_classe_comunitaria,
    _inferir_classes_comunitarias,
    _mapear_donos_participantes,
    _sincronizar_modelo_canonico,
    buscar_logs_pendentes_usuario,
    gerar_hash_luta,
    marcar_log_pendente_processado,
    salvar_combate_nuvem,
)

from services.repositories.public_query_repo import (
    _filtrar_partidas_com_visibilidade_publica,
    _partida_eh_ignorada,
    buscar_perfis_publicos,
    buscar_partidas_publicas,
    carregar_historico_publico,
    carregar_partida_publica,
    carregar_perfil_publico,
    obter_perfil_publico,
)

from services.repositories.legacy_history_repo import (
    carregar_combate_por_id,
    carregar_historico_usuario,
)
