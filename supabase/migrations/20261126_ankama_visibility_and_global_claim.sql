-- Privacidade separada: a opcao publica apenas a Conta Ankama.
-- O perfil, personagens e historico continuam sujeitos as regras existentes do App.

alter table public.profiles
    add column if not exists ankama_tag_publica boolean not null default false;

-- Migra preferencias antigas sem tornar contas publicas automaticamente.
update public.profiles
set ankama_tag_publica = false;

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
from public.profiles
where is_publico = true
  and consentimento_compartilhamento = true;

grant select on public.public_profiles to anon, authenticated;

-- Garantias para o repositório global: participantes sem perfil permanecem no histórico.
comment on column public.match_participants.profile_id is 'Perfil vinculado quando o personagem pertence a uma conta cadastrada; NULL permanece no repositorio global.';
comment on column public.combate_participantes.user_id is 'Conta vinculada quando o personagem pertence a um usuario cadastrado; NULL permanece no repositorio global.';
