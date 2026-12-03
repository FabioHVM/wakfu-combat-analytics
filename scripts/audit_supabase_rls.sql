-- Read-only audit for the public schema. Run the entire script in Supabase SQL Editor.
with
expected_access(table_name, anon_privileges, authenticated_privileges) as (
    values
        ('profiles', array[]::text[], array['INSERT', 'UPDATE', 'DELETE']),
        ('combates', array['SELECT'], array['SELECT', 'INSERT', 'UPDATE', 'DELETE']),
        ('combate_participantes', array['SELECT'], array['SELECT', 'INSERT', 'UPDATE', 'DELETE']),
        ('logs_pendentes', array[]::text[], array['SELECT', 'INSERT', 'UPDATE', 'DELETE']),
        ('characters', array['SELECT'], array['SELECT', 'INSERT', 'UPDATE', 'DELETE']),
        ('matches', array['SELECT'], array['SELECT', 'INSERT', 'UPDATE', 'DELETE']),
        ('match_participants', array['SELECT'], array['SELECT', 'INSERT', 'UPDATE', 'DELETE']),
        ('telemetry_events', array[]::text[], array['SELECT', 'INSERT', 'DELETE']),
        ('public_profiles', array['SELECT'], array['SELECT'])
),
allowed_grants as (
    select table_name, 'anon'::text as grantee, unnest(anon_privileges) as privilege_type
    from expected_access
    union all
    select table_name, 'authenticated'::text as grantee, unnest(authenticated_privileges) as privilege_type
    from expected_access
    union all
    select table_name, 'service_role'::text as grantee, 'SELECT'::text as privilege_type
    from expected_access
    where table_name <> 'public_profiles'
    union all
    select table_name, 'service_role'::text as grantee, privilege_type
    from (values
        ('combates'::text, 'UPDATE'::text),
        ('combates', 'DELETE'),
        ('combate_participantes', 'UPDATE'),
        ('combate_participantes', 'DELETE'),
        ('matches', 'UPDATE'),
        ('matches', 'DELETE'),
        ('match_participants', 'UPDATE'),
        ('match_participants', 'DELETE')
    ) as service_role_write_access(table_name, privilege_type)
),
profile_column_status as (
    select
        roles.grantee,
        profile_columns.column_name,
        has_column_privilege(roles.grantee, 'public.profiles', profile_columns.column_name, 'SELECT') as can_select
    from (values ('anon'::text), ('authenticated'::text)) as roles(grantee)
    cross join (values
        ('id'::text), ('nickname_wakfu'), ('personagens'), ('servidor'), ('elo_pvp'),
        ('is_publico'), ('ankama_tag_publica'), ('consentimento_compartilhamento'), ('ankama_tag')
    ) as profile_columns(column_name)
),
profile_view_status as (
    select
        r.view_oid,
        lower(coalesce(pg_get_viewdef(r.view_oid, true), '')) as view_definition,
        coalesce(c.reloptions @> array['security_barrier=true']::text[], false) as security_barrier,
        coalesce(c.reloptions @> array['security_invoker=true']::text[], false) as security_invoker
    from (select to_regclass('public.public_profiles') as view_oid) r
    left join pg_class c on c.oid = r.view_oid
),
profile_privacy_findings as (
    select
        'Coluna Ankama protegida na tabela base e mascarada na view'::text as check_name,
        case
            when count(*) filter (where column_name <> 'ankama_tag' and not can_select) = 0
             and count(*) filter (where column_name = 'ankama_tag' and can_select) = 0
             and not has_table_privilege('anon', 'public.profiles', 'SELECT')
               and not has_table_privilege('authenticated', 'public.profiles', 'SELECT')
               and has_table_privilege('anon', view_oid, 'SELECT')
               and has_table_privilege('authenticated', view_oid, 'SELECT')
               and view_definition ~ 'case[[:space:]]+when[[:space:]]+([a-z_]+[.])?ankama_tag_publica[[:space:]]+then[[:space:]]+([a-z_]+[.])?ankama_tag[[:space:]]+else[[:space:]]+null'
               and security_barrier
               and not security_invoker
                then 'PASS' else 'FAIL'
        end as status,
        case
            when count(*) filter (where column_name <> 'ankama_tag' and not can_select) = 0
             and count(*) filter (where column_name = 'ankama_tag' and can_select) = 0
             and not has_table_privilege('anon', 'public.profiles', 'SELECT')
             and not has_table_privilege('authenticated', 'public.profiles', 'SELECT')
             and has_table_privilege('anon', view_oid, 'SELECT')
             and has_table_privilege('authenticated', view_oid, 'SELECT')
             and view_definition ~ 'case[[:space:]]+when[[:space:]]+([a-z_]+[.])?ankama_tag_publica[[:space:]]+then[[:space:]]+([a-z_]+[.])?ankama_tag[[:space:]]+else[[:space:]]+null'
             and security_barrier
             and not security_invoker
                then 'As colunas publicas seguem legiveis, ankama_tag nao e selecionavel na tabela base e a view aplica a preferencia.'
            else 'Grants de profiles ou definicao/grants de public_profiles nao garantem o mascaramento de ankama_tag.'
        end as detail
    from profile_column_status
    cross join profile_view_status
    group by view_oid, view_definition, security_barrier, security_invoker
),
public_entity_policy_status as (
    select
        count(*) filter (
            where tablename = 'profiles'
              and cmd = 'SELECT'
                            and ('public' = any(roles) or ('anon' = any(roles) and 'authenticated' = any(roles)))
              and lower(trim(coalesce(qual, ''), '() ')) = 'true'
        ) as profiles_policy_count,
        count(*) filter (
            where tablename = 'characters'
              and cmd = 'SELECT'
                            and ('public' = any(roles) or ('anon' = any(roles) and 'authenticated' = any(roles)))
              and lower(trim(coalesce(qual, ''), '() ')) = 'true'
        ) as characters_policy_count
    from pg_policies
    where schemaname = 'public'
      and tablename in ('profiles', 'characters')
),
public_entity_policy_findings as (
    select
        'Perfis e personagens publicos para anon e authenticated'::text as check_name,
        case when profiles_policy_count > 0 and characters_policy_count > 0 then 'PASS' else 'FAIL' end as status,
        case
            when profiles_policy_count > 0 and characters_policy_count > 0
                then 'Policies de leitura publica existem; a coluna ankama_tag continua controlada separadamente.'
            else 'Falta policy SELECT publica em profiles ou characters.'
        end as detail
    from public_entity_policy_status
),
rls_findings as (
    select
        'RLS em todas as tabelas public'::text as check_name,
        case when count(*) = 0 then 'PASS' else 'FAIL' end as status,
        coalesce(string_agg(format('%I (rowsecurity=false)', tablename), ', '), 'Todas as tabelas public estao com RLS habilitado.') as detail
    from pg_tables
    where schemaname = 'public'
      and rowsecurity = false
),
grant_findings as (
    select
        'Privilégios anon/authenticated'::text as check_name,
        case when count(*) = 0 then 'PASS' else 'FAIL' end as status,
        coalesce(
            string_agg(format('%I.%I: %s para %s (grantable=%s)', g.table_schema, g.table_name, g.privilege_type, g.grantee, g.is_grantable), ', '),
            'Nenhum privilegio fora da allowlist.'
        ) as detail
    from information_schema.role_table_grants g
    left join allowed_grants a
      on a.table_name = g.table_name
     and a.grantee = g.grantee
     and a.privilege_type = g.privilege_type
    where g.table_schema = 'public'
      and g.grantee in ('anon', 'authenticated')
      and (a.table_name is null or g.is_grantable = 'YES')
),
missing_grant_findings as (
    select
        'Privilégios necessarios (inclui service_role E2E)'::text as check_name,
        case when count(*) = 0 then 'PASS' else 'FAIL' end as status,
        coalesce(
            string_agg(format('%I: falta %s para %s', a.table_name, a.privilege_type, a.grantee), ', '),
            'Todos os privilegios previstos estao concedidos.'
        ) as detail
    from allowed_grants a
    left join information_schema.role_table_grants g
      on g.table_schema = 'public'
     and g.table_name = a.table_name
     and g.grantee = a.grantee
     and g.privilege_type = a.privilege_type
    where g.table_name is null
),
policy_findings as (
    select
        'Policies USING (true) em tabelas privadas'::text as check_name,
        case when count(*) = 0 then 'PASS' else 'FAIL' end as status,
        coalesce(
            string_agg(format('%I.%I policy %I', schemaname, tablename, policyname), ', '),
            'Nenhuma policy privada com USING (true).'
        ) as detail
    from pg_policies
    where schemaname = 'public'
      and tablename in (
          'combates', 'combate_participantes', 'logs_pendentes',
          'telemetry_events', 'matches', 'match_participants'
      )
      and lower(trim(coalesce(qual, ''), '() ')) = 'true'
),
match_anonymization_policy as (
    select
        count(*) filter (
            where cmd = 'UPDATE'
              and 'authenticated' = any(roles)
              and lower(regexp_replace(coalesce(qual, ''), '[[:space:]()]', '', 'g'))
                    like '%sent_by=auth.uid%'
              and lower(regexp_replace(coalesce(with_check, ''), '[[:space:]()]', '', 'g'))
                    like '%sent_by=auth.uid%'
              and lower(regexp_replace(coalesce(with_check, ''), '[[:space:]()]', '', 'g'))
                    like '%sent_byisnull%'
              and lower(regexp_replace(coalesce(with_check, ''), '[[:space:]()]', '', 'g'))
                    like '%is_public=false%'
        ) as valid_policy_count
    from pg_policies
    where schemaname = 'public'
      and tablename = 'matches'
      and policyname = 'matches_update_sender'
),
match_anonymization_findings as (
    select
        'Anonimizacao privada de matches pelo remetente'::text as check_name,
        case when valid_policy_count = 1 then 'PASS' else 'FAIL' end as status,
        case
            when valid_policy_count = 1
                then 'A policy permite ao remetente anonimizar a partida mantendo-a privada.'
            else 'A policy matches_update_sender esta ausente ou nao permite sent_by=NULL somente com is_public=false.'
        end as detail
    from match_anonymization_policy
),
private_match_visibility_status as (
    select
        count(*) filter (
            where tablename = 'matches'
              and cmd = 'SELECT'
              and lower(regexp_replace(coalesce(qual, ''), '[[:space:]()]', '', 'g'))
                    like '%is_public=true%'
              and lower(regexp_replace(coalesce(qual, ''), '[[:space:]()]', '', 'g'))
                    like '%sent_by=auth.uid%'
        ) as matches_policy_count,
        count(*) filter (
            where tablename = 'match_participants'
              and cmd = 'SELECT'
              and lower(regexp_replace(coalesce(qual, ''), '[[:space:]()]', '', 'g'))
                    like '%m.is_public=true%'
              and lower(regexp_replace(coalesce(qual, ''), '[[:space:]()]', '', 'g'))
                    like '%m.sent_by=auth.uid%'
        ) as participants_policy_count
    from pg_policies
    where schemaname = 'public'
      and tablename in ('matches', 'match_participants')
),
private_match_visibility_findings as (
    select
        'Partidas privadas filtradas em matches e match_participants'::text as check_name,
        case when matches_policy_count > 0 and participants_policy_count > 0 then 'PASS' else 'FAIL' end as status,
        case
            when matches_policy_count > 0 and participants_policy_count > 0
                then 'As policies restringem a partida a is_public=true ou ao remetente e participantes seguem a visibilidade da partida.'
            else 'Policies SELECT de matches/match_participants nao comprovam o bloqueio de partidas privadas.'
        end as detail
    from private_match_visibility_status
),
deletion_rpc_status as (
    select
        count(*) filter (
            where p.prosecdef
              and coalesce(p.proconfig, array[]::text[]) @> array['search_path=""']::text[]
              and has_function_privilege('authenticated', p.oid, 'EXECUTE')
              and not has_function_privilege('anon', p.oid, 'EXECUTE')
              and position('delete from public.logs_pendentes' in lower(p.prosrc)) > 0
              and position('delete from public.telemetry_events' in lower(p.prosrc)) > 0
              and position('update public.combate_participantes' in lower(p.prosrc)) > 0
              and position('update public.match_participants' in lower(p.prosrc)) > 0
              and position('set user_id = null' in lower(p.prosrc)) > 0
              and position('set profile_id = null' in lower(p.prosrc)) > 0
              and position('character_id = null' in lower(p.prosrc)) > 0
              and position('update public.matches' in lower(p.prosrc)) > 0
              and position('is_public = false' in lower(p.prosrc)) > 0
              and position('sent_by = null' in lower(p.prosrc)) > 0
              and position('delete from public.characters' in lower(p.prosrc)) > 0
              and position('delete from public.profiles' in lower(p.prosrc)) > 0
        ) as valid_function_count
    from pg_proc p
    join pg_namespace n on n.oid = p.pronamespace
    where n.nspname = 'public'
      and p.proname = 'delete_own_user_data'
      and p.pronargs = 1
      and p.proargtypes[0] = 'uuid'::regtype
),
deletion_rpc_findings as (
    select
        'RPC de exclusao segura de dados'::text as check_name,
        case when valid_function_count = 1 then 'PASS' else 'FAIL' end as status,
        case
            when valid_function_count = 1
                then 'A RPC e SECURITY DEFINER, usa search_path isolado e so pode ser executada por authenticated.'
            else 'RPC ausente ou com SECURITY DEFINER, search_path ou grants incorretos.'
        end as detail
    from deletion_rpc_status
),
view_findings as (
    select
        'Views expostas com security_invoker (exceto view de perfil mascarada)'::text as check_name,
        case when count(*) = 0 then 'PASS' else 'FAIL' end as status,
        coalesce(
            string_agg(format('%I.%I (security_invoker ausente ou false)', n.nspname, c.relname), ', '),
            'Todas as outras views concedidas a anon/authenticated usam security_invoker=true.'
        ) as detail
    from pg_class c
    join pg_namespace n on n.oid = c.relnamespace
        where n.nspname = 'public'
      and c.relkind = 'v'
            and c.relname <> 'public_profiles'
      and exists (
          select 1
          from information_schema.role_table_grants g
          where g.table_schema = 'public'
            and g.table_name = c.relname
            and g.grantee in ('anon', 'authenticated')
            and g.privilege_type = 'SELECT'
      )
      and not (coalesce(c.reloptions, array[]::text[]) @> array['security_invoker=true']::text[])
),
required_indexes(table_name, column_name, must_be_unique) as (
    values
        ('profiles', 'id', true),
        ('combates', 'match_id', true),
        ('combates', 'enviado_por', false),
        ('combate_participantes', 'user_id', false),
        ('combate_participantes', 'nome_personagem', false),
        ('logs_pendentes', 'match_id', true),
        ('logs_pendentes', 'user_id', false),
        ('characters', 'profile_id', false),
        ('characters', 'name', false),
        ('matches', 'match_id', true),
        ('matches', 'sent_by', false),
        ('matches', 'season', false),
        ('match_participants', 'match_id', false),
        ('match_participants', 'profile_id', false),
        ('match_participants', 'character_id', false),
        ('match_participants', 'character_name', false),
        ('telemetry_events', 'match_id', false),
        ('telemetry_events', 'user_id', false)
),
index_status as (
    select
        r.table_name,
        r.column_name,
        r.must_be_unique,
        coalesce(bool_or(
            a.attname is not null
            and i.indisvalid
            and i.indisready
            and (not r.must_be_unique or i.indisunique)
        ), false) as active
    from required_indexes r
    left join pg_class t on t.oid = to_regclass(format('public.%I', r.table_name))
    left join pg_index i on i.indrelid = t.oid
    left join pg_attribute a
      on a.attrelid = t.oid
     and a.attnum = any(i.indkey)
     and a.attname = r.column_name
     and not a.attisdropped
    group by r.table_name, r.column_name, r.must_be_unique
),
index_findings as (
    select
        'Constraints UNIQUE e indices requeridos ativos'::text as check_name,
        case when count(*) filter (where not active) = 0
                  and (select count(*) from pg_index i join pg_class t on t.oid = i.indrelid join pg_namespace n on n.oid = t.relnamespace where n.nspname = 'public' and (not i.indisvalid or not i.indisready)) = 0
             then 'PASS' else 'FAIL' end as status,
        coalesce(
            string_agg(format('%I.%I: indice %s', table_name, column_name, case when must_be_unique then 'UNIQUE ativo ausente' else 'ativo ausente' end), ', ') filter (where not active),
            'Todos os indices requeridos estao ativos.'
        )
        || case
            when exists (
                select 1 from pg_index i
                join pg_class t on t.oid = i.indrelid
                join pg_namespace n on n.oid = t.relnamespace
                where n.nspname = 'public' and (not i.indisvalid or not i.indisready)
            ) then ' Ha tambem indices INVALID/NOT READY em public.'
            else ''
        end as detail
    from index_status
),
unique_constraint_findings as (
    select
        'Constraints UNIQUE requeridas e validadas'::text as check_name,
        case when count(*) filter (where c.oid is null or not c.convalidated or not i.indisvalid or not i.indisready) = 0 then 'PASS' else 'FAIL' end as status,
        coalesce(
            string_agg(format('%I constraint %I ausente, nao validada ou inativa', r.table_name, r.constraint_name), ', ')
                filter (where c.oid is null or not c.convalidated or not i.indisvalid or not i.indisready),
            'Constraints UNIQUE de personagens e participantes estao ativas e validadas.'
        ) as detail
    from (values
        ('characters', 'characters_name_server_unique'),
        ('match_participants', 'match_participants_unique')
    ) as r(table_name, constraint_name)
    left join pg_class t on t.oid = to_regclass(format('public.%I', r.table_name))
    left join pg_constraint c on c.conrelid = t.oid and c.conname = r.constraint_name and c.contype = 'u'
    left join pg_index i on i.indexrelid = c.conindid
),
all_unique_constraint_findings as (
    select
        'Todas as constraints UNIQUE/PK ativas'::text as check_name,
        case when count(*) filter (
            where not c.convalidated or not i.indisvalid or not i.indisready
        ) = 0 then 'PASS' else 'FAIL' end as status,
        coalesce(
            string_agg(
                format('%I.%I constraint %I nao validada ou inativa', n.nspname, t.relname, c.conname),
                ', '
            ) filter (where not c.convalidated or not i.indisvalid or not i.indisready),
            'Todas as constraints UNIQUE/PK estao validadas e ativas.'
        ) as detail
    from pg_constraint c
    join pg_class t on t.oid = c.conrelid
    join pg_namespace n on n.oid = t.relnamespace
    left join pg_index i on i.indexrelid = c.conindid
    where n.nspname = 'public'
      and c.contype in ('u', 'p')
)
select check_name, status, detail from rls_findings
union all
select check_name, status, detail from profile_privacy_findings
union all
select check_name, status, detail from public_entity_policy_findings
union all
select check_name, status, detail from grant_findings
union all
select check_name, status, detail from missing_grant_findings
union all
select check_name, status, detail from policy_findings
union all
select check_name, status, detail from match_anonymization_findings
union all
select check_name, status, detail from private_match_visibility_findings
union all
select check_name, status, detail from deletion_rpc_findings
union all
select check_name, status, detail from view_findings
union all
select check_name, status, detail from index_findings
union all
select check_name, status, detail from unique_constraint_findings
union all
select check_name, status, detail from all_unique_constraint_findings
order by status desc, check_name;
