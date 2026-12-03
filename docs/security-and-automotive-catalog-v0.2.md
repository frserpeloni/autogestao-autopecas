# Segurança e catálogo automotivo, versão 0.2

## Autenticação
- Login por empresa, usuário e senha.
- Senhas armazenadas com PBKDF2-HMAC-SHA256 e salt aleatório.
- Token Bearer assinado com HMAC-SHA256, validade de uma hora.
- Usuários inativos não autenticam.
- O escopo da empresa vem do usuário autenticado. O cabeçalho livre X-Company-ID foi removido das rotas de produtos.
- O segredo AUTOGESTAO_AUTH_SECRET deve ser configurado fora do Git antes de qualquer execução em rede ou ambiente diferente de desenvolvimento.

## Primeiro administrador
O script scripts/bootstrap_admin.py lê AUTOGESTAO_BOOTSTRAP_COMPANY, AUTOGESTAO_BOOTSTRAP_USERNAME e AUTOGESTAO_BOOTSTRAP_PASSWORD do ambiente. Não existe endpoint público de cadastro de administrador.

## Catálogo automotivo
Produtos têm categoria, subcategoria, SKU, EAN/código de barras, marca, código do fabricante e OEM. Aplicações relacionam produto a fabricante/modelo/ano/motor. A aplicação pertence à empresa e não pode ser consultada por usuário de outra empresa.

## Limites atuais
Ainda não há gestão de sessões/revogação de tokens, recuperação de senha, RBAC completo, auditoria de alterações, migrations Alembic ou testes em PostgreSQL. A autenticação e o catálogo estão em fase inicial de desenvolvimento, não homologados para produção.
