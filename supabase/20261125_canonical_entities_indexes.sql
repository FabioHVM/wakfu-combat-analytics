-- Adiciona suporte a partidas PvM Rankeadas (calabouços modulados na faixa correta).

alter table public.combates
    add column if not exists is_ranked_pvm boolean not null default false,
    add column if not exists adjusted_level integer,
    add column if not exists dungeon_name text;

alter table public.matches
    add column if not exists is_ranked_pvm boolean not null default false,
    add column if not exists adjusted_level integer,
    add column if not exists dungeon_name text;

do $$
begin
    if not exists (
        select 1 from pg_constraint
        where conname = 'matches_adjusted_level_positive'
          and conrelid = 'public.matches'::regclass
    ) then
        alter table public.matches
            add constraint matches_adjusted_level_positive
            check (adjusted_level is null or adjusted_level >= 1);
    end if;
end $$;

create index if not exists matches_ranked_pvm_idx
    on public.matches (is_ranked_pvm, adjusted_level, match_timestamp desc);

create index if not exists matches_dungeon_name_idx
    on public.matches (dungeon_name)
    where dungeon_name is not null;