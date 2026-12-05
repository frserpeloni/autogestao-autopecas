# Matriz de permissões e contexto de acesso

- Documento: SPEC-ACESSO-MULTIFILIAL-001
- Projeto: SERMAX AUTOGESTAO
- Data: 2026-12-05
- Base técnica observada: branch `develop`, commit `78bb58b7eaa7989cd1f5859edf5f43a5e59cf315`
- Referências: `docs/ADR-0001-empresas-filiais-pdvs-estoque.md` e `docs/SPEC-DADOS-MULTIFILIAL-001.md`
- Estado: proposta recomendada para aprovação antes da implementação.
- Escopo: documentação. Nenhum código, banco, usuário, permissão real ou ambiente foi alterado.

## 1. Diagnóstico do controle atual

O modelo `User` possui `company_id`, `username`, `role`, `discount_limit_pct` e `active`. Os papéis encontrados no código são `owner`, `admin` e `operator`.

O JWT atual registra usuário, empresa e papel. Não registra filial nem PDV. O token atual tem validade de uma hora.

As verificações explícitas de papel encontradas incluem:
- Consulta e alteração dos limites de desconto: `admin` ou `owner`.
- Confirmação e cancelamento de contas a pagar: `admin` ou `owner`.
- Autorização de desconto acima do limite: consulta usuários com papel `admin` ou `owner`.

Várias rotas de produtos, estoque, fornecedores, compras, recebimento, caixa, vendas e relatórios exigem usuário autenticado, mas não exibem uma verificação granular de permissão no código atual. Isso significa que o controle por função ainda está incompleto. Não significa que todas essas operações devam continuar liberadas ao operador.

Este documento propõe a matriz alvo. Não descreve permissões já implantadas.

## 2. Princípios obrigatórios

1. O tenant é a primeira fronteira: nenhuma permissão ultrapassa `company_id`.
2. Filial e PDV são escopos operacionais adicionais.
3. O usuário só acessa filiais explicitamente autorizadas, salvo proprietário com acesso integral à própria empresa.
4. PDV selecionado precisa pertencer à filial selecionada.
5. Caixa selecionado precisa pertencer ao PDV, filial e empresa da sessão.
6. IDs enviados pelo navegador não concedem acesso.
7. Permissão é verificada no backend em toda operação, não somente na interface.
8. Negar por padrão. Ausência de permissão significa acesso negado.
9. Ações sensíveis exigem trilha de auditoria com ator, alvo, empresa, filial/PDV, horário e justificativa quando aplicável.
10. Alterar papel, escopo ou permissão invalida sessões/contextos anteriores em prazo controlado.
11. Nenhuma permissão de proprietário é concedida por herança implícita ao administrador.
12. Permissões especiais são atribuídas nominalmente e auditadas.

## 3. Papéis base recomendados

Os papéis existentes permanecem reconhecidos. A proposta é definir seus limites sem alterar os usuários atuais até uma migração e revisão autorizadas.

### OWNER
Proprietário da empresa:
- Acesso a todas as filiais e PDVs da própria empresa.
- Gerencia filiais, PDVs, usuários, papéis e permissões.
- Configura limites de desconto.
- Acessa e administra vendas, estoque, compras, caixa e financeiro.
- Autoriza fechamento de caixa por terceiro e ajustes compensatórios.
- Autoriza rateios, transferências e reconciliações.
- Acessa relatórios consolidados.
- Não acessa dados de outra empresa SaaS.
- Ações de alto impacto, como transferência de titularidade ou encerramento da empresa, ficam fora desta matriz operacional e exigem fluxo próprio.

### ADMIN
Administrador operacional:
- Acesso às filiais e PDVs atribuídos ao usuário.
- Gerencia rotinas e cadastros operacionais dentro do escopo concedido.
- Gerencia usuários operacionais e seus acessos, sem conceder papel OWNER nem ampliar o próprio escopo.
- Consulta e altera limites de desconto quando autorizado pelo proprietário.
- Executa rotinas financeiras e de compras somente quando receber as permissões correspondentes.
- Fechamento de caixa de terceiro, ajustes compensatórios, rateio após pagamento e reconciliação manual exigem permissões específicas.
- Não transfere titularidade, não altera proprietário, não encerra tenant e não altera configuração de cobrança SaaS.

Admin não significa acesso automático a todas as filiais. O proprietário concede acesso global ou filiais específicas.

