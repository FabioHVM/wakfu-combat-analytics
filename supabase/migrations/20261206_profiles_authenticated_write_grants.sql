-- Allow authenticated profile upserts without granting direct SELECT on ankama_tag.
-- Public reads continue to use public_profiles, whose view masks ankama_tag.

grant insert, update, delete on table public.profiles to authenticated;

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

-- Recreate the public view after the write grants so both public fields and
-- the masked tag are resolved consistently.
drop view if exists public.public_profiles;
create view public.public_profiles
with (security_barrier = true) as
select
    id,
    nickname_wakfu,
    case
        when ankama_tag_publica then ankama_tag
        else null
    end as ankama_tag,
    personagens,
    servidor,
    elo_pvp
from public.profiles
where is_publico = true
  and consentimento_compartilhamento = true;

revoke all privileges on table public.public_profiles from anon, authenticated;
grant select on table public.public_profiles to anon, authenticated;

create or replace function public.upsert_own_profile(
    p_expected_user_id uuid,
    p_nickname text,
    p_ankama_tag text,
    p_personagens jsonb,
    p_servidor text,
    p_is_publico boolean,
    p_ankama_tag_publica boolean,
    p_consentimento boolean
)
returns void
language plpgsql
security definer
set search_path = ''
as $function$
declare
    v_user_id uuid := auth.uid();
begin
    if v_user_id is null or p_expected_user_id is distinct from v_user_id then
        raise exception 'Authenticated user does not match the requested profile'
            using errcode = '42501';
    end if;

    insert into public.profiles (
        id,
        nickname_wakfu,
        ankama_tag,
        personagens,
        servidor,
        is_publico,
        ankama_tag_publica,
        consentimento_compartilhamento
    ) values (
        v_user_id,
        p_nickname,
        p_ankama_tag,
        p_personagens,
        p_servidor,
        p_is_publico,
        p_ankama_tag_publica,
        p_consentimento
    )
    on conflict (id) do update set
        nickname_wakfu = excluded.nickname_wakfu,
        ankama_tag = excluded.ankama_tag,
        personagens = excluded.personagens,
        servidor = excluded.servidor,
        is_publico = excluded.is_publico,
        ankama_tag_publica = excluded.ankama_tag_publica,
        consentimento_compartilhamento = excluded.consentimento_compartilhamento;
end;
$function$;

revoke all on function public.upsert_own_profile(uuid, text, text, jsonb, text, boolean, boolean, boolean) from public, anon;
grant execute on function public.upsert_own_profile(uuid, text, text, jsonb, text, boolean, boolean, boolean) to authenticated;
