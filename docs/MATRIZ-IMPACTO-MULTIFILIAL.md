# Matriz de impacto: expansão para empresas, filiais e PDVs

- Status: análise técnica preliminar
- Base examinada: branch `develop`, modelos SQLAlchemy, rotas FastAPI, schemas e router financeiro
- Relação com: ADR-0001
- Escopo: documentação; não altera código, banco ou infraestrutura

## 1. Estado observado no código atual

| Área | Estruturas atuais | Comportamento observado | Impacto da expansão |
|---|---|---|---|
| Identidade | `User`, `company_id` textual | Usuário pertence à empresa; papéis admin/owner/operator | Adicionar escopo de filial e autorização por PDV sem quebrar login e tokens |
| Produtos | `Product`, `VehicleApplication` | Cadastro e aplicação veicular no nível empresa | Permanecem compartilhados entre filiais |
| Estoque | `InventoryMovement` | Ledger IN/OUT por empresa e produto; saldo calculado globalmente | Acrescentar origem operacional e tipo de evento; preservar saldo global |
| Compras | `Purchase`, `PurchaseItem`, `PurchaseAudit` | Compra pertence à empresa; recebimento integral muda status e gera entradas no ledger | Associar filial de recebimento; decidir recebimento parcial antes de desenhar o modelo |
| Fornecedores | `Supplier` | Cadastro no nível empresa | Compartilhado entre filiais |
| Caixa | `CashRegister`, `CashMovement` | Um caixa aberto por empresa; movimentos ligados ao caixa | Associar PDV e filial; unicidade passa a ser por PDV |
| Vendas | `Sale`, `SaleItem`, `SalePayment` | Venda ligada ao caixa; itens e pagamentos ligados à venda | Validar empresa, filial, PDV e caixa como uma única cadeia |
| Financeiro | `AccountsPayable` | Título vinculado à empresa e fornecedor; sem filial ou rateio | Definir despesa corporativa, filial ou rateio |
| Auditoria | `PurchaseAudit` | Histórico de alteração/cancelamento de compras | Preservar escopo empresarial e acrescentar contexto operacional quando aplicável |

## 2. Rotas que exigem revisão

### Autenticação e usuários
- `POST /api/auth/login`
- `GET /api/users/discount-limits`
- `PATCH /api/users/{user_id}/discount-limit`

Revisar escopo do usuário, permissões por filial, vínculo com PDVs e autorização de administradores. O login atual recebe `company_id`, usuário e senha; a empresa continua sendo o limite de isolamento.

### Produtos e estoque
- `POST /api/products`
- `GET /api/products`
- `GET /api/products/{product_id}`
- `POST /api/products/{product_id}/applications`
- `GET /api/products/{product_id}/applications`
- `POST /api/products/{product_id}/inventory/movements`
- `GET /api/products/{product_id}/stock`
- `GET /api/products/{product_id}/inventory/movements`

Produtos e aplicações permanecem no nível da empresa. Movimentos devem receber contexto de filial e origem operacional, sem transformar o saldo em estoque separado por filial. Testar concorrência e saldo consolidado.

### Fornecedores e compras
- `POST /api/suppliers`
- `GET /api/suppliers`
- `POST /api/purchases`
- `GET /api/purchases`
- `GET /api/purchases/{purchase_id}`
- `POST /api/purchases/{purchase_id}/receive`
- `PUT /api/purchases/{purchase_id}`
- `DELETE /api/purchases/{purchase_id}`
- `GET /api/purchases/{purchase_id}/audit`

O recebimento atual é integral: percorre todos os itens e gera movimentos IN. Não existe entidade de recebimento parcial. Regra aprovada: implementar recebimentos parciais múltiplos, inclusive em filiais diferentes, com saldo pendente por item e bloqueio de recebimento acima da quantidade comprada sem autorização.

### Caixa e vendas
- `POST /api/cash-registers`
- `GET /api/cash-registers/current`
- `POST /api/cash-registers/{register_id}/movements`
- `POST /api/cash-registers/{register_id}/close`
- `POST /api/sales`
- `GET /api/sales`
- `GET /api/reports/sales`

