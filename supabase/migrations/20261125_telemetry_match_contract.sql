-- Contrato canonico de telemetria 1.0
-- Mantem hash_luta por compatibilidade durante a migracao.

alter table public.combates
    add column if not exists match_id text,
    add column if not exists schema_version text,
    add column if not exists parser_version text;

-- Backfill seguro para registros existentes.
update public.combates
set
    match_id = coalesce(match_id, hash_luta),
    schema_version = coalesce(schema_version, 'legacy'),
    parser_version = coalesce(parser_version, 'legacy')
where match_id is null
   or schema_version is null
   or parser_version is null;

-- Remove duplicatas antigas no campo canonico antes da constraint.
drop index if exists public.combates_match_id_unique_idx;
create unique index combates_match_id_unique_idx
    on public.combates (match_id)
    where match_id is not null;

create index if not exists combates_parser_version_idx
    on public.combates (parser_version);

create index if not exists combates_schema_version_idx
    on public.combates (schema_version);
