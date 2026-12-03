# Equipe de desenvolvimento Autogestão

Cópia adaptada dos componentes da equipe existente no SERMAX, sem dependência de runtime ou workspace do SERMAX original.

Papéis preservados: analista, pesquisador, programador e testador. A coordenação permanece incorporada ao DevelopmentTeam.

## Segurança

- O executor aponta somente para a raiz deste repositório.
- O backend Groq não é ativado por padrão.
- Não copie chaves ou credenciais do SERMAX.
- Não execute tarefas autônomas sem configurar explicitamente um backend.
- O TestRunner aceita somente suítes predefinidas.
- O workspace mantém backup de arquivos substituídos.

## Execução

A partir da raiz do repositório, após preparar o ambiente:

```powershell
python -m unittest discover -s agents/tests -v
```

O executor com Groq exige uma decisão separada sobre provedor, chave e custos.
