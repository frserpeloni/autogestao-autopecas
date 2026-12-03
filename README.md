# SERMAX AUTOGESTÃO

Sistema de gestão comercial para lojas de autopeças. Primeira implantação planejada: Tiger Auto Peças.

## Estado do projeto

Branch de trabalho: `develop`. A equipe de agentes adaptada e os testes iniciais estão versionados. A validação local no Windows ainda está pendente.

Projeto em implantação técnica inicial. Este repositório é independente do SERMAX e do AndroidForge.

## Arquitetura aprovada

- Fase inicial: servidor central local na loja, com clientes conectados pela rede local.
- Evolução prevista: migração para infraestrutura em nuvem, preservando módulos, regras comerciais e dados.
- Preparação desde o início para múltiplas empresas e filiais.
- Banco de dados, aplicação e arquivos com responsabilidades separadas.
- Ambientes distintos para desenvolvimento, testes e produção.
- Dados fictícios nos testes. Dados reais não devem ser usados em desenvolvimento.

## Módulos planejados

1. Cadastro de produtos, marcas, códigos e aplicações automotivas.
2. Estoque e movimentações.
3. Fornecedores e compras.
4. Frente de caixa e vendas.
5. Financeiro e boletos.
6. Relatórios e indicadores.
7. Administração de empresas, filiais, usuários e licenças.

## Equipe de desenvolvimento

Será feita adaptação dos componentes existentes da equipe SERMAX, preservando o projeto original. Papéis: analista, pesquisador, programador e testador. Credenciais e ambientes serão independentes.

## Regras de segurança

- Nunca versionar chaves, tokens, senhas ou arquivos .env.
- Não conectar este projeto ao banco ou aos arquivos do SERMAX.
- Não usar dados reais de clientes nas suítes de teste.
- Toda alteração deve ter testes e revisão.
- Não executar migrações destrutivas sem backup e autorização específica.

## Estrutura prevista

- `backend/`: API e regras de negócio.
- `frontend/`: interface web e PDV.
- `database/`: migrações e configuração de banco.
- `tests/`: testes automatizados.
- `docs/`: decisões, arquitetura e requisitos.
- `agents/`: cópias adaptadas dos agentes de desenvolvimento.
- `scripts/`: preparação e execução local.
- `infrastructure/`: configurações de implantação.

## Situação

A base do repositório está sendo preparada. Nenhum ambiente de produção foi configurado e nenhum serviço pago foi contratado.