### OPERATOR
Operador de loja:
- Acesso às filiais e PDVs explicitamente atribuídos.
- Consulta produtos, preços e saldo consolidado de estoque.
- Registra vendas no PDV autorizado.
- Opera o caixa aberto no PDV da sessão, incluindo movimentos de suprimento e sangria conforme política.
- Concede desconto dentro do limite individual configurado.
- Consulta informações necessárias à operação e relatórios limitados ao escopo autorizado.
- Não administra usuários, filiais, PDVs ou permissões.
- Não altera cadastro/preço de produtos nem ajusta estoque sem permissão adicional.
- Não cria ou recebe compras sem permissão adicional.
- Não confirma/cancela títulos financeiros.
- Não fecha caixa de outro funcionário.
- Não executa ajustes compensatórios nem reconcilia formulários manuais sem permissão adicional.
- Não confirma transferências sem permissão adicional.

## 4. Matriz de permissões recomendada

Legenda:
- **Base**: incluída no papel quando o usuário possui o escopo correspondente.
- **Condicional**: exige concessão explícita adicional.
- **Negado**: não permitido pelo papel base.
- **Aprovação OWNER**: exige autorização do proprietário e registro da decisão.

| Permissão | OWNER | ADMIN | OPERATOR |
|---|---|---|---|
| Consultar produtos e preços | Base | Base | Base |
| Cadastrar/editar produtos | Base | Base | Negado |
| Alterar preço de venda | Base | Condicional | Negado |
| Consultar estoque consolidado | Base | Base | Base |
| Registrar ajuste manual de estoque | Base | Condicional | Negado |
| Consultar movimentos de estoque | Base | Base | Base |
| Cadastrar/editar fornecedores | Base | Base | Negado |
| Criar/editar pedidos de compra | Base | Condicional | Negado |
| Registrar recebimento de compra | Base | Condicional | Negado |
| Autorizar recebimento excedente | Aprovação OWNER | Negado por padrão | Negado |
| Abrir caixa do próprio PDV | Base | Base | Base |
| Registrar sangria/suprimento no próprio caixa | Base | Base | Base |
| Consultar caixa do próprio PDV | Base | Base | Base |
| Fechar o próprio caixa | Base | Base | Base |
| Fechar caixa de outro operador | Base | Condicional | Negado |
| Ajuste compensatório de caixa | Base | Condicional + justificativa | Negado |
| Registrar venda no PDV autorizado | Base | Base | Base |
| Aplicar desconto dentro do limite individual | Base | Base | Base |
| Alterar limite de desconto de usuário | Base | Condicional | Negado |
| Autorizar desconto acima do limite | Base | Condicional | Negado |
| Criar conta a pagar | Base | Condicional | Negado |
| Consultar contas a pagar | Base | Base ou Condicional | Negado |
| Confirmar pagamento de título | Base | Condicional | Negado |
| Cancelar título | Base | Condicional + justificativa | Negado |
| Definir/alterar rateio | Base | Condicional | Negado |
| Registrar formulário manual | Base | Condicional | Condicional |
| Lançar formulário manual no sistema | Base | Condicional | Negado |
| Reconciliar formulário manual | Base | Condicional + justificativa | Negado |
| Solicitar transferência entre filiais | Base | Condicional | Negado |
| Confirmar transferência | Base | Condicional | Negado |
| Consultar relatórios consolidados | Base | Condicional | Negado |
| Consultar relatórios da filial autorizada | Base | Base | Condicional |
| Cadastrar/inativar filiais e PDVs | Base | Condicional | Negado |
| Gerenciar usuários e acessos | Base | Condicional limitada | Negado |
| Conceder papel OWNER | Não delegável | Negado | Negado |
| Alterar proprietário da empresa | Fluxo próprio | Negado | Negado |
| Acessar outra empresa | Negado | Negado | Negado |

A coluna ADMIN é deliberadamente condicional em operações financeiras, estoque e compras. O proprietário libera essas funções conforme responsabilidade real do funcionário.

## 5. Permissões granulares

Chaves propostas, a validar contra a nomenclatura final do backend:

### Cadastros e acesso
- `branch.read`
- `branch.manage`
- `pos.read`
- `pos.manage`
- `user.read`
- `user.manage`
- `user.scope.manage`
- `role.assign`
- `discount.limit.manage`

