import hashlib
import json
import math
import os
import time
from typing import Dict, List, Optional, Tuple
from urllib.parse import urlsplit
import requests
from parser.combat_parser import extrair_combates_do_log
from services.telemetry import gerar_match_id
from models.telemetry_contract import PARSER_VERSION, TELEMETRY_SCHEMA_VERSION
from services.ankama_profile import buscar_personagens_ankama
from config.constants import SERVIDORES_DISPONIVEIS


_TIPOS_EVENTO_DIAGNOSTICO = {"sync_match", "offline_queue", "parse_ignored", "parser_ignored"}
_RESULTADOS_DIAGNOSTICO = {"ok", "duplicado", "erro", "ignorado"}


def _filtrar_personagens(personagens) -> List[dict]:
    if not isinstance(personagens, list):
        return []
    return [
        personagem for personagem in personagens
        if isinstance(personagem, dict)
        and isinstance(personagem.get("nome"), str)
        and isinstance(personagem.get("classe"), str)
    ]


def _timestamp_diagnostico(valor) -> Optional[str]:
    if not isinstance(valor, str) or len(valor) != 20:
        return None
    try:
        return valor if time.strftime("%Y-%m-%dT%H:%M:%SZ", time.strptime(valor, "%Y-%m-%dT%H:%M:%SZ")) == valor else None
    except ValueError:
        return None


def _carregar_config_supabase() -> Tuple[str, str]:
    """
    Carrega SUPABASE_URL e SUPABASE_ANON_KEY de variáveis de ambiente,
    do arquivo .streamlit/secrets.toml ou utiliza os padrões conhecidos.
    Normaliza a URL para extrair apenas scheme://netloc (eliminando subcaminhos).
    """
    url = os.environ.get("SUPABASE_URL")
    key = os.environ.get("SUPABASE_ANON_KEY") or os.environ.get("SUPABASE_KEY")

    if not url or not key:
        caminhos_secrets = [
            os.path.join(os.path.dirname(__file__), "..", ".streamlit", "secrets.toml"),
            os.path.join(os.getcwd(), ".streamlit", "secrets.toml"),
            os.path.join(os.getcwd(), "wakfu_report", ".streamlit", "secrets.toml"),
        ]
        for c in caminhos_secrets:
            if os.path.exists(c):
                try:
                    with open(c, "r", encoding="utf-8") as f:
                        for linha in f:
                            linha_limpa = linha.strip()
                            if linha_limpa.startswith("SUPABASE_URL") and not url:
                                val = linha_limpa.split("=", 1)[1].strip().strip('"').strip("'")
                                url = val
                            elif (linha_limpa.startswith("SUPABASE_KEY") or linha_limpa.startswith("SUPABASE_ANON_KEY")) and not key:
                                val = linha_limpa.split("=", 1)[1].strip().strip('"').strip("'")
                                key = val
                except Exception:
                    pass
                if url and key:
                    break

    url = url or "https://pogdlzbgjiweimwsosxy.supabase.co"
    key = key or "sb_publishable_qdgsBomDjcY6-_iejkmnkQ_grRuGaJl"

    parts = urlsplit(url)
    if parts.scheme and parts.netloc:
        url = f"{parts.scheme}://{parts.netloc}"

    return url.rstrip("/"), key


SUPABASE_URL, SUPABASE_ANON_KEY = _carregar_config_supabase()

PASTA_DADOS = os.path.join(os.path.expandvars(r"%APPDATA%"), "WakfuCombatReport")
ARQUIVO_SESSAO = os.path.join(PASTA_DADOS, "session.json")
PASTA_FILA_OFFLINE = os.path.join(PASTA_DADOS, "pending_uploads")

os.makedirs(PASTA_DADOS, exist_ok=True)
os.makedirs(PASTA_FILA_OFFLINE, exist_ok=True)


