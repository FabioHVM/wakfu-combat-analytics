-- Muda o modelo de privacidade para OP.GG:
-- Perfis, personagens, partidas e histórico são públicos por padrão;
-- A preferência do usuário controla apenas a exibição da Conta Ankama (ankama_tag_publica).

alter table public.profiles
    alter column is_publico set default true,
    alter column consentimento_compartilhamento set default true;

update public.profiles
set is_publico = true,
    consentimento_compartilhamento = true
where is_publico = false
   or consentimento_compartilhamento = false;

drop view if exists public.public_profiles;

create view public.public_profiles
with (security_invoker = true) as
select
    id,
    nickname_wakfu,
    case when ankama_tag_publica then ankama_tag else null end as ankama_tag,
    personagens,
    servidor,
    elo_pvp
from public.profiles;

grant select on public.public_profiles to anon, authenticated;

drop policy if exists "profiles_select_public_or_owner" on public.profiles;
create policy "profiles_select_public_or_owner"
on public.profiles for select
using (true);

drop policy if exists "characters_select_public_or_owner" on public.characters;
create policy "characters_select_public_or_owner"
on public.characters for select
using (true);

drop policy if exists "combates_select_public" on public.combates;
create policy "combates_select_public"
on public.combates for select
using (
    is_publico = true
    or enviado_por = auth.uid()
);

drop policy if exists "combate_participantes_select_public" on public.combate_participantes;
create policy "combate_participantes_select_public"
on public.combate_participantes for select
using (
    exists (
        select 1
        from public.combates c
        where c.id = combate_participantes.combate_id
          and (c.is_publico = true or c.enviado_por = auth.uid())
    )
);

drop policy if exists "matches_select_public" on public.matches;
create policy "matches_select_public"
on public.matches for select
using (
    is_public = true
    or sent_by = auth.uid()
);

drop policy if exists "match_participants_select_public" on public.match_participants;
create policy "match_participants_select_public"
on public.match_participants for select
using (
    exists (
        select 1
        from public.matches m
        where m.match_id = match_participants.match_id
          and (m.is_public = true or m.sent_by = auth.uid())
    )
);
