# Execução local da equipe de desenvolvimento

A equipe usa quatro papéis sequenciais: Analista, Pesquisador, Programador e Testador.

## Requisitos

- Python 3.11 ou superior.
- Ollama instalado e em execução na máquina.
- Modelo local instalado. O padrão do projeto é `qwen2.5:3b`, escolhido para reduzir o consumo de memória.
- Dependências do projeto instaladas com `python -m pip install -r requirements.txt`.

## Preparar o modelo

No terminal da máquina que executará o projeto:

```powershell
ollama pull qwen2.5:3b
ollama serve
```

Se o Ollama já iniciar como serviço do Windows, basta confirmar que responde em `http://127.0.0.1:11434`.

## Executar uma tarefa autorizada

Na raiz do repositório:

```powershell
python -m agents.autogestao_agent_runner --task "Descreva aqui uma tarefa técnica delimitada"
```

O runner usa Ollama local por padrão. Não exige chave de API nem gera cobrança de provedor externo.

Para selecionar outro modelo local:

```powershell
$env:AUTOGESTAO_OLLAMA_MODEL = "nome-do-modelo-instalado"
python -m agents.autogestao_agent_runner --task "Tarefa delimitada"
```

## Limites e segurança

- O endpoint é restrito a localhost.
- O agente trabalha no checkout atual e grava cópias de segurança dos arquivos alterados em `.autogestao_dev_backups`.
- A pasta `.git`, segredos, memórias e arquivos protegidos não entram no escopo de leitura ou escrita.
- O runner não faz commit nem push. Revise o diff e os testes antes de registrar alterações no GitHub.
- Groq permanece opcional. Seu uso depende de chave, limites e decisão separada sobre custos.
- O CI do GitHub valida código e testes. Ele não executa este agente local nem acessa o Ollama do computador da loja.

