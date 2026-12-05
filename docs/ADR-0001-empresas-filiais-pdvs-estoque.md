# ADR-0001: Modelo operacional de empresas, filiais, PDVs e estoque

- Status: Proposto
- Data: 2026-12-05
- Escopo: decisão arquitetural, sem alteração de banco ou código funcional

## Contexto

O SERMAX AUTOGESTAO será um SaaS multiempresa. Cada empresa poderá operar uma ou mais filiais e vários pontos de venda. O estoque deve permanecer consolidado por empresa, conforme decisão de produto já aprovada.

O modelo atual usa `company_id` textual em entidades comerciais. O caixa possui uma restrição que permite somente um caixa aberto por empresa. Compras e movimentos de estoque não identificam a filial de origem. Vendas e caixas são associados por `register_id`, mas ainda não possuem uma entidade explícita de filial ou terminal.

## Decisões propostas

### 1. Empresa

- Representa o limite de isolamento SaaS e a titularidade dos dados.
- Todos os registros comerciais continuam vinculados a uma empresa.
- O identificador atual `company_id` será preservado durante a evolução.
- Uma empresa poderá ter várias filiais.

### 2. Filial

- Entidade subordinada a uma empresa.
- Cada filial terá identificador próprio, código operacional, nome, endereço e estado ativo/inativo.
- Filial não terá saldo de estoque independente nesta fase.
- Operações que exigem localização operacional registrarão a filial responsável.
- O backend validará que a filial pertence à empresa autenticada.

### 3. PDV

- Entidade subordinada a uma filial.
- Identifica o terminal físico ou lógico que iniciou uma venda.
- Cada venda deverá registrar empresa, filial, PDV, caixa e operador.
- O PDV não manterá cadastro local, estoque local ou banco comercial próprio.
- Em perda de conexão, aplica-se o procedimento manual aprovado, com lançamento posterior e trilha de auditoria.

### 4. Caixa

- Cada caixa aberto pertence a um PDV e, por consequência, a uma filial e empresa.
- A restrição atual de um caixa aberto por empresa deverá ser substituída por uma regra que impeça dois caixas abertos simultaneamente no mesmo PDV.
- Um funcionário poderá operar conforme permissões e regras de escala, sem transformar o caixa em propriedade permanente do usuário.
- Sangrias, suprimentos, abertura, fechamento e vendas devem manter referência ao caixa e à filial.
- Fechamento e conferência permanecem individuais por caixa. Relatórios consolidados poderão agregar caixas por filial e empresa.

### 5. Estoque

- O saldo permanece único por empresa e produto.
- Não será criado saldo separado por filial nesta fase.
- Entradas, saídas, ajustes e recebimentos de compras registrarão filial de origem/responsabilidade quando conhecida.
- Transferências entre filiais não alteram o saldo consolidado da empresa, mas devem gerar eventos auditáveis de saída da origem e entrada no destino, com vínculo entre os dois registros.
- Consultas poderão filtrar movimentações por filial, sem alterar o cálculo do saldo consolidado.

### 6. Compras e recebimentos

- Compra pertence à empresa.
- Pedido e recebimento devem registrar filial responsável pelo recebimento.
- Recebimentos adicionam quantidade ao estoque consolidado da empresa.
- A filial é informação de rastreabilidade operacional, não um depósito de estoque separado nesta fase.

### 7. Usuários e permissões

- Usuário pertence a uma empresa.
- O acesso poderá abranger todas as filiais ou uma lista explícita de filiais autorizadas.
- A autorização deve validar empresa e filial no servidor em toda operação sensível.
- Papel administrativo da empresa não deve conceder acesso a outra empresa.
- Operadores de PDV devem estar vinculados às filiais e terminais permitidos.
- Não confiar em `company_id`, `branch_id` ou `pos_id` enviados pelo cliente sem validação de pertencimento e permissão.

## Modelo lógico proposto

```text
Empresa
  ├── Usuários e permissões por filial
  ├── Produtos e estoque consolidado
  ├── Fornecedores e compras
  └── Filiais
       ├── PDVs
       │    └── Caixas
       │         ├── Vendas
       │         └── Movimentos de caixa
       ├── Recebimentos e movimentos identificados por origem
       └── Relatórios operacionais
```

## Compatibilidade e migração

- Não converter nem substituir `company_id` textual nesta etapa.
- Não renumerar IDs existentes.
- Novas relações devem ser introduzidas por migrações Alembic versionadas.
- Registros históricos existentes exigirão estratégia explícita de associação a uma filial legada, sem atribuição silenciosa.
- Antes de tornar `branch_id` obrigatório, criar filial padrão por empresa e validar a associação de cada registro.
- Migração deve incluir backup, verificação de contagens, integridade referencial, teste de restauração e plano de reversão.
- Nenhuma migração será aplicada a produção sem autorização e janela de implantação aprovada.

## Entidades e campos candidatos para a próxima etapa

- `companies`: cadastro formal de empresas, com estratégia compatível com os valores atuais de `company_id`.
- `branches`: `id`, `company_id`, `code`, `name`, dados cadastrais e `active`.
- `point_of_sales`: `id`, `company_id`, `branch_id`, `code`, `name`, `active`.
- `user_branch_access`: associação entre usuário e filiais autorizadas, com escopo administrativo explícito.
- `cash_registers`: adicionar referência a PDV e filial; rever índice único para caixa aberto por PDV.
- Operações comerciais: adicionar filial e PDV quando aplicável, mantendo `company_id` para isolamento.
- `inventory_movements` e recebimentos: adicionar filial de origem/responsabilidade, sem particionar o saldo.

Os nomes e tipos finais serão definidos após revisão de todos os endpoints, índices e migrações existentes.

## Consequências

### Benefícios

- Isolamento multiempresa preservado.
- Estoque único conforme requisito do negócio.
- Fechamento de caixa por terminal.
- Rastreabilidade de vendas, compras e movimentações por filial.
- Permissões explícitas por unidade operacional.

### Riscos e controles

- Associação errada de registros históricos: executar migração em etapas e validar amostras.
- Acesso cruzado entre filiais: testes negativos de autorização em todos os endpoints.
- Concorrência de abertura de caixa: índice único parcial por PDV e testes concorrentes.
- Transferências inconsistentes: transação única e identificador comum de transferência.
- Divergência de saldo: manter ledger como fonte de verdade e testar invariantes.

## Fora do escopo desta decisão

- Estoque físico independente por filial.
- Transferência logística com reserva ou trânsito de mercadorias.
- Integração fiscal, NFC-e, NF-e e regras tributárias ainda não homologadas.
- Contratação de nuvem, banco gerenciado ou serviços pagos.
- Publicação em produção.
- Alterações em banco ou dados existentes.

## Critérios para autorizar implementação

1. Aprovar formalmente este modelo operacional.
2. Revisar todos os endpoints e tabelas que precisam de escopo de filial/PDV.
3. Definir política de filial padrão para dados históricos.
4. Preparar migrações reversíveis e testes de isolamento.
5. Validar abertura simultânea de caixas em PDVs diferentes e bloqueio no mesmo PDV.
6. Obter autorização específica antes de qualquer alteração em produção.
