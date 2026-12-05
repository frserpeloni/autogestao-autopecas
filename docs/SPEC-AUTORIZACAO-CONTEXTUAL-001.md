# Especificação de implementação: autorização e contexto operacional

- Documento: SPEC-AUTORIZACAO-CONTEXTUAL-001
- Projeto: SERMAX AUTOGESTAO
- Data: 2026-12-05
- Base: aprovação da matriz em 2026-12-05; PR #6
- Estado: especificação técnica para orientar implementação incremental
- Escopo: backend, persistência, sessão contextual, auditoria e testes
- Não autoriza merge, migração em produção, contratação ou publicação.

## 1. Decisões aprovadas e invariantes

A matriz aprovada estabelece:
- OWNER: acesso a todas as filiais e PDVs da própria empresa.
- ADMIN: acesso às filiais atribuídas; funções sensíveis dependem de concessão explícita.
- OPERATOR: acesso aos PDVs e filiais atribuídos, com operação de venda e caixa próprio conforme permissões.
- Nenhum papel atravessa o tenant.
- ADMIN não concede OWNER nem amplia o próprio escopo.
- Permissões são verificadas no backend, com negação por padrão.
- A autorização funcional e a autorização de escopo são verificações independentes.
- Alterações de papel, concessões ou escopo invalidam contextos anteriores.
- Ações sensíveis geram auditoria.

A sessão operacional sempre deriva empresa, filial e PDV do token contextual validado pelo servidor. Valores enviados pelo navegador nunca definem a identidade do escopo.

## 2. Modelo de persistência

A implementação deve usar tabelas relacionais, compatíveis com SQLAlchemy, Alembic, SQLite de testes e PostgreSQL cloud.

### 2.1 users
Adicionar:
- `permissions_version INTEGER NOT NULL DEFAULT 1`.
- Opcionalmente `auth_version INTEGER NOT NULL DEFAULT 1`, caso a implementação separe revogação geral de credenciais da versão de permissões.

A versão é incrementada na mesma transação de qualquer mudança de papel, estado ativo, escopo de filial/PDV ou concessão individual.

### 2.2 permission_grants
Tabela de concessões adicionais por usuário:
- `id` PK.
- `company_id` obrigatório.
- `user_id` obrigatório.
- `permission_code` obrigatório, catálogo fechado no backend.
- `granted_by_user_id` obrigatório.
- `created_at` UTC.
- `revoked_at` nullable.
- `revoked_by_user_id` nullable.
- `reason` obrigatório para concessão/revogação administrativa.

Restrições:
- Unicidade de concessão ativa por empresa, usuário e código.
- FK composta para garantir que usuário e concedente pertençam à empresa.
- Concessão não amplia o escopo de filial/PDV.
- Revogação é lógica e auditada. Não apagar histórico.
- O concedente deve ter `user.scope.manage` ou autoridade OWNER. ADMIN nunca concede permissão a si próprio nem concede OWNER.

### 2.3 user_branch_access
Tabela de escopo:
- `id`, `company_id`, `user_id`, `branch_id`, `granted_by_user_id`, `created_at`, `revoked_at`, `revoked_by_user_id`, `reason`.
- Unicidade de vínculo ativo por empresa, usuário e filial.
- FKs compostas para empresa/usuário e empresa/filial.
- OWNER não depende de linhas nesta tabela para acessar filiais da própria empresa.
- ADMIN e OPERATOR precisam de vínculo explícito. Acesso global de ADMIN só existe como concessão explícita do OWNER, representada por escopo global auditado, não inferida do papel.

### 2.4 user_pos_access
Tabela opcional de restrição por PDV:
- `id`, `company_id`, `user_id`, `pos_id`, `granted_by_user_id`, timestamps de concessão/revogação e justificativa.
- Quando o usuário tem restrições de PDV, a seleção deve respeitar a lista.
- Sem restrição específica de PDV, o acesso continua limitado às filiais atribuídas.
- OWNER acessa todos os PDVs ativos da própria empresa.

A semântica de “todos os PDVs da filial” deve ser representada de forma explícita e testada, sem confundir ausência de linhas com autorização global.

### 2.5 context_sessions
Sessões contextuais revogáveis:
- `jti` identificador aleatório e único.
- `company_id`, `user_id`, `branch_id`, `pos_id`.
- `permissions_version` e `auth_version`.
- `issued_at`, `expires_at`, `revoked_at`, `revoked_by_user_id`.
- Índices por empresa/usuário e por expiração.

A tabela permite revogação imediata, logout e invalidação por alteração de escopo. Rotina de limpeza remove somente sessões expiradas/revogadas após prazo de retenção definido; auditoria não é removida.