class SupabaseAgentClient:
    def __init__(self):
        self.session_data: Optional[dict] = self._carregar_sessao_local()

    def _headers_base(self, access_token: Optional[str] = None) -> Dict[str, str]:
        token = access_token or (self.session_data or {}).get("access_token") or SUPABASE_ANON_KEY
        return {
            "apikey": SUPABASE_ANON_KEY,
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "Prefer": "resolution=ignore-duplicates,return=minimal"
        }

    def _carregar_sessao_local(self) -> Optional[dict]:
        if not os.path.exists(ARQUIVO_SESSAO):
            return None
        try:
            with open(ARQUIVO_SESSAO, "r", encoding="utf-8") as f:
                dados = json.load(f)
            if dados.get("refresh_token") or dados.get("user_id") or dados.get("id"):
                return dados
        except Exception:
            pass
        return None

    def _salvar_sessao_local(self, dados: dict):
        self.session_data = dados
        with open(ARQUIVO_SESSAO, "w", encoding="utf-8") as f:
            json.dump(dados, f, ensure_ascii=False, indent=2)

    def sair(self):
        self.session_data = None
        if os.path.exists(ARQUIVO_SESSAO):
            try:
                os.remove(ARQUIVO_SESSAO)
            except Exception:
                pass

    def login(self, email: str, password: str) -> Tuple[bool, str]:
        url = f"{SUPABASE_URL}/auth/v1/token?grant_type=password"
        try:
            resp = requests.post(
                url,
                headers={"apikey": SUPABASE_ANON_KEY, "Content-Type": "application/json"},
                json={"email": email.strip(), "password": password},
                timeout=12
            )
            data = resp.json()
            if resp.status_code == 200 and data.get("access_token"):
                user = data.get("user") or {}
                meta = user.get("user_metadata") or {}
                personagens = _filtrar_personagens(meta.get("personagens"))
                if not personagens:
                    personagens = self._carregar_personagens_perfil(user.get("id"), data["access_token"])
                sessao = {
                    "user_id": user.get("id"),
                    "id": user.get("id"),
                    "email": user.get("email"),
                    "nickname_wakfu": meta.get("nickname_wakfu") or email.split("@")[0],
                    "ankama_tag": meta.get("ankama_tag", ""),
                    "servidor": meta.get("servidor", "Ogrest"),
                    "personagens": personagens,
                    "access_token": data["access_token"],
                    "refresh_token": data["refresh_token"],
                }
                self._salvar_sessao_local(sessao)
                return True, f"Conectado como {sessao['nickname_wakfu']}!"
            return False, data.get("error_description") or data.get("msg") or "Credenciais inválidas."
        except Exception as e:
            return False, f"Erro de conexão: {e}"

    def registrar_conta(
        self,
        email: str,
        password: str,
        nickname_wakfu: str,
        servidor: str,
        ankama_tag: str = "",
        personagens: Optional[List[dict]] = None,
    ) -> Tuple[bool, str]:
        ankama_tag = ankama_tag.strip()
        personagens = _filtrar_personagens(personagens or [])
        if not ankama_tag or "#" not in ankama_tag:
            return False, "Informe uma Conta Ankama válida no formato Conta#1234."
        if servidor not in SERVIDORES_DISPONIVEIS:
            return False, f"Servidor indisponível. Atualmente, somente {SERVIDORES_DISPONIVEIS[0]} está liberado."
        try:
            response = requests.post(
                f"{SUPABASE_URL}/auth/v1/signup",
                headers={"apikey": SUPABASE_ANON_KEY, "Content-Type": "application/json"},
                json={
                    "email": email.strip(),
                    "password": password,
                    "data": {
                        "nickname_wakfu": nickname_wakfu.strip(),
                        "ankama_tag": ankama_tag.strip(),
                        "personagens": personagens,
                        "servidor": servidor,
                        "is_publico": False,
                        "ankama_tag_publica": False,
                        "consentimento_compartilhamento": False,
                    },
                },
                timeout=12,
            )
            data = response.json()
            if response.status_code not in (200, 201):
                return False, (
                    data.get("msg") or data.get("message") or data.get("error_description")
                    or "Não foi possível criar a conta. Verifique os dados e tente novamente."
                )

            user = data.get("user") or data
            user_id = user.get("id")
            if not user_id:
                return False, "O serviço de cadastro não retornou um identificador de conta."

            access_token = data.get("access_token")
            if not access_token:
                self.session_data = None
                return True, "Conta criada. Confira seu e-mail para confirmar o cadastro e depois entre no agente."

            sessao = {
                "id": user_id,
                "user_id": user_id,
                "email": user.get("email") or email.strip(),
                "nickname_wakfu": nickname_wakfu.strip(),
                "ankama_tag": ankama_tag.strip(),
                "personagens": personagens,
                "servidor": servidor,
                "access_token": access_token,
                "refresh_token": data.get("refresh_token", ""),
            }
            perfil_salvo = False
            try:
                perfil_response = requests.post(
                    f"{SUPABASE_URL}/rest/v1/profiles",
                    params={"on_conflict": "id"},
                    headers={
                        **self._headers_base(access_token),
                        "Prefer": "resolution=merge-duplicates,return=minimal",
                    },
                    json={
                        "id": user_id,
                        "nickname_wakfu": sessao["nickname_wakfu"],
                        "ankama_tag": sessao["ankama_tag"],
                        "personagens": personagens,
                        "servidor": servidor,
                        "is_publico": False,
                        "ankama_tag_publica": False,
                        "consentimento_compartilhamento": False,
                    },
                    timeout=12,
                )
                perfil_salvo = perfil_response.status_code in (200, 201, 204)
            except requests.RequestException:
                pass

            self._salvar_sessao_local(sessao)
            if perfil_salvo:
                return True, "Conta criada e conectada."
            return True, "Conta criada e conectada. O perfil será sincronizado ao entrar no painel web."
        except (requests.RequestException, ValueError, TypeError) as exc:
            return False, f"Falha ao criar conta: {exc}"

    def buscar_personagens_ankama(self, ankama_tag: str, servidor: str = "Ogrest"):
        return buscar_personagens_ankama(ankama_tag, servidor)

    def precisa_sincronizar_personagens_hoje(self) -> bool:
        if not self.session_data:
            return False
        return self.session_data.get("ankama_last_sync_date") != time.strftime("%Y-%m-%d")

    def sincronizar_personagens_ankama(self, forcar: bool = False) -> Tuple[bool, str, int]:
        sessao = self.session_data
        if not sessao:
            return False, "Entre na sua conta antes de sincronizar personagens.", 0
        if not forcar and not self.precisa_sincronizar_personagens_hoje():
            return True, "Os personagens ja foram sincronizados hoje.", len(sessao.get("personagens") or [])

        ankama_tag = str(sessao.get("ankama_tag") or "").strip()
        user_id = sessao.get("user_id") or sessao.get("id")
        access_token = sessao.get("access_token")
        if not ankama_tag or not user_id or not access_token:
            return False, "A sessao nao possui Conta Ankama ou credenciais validas.", 0

        servidor = str(sessao.get("servidor") or "Ogrest")
        ok, mensagem, personagens = self.buscar_personagens_ankama(ankama_tag, servidor)
        if not ok:
            return False, mensagem, 0

        personagens = _filtrar_personagens(personagens)
        if not personagens:
            return False, "A consulta nao retornou personagens validos.", 0

        personagens_db = []
        for personagem in personagens:
            nome = personagem["nome"].strip()
            if not nome:
                continue
            try:
                nivel = int(personagem.get("nivel") or 0)
            except (TypeError, ValueError):
                return False, f"Nivel invalido para o personagem {nome}.", 0
            personagens_db.append({
                "profile_id": user_id,
                "name": nome,
                "class_name": personagem["classe"].strip() or "Desconhecida",
                "server": str(personagem.get("servidor") or servidor),
                "level": nivel,
            })
        if not personagens_db:
            return False, "A consulta nao retornou personagens com nome valido.", 0
        headers = {
            **self._headers_base(access_token),
            "Prefer": "resolution=merge-duplicates,return=minimal",
        }
        try:
            resposta_personagens = requests.post(
                f"{SUPABASE_URL}/rest/v1/characters",
                params={"on_conflict": "profile_id,name,server"},
                headers=headers,
                json=personagens_db,
                timeout=12,
            )
            if resposta_personagens.status_code not in (200, 201, 204):
                return False, f"Falha ao atualizar personagens: {self._extrair_mensagem_erro(resposta_personagens)}", 0

            resposta_perfil = requests.patch(
                f"{SUPABASE_URL}/rest/v1/profiles",
                params={"id": f"eq.{user_id}"},
                headers={**headers, "Prefer": "return=representation"},
                json={"personagens": personagens},
                timeout=12,
            )
            if resposta_perfil.status_code != 200:
                return False, f"Personagens atualizados, mas falhou a atualizacao do perfil: {self._extrair_mensagem_erro(resposta_perfil)}", 0
            try:
                perfis_atualizados = resposta_perfil.json()
            except (ValueError, TypeError):
                perfis_atualizados = []
            if not isinstance(perfis_atualizados, list) or not any(
                str(perfil.get("id")) == str(user_id)
                for perfil in perfis_atualizados
                if isinstance(perfil, dict)
            ):
                return False, "Os personagens foram gravados, mas o perfil nao confirmou a atualizacao.", 0
        except requests.RequestException as exc:
            return False, f"Falha de conexao ao salvar personagens: {exc}", 0

        sessao["personagens"] = personagens
        sessao["ankama_last_sync_date"] = time.strftime("%Y-%m-%d")
        self._salvar_sessao_local(sessao)
        return True, mensagem, len(personagens)

    def _carregar_personagens_perfil(self, user_id: Optional[str], access_token: str) -> List[dict]:
        if not user_id or not access_token:
            return []
        try:
            response = requests.get(
                f"{SUPABASE_URL}/rest/v1/profiles",
                headers=self._headers_base(access_token),
                params={"select": "personagens", "id": f"eq.{user_id}"},
                timeout=8,
            )
            if response.status_code != 200:
                return []
            perfis = response.json()
            if not isinstance(perfis, list) or not perfis:
                return []
            return _filtrar_personagens(perfis[0].get("personagens"))
        except (requests.RequestException, ValueError, TypeError, AttributeError):
            return []

    def renovar_token(self) -> bool:
        if not self.session_data or not self.session_data.get("refresh_token"):
            return False
        url = f"{SUPABASE_URL}/auth/v1/token?grant_type=refresh_token"
        try:
            resp = requests.post(
                url,
                headers={"apikey": SUPABASE_ANON_KEY, "Content-Type": "application/json"},
                json={"refresh_token": self.session_data["refresh_token"]},
                timeout=12
            )
            data = resp.json()
            if resp.status_code == 200 and data.get("access_token"):
                self.session_data["access_token"] = data["access_token"]
                self.session_data["refresh_token"] = data.get("refresh_token", self.session_data["refresh_token"])
                user = data.get("user") or {}
                meta = user.get("user_metadata") or {}
                if not self.session_data.get("ankama_tag"):
                    self.session_data["ankama_tag"] = meta.get("ankama_tag", "")
                if not self.session_data.get("servidor"):
                    self.session_data["servidor"] = meta.get("servidor", "Ogrest")
                if not _filtrar_personagens(self.session_data.get("personagens")):
                    personagens = _filtrar_personagens(meta.get("personagens"))
                    if not personagens:
                        personagens = self._carregar_personagens_perfil(
                            self.session_data.get("user_id") or self.session_data.get("id"),
                            data["access_token"],
                        )
                    self.session_data["personagens"] = personagens
                self._salvar_sessao_local(self.session_data)
                return True
        except Exception:
            pass
        return False

    def _extrair_mensagem_erro(self, resp: requests.Response) -> str:
        try:
            data = resp.json()
            if isinstance(data, dict):
                msg = data.get("message") or data.get("error_description") or data.get("msg") or data.get("hint")
                if msg:
                    hint = f" ({data.get('hint')})" if data.get("hint") and data.get("hint") != msg else ""
                    return f"{msg}{hint}"
        except Exception:
            pass
        return resp.text[:200].strip() or f"Código HTTP {resp.status_code}"

    def _arquivo_marcas_sincronizadas(self) -> str:
        return os.path.join(PASTA_DADOS, "synced_match_ids.json")

    def _marcas_sincronizadas(self) -> Dict[str, List[str]]:
        try:
            with open(self._arquivo_marcas_sincronizadas(), "r", encoding="utf-8") as arquivo:
                dados = json.load(arquivo)
            return dados if isinstance(dados, dict) else {}
        except (OSError, ValueError, AttributeError):
            return {}

    def _marcar_match_sincronizado(self, user_id: str, match_id: str) -> None:
        marcas = self._marcas_sincronizadas()
        ids = marcas.get(str(user_id), [])
        if match_id not in ids:
            ids = [*ids, match_id]
        marcas[str(user_id)] = ids[-5000:]
        try:
            os.makedirs(PASTA_DADOS, exist_ok=True)
            with open(self._arquivo_marcas_sincronizadas(), "w", encoding="utf-8") as arquivo:
                json.dump(marcas, arquivo, ensure_ascii=False)
        except OSError:
            pass

    def enviar_combate_bruto(self, linhas_combate: List[str]) -> Tuple[str, str]:
        """
        Retorna (status, mensagem), onde status pode ser:
        - "ok": enviado com sucesso
        - "duplicado": luta já enviada anteriormente (HTTP 409 / 23505)
        - "erro": falha de rede/permissão (salvo na fila offline)
        """
        if not self.session_data:
            return "erro", "Usuário não autenticado."

        uid = self.session_data.get("user_id") or self.session_data.get("id")
        if not uid:
            return "erro", "Sessão inválida: user_id não encontrado."

        combates_extraidos = extrair_combates_do_log(linhas_combate)
        if combates_extraidos:
            primeiro = combates_extraidos[0]
            match_id = primeiro.match_id or gerar_match_id(primeiro.df, primeiro.participantes)
            parser_version = primeiro.parser_version
        else:
            match_id = hashlib.sha256("\n".join(linhas_combate[:25]).encode("utf-8")).hexdigest()
            parser_version = "1.0"

        if match_id in self._marcas_sincronizadas().get(str(uid), []):
            self.registrar_evento_local(
                event_type="sync_match",
                outcome="duplicado",
                match_id=match_id,
                detail="Marcador local silencioso: partida já sincronizada por esta conta.",
            )
            return "duplicado", "Esta partida já foi sincronizada anteriormente nesta conta."

        payload = {
            "user_id": uid,
            "match_id": match_id,
            "hash_bruto": match_id,
            "parser_version": parser_version,
            "schema_version": "1.0",
            "linhas_combate": linhas_combate,
            "processado": False
        }

        inicio = time.perf_counter()
        status, msg = self._post_payload(payload)
        duration_ms = int((time.perf_counter() - inicio) * 1000)
        self.registrar_evento_local(
            event_type="sync_match",
            outcome=status,
            match_id=match_id,
            detail=msg,
            duration_ms=duration_ms,
        )
        if status == "duplicado":
            self._marcar_match_sincronizado(str(uid), match_id)
            return "duplicado", "Esta partida já foi sincronizada anteriormente."

        if status == "ok":
            self._marcar_match_sincronizado(str(uid), match_id)

        if status != "ok":
            arq_offline = os.path.join(PASTA_FILA_OFFLINE, f"{int(time.time())}_{match_id}.json")
            try:
                with open(arq_offline, "w", encoding="utf-8") as f:
                    json.dump(payload, f, ensure_ascii=False)
            except Exception:
                pass
            return "erro", f"Falha ao enviar ({msg}) — salvo na fila offline."

        self.processar_fila_offline()
        return "ok", "Partida enviada com sucesso para a nuvem!"

    def _post_payload(self, payload: dict) -> Tuple[str, str]:
        url = f"{SUPABASE_URL}/rest/v1/logs_pendentes"
        headers = self._headers_base()
        try:
            resp = requests.post(url, headers=headers, json=payload, timeout=15)
            if resp.status_code in (200, 201, 204):
                return "ok", "OK"
            if resp.status_code == 409 or "23505" in resp.text or "duplicate key" in resp.text.lower():
                return "duplicado", "Partida já sincronizada."
            if resp.status_code == 401 and self.renovar_token():
                headers = self._headers_base()
                resp = requests.post(url, headers=headers, json=payload, timeout=15)
                if resp.status_code in (200, 201, 204):
                    return "ok", "OK"
                if resp.status_code == 409 or "23505" in resp.text or "duplicate key" in resp.text.lower():
                    return "duplicado", "Partida já sincronizada."

            erro_detalhado = self._extrair_mensagem_erro(resp)
            return "erro", f"HTTP {resp.status_code}: {erro_detalhado}"
        except Exception as e:
            return "erro", f"Falha de conexão: {e}"

    def registrar_evento_local(
        self,
        event_type: str,
        outcome: str,
        match_id: Optional[str] = None,
        detail: Optional[str] = None,
        duration_ms: Optional[int] = None,
    ) -> None:
        arquivo_eventos = os.path.join(PASTA_DADOS, "telemetry_events.jsonl")
        registro = {
            "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "event_type": event_type,
            "outcome": outcome,
            "match_id": match_id,
            "parser_version": "1.0",
            "schema_version": "1.0",
            "detail": detail,
            "duration_ms": duration_ms,
        }
        try:
            with open(arquivo_eventos, "a", encoding="utf-8") as f:
                f.write(json.dumps(registro, ensure_ascii=False) + "\n")
        except OSError:
            pass

    def obter_status_operacional(self) -> Dict:
        pendentes = 0
        try:
            pendentes = len([
                nome for nome in os.listdir(PASTA_FILA_OFFLINE)
                if nome.lower().endswith(".json")
            ])
        except OSError:
            pass

        ultimo_evento = None
        eventos = []
        arquivo_eventos = os.path.join(PASTA_DADOS, "telemetry_events.jsonl")
        try:
            with open(arquivo_eventos, "r", encoding="utf-8") as arquivo:
                linhas = arquivo.readlines()
            for linha in linhas:
                try:
                    eventos.append(json.loads(linha))
                except json.JSONDecodeError:
                    continue
            if eventos:
                ultimo_evento = eventos[-1]
        except OSError:
            pass

        hoje = time.strftime("%Y-%m-%d", time.gmtime())
        eventos_hoje = [
            evento for evento in eventos
            if str(evento.get("timestamp", "")).startswith(hoje)
        ]
        sync_events = [evento for evento in eventos_hoje if evento.get("event_type") == "sync_match"]
        ignored_events = [evento for evento in eventos_hoje if evento.get("event_type") in ("parse_ignored", "parser_ignored")]
        failures = [evento for evento in sync_events if evento.get("outcome") not in ("ok", "duplicado")]
        latencias = [
            int(evento["duration_ms"])
            for evento in sync_events
            if isinstance(evento.get("duration_ms"), (int, float))
        ]

        ultima_sincronizacao = None
        if ultimo_evento and ultimo_evento.get("event_type") == "sync_match":
            ultima_sincronizacao = {
                "timestamp": ultimo_evento.get("timestamp"),
                "outcome": ultimo_evento.get("outcome"),
                "match_id": ultimo_evento.get("match_id"),
            }

        total_parseados = len(sync_events) + len(ignored_events)
        taxa_ignorados = round(len(ignored_events) * 100.0 / total_parseados, 2) if total_parseados else 0.0
        volume_diario = len([evento for evento in sync_events if evento.get("outcome") in ("ok", "duplicado")])

        return {
            "pendentes": pendentes,
            "ultima_sincronizacao": ultima_sincronizacao,
            "taxa_eventos_ignorados_pct": taxa_ignorados,
            "falhas_sincronizacao_hoje": len(failures),
            "latencia_ingestao_ms_media": round(sum(latencias) / len(latencias), 2) if latencias else 0.0,
            "volume_diario_partidas": volume_diario,
            "arquivo_eventos": arquivo_eventos,
            "pasta_fila": PASTA_FILA_OFFLINE,
            "parser_version": PARSER_VERSION,
            "schema_version": TELEMETRY_SCHEMA_VERSION,
        }

    def exportar_diagnostico(self, caminho_destino: str) -> Tuple[bool, str]:
        try:
            import zipfile

            status = self.obter_status_operacional()
            eventos_sanitizados = []
            arquivo_eventos = os.path.join(PASTA_DADOS, "telemetry_events.jsonl")
            try:
                with open(arquivo_eventos, "r", encoding="utf-8") as arquivo:
                    for linha in arquivo:
                        try:
                            evento = json.loads(linha)
                        except json.JSONDecodeError:
                            continue
                        if not isinstance(evento, dict):
                            continue
                        tipo_evento = evento.get("event_type")
                        if not isinstance(tipo_evento, str) or tipo_evento not in _TIPOS_EVENTO_DIAGNOSTICO:
                            continue
                        evento_seguro = {"event_type": tipo_evento}
                        timestamp = _timestamp_diagnostico(evento.get("timestamp"))
                        if timestamp:
                            evento_seguro["timestamp"] = timestamp
                        outcome = evento.get("outcome")
                        if isinstance(outcome, str) and outcome in _RESULTADOS_DIAGNOSTICO:
                            evento_seguro["outcome"] = outcome
                        duracao = evento.get("duration_ms")
                        if isinstance(duracao, int) and not isinstance(duracao, bool) and 0 <= duracao <= 86400000:
                            evento_seguro["duration_ms"] = duracao
                        elif isinstance(duracao, float) and math.isfinite(duracao) and 0 <= duracao <= 86400000:
                            evento_seguro["duration_ms"] = duracao
                        evento_seguro["parser_version"] = PARSER_VERSION
                        evento_seguro["schema_version"] = TELEMETRY_SCHEMA_VERSION
                        eventos_sanitizados.append(evento_seguro)
            except OSError:
                pass

            status_sanitizado = {
                "pendentes_fila_offline": status["pendentes"],
                "ultima_sincronizacao": {
                    "timestamp": _timestamp_diagnostico(status["ultima_sincronizacao"].get("timestamp")),
                    "outcome": status["ultima_sincronizacao"].get("outcome")
                    if isinstance(status["ultima_sincronizacao"].get("outcome"), str)
                    and status["ultima_sincronizacao"].get("outcome") in _RESULTADOS_DIAGNOSTICO else None,
                } if status["ultima_sincronizacao"] else None,
                "taxa_eventos_ignorados_pct": status["taxa_eventos_ignorados_pct"],
                "falhas_sincronizacao_hoje": status["falhas_sincronizacao_hoje"],
                "latencia_ingestao_ms_media": status["latencia_ingestao_ms_media"],
                "volume_diario_partidas": status["volume_diario_partidas"],
                "parser_version": PARSER_VERSION,
                "schema_version": TELEMETRY_SCHEMA_VERSION,
            }
            with zipfile.ZipFile(caminho_destino, "w", zipfile.ZIP_DEFLATED) as zip_file:
                jsonl = "".join(json.dumps(evento, ensure_ascii=False) + "\n" for evento in eventos_sanitizados)
                zip_file.writestr("telemetry_events.jsonl", jsonl)
                zip_file.writestr("status_operacional.json", json.dumps(status_sanitizado, ensure_ascii=False, indent=2))
            return True, caminho_destino
        except Exception as exc:
            return False, str(exc)

    def processar_fila_offline(self, max_tentativas: int = 3) -> Dict[str, int]:
        resultado = {"processados": 0, "enviados": 0, "falhas": 0}
        try:
            arquivos = sorted(os.listdir(PASTA_FILA_OFFLINE))
        except Exception:
            return resultado

        for nome in arquivos:
            caminho = os.path.join(PASTA_FILA_OFFLINE, nome)
            resultado["processados"] += 1
            try:
                with open(caminho, "r", encoding="utf-8") as f:
                    payload = json.load(f)

                tentativas = int(payload.get("tentativas_offline", 0))
                status_fila = "erro"
                mensagem = "Falha ao reenviar."

                while tentativas < max_tentativas:
                    status_fila, mensagem = self._post_payload(payload)
                    tentativas += 1
                    payload["tentativas_offline"] = tentativas
                    payload["ultima_tentativa"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
                    payload["ultimo_erro"] = mensagem

                    if status_fila in ("ok", "duplicado"):
                        os.remove(caminho)
                        resultado["enviados"] += 1
                        self.registrar_evento_local(
                            event_type="offline_queue",
                            outcome="ok" if status_fila == "ok" else "duplicado",
                            match_id=payload.get("match_id"),
                            detail=f"Item da fila reenviado após {tentativas} tentativa(s).",
                        )
                        break

                if status_fila not in ("ok", "duplicado"):
                    resultado["falhas"] += 1
                    with open(caminho, "w", encoding="utf-8") as f:
                        json.dump(payload, f, ensure_ascii=False)
                    self.registrar_evento_local(
                        event_type="offline_queue",
                        outcome="erro",
                        match_id=payload.get("match_id"),
                        detail=mensagem,
                    )

            except json.JSONDecodeError:
                resultado["falhas"] += 1
                self.registrar_evento_local(
                    event_type="offline_queue",
                    outcome="erro",
                    detail="Arquivo JSON da fila invalido.",
                )
            except (KeyError, OSError) as exc:
                resultado["falhas"] += 1
                self.registrar_evento_local(
                    event_type="offline_queue",
                    outcome="erro",
                    detail=str(exc),
                )

        return resultado