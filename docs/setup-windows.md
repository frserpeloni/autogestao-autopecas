# Preparação do ambiente Windows

## Requisitos

- Windows 11.
- Python 3.11 ou superior disponível no PATH.
- Git opcional para clonar e atualizar o repositório.

A configuração inicial usa a biblioteca padrão do Python. Não instala pacotes externos nem chama serviços pagos.

## Preparação

Abra PowerShell na pasta do repositório e execute:

```powershell
Set-ExecutionPolicy -Scope Process Bypass
.\scripts\setup_windows.ps1
```

## Testes

Depois execute:

```powershell
.\scripts\test_windows.ps1
```

A suíte usa unittest e dados temporários. Não conecta ao banco do SERMAX nem usa dados reais da loja.

## Observação

Os testes ainda precisam ser executados no computador Windows de desenvolvimento. A criação dos arquivos no GitHub não equivale à execução local nem comprova aprovação da suíte.
