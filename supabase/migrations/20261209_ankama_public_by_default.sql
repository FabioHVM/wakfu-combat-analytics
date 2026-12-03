-- Conta Ankama publica por padrao em novos perfis.
-- Usuarios continuam podendo ocultar a tag na configuracao do perfil.

alter table public.profiles
    alter column ankama_tag_publica set default true;

update public.profiles
set ankama_tag_publica = true,
    is_publico = true,
    consentimento_compartilhamento = true
where ankama_tag_publica = false
   or is_publico = false
   or consentimento_compartilhamento = false;