### 2.6 authorization_audit
Eventos append-only:
- `id`, `company_id`, `actor_user_id`.
- `action`, `target_type`, `target_id`.
- `branch_id`, `pos_id`, quando aplicável.
- `result` (ALLOW/DENY/CHANGE).
- `reason`, `metadata_json` sem segredos.
- `occurred_at` UTC.

Nunca registrar senha, hash de senha, bearer token, segredo de assinatura ou credencial de autorizador.

## 3. Catálogo e resolução de permissões

O catálogo de códigos é versionado no código e validado ao gravar concessões. Código desconhecido é rejeitado.

As permissões base são mapas explícitos por papel:
- OWNER recebe o conjunto operacional completo dentro do próprio tenant.
- ADMIN recebe somente permissões de rotina explicitamente definidas como base. Financeiro, compras, alterações de estoque, gestão de acesso e ações sensíveis ficam condicionais.
- OPERATOR recebe consulta de catálogo/estoque, venda, caixa próprio e desconto dentro do limite, dentro do escopo autorizado.

Concessões individuais adicionam permissões. Não há concessão implícita por ausência de registro. Não implementar negação individual nesta primeira versão: remoção de uma permissão base exige alterar a política versionada do papel, não inserir um registro ambíguo de negação.

Resolução por requisição:
1. Validar assinatura, tipo, expiração e sessão do token.
2. Buscar usuário ativo pelo ID e empresa do token.
3. Comparar versões de autenticação e permissões.
4. Validar que filial e PDV estão ativos e pertencem à empresa.
5. Validar que o PDV pertence à filial.
6. Validar vínculo do usuário à filial/PDV, exceto OWNER dentro do tenant.
7. Resolver permissões base do papel e concessões ativas.
8. Verificar a permissão exigida pela operação.
9. Registrar auditoria para operações sensíveis e negativas relevantes.

O frontend pode ocultar comandos sem permissão, mas isso é apresentação. A API é a autoridade.

## 4. Contratos HTTP

Todos os caminhos abaixo são contratos propostos. Prefixo `/api/auth`.

### POST /login
Entrada: `company_id`, `username`, `password`.
Saída: token de autenticação inicial, `expires_in`, dados mínimos do usuário.
O token inicial identifica usuário e tenant, mas não libera operações de loja. Não contém filial, PDV nem lista de permissões confiável para o cliente.

### GET /contexts
Requer token inicial.
Retorna filiais e PDVs ativos autorizados para seleção, sem revelar entidades de outras empresas.
OWNER recebe todos os contextos da própria empresa.
ADMIN/OPERATOR recebem somente contextos atribuídos.

### POST /context
Requer token inicial.
Entrada: `branch_id`, `pos_id`.
O backend valida empresa, estado ativo, pertencimento PDV-filial, escopo e usuário.
Saída: token operacional contextual, `expires_in`, resumo do contexto.
TTL inicial: 15 minutos. Renovação ocorre por endpoint próprio e revalida todos os vínculos. O TTL deve ser configurável e coberto por testes.

### POST /context/refresh
Requer token operacional válido.
Revalida usuário, filial, PDV, versões e permissões. Emite novo `jti` e revoga o anterior na mesma transação.

### DELETE /context
Revoga a sessão contextual atual. A operação é idempotente.

### GET /me
Retorna usuário, papel, empresa e contexto atual. Não retorna hash, token, segredo ou permissões de outros usuários.

### POST /logout
Revoga sessão/contexto e, se aplicável, token inicial associado. Deve ser idempotente.

Respostas:
- 401: token ausente, inválido, expirado, revogado ou versão divergente.
- 403: identidade válida, mas sem permissão ou escopo.
- 404: recurso fora do tenant pode responder como inexistente para reduzir enumeração.
- 409: contexto operacional incompatível ou PDV/filial inativo.
- 422: payload malformado.

## 5. Claims dos tokens

### Token inicial
Claims mínimos:
- `typ = auth`
- `sub = user_id`
- `company`
- `auth_version`
- `iat`, `exp`, `jti`

### Token operacional
Claims mínimos:
- `typ = operational`
- `sub = user_id`
- `company`
- `branch_id`
- `pos_id`
- `role`
- `permissions_version`
- `auth_version`
- `iat`, `exp`, `jti`

Não inserir a lista de permissões como autoridade no token. O backend resolve permissões atuais e valida versões/sessão. Claims são assinados e não são aceitos do corpo da requisição.

## 6. Integração com rotas existentes

A migração será gradual e protegida por testes.

