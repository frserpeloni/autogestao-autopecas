# Especificação técnica de dados: empresas, filiais, PDVs e operações

- Documento: SPEC-DADOS-MULTIFILIAL-001
- Projeto: SERMAX AUTOGESTAO
- Data: 2026-12-05
- Base analisada: `develop`, commit `78bb58b7eaa7989cd1f5859edf5f43a5e59cf315`
- Referências: ADR-0001 e `docs/MATRIZ-IMPACTO-MULTIFILIAL.md`
- Estado: proposta técnica para revisão antes da implementação.
- Escopo desta entrega: documentação. Nenhum modelo, banco, dado, migração executada ou ambiente de produção foi alterado.

## 1. Objetivo e limites

Definir o desenho de dados para suportar o modelo multiempresa e multifilial aprovado: empresas, filiais, PDVs, caixas simultâneos por PDV, estoque consolidado, recebimentos parciais, rateio financeiro, contingência manual e histórico sem filial comprovada.

Requisitos preservados:
- SaaS em nuvem, sem servidor local como requisito operacional.
- Isolamento por `company_id`.
- Estoque único por empresa e produto.
- PDVs sem base local de cadastros ou estoque.
- Compras com vários recebimentos parciais, inclusive em filiais diferentes.
- Contas a pagar corporativas, por filial ou rateadas.
- Caixa individual por PDV, com fechamento por terceiro autorizado e justificativa.
- Formulário físico pré-numerado para contingência.
- Histórico sem origem comprovada classificado como `LEGACY_UNASSIGNED`.
- Produção, contratação de serviços, publicação e merge continuam sujeitos às autorizações específicas já estabelecidas.

## 2. Estado técnico observado em develop

### 2.1 Persistência e migrações
- ORM: SQLAlchemy em `backend/app/models.py`.
- Alembic: `alembic.ini`, diretório `database/migrations`.
- Revisões existentes: `0001_initial_schema` até `0006_accounts_payable`.
- `database/migrations/env.py` importa `Base.metadata` e os modelos.
- URL de banco configurável por `AUTOGESTAO_DATABASE_URL`.
- SQLite é o padrão de desenvolvimento. A arquitetura SaaS deve ser homologada em PostgreSQL.
- O startup da API ainda contém criação condicional de schema. Alembic deve ser a fonte oficial do schema e a criação automática deve permanecer bloqueada em produção.

### 2.2 Modelos existentes
- `User`: `company_id` textual, username, hash, papel, limite de desconto e estado.
- `Product` e `VehicleApplication`: catálogo no nível da empresa.
- `InventoryMovement`: ledger IN/OUT por empresa e produto.
- `Supplier`, `Purchase`, `PurchaseItem`, `PurchaseAudit`: compra com recebimento integral atual, sem entidade de recebimento.
- `CashRegister`: índice único parcial atual para um caixa OPEN por empresa.
- `CashMovement`, `Sale`, `SaleItem`, `SalePayment`: caixa, venda, itens e pagamentos.
- `AccountsPayable`: título da empresa, sem filial ou rateio.

### 2.3 Lacunas
1. Não existem tabelas de filial e PDV.
2. A unicidade de caixa aberto é por empresa, não por PDV.
3. Venda não registra filial e PDV.
4. Compras não possuem recebimentos independentes.
5. Contas a pagar não possuem alocação por filial.
6. Movimentos de estoque não registram filial operacional.
7. Muitos vínculos usam IDs simples, sem FK composta para impedir referências entre empresas.
8. Usuários ainda não possuem escopo explícito de filial/PDV.

## 3. Modelo lógico proposto

```text
companies
  ├── users
  │    └── user_branch_access
  ├── products
  │    └── inventory_movements
  ├── suppliers
  │    └── purchases
  │         ├── purchase_items
  │         └── purchase_receipts
  │              └── purchase_receipt_items
  ├── branches
  │    ├── point_of_sales
  │    │    └── cash_registers
  │    │         ├── cash_movements
  │    │         └── sales
  │    │              ├── sale_items
  │    │              └── sale_payments
  │    ├── branch_transfers
  │    └── manual_sales
  └── accounts_payable
       └── accounts_payable_allocations
```

Produtos, fornecedores e saldo de estoque permanecem compartilhados no nível da empresa. Filial e PDV representam contexto operacional, não depósitos independentes.

## 4. Entidades e campos propostos

