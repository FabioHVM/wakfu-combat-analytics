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
- `matches`: leitura publica com consentimento do perfil remetente, ou pelo remetente; alteração restrita ao remetente.
- `match_participants`: leitura conforme visibilidade da partida; escrita pelo remetente da partida.
- Indices: titular, personagem, temporada, timestamp e remetente.

## Política de acesso

- A fila `logs_pendentes` é privada e acessível somente ao `user_id` autenticado.
- Perfis públicos são visíveis por consulta pública apenas quando `is_publico=true`.
- Perfis privados continuam acessíveis ao próprio usuário.
- Partidas publicas sao somente leitura para visitantes quando o remetente consentiu em compartilhar o perfil.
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
- Telemetria pessoal e logs pendentes.
- Vinculos pessoais em `combate_participantes` e `match_participants`.
- Remetente e visibilidade das partidas anonimizadas, preservando registros e participantes restantes.

O usuario do Supabase Auth deve ser removido pelo fluxo administrativo confiavel; o script E2E faz essa etapa com a `service_role` key somente depois de validar a limpeza dos dados.

Use:

```python
excluir_dados_usuario(user_session)
```

## Validação no Supabase

O audit read-only completo esta em [`scripts/audit_supabase_rls.sql`](../scripts/audit_supabase_rls.sql). Ele verifica RLS, grants de `anon`/`authenticated`, leitura de verificacao para `service_role`, policies abertas, views expostas e indices/constraints necessarios. Execute o arquivo inteiro no SQL Editor depois de aplicar as migrations; investigue todo resultado `FAIL`.

No SQL Editor, aplique as migrations abaixo nesta ordem, copiando e executando o conteudo integral de cada arquivo:

1. `supabase/migrations/20261125_canonical_entities_indexes.sql`
2. `supabase/migrations/20261125_integrity_observability.sql`
3. `supabase/migrations/20261125_privacy_enforcement.sql`
4. `supabase/migrations/20261125_reinforce_match_deduplication.sql`
5. `supabase/migrations/20261125_rls_privacy_review.sql`
6. `supabase/migrations/20261125_telemetry_match_contract.sql`
7. `supabase/migrations/20261126_secure_user_data_deletion.sql`

Depois, execute `scripts/audit_supabase_rls.sql` inteiro. O resultado deve conter apenas `PASS`.

Antes das migrations de deduplicacao, confirme que nao ha conflitos legados que exijam consolidacao manual:

```sql
select coalesce(match_id, hash_luta) as effective_match_id, count(*)
from public.combates
where coalesce(match_id, hash_luta) is not null
group by coalesce(match_id, hash_luta)
having count(*) > 1;

select coalesce(match_id, hash_bruto) as effective_match_id, count(*)
from public.logs_pendentes
where coalesce(match_id, hash_bruto) is not null
group by coalesce(match_id, hash_bruto)
having count(*) > 1;
```

Se alguma consulta retornar linhas, pare e consolide os registros e seus participantes antes de criar os indices unicos; nao descarte linhas automaticamente.

## Homologacao E2E de staging

O teste real e opt-in e nao e carregado pela suite unitária. Ele registra duas contas, grava e reenvia uma partida real pelo serviço da aplicação, verifica RLS como Conta B e anon, apaga Conta A e por fim apaga o usuario A do Supabase Auth. A Conta B permanece no projeto para verificacao. Use um projeto staging descartavel, contas dedicadas e a `service_role` key apenas por variaveis de ambiente; nunca use credenciais de producao. Configure o staging para concluir cadastro e login imediatamente (confirmacao de e-mail desativada ou fluxo de teste equivalente). Se o processo parar depois do cadastro, execute novamente com `--resume-existing-test-accounts` e as mesmas credenciais de teste.

O comando completo de execucao esta no resultado da tarefa. O script e [`scripts/test_supabase_e2e_staging.py`](../scripts/test_supabase_e2e_staging.py). Use um novo e-mail para Conta B em cada execucao; Conta A e apagada pelo teste, Conta B fica no staging.

## Ajustes de seguranca nas migrations

- A policy final de `profiles` e a view `public_profiles` exigem tanto `is_publico=true` quanto `consentimento_compartilhamento=true`.
- Partidas nos dois modelos so sao publicas quando o perfil do remetente tambem tem consentimento; o remetente continua podendo ler a propria partida.
- A policy de `matches` permite que o remetente zere `sent_by` somente ao tornar a partida privada durante a exclusao/anonimizacao.
- A exclusao de dados usa a RPC `delete_own_user_data`, `SECURITY DEFINER` e restrita ao `auth.uid()` autenticado. Todas as remocoes, desvinculacoes e anonimizacoes ocorrem na mesma transacao.
- `telemetry_events` permite ao titular apagar seus eventos, necessarios para a exclusao de dados.
- A migration final remove policies permissivas legadas identificadas no audit e reaplica grants estritos a `anon` e `authenticated`.
- A replicacao canonica propaga erros em vez de reportar sucesso com apenas um modelo gravado; falhas em partidas novas acionam limpeza compensatoria e retornam detalhes de falha.
- O indice unico de `combates.match_id` nao e removido durante a migration do contrato.
- Foram adicionados indices para consulta por titular, personagem e remetente.

## Testes de segurança recomendados

1. Usuário A não consegue consultar fila do Usuário B.
2. Usuário A não consegue alterar partida enviada por B.
3. Usuário anônimo não recebe perfis privados.
4. Usuário anônimo pode consultar perfil público escolhido pelo dono.
5. Exclusao remove vinculos, fila e telemetria pessoal, mas mantem a partida anonimizada para preservar os demais participantes.
