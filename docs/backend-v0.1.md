# Backend inicial v0.1

Esta primeira base técnica contém API HTTP, persistência SQLAlchemy e cadastro mínimo de produtos.

## Rotas

- `GET /health`
- `POST /api/products`
- `GET /api/products`
- `GET /api/products/{product_id}`

O escopo de empresa é recebido pelo cabeçalho `X-Company-ID` e aplicado em todas as consultas de produto desta versão.

## Limitações de segurança

O cabeçalho de empresa ainda não é identidade autenticada. Esta versão é exclusivamente de desenvolvimento e não deve ser exposta à rede da loja nem receber dados reais. Autenticação, autorização, auditoria, migrações Alembic, validação fiscal e isolamento robusto devem ser implementados antes de homologação.

## Banco

SQLite é o padrão local de desenvolvimento. PostgreSQL pode ser configurado por `AUTOGESTAO_DATABASE_URL`. A compatibilidade ainda exige testes de migração e concorrência.

## Próxima etapa

Implementar autenticação e autorização, migrações versionadas e cadastro completo com aplicações automotivas, equivalências e regras de importação.
