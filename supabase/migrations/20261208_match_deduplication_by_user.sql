-- Permite que jogadores diferentes enviem/vinculem uma mesma partida,
-- mantendo idempotencia por conta e partida.

drop index if exists public.logs_pendentes_match_id_unique_idx;

create unique index if not exists logs_pendentes_match_id_user_unique_idx
    on public.logs_pendentes (match_id, user_id)
    where match_id is not null and user_id is not null;

create index if not exists logs_pendentes_match_id_lookup_idx
    on public.logs_pendentes (match_id);
