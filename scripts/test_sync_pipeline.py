import os
import sys

# Garante importação do pacote wakfu_report
BASE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from companion_agent.log_watcher import localizar_log_wakfu, extrair_ultimo_combate_do_arquivo
from companion_agent.api_client import SupabaseAgentClient, SUPABASE_URL, SUPABASE_ANON_KEY
from parser.combat_parser import extrair_combates_do_log
from services.class_detector import classificar_tipo_combate
from services.mvp import calcular_pontuacao_mvp, detectar_time_vencedor, identificar_mvp_e_svp
from services.database import (
    get_supabase_client,
    salvar_combate_nuvem,
    carregar_historico_usuario,
    buscar_logs_pendentes_usuario
)

def main():
    print("=" * 60)
    print("TESTE DE AUDITORIA E PIPELINE PONTA A PONTA")
    print("=" * 60)

    # 1. Localização e Extração do Log Real
    caminho_log = localizar_log_wakfu()
    print(f"\n[1] Arquivo de Log do Wakfu:")
    print(f"    Caminho: {caminho_log}")
    assert caminho_log and os.path.exists(caminho_log), "Log do Wakfu não encontrado!"

    linhas_combate = extrair_ultimo_combate_do_arquivo(caminho_log)
    print(f"    Linhas extraídas do último combate: {len(linhas_combate)}")
    assert len(linhas_combate) >= 3, "Nenhum bloco de combate válido extraído!"
    print(f"    Primeira linha: {linhas_combate[0]}")
    print(f"    Última linha:   {linhas_combate[-1]}")

    # 2. Parsing das Linhas Isoladas de Combate
    print(f"\n[2] Teste de compatibilidade do Parser com linhas isoladas:")
    combates = extrair_combates_do_log(linhas_combate)
    print(f"    Combates gerados: {len(combates)}")
    assert len(combates) >= 1, "Parser falhou em extrair combate do array de linhas!"
    comb = combates[0]
    print(f"    Título: {comb.titulo}")
    print(f"    Participantes: {comb.participantes}")
    print(f"    Classes: {comb.classes}")
    print(f"    Total de Eventos: {len(comb.df)}")
    print(f"    Nocauteados: {comb.nocauteados} (Turnos: {comb.nocautes_turnos})")

    # 3. Teste de Autenticação / Sessão do Companion Agent
    print(f"\n[3] Teste de Configuração e Sessão do Agente:")
    print(f"    SUPABASE_URL: {SUPABASE_URL}")
    print(f"    SUPABASE_ANON_KEY: {SUPABASE_ANON_KEY[:10]}...{SUPABASE_ANON_KEY[-6:]}")
    client = SupabaseAgentClient()
    sessao = client.session_data
    if sessao:
        uid = sessao.get("user_id") or sessao.get("id")
        print(f"    Sessão ativa encontrada para: {sessao.get('nickname_wakfu')} (UID: {uid})")
    else:
        print("    ⚠️ Nenhuma sessão local encontrada em session.json. (Tentando login teste ou mock)")

    # 4. Teste de Envio para a Fila REST (logs_pendentes)
    print(f"\n[4] Teste de Envio para a Tabela logs_pendentes:")
    if sessao:
        ok_rest, msg_rest = client.enviar_combate_bruto(linhas_combate)
        print(f"    Resultado do Envio: {'SUCESSO' if ok_rest else 'FALHA/OFFLINE'}")
        print(f"    Mensagem: {msg_rest}")
    else:
        print("    Pulando envio REST por ausência de sessão.")

    # 5. Teste de Persistência Direta e Vinculação de Participantes
    print(f"\n[5] Teste de Persistência (salvar_combate_nuvem) e Vinculação de UID:")
    if sessao:
        tipo_c = classificar_tipo_combate(comb.classes)
        classes_c = {p: comb.classes.get(p, "Desconhecida") for p in comb.participantes}
        times_c = {p: ("Azul" if i % 2 == 0 else "Vermelho") for i, p in enumerate(comb.participantes)}
        pesos_padrao = {
            "dano": 0.8,
            "cura": 0.8,
            "armadura_aliado": 0.6,
            "armadura_sobrevivencia": 0.4,
            "cura_sobrevivencia": 0.4,
            "tanque": 0.5,
            "papm": 15.0,
            "res": 0.5,
        }
        sc_mvp, det_papel = calcular_pontuacao_mvp(
            comb.df, comb.participantes, comb.nocauteados, pesos_padrao, times_c
        )
        vencedor = detectar_time_vencedor(comb.participantes, times_c, comb.nocauteados, "Auto (Detectar por K.O.)")
        mvp_j, svp_j = identificar_mvp_e_svp(comb.participantes, times_c, sc_mvp, vencedor, comb.nocauteados)

        ok_salvar, msg_salvar = salvar_combate_nuvem(
            comb, tipo_c, times_c, classes_c, sc_mvp, det_papel,
            mvp_j, svp_j, vencedor, sessao
        )
        print(f"    Resultado salvar_combate_nuvem: {ok_salvar}")
        print(f"    Mensagem: {msg_salvar}")

        # 6. Verificação do Histórico do Usuário
        print(f"\n[6] Consulta ao Histórico de Partidas do Usuário (OP.GG):")
        historico = carregar_historico_usuario(sessao.get("user_id") or sessao.get("id"), limite=5)
        print(f"    Partidas encontradas no histórico do usuário: {len(historico)}")
        for idx, h in enumerate(historico):
            comb_info = h.get("combates") or {}
            print(f"    #{idx+1}: {h.get('nome_personagem')} ({h.get('classe')}) | Luta: {comb_info.get('titulo')}")

    print("\n" + "=" * 60)
    print("FIM DO TESTE")
    print("=" * 60)

if __name__ == "__main__":
    main()
