# Instalação e homologação Windows

## Instalador de homologação

O instalador é gerado pelo GitHub Actions em um runner Windows. Ele inclui runtime Python interno e dependências. O computador não precisa ter Python instalado.

1. Baixe o artefato SERMAX-AUTOGESTAO-INSTALADOR na execução aprovada.
2. Execute SERMAX-AUTOGESTAO-INSTALAR.exe.
3. O instalador copia o aplicativo para a pasta do usuário e cria o atalho SERMAX AUTOGESTÃO na área de trabalho.
4. Abra o atalho. No primeiro acesso, informe o usuário e defina uma senha com pelo menos 12 caracteres.
5. A aplicação prepara o banco local, cria a empresa Tiger, a filial 01 e o PDV-01, e abre o navegador em http://127.0.0.1:8765.

A instalação não exige comandos no PowerShell, instalação manual do Python ou configuração de variáveis de ambiente.

## Dados e atualizações

O banco e o segredo de autenticação ficam em %LOCALAPPDATA%\SERMAX AUTOGESTAO\data, fora da pasta do programa. Reinstalar ou atualizar o aplicativo não deve apagar essa pasta. Faça backup do arquivo autogestao.sqlite3 antes de qualquer atualização.

O servidor fica vinculado a 127.0.0.1. Esta entrega destina-se à homologação no próprio computador. Não libera acesso pela internet ou por outros dispositivos.

## Escopo incluído

- Cadastro e consulta de produtos.
- Consulta e movimentação de estoque.
- Cadastro e consulta de fornecedores.
- Compras com recebimento parcial ou integral.
- Contas a pagar.
- Usuários e permissões.
- Frente de caixa, vendas, pagamentos e fechamento.
- Contexto de filial e PDV.

## Limites

- Não emite NF-e, NFC-e ou outro documento fiscal.
- O comprovante é não fiscal.
- Não usar como sistema oficial de vendas nem como banco oficial da loja antes da homologação presencial.
- Backup e restauração ainda precisam de validação operacional.
- O pacote usa Python embutido 3.12.
- A CI automatizada cobre Python 3.11, 3.12 e 3.13. A homologação real no computador da Tiger continua obrigatória.

## Validação obrigatória na Tiger Auto Peças

1. Instalar em computador Windows limpo, sem Python.
2. Fazer o primeiro cadastro e confirmar o acesso administrador.
3. Abrir o sistema e cadastrar um produto de teste.
4. Abrir caixa, registrar uma venda de teste e fechar o caixa.
5. Reiniciar o computador e confirmar login e persistência.
6. Confirmar que a pasta de dados permanece intacta após reinstalação.

O pacote só será considerado homologado após esses testes no computador de destino.
