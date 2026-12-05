# Homologação técnica no Windows

## Situação deste documento

Este documento descrevia uma implantação local em servidor Windows. Essa arquitetura foi substituída pela decisão aprovada de hospedagem exclusivamente em nuvem.

**Os procedimentos de servidor local abaixo não são instruções de implantação da Tiger Auto Peças e não devem ser usados como ambiente operacional da loja.**

Os scripts Windows permanecem no repositório para tarefas de desenvolvimento e validação técnica. O CI executa testes em ambiente temporário no Windows. Isso não significa que o produto será hospedado localmente.

## Escopo funcional já coberto pela base técnica

A interface e a API possuem fluxos iniciais para autenticação, cadastro de produtos e fornecedores, movimentações de estoque, compras com vários itens, edição e auditoria de compras, confirmação de recebimento, frente de caixa, pagamentos e registro de vendas.

A existência desses fluxos não representa homologação operacional completa. Permanecem pendentes, entre outros itens, emissão fiscal, fechamento completo de caixa, permissões abrangentes, armazenamento de arquivos em nuvem, backups e restauração testados, isolamento multiempresa e validação em infraestrutura cloud.

## Validação automatizada

A suíte automatizada roda no GitHub Actions em Windows com Python 3.11, 3.12 e 3.13. O CI também verifica a interface e os fluxos E2E em navegador.

Os resultados do CI comprovam somente os cenários automatizados executados. Não comprovam disponibilidade em nuvem, segurança de produção, desempenho sob carga ou compatibilidade com os equipamentos físicos da loja.

## Regras para a próxima homologação

1. Preparar ambiente de testes isolado em nuvem, sem dados reais.
2. Validar autenticação, isolamento entre empresas e filiais.
3. Validar PDVs em computadores e dispositivos móveis.
4. Testar queda e retorno de conexão, mantendo a contingência manual aprovada.
5. Validar impressoras, leitores e maquininhas utilizadas pela loja.
6. Testar backups, restauração, monitoramento e recuperação.
7. Concluir os requisitos fiscais após confirmação do regime tributário.
8. Obter autorização específica antes de contratar serviços ou publicar em produção.

## Segurança

Não usar banco de homologação, credenciais de teste ou dados fictícios como base oficial da loja. Não inserir dados reais de clientes nos testes. Não publicar em produção sem autorização.
