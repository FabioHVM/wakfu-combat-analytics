-- Enforcement de privacidade no banco.

alter table public.profiles
    add column if not exists is_publico boolean not null default false,
    add column if not exists consentimento_compartilhamento boolean not null default false;

update public.profiles
set is_publico = false
where is_publico = true
  and consentimento_compartilhamento = false;

do $$
begin
    if not exists (
        select 1 from pg_constraint
        where conname = 'profiles_public_requires_consent'
          and conrelid = 'public.profiles'::regclass
    ) then
        alter table public.profiles
            add constraint profiles_public_requires_consent
            check (is_publico = false or consentimento_compartilhamento = true);
    end if;
end $$;

-- A visibilidade publica exige consentimento explicito.
drop policy if exists "profiles_select_public_or_owner" on public.profiles;
create policy "profiles_select_public_or_owner"
on public.profiles for select
using (
    auth.uid() = id
    or (is_publico = true and consentimento_compartilhamento = true)
);

create or replace view public.public_profiles
with (security_invoker = true) as
select
    id,
    nickname_wakfu,
    personagens,
    servidor,
    elo_pvp
from public.profiles
where is_publico = true
  and consentimento_compartilhamento = true;

grant select on public.public_profiles to anon, authenticated;

-- Ocultar partidas canonicas e legadas quando removidas ou privadas.
alter table public.matches
    add column if not exists is_public boolean not null default true;

alter table public.combates
    add column if not exists is_publico boolean not null default true;

-- Personagens canonicos sem perfil deixam de ser encontrados por dados pessoais.
drop policy if exists "characters_select_public_or_owner" on public.characters;
create policy "characters_select_public_or_owner"
on public.characters for select
using (
    profile_id is null
    or exists (
        select 1 from public.profiles p
        where p.id = characters.profile_id
          and (
              p.id = auth.uid()
              or (
                  p.is_publico = true
                  and p.consentimento_compartilhamento = true
              )
          )
    )
);
