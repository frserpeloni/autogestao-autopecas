# ADR-0001: Modelo operacional de empresas, filiais, PDVs e estoque

- Status: Aprovado pelo responsável do produto em 2026-12-05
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


## Revisão técnica complementar

Esta seção complementa a proposta após comparação com os modelos e endpoints existentes em `develop`. Ela não autoriza implementação.

### 8. Integridade entre empresa, filial, PDV e registros

- Toda relação entre entidades operacionais deve impedir referências cruzadas entre empresas.
- A validação no endpoint é obrigatória, mas não substitui as garantias do banco.
- Na modelagem final, avaliar chaves estrangeiras compostas que incluam `company_id`, por exemplo: PDV + empresa, filial + empresa, caixa + PDV + empresa e venda + caixa + empresa.
- IDs enviados pelo cliente nunca definem o escopo de autorização. O servidor deriva a empresa do usuário autenticado e valida os demais vínculos.
- Registros filhos de uma venda ou compra devem pertencer à mesma empresa do registro-pai. A implementação deve cobrir também itens, pagamentos, auditoria e movimentos de estoque.
- A filial e o PDV da venda devem ser consistentes com o caixa utilizado. Não aceitar combinações independentes fornecidas pelo cliente.

### 9. Política de caixa por PDV

- Cada PDV admite no máximo uma sessão de caixa aberta por vez.
- PDVs diferentes da mesma empresa podem manter caixas abertos simultaneamente.
- O operador autenticado deve ter permissão para operar naquele PDV e filial.
- O fechamento registra operador responsável, conferência, valores esperados e valores informados, diferenças e justificativa.
- Caixa fechado não deve ser reaberto nem ter seus movimentos históricos editados. Correções devem gerar lançamentos compensatórios auditáveis.
- A permissão para fechar caixa de outro operador deve ser definida como regra de proprietário/supervisor.
- A restrição de unicidade deve ser por PDV, com proteção contra concorrência no banco, não somente por consulta prévia na API.

### 10. Estoque consolidado e transferências

- O saldo oficial continua calculado no nível empresa + produto.
- Uma transferência entre filiais não representa entrada ou saída líquida do estoque da empresa.
- Os dois eventos operacionais da transferência devem compartilhar um identificador único e registrar filial de origem, filial de destino, produto, quantidade, responsável e horários.
- A implementação deve impedir que a transferência duplique ou reduza o saldo consolidado. Os eventos de transferência precisam ser tratados como um par indivisível e testados contra o cálculo atual do ledger.
- Não implementar reserva, estoque em trânsito ou saldo por filial sem nova decisão de negócio.

### 11. Compras, recebimentos e financeiro

- O modelo atual de `Purchase` registra fornecedor, estado e datas de recebimento, mas não possui entidade própria de recebimento nem filial. A proposta futura precisa distinguir pedido de compra, recebimento físico e lançamento financeiro.
- Antes de implementar, decidir se uma compra aceita recebimentos parciais em datas diferentes e em filiais diferentes.
- Cada recebimento confirmado deve identificar a filial que recebeu, os itens e quantidades efetivamente recebidos, o responsável e a data/hora. O estoque só deve ser atualizado pela quantidade efetivamente recebida.
- Contas a pagar precisam de regra de atribuição: despesa da empresa, despesa de uma filial ou rateio entre filiais. O modelo atual não define essa dimensão.
- Não inferir que a filial que solicitou a compra é a mesma que recebeu os produtos ou que deve assumir a despesa.

### 12. Dados históricos e filial legada

- Não atribuir registros antigos à filial principal por conveniência técnica.
- Para registros cuja filial real não possa ser comprovada, manter a informação como não classificada/legada, com trilha da decisão de migração. Não apresentar essa classificação como filial física real.
- A filial operacional padrão para novos registros é uma decisão separada da classificação de dados históricos.
- Antes de exigir `branch_id`, produzir relatório de registros sem classificação, plano de tratamento, contagem por tabela e aprovação do responsável.
- A migração deve preservar datas, identificadores, valores, vínculos e dados de auditoria originais.

### 13. Lançamentos feitos após contingência manual

- Quando a conexão cair, a operação será anotada manualmente conforme procedimento da loja. O sistema não deve simular que a venda foi registrada online no momento em que ocorreu.
- No lançamento posterior, registrar separadamente a data/hora informada da operação e a data/hora real de inclusão no sistema.
- Registrar operador que fez a anotação, usuário que digitou posteriormente, filial, PDV de referência quando aplicável e identificador/referência do documento manual.
- Prever prevenção de duplicidade e trilha de auditoria para correções.
- Definir como reconciliar estoque, caixa e pagamentos dessas operações, pois o recebimento de cartão pode ter sido processado diretamente na maquininha durante a indisponibilidade.

### 14. Relatórios e permissões