Os tipos são lógicos. A implementação deve manter precisão decimal e compatibilidade entre PostgreSQL e SQLite de testes.

### 4.1 companies
Formalizar o tenant sem substituir o identificador atual:
- `id VARCHAR(64)`: PK, exatamente o valor atual de `company_id`.
- `legal_name`, `trade_name`, `document`: opcionais inicialmente.
- `active`, `created_at`, `updated_at`.

Backfill: inserir os valores distintos de `company_id` encontrados nas tabelas atuais. Comparar os conjuntos por tabela e registrar divergências antes do backfill. Não normalizar, renumerar ou substituir IDs. Não presumir que documentos fiscais estejam disponíveis.

### 4.2 branches
- `id` PK.
- `company_id VARCHAR(64)` obrigatório.
- `code`, `name` obrigatórios.
- `document`, `address`, `phone` opcionais.
- `active`, `created_at`, `updated_at`.
- UNIQUE (`company_id`, `id`) e UNIQUE (`company_id`, `code`).
- FK `company_id` -> `companies.id`.
- Filial inativa não recebe novas operações, mas mantém histórico.

### 4.3 point_of_sales
- `id` PK, `company_id`, `branch_id`, `code`, `name`, `active`, timestamps.
- UNIQUE (`company_id`, `id`).
- UNIQUE (`company_id`, `branch_id`, `code`).
- FK composta (`company_id`, `branch_id`) -> `branches(company_id,id)`.
- PDV pertence a uma única filial e empresa.

### 4.4 user_branch_access
- `id`, `company_id`, `user_id`, `branch_id`, `granted_by`, `created_at`.
- UNIQUE (`company_id`, `user_id`, `branch_id`).
- FKs compostas garantem que usuário e filial pertençam à mesma empresa.
- Acesso a todas as filiais será explícito. A escolha entre flag `all_branches` ou tabela de escopos deve ser fechada na especificação de autenticação.
- Não conceder permissões novas automaticamente aos papéis atuais.

### 4.5 Contexto operacional e histórico
Adicionar, conforme aplicabilidade:
- `branch_id`, nullable durante migração e para histórico sem evidência.
- `pos_id`, nullable em registros sem operação de PDV.
- `operational_context_status`, incluindo `LEGACY_UNASSIGNED`.

Aplicação:
- `inventory_movements`: filial de origem/responsabilidade, sem alterar o saldo consolidado.
- `purchases`: filial solicitante opcional, separada da filial receptora.
- `cash_registers`: filial e PDV obrigatórios para novos caixas.
- `sales`: filial e PDV obrigatórios para novas vendas.
- `cash_movements`: contexto herdado do caixa.
- `purchase_audit`: preservar ator, empresa, compra e horário.

Registros antigos sem evidência ficam com `branch_id = NULL` e estado `LEGACY_UNASSIGNED`. Não criar filial física fictícia. Novas operações exigem contexto válido na API e, após transição, no banco.

### 4.6 cash_registers
Adicionar:
- `branch_id`, `pos_id`.
- IDs internos de usuário para abertura e fechamento, mantendo campos textuais enquanto houver necessidade de compatibilidade.
- Justificativa de fechamento por terceiro ou divergência.
- Valores esperados e contados, diferenças e observações.

Restrições:
- UNIQUE (`company_id`, `id`).
- FKs compostas para filial e PDV.
- Índice único parcial para `pos_id` quando `status = 'OPEN'`, substituindo o índice atual por empresa.
- PDVs distintos da mesma empresa podem operar caixas simultâneos.
- Um PDV não admite dois caixas OPEN.

A troca do índice exige detectar duplicidades, preparar o novo índice e validar a transição antes de remover o índice antigo.

### 4.7 sales, sale_items, sale_payments e cash_movements
- Adicionar `branch_id` e `pos_id` em `sales`, mantendo `register_id`.
- A venda herda filial e PDV do caixa validado no servidor.
- `cash_movements` usa o caixa como fonte de verdade. Se contexto for duplicado, constraints devem impedir divergência.
- Itens e pagamentos mantêm `company_id` e ganham FK composta para venda e empresa.
- Preservar snapshots do item, valores e idempotência atual por (`company_id`, `idempotency_key`).

### 4.8 Compras e recebimentos
Manter `purchases` como pedido e `purchase_items` como quantidades compradas.

Criar `purchase_receipts`:
- `id`, `company_id`, `purchase_id`, `branch_id`.
- `received_by_user_id`, `received_at`, `created_at`, `notes`.
- `status`: DRAFT, CONFIRMED, CANCELLED.

