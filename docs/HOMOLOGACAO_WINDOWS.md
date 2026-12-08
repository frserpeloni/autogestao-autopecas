# Pacote de homologação local com PDV

## Escopo desta entrega

Esta versão inclui uma frente de caixa funcional para homologação local, integrada aos cadastros, ao estoque e ao histórico de vendas.

### Frente de caixa e vendas

- Abertura de caixa com fundo inicial.
- Busca de produto por SKU, código de barras ou descrição.
- Inclusão de produtos no carrinho, com quantidade e desconto por item.
- Cálculo de subtotal, descontos e total.
- Pagamento dividido entre formas diferentes.
- Formas de pagamento: dinheiro, PIX e cartão.
- Identificação da máquina de cartão.
- Autorização de responsável para descontos acima do limite do funcionário.
- Finalização da venda e baixa automática do estoque.
- Histórico de vendas e impressão de comprovante não fiscal.
- Suprimento e sangria de caixa.
- Fechamento de caixa com resumo de dinheiro, PIX, cartões, suprimentos e sangrias.
- Separação de caixa, vendas e movimentos pelo contexto de filial e PDV.

### Outros módulos incluídos

- Cadastro e consulta de produtos.
- Consulta e movimentação de estoque.
- Cadastro e consulta de fornecedores.
- Compras com vários itens e recebimento parcial ou integral.
- Contas a pagar.
- Usuários, permissões e limites de desconto, conforme o perfil.
- Seleção de filial e PDV após o login.

### Limites desta versão

- Não emite NF-e, NFC-e ou outro documento fiscal.
- O comprovante impresso é identificado como não fiscal.
- Não usar como sistema oficial de vendas nem como banco oficial da loja.
- Não inserir dados reais de clientes ou credenciais de produção.
- A rotina de backup ainda não foi validada como procedimento operacional.
- Python 3.14 não foi validado nesta entrega. O CI desta versão cobre Python 3.11, 3.12 e 3.13.
- Esta é uma versão de homologação local. Não configura nuvem nem acesso externo.

## Gerar pacote ZIP

Na pasta do projeto, execute:

```powershell
.\scripts\package_windows.ps1
```

O arquivo será gerado em `dist/SERMAX-AUTOGESTAO-HOMOLOGACAO.zip`. O pacote exclui `.git`, ambientes virtuais, banco local e pastas de cache.

## Requisitos

- Windows 10 ou 11.
- Python 3.11, 3.12 ou 3.13, versões cobertas pelo CI desta entrega.
- Acesso à internet durante a preparação para baixar dependências.
- Rede local entre os computadores que acessarão o servidor de homologação.

## Preparar o computador servidor

Extraia o ZIP. Abra o PowerShell na pasta extraída e execute:

```powershell
Set-ExecutionPolicy -Scope Process Bypass
.\scripts\setup_windows.ps1
```

## Criar o primeiro administrador e o PDV inicial

Execute no mesmo PowerShell. A senha precisa ter ao menos 12 caracteres.

```powershell
$env:AUTOGESTAO_DATABASE_URL = "sqlite:///./data/autogestao_dev.sqlite3"
$env:AUTOGESTAO_BOOTSTRAP_COMPANY = "tiger"
$env:AUTOGESTAO_BOOTSTRAP_USERNAME = "admin"
$env:AUTOGESTAO_BOOTSTRAP_PASSWORD = Read-Host "Defina uma senha forte"
.\.venv\Scripts\python.exe .\scripts\bootstrap_admin.py
Remove-Item Env:AUTOGESTAO_BOOTSTRAP_PASSWORD
```

Antes de cadastrar os dados iniciais, o bootstrap aplica as migrações versionadas do Alembic até `head`. Em seguida, cria a empresa `tiger` quando necessário, o usuário administrador, a filial `01` (Matriz), o PDV `PDV-01` (Balcão 1) e o acesso do administrador a esse contexto. Em instalações novas, esse contexto já fica disponível após o login.

Guarde a senha em local seguro. O script não mostra nem recupera a senha. O bootstrap não altera uma conta já existente. Se o usuário já existir, ele encerra sem modificar dados.

## Iniciar o servidor local

```powershell
.\scripts\start_windows.ps1
```

No computador servidor, abra `http://localhost:8765`. Em outro computador ou celular Android conectado à mesma rede Wi-Fi privada, abra `http://IP-DO-SERVIDOR:8765`, substituindo pelo IPv4 local do computador servidor. No Android, use o Chrome. Não é necessário instalar Python, banco de dados ou servidor no celular. O Firewall do Windows poderá solicitar autorização para a rede privada.

Não configure encaminhamento de portas no roteador. Nesta etapa, o acesso deve permanecer restrito à rede local.

## Dados e segurança

O banco de homologação fica em `data/autogestao_dev.sqlite3`. Faça uma cópia desse arquivo antes de atualizar o pacote. Não misture este banco com dados oficiais da loja.

O segredo de autenticação é gerado a cada inicialização do script. Ao reiniciar o servidor, será necessário entrar novamente. O token de sessão dura uma hora; o contexto operacional tem validade própria e é renovado pela interface.

## Validação conhecida

O commit de origem passou no GitHub Actions em Windows com quatro verificações aprovadas: Browser E2E, Python 3.11, Python 3.12 e Python 3.13. A geração do pacote ZIP também ocorreu nesse fluxo. A atualização deste guia e do bootstrap precisa passar por nova execução do CI antes de ser tratada como nova versão validada.
