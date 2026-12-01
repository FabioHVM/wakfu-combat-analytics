-- Keep profile fields public while preventing direct reads of ankama_tag.
revoke select on table public.profiles from anon, authenticated;

grant select (
    id,
    nickname_wakfu,
    personagens,
    servidor,
    elo_pvp,
    is_publico,
    ankama_tag_publica,
    consentimento_compartilhamento
) on table public.profiles to anon, authenticated;

drop view if exists public.public_profiles;
create view public.public_profiles
with (security_barrier = true) as
select
    id,
    nickname_wakfu,
    case when ankama_tag_publica then ankama_tag else null end as ankama_tag,
    personagens,
    servidor,
    elo_pvp
from public.profiles
where is_publico = true;

revoke all privileges on table public.public_profiles from anon, authenticated;
grant select on table public.public_profiles to anon, authenticated;