- Relatórios devem distinguir visão da empresa, visão da filial e visão do PDV, aplicando o escopo autorizado ao usuário.
- Usuário com acesso a todas as filiais continua limitado à própria empresa.
- Usuário sem permissão explícita para uma filial deve receber acesso negado, inclusive em consultas por ID.
- A regra de acesso deve ser aplicada em exportações, relatórios, auditoria, compras, financeiro, estoque e caixa, não somente nas telas principais.

## Decisões de negócio aprovadas

As definições abaixo foram aprovadas pelo responsável do produto em 2026-12-05 e passam a orientar a especificação técnica.

### 1. Compras e recebimentos parciais

- Uma compra poderá ter vários recebimentos parciais.
- Os recebimentos poderão ocorrer em filiais diferentes da mesma empresa.
- Cada recebimento será um registro próprio, com filial receptora, responsável, data/hora, itens e quantidades efetivamente recebidas.
- O sistema não permitirá receber quantidade acumulada superior à quantidade comprada sem um fluxo explícito de autorização e ajuste da compra.
- O status da compra deverá distinguir aberta, parcialmente recebida, recebida e cancelada.
- O estoque consolidado será atualizado uma única vez por quantidade efetivamente recebida.
- A compra continuará pertencendo à empresa. A filial solicitante, quando houver, será informação distinta da filial que recebeu.

### 2. Contas a pagar e rateio

- O título financeiro pertence à empresa.
- O padrão será despesa corporativa, sem atribuição obrigatória a uma filial.
- O sistema aceitará atribuição integral a uma filial ou rateio entre várias filiais.
- O rateio poderá ser por valor ou percentual, com soma obrigatória igual a 100% ou ao valor total do título, conforme o método escolhido.
- O sistema preservará o valor original do título e os lançamentos de rateio, com histórico de alterações e responsável.
- Não inferir automaticamente que a filial que recebeu a mercadoria é a responsável financeira pela despesa.

### 3. Caixa e fechamento por outro funcionário

- Proprietário ou administrador autorizado poderá fechar caixa aberto por outro funcionário.
- O fechamento por terceiro exigirá justificativa obrigatória e registrará operador de abertura, operador responsável pelo fechamento, usuário que executou a ação, data/hora e valores conferidos.
- Diferenças entre valor esperado e valor contado exigirão justificativa.
- Ajustes posteriores ao fechamento não alterarão os movimentos originais. Serão lançamentos compensatórios auditáveis, autorizados por proprietário ou administrador.
- O sistema manterá fechamento individual por PDV. Relatórios poderão consolidar por filial e empresa.
- A implementação deverá prever permissão específica para fechamento por terceiro e ajustes, sem concedê-la automaticamente a operadores comuns.

### 4. Contingência manual em caso de queda de conexão

- A loja usará formulário físico pré-numerado, em sequência controlada por filial.
- Cada venda manual deverá registrar número único do formulário, data/hora da operação, filial, PDV, funcionário, itens, quantidades, preços, descontos, total, forma de pagamento e referência do comprovante da maquininha quando houver.
- O lançamento posterior registrará também data/hora de inclusão no sistema e usuário responsável pela digitação.
- O número do formulário será chave de prevenção de duplicidade dentro da empresa.
- Correções posteriores manterão o lançamento original e gerarão trilha de auditoria.
- A operação manual não será apresentada como venda online registrada no horário da queda.
- A reconciliação de caixa, estoque e pagamentos deverá usar os dados do formulário e os comprovantes disponíveis.

### 5. Registros históricos sem filial comprovada

- Registros históricos cuja filial de origem não possa ser comprovada serão classificados como `LEGACY_UNASSIGNED`.
- Essa classificação será um estado técnico de origem desconhecida, não uma filial física nem uma filial padrão.
- Não preencher `branch_id` com a filial principal por conveniência.
- Novas operações que exigem contexto operacional deverão receber filial e, quando aplicável, PDV válidos.
- Relatórios deverão permitir identificar e filtrar registros legados não classificados.
- Qualquer reclassificação posterior exigirá evidência, usuário responsável, data/hora e trilha de auditoria.


## Cobertura mínima da revisão técnica antes da implementação

A revisão de impacto deve incluir, no mínimo:

- Usuários, papéis e permissões.
- Produtos e aplicações veiculares.
- Movimentos de estoque e cálculo do saldo.
- Fornecedores, compras, itens, recebimentos e auditoria.
- Caixas, movimentos de caixa, vendas, itens, pagamentos e fechamento.
- Contas a pagar e demais módulos financeiros.
- Relatórios, exportações, consultas por identificador e endpoints de histórico.
- Migrações Alembic, índices únicos, chaves estrangeiras e testes de concorrência.

A implementação funcional do modelo está autorizada por esta aprovação de produto, respeitando a sequência técnica e os controles deste ADR. A aprovação não autoriza merge dos PRs existentes, migração em produção, contratação de serviços ou publicação. Essas ações continuam sujeitas a autorização específica. Esta atualização documental não altera código, banco, infraestrutura ou produção.