Criar `purchase_receipt_items`:
- `id`, `company_id`, `receipt_id`, `purchase_item_id`, `product_id`.
- `quantity_received Numeric(14,3)`, `unit_cost Numeric(14,4)`.

Regras:
- Recebimento e filial pertencem à mesma empresa da compra.
- Soma confirmada por item não supera a quantidade comprada.
- Validar soma sob transação/bloqueio para evitar concorrência. Constraint simples não controla soma entre linhas.
- Confirmar recebimento e lançar movimentos IN na mesma transação.
- Cada item confirmado gera movimento de estoque identificável e idempotente.
- Estorno não apaga movimentos originais, gera evento compensatório auditável.
- Status da compra: OPEN, PARTIALLY_RECEIVED, RECEIVED ou CANCELLED.
- Filial solicitante não é automaticamente a filial receptora.

Compras antigas recebidas só serão convertidas em recebimentos históricos quando itens e quantidades puderem ser comprovados. Sem evidência, preservar o estado antigo e classificar como legado, sem inventar quantidades.

### 4.9 Contas a pagar e rateio
Criar `accounts_payable_allocations`:
- `id`, `company_id`, `payable_id`, `branch_id` nullable para modo corporativo.
- `allocation_method`: CORPORATE, BRANCH, AMOUNT ou PERCENTAGE.
- `amount Numeric(14,2)`, `percentage Numeric(7,4)`.
- `created_by`, `created_at`.
- Histórico de alterações sem sobrescrever o valor original.

Regras:
- CORPORATE: título corporativo, sem filial.
- BRANCH: valor integral atribuído a uma filial.
- AMOUNT: soma dos valores igual ao título.
- PERCENTAGE: soma dos percentuais igual a 100%, com regra explícita de arredondamento em centavos.
- Filial precisa pertencer à empresa do título.
- Cabeçalho guarda o modo de alocação. Detalhes ficam na tabela filha.
- Título pago exige fluxo restrito e auditado para alteração de rateio.

Títulos antigos recebem modo CORPORATE, sem atribuição fictícia.

### 4.10 Transferências entre filiais
Criar `branch_transfers` e `branch_transfer_items`:
- Cabeçalho: empresa, filial origem, filial destino, estado, responsável, datas e identificador único.
- Itens: produto, quantidade e observações.
- Estados: DRAFT, CONFIRMED, CANCELLED.

Confirmação gera eventos pareados de saída/entrada com o mesmo identificador. O saldo líquido consolidado não muda. O tratamento desses eventos no ledger atual precisa ser definido e testado antes de ativar a função. Não introduzir estoque em trânsito, reserva ou saldo por filial nesta fase.

### 4.11 Contingência manual
Criar `manual_sales` e `manual_sale_items`, ou estrutura equivalente.

Cabeçalho:
- empresa, filial, PDV de referência quando identificável;
- `form_number`, `occurred_at`, `recorded_at`;
- funcionário que anotou e usuário que digitou;
- subtotal, desconto, total;
- forma de pagamento e referência do comprovante da maquininha;
- estado de reconciliação e auditoria.

Itens:
- produto, SKU/descrição em snapshot, quantidade, preço, desconto e total.

Restrições:
- UNIQUE (`company_id`, `form_number`).
- Sequência física controlada por filial, chave de duplicidade única dentro da empresa.
- Não simular venda online com timestamp retroativo.
- Reconciliação de caixa, estoque e pagamentos referencia o formulário.
- Correções preservam o original e geram auditoria.

## 5. Integridade referencial e isolamento

Padrão recomendado:
1. UNIQUE (`company_id`, `id`) nas tabelas referenciadas.
2. FKs compostas (`company_id`, `foreign_id`) para (`company_id`, `id`).
3. Filtro de empresa derivado do usuário autenticado em toda consulta.
4. Validação de filial e PDV no servidor.
5. Nunca confiar em IDs enviados pelo cliente para definir autorização.

Aplicar em usuário/filial, filial/PDV, PDV/caixa, caixa/venda, venda/itens/pagamentos, compra/itens/recebimentos, título/rateios e transferência/filiais. Evitar cascatas destrutivas em registros financeiros, vendas, caixa, recebimentos e auditoria. Preferir cancelamento e estorno.

## 6. Estados e transições

