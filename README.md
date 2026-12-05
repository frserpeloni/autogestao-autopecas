# SERMAX AUTOGESTÃO

Sistema de gestão comercial para lojas de autopeças. Primeira implantação planejada: Tiger Auto Peças.

## Estado do projeto

Branch de integração: `develop`. O projeto está em implantação técnica inicial, com módulos comerciais em desenvolvimento e validação automatizada contínua.

Este repositório é independente do SERMAX e do AndroidForge. Não compartilhará banco de dados, credenciais ou arquivos internos desses projetos.

## Arquitetura aprovada

- Infraestrutura exclusivamente em nuvem. Não usar servidor local como hospedagem do sistema.
- Aplicação acessível por computadores, PDVs e dispositivos móveis, por navegador ou instalação compatível.
- Arquitetura SaaS preparada para múltiplas empresas e filiais, com isolamento dos dados por empresa.
- Estoque centralizado e compartilhado entre os PDVs autorizados.
- PDVs dependem de conexão com o serviço em nuvem para consultar dados e registrar operações.
- Em indisponibilidade de conexão, a contingência operacional será o registro manual das vendas, com lançamento posterior no sistema. O PDV não manterá uma base local paralela de cadastros ou estoque.
- Banco de dados, aplicação e arquivos terão responsabilidades separadas.
- Ambientes distintos para desenvolvimento, testes e produção.
- Dados fictícios nos testes. Dados reais não devem ser usados em desenvolvimento.
- A infraestrutura poderá compartilhar recursos físicos ou administrativos com o SERMAX, mantendo aplicações, bancos, credenciais e dados independentes.

## Módulos planejados

1. Cadastro de produtos, marcas, códigos e aplicações automotivas.
2. Estoque e movimentações.
3. Fornecedores e compras.
4. Frente de caixa e vendas.
5. Financeiro e boletos.
6. Relatórios e indicadores.
7. Administração de empresas, filiais, usuários e licenças.

## Regras operacionais já definidas

- Estoque único por empresa, compartilhado entre os caixas e filiais conforme as permissões configuradas.
- Três ou mais PDVs previstos para a primeira implantação.
- Pagamentos registrados em dinheiro, PIX e cartões processados pelas maquininhas utilizadas pela loja.
- Não haverá crediário próprio da loja nesta etapa.
- Limites de desconto definidos pelo proprietário por funcionário. Cada concessão deve registrar valor original, desconto, valor final, funcionário, autorização quando necessária e data/hora.
- O controle de caixa deve registrar fundo de caixa, suprimentos e sangrias.
- Os PDVs não devem manter cópia local de cadastros, estoque ou banco central. A contingência offline será manual, com posterior lançamento das vendas.

## Equipe de desenvolvimento

Papéis: analista, pesquisador, programador e testador. A equipe adaptada deve preservar o projeto SERMAX original. Credenciais e ambientes são independentes.

## Regras de segurança

- Nunca versionar chaves, tokens, senhas ou arquivos .env.
- Não conectar este projeto ao banco ou aos arquivos do SERMAX.
- Não usar dados reais de clientes nas suítes de teste.
- Toda alteração deve ter testes e revisão.
- Não executar migrações destrutivas sem backup e autorização específica.
- Não contratar serviços pagos nem publicar em produção sem autorização específica.

## Estrutura do repositório

- `backend/`: API e regras de negócio.
- `frontend/`: interface web e PDV.
- `database/`: migrações e configuração de banco.
- `tests/`: testes automatizados.
- `docs/`: decisões, arquitetura e requisitos.
- `agents/`: componentes adaptados dos agentes de desenvolvimento.
- `scripts/`: preparação e execução.
- `infrastructure/`: configurações de implantação em nuvem.

## Situação da infraestrutura

A arquitetura de nuvem está definida. Nenhum ambiente de produção foi configurado e nenhum serviço pago foi contratado. A implantação em produção depende de autorização específica.
