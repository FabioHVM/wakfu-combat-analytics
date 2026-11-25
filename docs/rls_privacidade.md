# RLS e Privacidade

## Dados sensíveis

- `auth.users`: e-mail e credenciais são gerenciados pelo Supabase Auth.
- `profiles`: nickname, Ankama tag, personagens, servidor e Elo.
- `logs_pendentes`: linhas brutas do log, potencialmente contendo nomes e ações.
- `combates`: telemetria normalizada da partida.
- `combate_participantes`: vínculo legado entre conta, personagem e partida.
- `characters`: personagens canonicos separados dos perfis.
- `matches`: partidas canonicas separadas dos participantes.
- `match_participants`: participante canonico com perfil, personagem, equipe e métricas.

## Modelo canonico

A migração `20261125_canonical_entities_indexes.sql` cria e backfilla `characters`, `matches` e `match_participants` mantendo as tabelas legadas durante a transição. O salvamento de novas partidas replica os dados nos dois modelos até a migração final ser concluída.

Políticas e índices principais:

- `characters`: leitura publica apenas para perfis publicos; escrita privada do dono.
- `matches`: leitura publica ou pelo remetente; alteração restrita ao remetente.
- `match_participants`: leitura conforme visibilidade da partida; escrita pelo remetente da partida.
- Índices: perfil e personagem, temporada e timestamp, remetente e equipe.

## Política de acesso

- A fila `logs_pendentes` é privada e acessível somente ao `user_id` autenticado.
- Perfis públicos são visíveis por consulta pública apenas quando `is_publico=true`.
- Perfis privados continuam acessíveis ao próprio usuário.
- Partidas públicas são somente leitura para visitantes.
- Atualização e exclusão de partidas ficam restritas ao `enviado_por`.
- Participantes somente podem ser escritos pelo remetente da partida.

## Consentimento e visibilidade

O perfil deve iniciar privado e exige `consentimento_compartilhamento=true` antes de optar por visibilidade pública.

Use:

```python
atualizar_privacidade_usuario(user_session, is_publico=True, consentimento=True)
```

## Exclusão

A exclusão remove:

- Perfil da conta.
- Logs pendentes privados.
- Vinculações pessoais em `combate_participantes`.

Os dados comunitários agregados podem permanecer anonimizados sem `user_id`.

Use:

```python
excluir_dados_usuario(user_session)
```

## Validação no Supabase

```sql
select tablename, rowsecurity
from pg_tables
where schemaname = 'public'
  and tablename in (
      'profiles',
      'combates',
      'combate_participantes',
      'characters',
      'matches',
      'match_participants',
      'logs_pendentes'
  );
```

```sql
select schemaname, tablename, policyname, cmd
from pg_policies
where schemaname = 'public'
order by tablename, policyname;
```

## Testes de segurança recomendados

1. Usuário A não consegue consultar fila do Usuário B.
2. Usuário A não consegue alterar partida enviada por B.
3. Usuário anônimo não recebe perfis privados.
4. Usuário anônimo pode consultar perfil público escolhido pelo dono.
5. Exclusão remove vínculos, fila e perfil, mas mantém telemetria comunitária anonimizada.
