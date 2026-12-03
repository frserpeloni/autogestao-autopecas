# Adaptação da equipe de agentes

Origem: branch `sermax-windows-integration-20261029` do repositório `frserpeloni/AndroidForge`.

Componentes copiados e renomeados para o Autogestão:
- DevelopmentTeam, com analista, pesquisador, programador e testador.
- Validador de propostas.
- Workspace isolado e TestRunner.
- Backend Groq opcional.
- Testes correspondentes.

O executor foi refeito para operar na raiz deste repositório. O contexto privado e os caminhos internos do SERMAX não foram copiados. Nenhuma credencial foi copiada.

A Groq permanece desativada por padrão. O código foi portado, mas os agentes ainda precisam de validação de execução e backend autorizado para operar com modelos.
