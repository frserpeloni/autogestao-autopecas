# Primeira versão de homologação

## Escopo desta entrega

A interface web inicial permite autenticar, cadastrar e listar produtos, cadastrar e listar fornecedores, registrar entrada e saída de estoque, consultar saldo e registrar compras com vários itens, consultar compras em aberto e confirmar o recebimento separadamente. O estoque só é atualizado após a confirmação do recebimento.

Esta versão não contém PDV, emissão fiscal, contas a pagar/receber, fechamento de caixa, controle completo de permissões ou rotina de backup validada. Não usar em vendas reais nem como banco oficial da loja.

## Gerar pacote ZIP de homologação

Na pasta do projeto, execute:

```powershell
.\\scripts\\package_windows.ps1
```

O arquivo será gerado em `dist/SERMAX-AUTOGESTAO-HOMOLOGACAO.zip`. O pacote exclui `.git`, ambientes virtuais, banco local e pastas de cache. A preparação do ambiente e a instalação das dependências continuam sendo feitas no computador de homologação.

## Requisitos

- Windows 10 ou 11.
- Python 3.11 ou superior.
- Acesso à internet durante a preparação para baixar dependências.
- Para outros computadores, rede local entre os equipamentos.

## Preparar

Abra PowerShell na pasta do projeto e execute:

```powershell
Set-ExecutionPolicy -Scope Process Bypass
.\scripts\setup_windows.ps1
```

## Criar o primeiro administrador

Execute no mesmo PowerShell, preenchendo os dados solicitados. A senha precisa ter ao menos 12 caracteres.

```powershell
$env:AUTOGESTAO_DATABASE_URL = "sqlite:///./data/autogestao_dev.sqlite3"
$env:AUTOGESTAO_BOOTSTRAP_COMPANY = "tiger"
$env:AUTOGESTAO_BOOTSTRAP_USERNAME = "admin"
$env:AUTOGESTAO_BOOTSTRAP_PASSWORD = Read-Host "Defina uma senha forte"
.\.venv\Scripts\python.exe .\scripts\bootstrap_admin.py
Remove-Item Env:AUTOGESTAO_BOOTSTRAP_PASSWORD
```

Guarde a senha em local seguro. O script não mostra nem recupera a senha.

## Iniciar

```powershell
.\scripts\start_windows.ps1
```

No computador servidor, abra http://localhost:8765. Em outro computador da rede, abra http://IP-DO-SERVIDOR:8765, substituindo pelo IPv4 local do computador servidor. O Firewall do Windows poderá solicitar autorização para a rede privada.

## Dados e segurança

O banco de homologação fica em `data/autogestao_dev.sqlite3`. Faça cópia desse arquivo antes de qualquer teste de atualização. Não coloque dados reais de clientes ou credenciais de produção nesta versão.

O segredo de autenticação é gerado a cada inicialização do script. Ao reiniciar o servidor, será necessário entrar novamente. O token de sessão dura uma hora.

## Validação

A suíte automatizada roda no GitHub Actions em Windows com Python 3.11, 3.12 e 3.13. O CI também verifica a sintaxe JavaScript da interface. Isso não substitui a instalação e o teste físico no computador da loja. A interface está em fase inicial de homologação.
