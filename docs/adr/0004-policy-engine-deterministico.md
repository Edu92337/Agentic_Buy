# ADR 0004 — Policy engine determinístico + aprovação assinada

**Status:** aceito · **Data:** 2026-12-21

## Contexto
Decisões sobre dinheiro não podem depender de um modelo que pode ser enganado.

## Decisão
Toda ação com efeito passa por regras em código (limites, domínio, preço, endereço). O resumo de aprovação é gerado pelas regras, e o usuário assina o hash do intent com passkey (WebAuthn). Só um intent assinado libera a emissão do cartão.

## Consequências
- (+) Não-repúdio e resistência a injeção no momento crítico.
- (−) Um passo extra de fricção por compra (desejado).