### Produtos e estoque
- `product.read`
- `product.create`
- `product.update`
- `product.price.update`
- `inventory.read`
- `inventory.adjust`
- `inventory.movement.read`

### Compras
- `supplier.manage`
- `purchase.read`
- `purchase.create`
- `purchase.update`
- `purchase.receive`
- `purchase.receive.override`
- `purchase.receive.reverse`

### PDV e caixa
- `sale.create`
- `sale.read`
- `sale.discount.within_limit`
- `sale.discount.override`
- `cash.open`
- `cash.movement.create`
- `cash.read.own_pos`
- `cash.close.own`
- `cash.close.others`
- `cash.adjust`

### Financeiro
- `payable.read`
- `payable.create`
- `payable.pay`
- `payable.cancel`
- `payable.allocate`
- `payable.allocate.paid`

### Contingência e transferência
- `manual_sale.form.create`
- `manual_sale.enter`
- `manual_sale.reconcile`
- `branch_transfer.create`
- `branch_transfer.confirm`
- `branch_transfer.cancel`

### Relatórios
- `report.branch.read`
- `report.company.read`

## 6. Escopo de filial e PDV

### Recomendação
- OWNER: acesso automático a todas as filiais e PDVs da própria empresa.
- ADMIN: recebe uma lista de filiais atribuídas. Acesso a todas exige concessão explícita do OWNER.
- OPERATOR: recebe uma lista de filiais e PDVs atribuídos. Sem atribuição, sem operação.
- Acesso global não atravessa o tenant.
- Permissão funcional e escopo geográfico são verificações separadas. Ter `purchase.receive` não autoriza receber em filial sem acesso.

### Seleção de contexto
1. Usuário autentica com empresa, usuário e senha.
2. API retorna filiais e PDVs autorizados.
3. Usuário seleciona filial e PDV para a sessão.
4. Backend verifica usuário ativo, empresa, acesso à filial, PDV ativo e pertencimento do PDV à filial.
5. Backend emite contexto de acesso de curta duração, associado a usuário, empresa, filial e PDV.
6. Cada endpoint operacional valida o contexto, o estado atual do usuário e a autorização necessária.
7. Trocar filial ou PDV exige novo contexto emitido pelo servidor.
8. Caixa em uso deve pertencer ao PDV do contexto. A API não aceita caixa de outro PDV.

### Token e revogação
O JWT atual contém `sub`, `company` e `role`, com validade de uma hora. Não contém filial nem PDV.

Proposta:
- Manter autenticação inicial separada da seleção operacional.
- Criar endpoint de seleção de contexto, por exemplo `POST /api/auth/context`.
- Emitir token contextual de curta duração, recomendação inicial de 15 minutos, com `sub`, `company`, `branch_id`, `pos_id`, `role`, `permissions_version`, `jti`, `iat` e `exp`.
- Revalidar usuário ativo, filial/PDV ativos, vínculo de acesso e versão das permissões nas requisições sensíveis.
- Troca de contexto emite novo token.
- Alteração de papel, permissões ou escopo incrementa versão e invalida contexto anterior.
- Logout/revogação deve invalidar `jti` ou sessão no servidor, conforme estratégia final.
- Não aceitar `company_id`, `branch_id`, `pos_id` ou permissões do corpo da requisição como fonte de autorização.

A duração de 15 minutos é proposta técnica, não requisito comercial. Deve ser testada com a rotina real do caixa e com política de renovação segura.

## 7. Regras para ações sensíveis

### Desconto acima do limite
- Registrar preço original, desconto, valor final, produto/venda, operador, autorizador e data/hora.
- Autorizar somente usuário com `sale.discount.override`.
- Não aceitar credencial de autorizador sem verificar sua identidade e permissão no servidor.
- Registrar tentativa negada quando houver tentativa de ultrapassar o limite.

### Fechamento de caixa por terceiro
- Exigir `cash.close.others`.
- Exigir justificativa.
- Registrar operador de abertura, operador esperado para fechamento, usuário executor, data/hora, valor esperado, valor contado e diferença.
- Não permitir edição dos movimentos originais após fechamento.
- Ajuste posterior gera lançamento compensatório, com `cash.adjust` e justificativa.