| Entidade | Estados propostos | Regra |
|---|---|---|
| Filial/PDV | ACTIVE, INACTIVE | Inativação bloqueia novas operações e preserva histórico |
| Caixa | OPEN, CLOSED | Um OPEN por PDV; CLOSED imutável |
| Compra | OPEN, PARTIALLY_RECEIVED, RECEIVED, CANCELLED | Derivado dos recebimentos |
| Recebimento | DRAFT, CONFIRMED, CANCELLED | Só CONFIRMED afeta estoque |
| Conta a pagar | OPEN, PAID, CANCELLED | Rateio preservado e auditado |
| Contingência | PENDING_RECONCILIATION, RECONCILED, CANCELLED | Documento original preservado |
| Transferência | DRAFT, CONFIRMED, CANCELLED | Eventos pareados |

As transições ficam no backend, com controle de concorrência e auditoria. O frontend não define estados livremente.

## 7. Plano de migrações Alembic

Sequência proposta. Nenhuma revisão nova foi criada ou executada nesta entrega.

### Fase 0, inventário
- Consultar `alembic current`, `alembic heads` e histórico em cada ambiente.
- Confirmar revisão `0006_accounts_payable`.
- Comparar schema real com migrações. A revisão `0001` tolera tabela products preexistente, então podem existir diferenças históricas.
- Inventariar tabelas, contagens, IDs, duplicidades e órfãos.
- Confirmar PostgreSQL como alvo cloud.
- Testar backup e restauração antes de qualquer migração com dados.

### Fase 1, tenant e cadastros
- Criar `companies` e preencher a partir dos `company_id` existentes.
- Criar `branches`, `point_of_sales` e `user_branch_access`.
- Adicionar índices e FKs compostas nas novas tabelas.
- Não exigir filial em registros históricos nesta fase.

### Fase 2, contexto legado
- Adicionar `branch_id` e `pos_id` nullable às tabelas aplicáveis.
- Adicionar marcador `operational_context_status`.
- Classificar registros antigos sem evidência como `LEGACY_UNASSIGNED`.
- Gerar contagens por tabela e empresa.
- Não preencher filial fictícia.

### Fase 3, caixa e PDV
- Criar FKs e índice único parcial por PDV.
- Detectar caixas OPEN duplicados antes da ativação.
- Associar caixas históricos somente com evidência.
- Trocar o índice por empresa pelo índice por PDV após validação.
- Adaptar abertura, consulta, fechamento, movimentos e vendas ao contexto autorizado.

### Fase 4, recebimentos
- Criar tabelas de recebimentos.
- Preservar quantidade comprada em `purchase_items`.
- Calcular saldo pendente por item.
- Preservar campos antigos durante transição.
- Converter histórico somente quando houver evidência item a item.

### Fase 5, financeiro
- Criar modo de alocação e tabela de rateios.
- Títulos antigos recebem modo CORPORATE.
- Validar soma em transação e preservar histórico.

### Fase 6, transferências e contingência
- Criar tabelas e eventos.
- Validar idempotência e prevenção de duplicidade.
- Não ativar transferência antes de validar o cálculo do ledger.

### Fase 7, constraints finais
- Exigir filial/PDV nas novas operações.
- Aplicar FKs compostas onde os dados estejam comprovados.
- Manter `LEGACY_UNASSIGNED` nos históricos sem evidência.
- Remover compatibilidade antiga somente após testes e plano de reversão.

### Reversão
- Cada revisão terá downgrade testado em banco descartável.
- Backfills preservam dados originais.
- Em produção, priorizar correção forward e restauração controlada, não downgrade destrutivo.
- Produção não está autorizada nesta etapa.

## 8. APIs e permissões

### Contexto
- Autenticação identifica usuário e empresa.
- Filial/PDV ativo é selecionado dentro do escopo autorizado.
- IDs enviados pelo frontend são referências, nunca prova de autorização.
- Troca de filial/PDV exige validação do servidor.

### Operações propostas
| Área | Operações | Controle |
|---|---|---|
| Filiais/PDVs | listar, cadastrar, editar, ativar/inativar | proprietário/admin |
| Acessos | conceder/remover escopo | proprietário/admin, auditado |
| Caixa | abrir, consultar por PDV, movimentar, fechar | operador autorizado; terceiro exige permissão e justificativa |
| Vendas | registrar e consultar | PDV autorizado; contexto derivado no servidor |
| Compras | criar/editar pedido | permissão de compras |
| Recebimentos | registrar, confirmar, estornar | permissão específica; excedente bloqueado |
| Financeiro | criar título, ratear, pagar, cancelar | função financeira, alterações auditadas |
| Contingência | registrar, lançar, reconciliar | permissão específica |
| Transferência | solicitar, confirmar, cancelar | permissões de origem/destino |
| Relatórios | empresa, filial, PDV | escopo autorizado |

