# ADR 0003 — Cofre isolado com envelope encryption

**Status:** aceito · **Data:** 2026-12-21

## Contexto
PII (endereço, CPF) precisa ser lida de volta no checkout, então hash não serve. Precisamos que um atacante com acesso ao banco ou à zona do agente não consiga lê-la.

## Decisão
Serviço de cofre em rede sem internet, acessível só por mTLS de serviços específicos. AES-256-GCM com DEK por usuário, KEK no KMS/HSM, AAD com `user_id`. Buscas via blind index HMAC-SHA256. O agente só conhece referências opacas.

## Consequências
- (+) Dump do banco não expõe dados; comprometer o agente não dá acesso ao cofre.
- (−) Mais um serviço para operar; rotação de chaves precisa de processo.
