# Arquitetura aprovada

## Modelo de implantação

O SERMAX AUTOGESTAO será hospedado exclusivamente em infraestrutura de nuvem. Servidor local na loja não faz parte da arquitetura aprovada, nem como etapa inicial de implantação.

A aplicação atenderá computadores, PDVs e dispositivos móveis por acesso web ou cliente compatível. A arquitetura SaaS deverá separar os dados de cada empresa e permitir filiais vinculadas à mesma empresa.

## Conectividade e contingência dos PDVs

- Operações normais dependem de conexão com os serviços em nuvem.
- O estoque será centralizado e compartilhado pelos PDVs autorizados.
- O PDV não manterá banco local paralelo, cópia de cadastros ou estoque.
- Se a conexão cair, a contingência será o registro manual das vendas e o lançamento posterior no sistema.
- O mecanismo de sincronização não deve duplicar vendas nem movimentos quando uma operação for reenviada.

## Separação de responsabilidades

- Aplicação: API, autenticação e regras de negócio.
- Banco de dados em nuvem: persistência, integridade e isolamento por empresa.
- Arquivos: documentos, imagens, tabelas de produtos e anexos.
- Frontend: interface de gestão e PDV para computadores e dispositivos móveis.
- Infraestrutura: hospedagem, observabilidade, backups e recuperação.
- Agentes: apoio ao desenvolvimento, em ambiente isolado.

## Multiempresa e filiais

Todo registro comercial deve pertencer a uma empresa. O acesso a dados deve validar o escopo da empresa em cada operação da API. Filiais pertencem à empresa e compartilham o estoque conforme as regras operacionais aprovadas.

A estratégia técnica de isolamento deve ser definida e testada antes da abertura comercial do SaaS. A implementação atual ainda requer revisão de cobertura para filiais e isolamento entre empresas.

## Segurança e operação

- Segredos fora do Git e diferentes por ambiente.
- Ambientes separados para desenvolvimento, testes e produção.
- Dados sintéticos nas suítes automatizadas.
- Migrações de banco versionadas e revisadas.
- Backups automáticos em nuvem e testes periódicos de restauração antes da operação real.
- Logs de auditoria para operações comerciais relevantes.
- Monitoramento de disponibilidade, falhas e tentativas de acesso.
- Nenhuma publicação em produção ou contratação de serviço pago sem autorização específica.

## Regras comerciais já aprovadas

- Primeira implantação: Tiger Auto Peças.
- Três ou mais PDVs previstos.
- Estoque único por empresa.
- Pagamentos em dinheiro, PIX e cartões processados pelas maquininhas da loja.
- Sem crediário próprio nesta etapa.
- Limites de desconto definidos pelo proprietário por funcionário, com registro do valor original, desconto, valor final, funcionário, autorizador quando necessário e data/hora.
- Controle de fundo de caixa, suprimentos e sangrias.

## Pendências para a implantação em nuvem

- Definir provedor e dimensionamento, sem contratação até autorização.
- Definir estratégia final de banco, isolamento multiempresa e filiais.
- Implementar e testar rotina de backup e restauração.
- Definir armazenamento seguro de documentos e imagens.
- Definir domínio, TLS, autenticação reforçada e monitoramento.
- Completar requisitos fiscais após confirmação do regime tributário.
- Homologar impressoras, leitores e demais periféricos previstos.
- Executar teste de carga, concorrência e recuperação de falhas antes da produção.
