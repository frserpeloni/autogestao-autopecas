# Arquitetura inicial

## Implantação local

Na primeira fase, um servidor central na loja hospeda a aplicação e o banco de dados. Os computadores de caixa e demais dispositivos acessam o sistema pela rede local.

A indisponibilidade da internet externa não deve interromper as operações internas quando o servidor e a rede local estiverem funcionando.

## Evolução para nuvem

A aplicação não deverá depender de caminhos fixos, endereços IP codificados ou armazenamento local acoplado à lógica comercial. Configurações de conexão serão externas ao código. A migração futura deverá contemplar backup, restauração, validação e plano de retorno.

## Separação de responsabilidades

- Aplicação: regras de negócio e API.
- Banco de dados: persistência e integridade.
- Arquivos: documentos e anexos.
- Frontend: interface para PDV e gestão.
- Agentes: apoio ao desenvolvimento, em ambiente isolado.

## Multiempresa e filiais

Os registros comerciais deverão ser associados à empresa e, quando aplicável, à filial. A autorização de acesso deverá validar o escopo em todas as operações. A estratégia técnica de isolamento será definida antes das primeiras tabelas de negócio.

## Segurança e testes

- Segredos fora do Git.
- Banco de testes separado.
- Dados sintéticos.
- Migrações versionadas.
- Backups e restauração testados.
- Testes automatizados para regras comerciais e isolamento entre empresas.

## Pontos ainda pendentes

- Definição do banco de dados e estratégia de isolamento multiempresa.
- Regime tributário e requisitos fiscais.
- Política de preços e descontos.
- Tratamento de falha do servidor local e da rede.
- Especificação de periféricos e impressoras.