A abertura e a consulta de caixa atuais procuram qualquer caixa aberto na empresa. A venda também seleciona qualquer caixa aberto na empresa. Essas rotas precisam passar a operar sobre o PDV autenticado/selecionado e validar a filial do caixa. Relatórios devem permitir filtros de filial e PDV respeitando permissões.

### Contas a pagar
- `POST /api/finance/payables`
- `GET /api/finance/payables`
- `POST /api/finance/payables/{payable_id}/pay`
- `POST /api/finance/payables/{payable_id}/cancel`

O modelo atual não contém `branch_id` nem rateio. Regra aprovada: título pertence à empresa, padrão corporativo, com opção de atribuição integral a uma filial ou rateio por valor/percentual entre filiais.

## 3. Invariantes que a implementação deve preservar

1. Nenhuma consulta ou mutação cruza `company_id`.
2. Filial pertence à empresa autenticada.
3. PDV pertence à filial validada.
4. Caixa pertence ao PDV e à mesma empresa.
5. Venda usa o caixa do PDV autorizado.
6. Itens, pagamentos, movimentos e auditoria pertencem ao mesmo registro-pai e empresa.
7. Estoque oficial é calculado por empresa + produto.
8. Transferência entre filiais não altera o saldo líquido consolidado.
9. Um PDV não tem dois caixas abertos simultaneamente.
10. PDVs distintos da mesma empresa podem operar caixas simultâneos.
11. Dados históricos sem filial comprovada não recebem atribuição fictícia.
12. Operações digitadas após contingência manual preservam horário da ocorrência e horário de registro.

## 4. Regras de negócio aprovadas

- Compras aceitam recebimentos parciais e em filiais diferentes, cada recebimento com responsável, horário, itens e quantidades.
- Contas a pagar pertencem à empresa, com padrão corporativo e opção de filial ou rateio.
- Proprietário/administrador autorizado pode fechar caixa de outro operador, com justificativa e identificação de todos os responsáveis.
- Diferenças de caixa exigem justificativa; correções após fechamento geram lançamentos compensatórios auditáveis.
- Contingência usa formulário físico pré-numerado por filial, com número único, data/hora, funcionário, PDV, itens, valores, descontos, pagamentos e comprovantes.
- Dados históricos sem filial comprovada recebem classificação técnica `LEGACY_UNASSIGNED`, sem vínculo fictício com filial física.

## 5. Sequência técnica recomendada, ainda sem execução

1. Detalhar as decisões aprovadas no ADR-0001 em especificação de dados, estados e permissões.
2. Mapear todos os modelos, rotas, schemas, relatórios e testes afetados.
3. Definir chaves estrangeiras e restrições compostas para isolamento.
4. Definir a política de dados históricos e filial legada.
5. Projetar migrações Alembic aditivas e compatíveis.
6. Implementar cadastros de empresa/filial/PDV e autorização.
7. Migrar caixa e venda para contexto de PDV.
8. Migrar compras, recebimentos e financeiro.
9. Migrar estoque e transferências com testes de invariantes.
10. Atualizar relatórios, auditoria, frontend e testes E2E.
11. Homologar em ambiente de teste com dados sintéticos e cenários multiempresa/multifilial.
12. Produção exige autorização específica, plano de backup, restauração e reversão.

## 6. Testes obrigatórios a planejar

- Empresa A não consulta nem altera dados da empresa B.
- Usuário de filial A não consulta nem altera dados da filial B sem permissão.
- PDV de filial A não abre caixa em filial B.
- Venda não aceita caixa de outro PDV.
- Dois PDVs da mesma empresa abrem caixas simultaneamente.
- Duas tentativas concorrentes no mesmo PDV resultam em um único caixa aberto.
- Fechamento de um caixa não afeta vendas e movimentos de outro.
- Recebimento de compra atualiza estoque uma única vez.
- Transferência entre filiais mantém o saldo consolidado.
- Lançamento posterior de contingência não duplica venda, estoque ou pagamento.
- Relatórios agregados e filtrados respeitam o escopo de acesso.
- Migração preserva contagens, valores, vínculos e histórico.

## 7. Limites desta análise

Esta matriz descreve o código observado em `develop`. Não declara que o modelo proposto já existe. Não executa alterações, migrações, testes, implantação ou contratação. Os PRs existentes permanecem sujeitos a revisão e autorização de merge.