### Recebimento excedente
- Bloqueado por padrão.
- Exige permissão separada `purchase.receive.override`, autorização definida pelo OWNER, justificativa e trilha.
- A regra de negócio de excedente ainda precisa de decisão explícita antes de implementação.

### Rateio financeiro
- Exigir `payable.allocate`.
- Alterar rateio de título pago exige `payable.allocate.paid`, justificativa e auditoria.
- A permissão não substitui validação de soma e pertencimento das filiais.

### Contingência
- Separar registrar formulário, digitar no sistema e reconciliar.
- Reconciliação exige `manual_sale.reconcile`.
- Preservar hora da venda e hora de digitação.
- Correções nunca apagam o lançamento original.

## 8. Auditoria mínima

Registrar eventos para:
- concessão/revogação de permissão;
- alteração de papel e escopo;
- seleção/troca de filial e PDV quando relevante;
- tentativas de acesso negadas em operações sensíveis;
- desconto acima do limite;
- fechamento por terceiro;
- ajustes de caixa;
- recebimento excedente e estorno;
- alteração de rateio;
- lançamento e reconciliação manual;
- criação, confirmação e cancelamento de transferência.

Campos mínimos: ID do evento, empresa, usuário ator, ação, entidade e ID, filial/PDV quando aplicável, data/hora UTC, resultado, justificativa e metadados não sensíveis. Nunca registrar senha, token ou segredo.

## 9. Testes de segurança e aceitação

1. Operador sem filial atribuída não inicia sessão operacional.
2. Operador atribuído à filial A não seleciona filial B.
3. PDV da filial B não é aceito com contexto da filial A.
4. Usuário da empresa A não acessa empresa B, mesmo conhecendo IDs.
5. Alteração de permissão invalida token contextual antigo.
6. Usuário inativo perde acesso.
7. PDV ou filial inativados não aceitam novas operações.
8. Operador não altera preço, limite de desconto, estoque ou contas a pagar sem concessão explícita.
9. Operador não fecha caixa de outro funcionário.
10. Admin não concede a si mesmo escopo maior nem papel OWNER.
11. Usuário com permissão de receber compras não recebe em filial fora do seu escopo.
12. Permissão de relatório de filial não libera relatório consolidado da empresa.
13. Endpoint rejeita permissões enviadas pelo cliente.
14. Tentativas negadas em ações sensíveis ficam auditadas.
15. Sessões simultâneas em PDVs diferentes funcionam sem misturar caixas.

## 10. Plano de implementação

1. Aprovar a matriz de papéis e a regra de escopo.
2. Definir o armazenamento das permissões: tabelas relacionais ou catálogo versionado com concessões por usuário.
3. Implementar serviço central de autorização, sem duplicar verificações ad hoc em cada rota.
4. Implementar seleção de contexto e token contextual.
5. Aplicar autorização nas rotas existentes antes de liberar novos endpoints.
6. Implementar filiais e PDVs.
7. Migrar caixa e vendas para contexto de PDV.
8. Criar testes negativos de isolamento e permissão.
9. Revisar frontend para ocultar ações sem permissão, mantendo o backend como autoridade.

## 11. Decisões aguardando aprovação do responsável do produto

A recomendação técnica é aprovar como padrão:
1. OWNER com acesso a todas as filiais da própria empresa.
2. ADMIN e OPERATOR com acesso somente às filiais atribuídas, salvo concessão global explícita do OWNER.
3. OPERATOR limitado à venda e operação do próprio caixa, com leitura de catálogo/estoque; outras funções dependem de concessão nominal.
4. ADMIN sem poderes de proprietário e sem concessão de OWNER.
5. Permissões granulares verificadas no backend, com negação por padrão.
6. Seleção de filial/PDV após login e emissão de token contextual de curta duração.
7. Alterações de papel, escopo e permissões revogam contextos anteriores.
8. Fechamento de caixa por terceiro, ajustes, recebimento excedente, rateio de título pago e reconciliação manual exigem permissões específicas e auditoria.

Até aprovação, esta matriz permanece proposta. Não aplicar a usuários atuais, não alterar papéis, não codificar autorização com base em suposições.

## 12. Critério de conclusão

Documento pronto para orientar implementação quando as decisões da seção 11 forem aprovadas, o modelo de concessões estiver definido e os testes negativos estiverem vinculados aos endpoints.

Nenhuma mudança funcional, banco, usuário, permissão real, migração ou produção foi executada nesta entrega documental.