Fase A:
- Adicionar modelos, migração e serviço central.
- Adicionar endpoints de seleção/renovação/revogação.
- Manter login legado em modo de compatibilidade apenas no ambiente de desenvolvimento/testes.
- Marcar rotas existentes com permissão requerida em inventário, sem liberar novas rotas.

Fase B:
- Aplicar dependências de autorização a produtos, estoque, fornecedores, compras, recebimentos, caixa, vendas, financeiro e relatórios.
- Operações de PDV exigem token operacional e usam `branch_id` e `pos_id` derivados do token.
- Remover IDs de empresa/filial/PDV do payload como fonte de autoridade.
- Verificar pertencimento do caixa ao PDV do contexto.
- Garantir isolamento de tenant em toda consulta e mutação.

Fase C:
- Remover compatibilidade de autenticação antiga depois de atualização do frontend e E2E.
- Exigir contexto operacional para toda operação de loja.
- Manter endpoints de saúde e autenticação fora do contexto operacional.

Nenhuma rota será considerada protegida por ocultação de botão no frontend.

## 7. Testes obrigatórios

### Token e sessão
1. Token inicial não acessa rota operacional.
2. Token operacional válido acessa somente seu contexto.
3. Token expirado ou revogado retorna 401.
4. Token com versão antiga retorna 401 após mudança de papel, permissão ou escopo.
5. Token adulterado ou com assinatura inválida retorna 401.
6. Refresh revoga token anterior e emite novo JTI.
7. Logout revoga sessão e não altera histórico de negócio.

### Tenant e escopo
8. Usuário da empresa A não lista filiais, PDVs, usuários ou sessões da empresa B.
9. ADMIN sem filial atribuída não seleciona filial.
10. OPERATOR da filial A não seleciona filial B.
11. PDV da filial B não é aceito com filial A.
12. PDV inativo não aceita novo contexto.
13. Usuário inativo perde acesso imediatamente.
14. OWNER acessa todos os PDVs ativos da própria empresa, nunca outra empresa.
15. ADMIN não concede a si mesmo escopo, permissão ou papel OWNER.

### Permissões
16. Permissão desconhecida é rejeitada ao conceder.
17. Operador sem `product.price.update` não altera preço.
18. Operador sem `inventory.adjust` não ajusta estoque.
19. Operador sem `payable.pay` não confirma pagamento.
20. ADMIN sem concessão financeira não executa pagamento.
21. Permissão funcional válida não supera escopo de filial inválido.
22. Escopo válido não supera ausência de permissão funcional.
23. Toda mutação sensível grava evento de auditoria.
24. Negativas sensíveis gravam evento DENY sem dados secretos.

### Compatibilidade
25. Testes atuais de autenticação e vendas continuam válidos durante a fase de compatibilidade.
26. Nenhuma mudança de schema é aplicada automaticamente em produção.
27. Upgrade/downgrade são testados em banco descartável SQLite e PostgreSQL.
28. Repetição de login/contexto/refresh não duplica concessões nem sessões ativas de forma indevida.

## 8. Sequência de entrega

1. Implementar tabelas e migração Alembic em branch isolada.
2. Implementar catálogo e serviço central de autorização.
3. Implementar tokens tipados e sessões revogáveis.
4. Implementar endpoints de contextos e seleção.
5. Implementar testes unitários e de API negativos.
6. Integrar filial/PDV conforme SPEC-DADOS-MULTIFILIAL-001.
7. Proteger rotas existentes por grupos, mantendo compatibilidade temporária.
8. Atualizar frontend e E2E.
9. Executar CI em todas as versões Python suportadas e validar SQLite/PostgreSQL.
10. Entregar PR com diff, resultados reais, riscos e plano de reversão.

## 9. Limites de execução

- Trabalhar em branch isolada.
- Não editar `develop` diretamente.
- Não fazer merge de PR sem autorização específica.
- Não executar migração em produção.
- Não publicar nem contratar serviço.
- Não alterar usuários reais nem conceder permissões em dados existentes.
- Não declarar testes aprovados sem execução registrada.
- Não inventar associação de usuários a filiais.
- Não atribuir filial a registros históricos sem evidência.

## 10. Critério de aceite

A implementação inicial estará pronta para revisão quando:
- modelos e migrações estiverem versionados;
- serviço central negar por padrão;
- tokens inicial e operacional forem distintos;
- seleção e renovação validarem escopo no backend;
- versões e revogação funcionarem;
- testes negativos de tenant, filial, PDV e permissões passarem;
- rotas protegidas estiverem inventariadas e cobertas;
- CI estiver concluída;
- nenhum dado de produção tiver sido alterado.
