# ADR 0002 — Padrão dual-LLM com leitor em quarentena

**Status:** aceito · **Data:** 2026-12-21

## Contexto
Páginas de lojas são conteúdo hostil em potencial. Se o modelo que tem tools lê esse conteúdo, uma injeção pode virar ação.

## Decisão
Separar em dois modelos: o **orquestrador** (`claude-opus-5-5`, com tools) nunca lê conteúdo web cru; o **leitor** (`claude-haiku-5-5`, sem tools) lê a página e devolve apenas JSON via structured outputs com schema fechado.

## Consequências
- (+) Uma injeção no leitor não chama tools; o efeito máximo é um dado errado, checado pelo policy engine.
- (−) Latência e custo de uma chamada extra por página; schemas precisam ser mantidos.
