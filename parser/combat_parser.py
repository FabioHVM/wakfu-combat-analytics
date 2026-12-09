from datetime import datetime
from typing import Dict, List, Optional, Tuple
import pandas as pd

from models.combat import Combat
from models.combat_event import CombatEvent
from models.combat_state import CombatParserState
from parser.regex_patterns import (
    RE_BASE, RE_JOGO_BASE,
    RE_NIVEL_AJUSTADO, RE_NIVEL_REAL, RE_BAU_CALABOUCO, RE_SAIU_GRUPO,
    RE_INVOCA, RE_LANCA, RE_DANO, RE_CURA,
    RE_ARMADURA_GANHO, RE_ARMADURA_DANO,
    RE_RECURSO, RE_RESIST, RE_APLICA_ESTADO, RE_KO,
)
from services.class_detector import (
    descobrir_classe_magia,
    eh_invocacao,
    eh_monstro_comum,
    eh_monstro_ou_invocacao,
    eh_chefe_pvm,
    eh_companheiro,
    normalizar_classe,
    obter_info_calabouco_chefe,
)

PARSER_VERSION = "1.1"


def extrair_combates_do_log(
    linhas: List[str],
    somente_ranked_pvm: bool = True,
) -> List[Combat]:
    combates: List[Combat] = []
    state = CombatParserState()

    # Estado persistente de modulação fora/entre combates:
    # { "nome_lower": {"modulated": bool, "level": int} }
    estado_modulacao: Dict[str, dict] = {}

    # Sinais competitivos observados na luta atual
    bau_calabouco_luta: Optional[str] = None
    gameplay_stasis_luta: bool = False

    def resetar_sinais_luta():
        nonlocal bau_calabouco_luta, gameplay_stasis_luta
        bau_calabouco_luta = None
        gameplay_stasis_luta = False

    def resolver_dono(entidade: str) -> str:
        return state.donos_invocacoes.get(entidade, entidade)

    def avaliar_ranked_pvm(participantes: List[str]) -> Tuple[bool, Optional[int], Optional[str]]:
        if state.mode == "pvp":
            return False, None, None

        chefes = [p for p in participantes if eh_chefe_pvm(p)]
        if not chefes:
            return False, None, None

        info_dg = None
        for chefe in chefes:
            info_dg = obter_info_calabouco_chefe(chefe)
            if info_dg and info_dg.get("expected_modulated_level"):
                break

        expected_level: Optional[int] = info_dg.get("expected_modulated_level") if info_dg else None
        dungeon_name: Optional[str] = (
            f"Calabouço {bau_calabouco_luta}"
            if bau_calabouco_luta
            else (info_dg.get("dungeon_name") if info_dg else None)
        )

        jogadores_humanos = [
            p for p in participantes
            if not eh_chefe_pvm(p)
            and not eh_monstro_comum(p)
            and not eh_monstro_ou_invocacao(p, state.donos_invocacoes)
            and not eh_companheiro(p)
        ]
        if not jogadores_humanos:
            return False, expected_level, dungeon_name

        niveis_modulados_observados: List[int] = []
        jogadores_sem_estado = 0

        for jogador in jogadores_humanos:
            st = estado_modulacao.get(jogador.strip().casefold())
            if st is None:
                jogadores_sem_estado += 1
                continue

            if not st.get("modulated"):
                return False, expected_level, dungeon_name

            lvl = st.get("level")
            if expected_level is not None and lvl != expected_level:
                return False, expected_level, dungeon_name

            if isinstance(lvl, int):
                niveis_modulados_observados.append(lvl)

        # Caso 1: Todos os jogadores têm estado de modulação rastreado e válido
        if jogadores_sem_estado == 0 and niveis_modulados_observados:
            if len(set(niveis_modulados_observados)) != 1:
                return False, expected_level, dungeon_name
            nivel_final = expected_level or niveis_modulados_observados[0]
            return True, nivel_final, dungeon_name

        # Caso 2: Log começou no meio da sessão (sem linha prévia de ajuste),
        # exige sinal explícito de calabouço competitivo na própria luta
        if bau_calabouco_luta or gameplay_stasis_luta:
            nivel_final = expected_level or (niveis_modulados_observados[0] if niveis_modulados_observados else None)
            if nivel_final is not None and all(n == nivel_final for n in niveis_modulados_observados):
                return True, nivel_final, dungeon_name

        return False, expected_level, dungeon_name

    def salvar_combate(hora_fim: str):
        if state.eventos_atuais:
            df_c = pd.DataFrame([e.to_dict() for e in state.eventos_atuais])
            participantes = [
                p for p in state.classes_detectadas.keys()
                if p != "Sistema" and not eh_invocacao(p, state.donos_invocacoes)
            ]
            nocautes_filtrados = {
                p: t for p, t in state.nocautes_turnos.items() if p in participantes
            }

            chefe_pvm = any(eh_chefe_pvm(p) for p in participantes)
            mob_comum = any(eh_monstro_comum(p) for p in participantes)

            if mob_comum and not chefe_pvm:
                state.reset()
                resetar_sinais_luta()
                return

            is_ranked_pvm, adjusted_level, dungeon_name = avaliar_ranked_pvm(participantes)

            if somente_ranked_pvm and not is_ranked_pvm:
                state.reset()
                resetar_sinais_luta()
                return

            titulo = f"Combate #{len(combates) + 1} ({state.hora_inicio}) — {' vs '.join(participantes[:4])}"
            combate = Combat(
                titulo=titulo,
                df=df_c,
                classes={p: state.classes_detectadas[p] for p in participantes},
                nocauteados=set(nocautes_filtrados.keys()),
                nocautes_turnos=nocautes_filtrados,
                started_at=state.hora_inicio,
                ended_at=hora_fim,
                parser_version=PARSER_VERSION,
                mode="pvm" if is_ranked_pvm else state.mode,
            )
            setattr(combate, "is_ranked_pvm", is_ranked_pvm)
            setattr(combate, "adjusted_level", adjusted_level)
            setattr(combate, "dungeon_name", dungeon_name)

            from services.telemetry import gerar_match_id
            combate.match_id = gerar_match_id(df_c, participantes)
            combates.append(combate)

        state.reset()
        resetar_sinais_luta()

    ultima_hora_lida = "00:00:00"

    for linha in linhas:
        linha_limpa = linha.strip()
        if not linha_limpa:
            continue

        # 1. Processa eventos de [Registro de Jogo] (modulação e baú competitivo)
        m_jogo = RE_JOGO_BASE.match(linha_limpa)
        if m_jogo:
            _, conteudo_jogo = m_jogo.groups()

            m_adj = RE_NIVEL_AJUSTADO.match(conteudo_jogo)
            if m_adj:
                jogador = m_adj.group(1).strip()
                nivel = int(m_adj.group(2))
                estado_modulacao[jogador.casefold()] = {"modulated": True, "level": nivel}
                continue

            m_real = RE_NIVEL_REAL.match(conteudo_jogo)
            if m_real:
                jogador = m_real.group(1).strip()
                nivel = int(m_real.group(2))
                estado_modulacao[jogador.casefold()] = {"modulated": False, "level": nivel}
                continue

            m_bau = RE_BAU_CALABOUCO.match(conteudo_jogo)
            if m_bau:
                bau_calabouco_luta = m_bau.group(1).strip()
                continue

            m_saiu = RE_SAIU_GRUPO.match(conteudo_jogo)
            if m_saiu:
                jogador = m_saiu.group(1).strip()
                estado_modulacao.pop(jogador.casefold(), None)
                continue

            continue

        # 2. Processa eventos de [Registro de Lutas]
        m_base = RE_BASE.match(linha_limpa)
        if not m_base:
            continue

        hora, conteudo = m_base.groups()
        ultima_hora_lida = hora
        ts_atual = datetime.strptime(hora, "%H:%M:%S")

        if state.ultimo_timestamp and (ts_atual - state.ultimo_timestamp).total_seconds() > 120:
            salvar_combate(hora)
        state.ultimo_timestamp = ts_atual

        if state.hora_inicio is None:
            state.hora_inicio = hora

        conteudo_lower = conteudo.lower()
        if "combate está retido" in conteudo_lower:
            state.mode = "pvp"
        elif "entrou automaticamente em um combate" in conteudo_lower:
            state.mode = "pvm"

        if "gameplay de stasis" in conteudo_lower or "stasis gameplay" in conteudo_lower:
            gameplay_stasis_luta = True

        gatilhos_fim = (
            "o combate terminou",
            "fim do combate",
            "the fight is over",
            "end of fight",
            "le combat est terminé",
            "fin du combat",
            "el combate ha terminado",
            "fin del combate",
        )
        if any(g in conteudo_lower for g in gatilhos_fim):
            salvar_combate(hora)
            continue

        m_inv = RE_INVOCA.match(conteudo)
        if m_inv:
            invocador = resolver_dono(m_inv.group(1).strip())
            nome_invocacao = m_inv.group(2).strip()
            state.donos_invocacoes[nome_invocacao] = invocador
            state.classes_detectadas.pop(nome_invocacao, None)
            continue

        m_ko = RE_KO.match(conteudo)
        if m_ko:
            vitima_ko = m_ko.group(1).strip()
            if (
                vitima_ko
                and vitima_ko != "Sistema"
                and not eh_invocacao(vitima_ko, state.donos_invocacoes)
            ):
                if vitima_ko not in state.classes_detectadas:
                    state.classes_detectadas[vitima_ko] = "Desconhecida"
                if vitima_ko not in state.nocautes_turnos:
                    state.nocautes_turnos[vitima_ko] = state.turno_atual
            continue

        if "segundos adiados para o turno seguinte" in conteudo:
            state.turno_atual += 1
            state.magia_ativa = "Fim de Turno / Estado"
            continue

        m_est = RE_APLICA_ESTADO.match(conteudo)
        if m_est and state.personagem_ativo != "Sistema":
            state.donos_estados[m_est.group(2)] = resolver_dono(state.personagem_ativo)

        m_lanca = RE_LANCA.match(conteudo)
        if m_lanca:
            quem_lancou = m_lanca.group(1).strip()
            state.magia_ativa = m_lanca.group(2).strip()

            if eh_invocacao(quem_lancou, state.donos_invocacoes):
                if quem_lancou not in state.donos_invocacoes and state.ultimo_jogador_real != "Sistema":
                    state.donos_invocacoes[quem_lancou] = state.ultimo_jogador_real
                state.personagem_ativo = quem_lancou
            else:
                state.personagem_ativo = quem_lancou
                state.ultimo_jogador_real = quem_lancou
                classe_encontrada = descobrir_classe_magia(state.magia_ativa)
                if classe_encontrada:
                    state.classes_detectadas[quem_lancou] = normalizar_classe(classe_encontrada)
                elif quem_lancou not in state.classes_detectadas:
                    state.classes_detectadas[quem_lancou] = "Desconhecida"
            continue

        m_dano = RE_DANO.match(conteudo)
        if m_dano:
            alvo = m_dano.group(1).strip()
            valor = int(m_dano.group(2).replace(".", ""))
            tags = [t for t in [m_dano.group(3), m_dano.group(4), m_dano.group(5)] if t]
            elemento = tags[0] if tags else "Neutro"
            origem_extra = tags[-1] if len(tags) > 1 else state.magia_ativa

            if not eh_invocacao(alvo, state.donos_invocacoes) and alvo not in state.classes_detectadas:
                state.classes_detectadas[alvo] = "Desconhecida"

            atacante_bruto = state.donos_estados.get(origem_extra, state.personagem_ativo)
            atacante_creditado = resolver_dono(atacante_bruto)
            dono_do_alvo = resolver_dono(alvo)

            if alvo != atacante_creditado and dono_do_alvo != atacante_creditado:
                state.eventos_atuais.append(CombatEvent(
                    turno=state.turno_atual,
                    atacante=atacante_creditado,
                    alvo=alvo,
                    magia=origem_extra,
                    tipo="Dano",
                    valor=valor,
                    detalhe=elemento
                ))
            continue

        m_cura = RE_CURA.match(conteudo)
        if m_cura:
            alvo = m_cura.group(1).strip()
            valor = int(m_cura.group(2).replace(".", ""))
            if valor <= 0:
                continue

            tags = [t for t in [m_cura.group(3), m_cura.group(4), m_cura.group(5)] if t]
            fonte_cura = tags[-1] if len(tags) > 1 else state.magia_ativa

            if not eh_invocacao(alvo, state.donos_invocacoes) and alvo not in state.classes_detectadas:
                state.classes_detectadas[alvo] = "Desconhecida"

            if "Gangrena" in fonte_cura:
                curandeiro_bruto = state.donos_estados.get("Gangrena", alvo)
            elif "Marca Eting" in fonte_cura:
                curandeiro_bruto = alvo
            elif fonte_cura in state.donos_invocacoes:
                curandeiro_bruto = state.donos_invocacoes[fonte_cura]
            else:
                curandeiro_bruto = state.personagem_ativo if state.personagem_ativo != "Sistema" else alvo

            curandeiro_creditado = resolver_dono(curandeiro_bruto)

            state.eventos_atuais.append(CombatEvent(
                turno=state.turno_atual,
                atacante=curandeiro_creditado,
                alvo=alvo,
                magia=fonte_cura,
                tipo="Cura",
                valor=valor,
                detalhe="PV"
            ))
            continue

        m_arm_g = RE_ARMADURA_GANHO.match(conteudo)
        if m_arm_g:
            alvo = m_arm_g.group(1).strip()
            valor = int(m_arm_g.group(2).replace(".", ""))
            if valor <= 0:
                continue

            tags = [t for t in [m_arm_g.group(3), m_arm_g.group(4)] if t]
            fonte_arm = tags[-1] if tags else state.magia_ativa

            if not eh_invocacao(alvo, state.donos_invocacoes) and alvo not in state.classes_detectadas:
                state.classes_detectadas[alvo] = "Desconhecida"

            if fonte_arm in state.donos_invocacoes:
                protetor_bruto = state.donos_invocacoes[fonte_arm]
            elif state.personagem_ativo != "Sistema":
                protetor_bruto = state.personagem_ativo
            else:
                protetor_bruto = alvo

            protetor_creditado = resolver_dono(protetor_bruto)

            state.eventos_atuais.append(CombatEvent(
                turno=state.turno_atual,
                atacante=protetor_creditado,
                alvo=alvo,
                magia=fonte_arm,
                tipo="Armadura",
                valor=valor,
                detalhe="Escudo"
            ))
            continue

        m_arm_d = RE_ARMADURA_DANO.match(conteudo)
        if m_arm_d:
            alvo = m_arm_d.group(1).strip()
            valor = int(m_arm_d.group(2).replace(".", ""))
            if valor > 0:
                tags = [t for t in [m_arm_d.group(3), m_arm_d.group(4)] if t]
                origem_extra = tags[-1] if tags else state.magia_ativa
                atacante_bruto = state.donos_estados.get(origem_extra, state.personagem_ativo)
                atacante_creditado = resolver_dono(atacante_bruto)
                dono_do_alvo = resolver_dono(alvo)

                if alvo != atacante_creditado and dono_do_alvo != atacante_creditado:
                    state.eventos_atuais.append(CombatEvent(
                        turno=state.turno_atual,
                        atacante=atacante_creditado,
                        alvo=alvo,
                        magia=origem_extra,
                        tipo="Armadura_Quebrada",
                        valor=valor,
                        detalhe="Escudo Absorvido"
                    ))
            continue

        m_rec = RE_RECURSO.match(conteudo)
        if m_rec:
            alvo = m_rec.group(1).strip()
            valor = int(m_rec.group(2))
            recurso = m_rec.group(3)
            fonte_rec = m_rec.group(4) or state.magia_ativa

            if recurso in ["PA", "PM"] and valor != 0:
                if valor < 0:
                    atacante_creditado = resolver_dono(state.personagem_ativo)
                    state.eventos_atuais.append(CombatEvent(
                        turno=state.turno_atual,
                        atacante=atacante_creditado,
                        alvo=alvo,
                        magia=fonte_rec,
                        tipo="PA_PM_Perdido",
                        valor=abs(valor),
                        detalhe=recurso
                    ))
                elif valor > 0 and not eh_invocacao(alvo, state.donos_invocacoes):
                    if fonte_rec in state.donos_invocacoes:
                        gerador_bruto = state.donos_invocacoes[fonte_rec]
                    elif state.personagem_ativo != "Sistema":
                        gerador_bruto = state.personagem_ativo
                    else:
                        gerador_bruto = alvo

                    gerador_creditado = resolver_dono(gerador_bruto)
                    tipo_evento = "PA_PM_Gerado" if gerador_creditado == alvo else "PA_PM_Concedido"

                    state.eventos_atuais.append(CombatEvent(
                        turno=state.turno_atual,
                        atacante=gerador_creditado,
                        alvo=alvo,
                        magia=fonte_rec,
                        tipo=tipo_evento,
                        valor=valor,
                        detalhe=recurso
                    ))
            continue

        m_res = RE_RESIST.match(conteudo)
        if m_res:
            alvo = m_res.group(1).strip()
            valor = int(m_res.group(2))
            if valor < 0:
                atacante_creditado = resolver_dono(state.personagem_ativo)
                state.eventos_atuais.append(CombatEvent(
                    turno=state.turno_atual,
                    atacante=atacante_creditado,
                    alvo=alvo,
                    magia=state.magia_ativa,
                    tipo="RES_Removida",
                    valor=abs(valor),
                    detalhe="Resistência"
                ))

    if state.eventos_atuais:
        salvar_combate(ultima_hora_lida)

    return combates