-- Reforca deduplicacao no repositorio comunitario e na fila.

alter table public.combates
    add column if not exists match_id text,
    add column if not exists schema_version text,
    add column if not exists parser_version text;

update public.combates
set match_id = coalesce(match_id, hash_luta)
where match_id is null and hash_luta is not null;

update public.combates
set
    schema_version = coalesce(schema_version, 'legacy'),
    parser_version = coalesce(parser_version, 'legacy')
where schema_version is null or parser_version is null;

create unique index if not exists combates_match_id_unique_idx
    on public.combates (match_id)
    where match_id is not null;

alter table public.logs_pendentes
    add column if not exists match_id text,
    add column if not exists schema_version text,
    add column if not exists parser_version text;

update public.logs_pendentes
set match_id = coalesce(match_id, hash_bruto)
where match_id is null and hash_bruto is not null;

create unique index if not exists logs_pendentes_match_id_unique_idx
    on public.logs_pendentes (match_id)
    where match_id is not null;

create index if not exists combates_match_id_lookup_idx
    on public.combates (match_id);

create index if not exists logs_pendentes_match_id_lookup_idx
    on public.logs_pendentes (match_id);

create index if not exists logs_pendentes_user_id_idx
    on public.logs_pendentes (user_id);