Permissões granulares candidatas:
- `branch.manage`
- `pos.manage`
- `branch.access.manage`
- `cash.close.others`
- `cash.adjust`
- `purchase.receive`
- `purchase.receive.override`
- `payable.allocate`
- `manual_sale.reconcile`
- `branch_transfer.create`
- `branch_transfer.confirm`

A matriz de associação entre papéis e permissões deve ser fechada antes das rotas. Não presumir que `admin`, `owner` e `operator` atuais já tenham todos esses direitos.

## 9. Testes de aceitação obrigatórios

### Isolamento
- Empresa A não consulta nem altera empresa B.
- Usuário de filial A não acessa filial B sem permissão.
- IDs de outra empresa não vazam dados.
- FKs compostas rejeitam vínculos cruzados.

### PDV e caixa
- Dois PDVs da mesma empresa abrem caixas simultaneamente.
- Duas aberturas concorrentes no mesmo PDV resultam em um único caixa.
- Venda usa caixa do PDV autorizado.
- Fechamento por terceiro exige permissão, justificativa e identificação de todos os responsáveis.
- Caixa fechado não permite edição dos movimentos originais.

### Compras
- Recebimentos parciais em datas e filiais diferentes.
- Recebimento acumulado igual à compra encerra como RECEIVED.
- Excedente é bloqueado, inclusive sob concorrência.
- Repetição da requisição não duplica estoque.
- Estorno preserva histórico.

### Financeiro
- Rateio corporativo, integral, por valor e percentual.
- Soma inválida é bloqueada.
- Arredondamento preserva total do título.
- Filial de outra empresa é rejeitada.
- Rateio de título pago exige fluxo restrito.

### Estoque e contingência
- Saldo permanece empresa + produto.
- Transferência não altera saldo líquido.
- Formulário repetido na mesma empresa é bloqueado.
- Horário da ocorrência difere do horário da digitação.
- Reconciliação não duplica estoque, caixa ou pagamento.
- Correções preservam o registro original.

### Migração
- Contagens antes/depois conciliadas.
- Nenhum ID, valor, data, vínculo ou auditoria perdido.
- Histórico não comprovado permanece `LEGACY_UNASSIGNED`.
- Upgrade, downgrade e restauração testados em ambiente descartável.

## 10. Sequência de implementação
1. Fechar matriz de papéis e permissões.
2. Fechar estratégia de tenant e sessão de filial/PDV.
3. Implementar cadastros de filial e PDV com isolamento.
4. Implementar contexto operacional no backend.
5. Migrar caixa e venda para PDV.
6. Implementar recebimentos parciais.
7. Implementar rateio financeiro.
8. Implementar contingência e reconciliação.
9. Implementar transferências após validar o ledger.
10. Atualizar frontend, relatórios, auditoria e E2E.
11. Homologar em PostgreSQL com dados sintéticos.
12. Preparar plano cloud, backup, restauração, observabilidade e reversão, sujeito a autorização específica.

## 11. Decisões técnicas pendentes antes de codificar
1. Matriz final de papéis e permissões.
2. Seleção e persistência do PDV ativo na sessão.
3. Estratégia de FKs compostas para SQLite e PostgreSQL.
4. Fluxo de estorno de recebimento confirmado.
5. Tratamento das transferências no ledger atual.
6. Campos e cálculo da conferência de caixa.
7. Regra de arredondamento do rateio percentual.
8. Conversão de compras antigas recebidas sem evidência item a item.
9. Retenção dos formulários e comprovantes manuais.

Não inventar regras de negócio para resolver esses pontos. Registrar decisão antes da implementação quando afetar operação, segurança ou contabilidade.

## 12. Critério de conclusão
A especificação orientará implementação quando os pontos da seção 11 estiverem resolvidos, o desenho estiver conferido contra os bancos reais, a matriz de permissões estiver aprovada e os testes estiverem vinculados a casos automatizados.

Este documento descreve uma proposta técnica baseada no código observado em `develop`. Não cria tabelas, não altera modelos, não executa migrações, não modifica dados e não autoriza produção.
