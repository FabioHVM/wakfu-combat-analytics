alter table public.characters
    add column if not exists level integer;

do $$
begin
    if not exists (
        select 1
        from pg_constraint
        where conname = 'characters_level_nonnegative'
          and conrelid = 'public.characters'::regclass
    ) then
        alter table public.characters
            add constraint characters_level_nonnegative
            check (level is null or level >= 0);
    end if;
end $$;
