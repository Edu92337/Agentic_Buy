# ADR 0001 — Pagamento com cartão virtual de uso único

**Status:** aceito · **Data:** 2026-12-21

## Contexto
O agente compra em qualquer site, inclusive lojas sem API. Precisamos preencher formulários de pagamento sem expor o cartão real do usuário a lojas desconhecidas, a skimmers JS ou ao LLM.

## Decisão
Para cada checkout aprovado, o cofre emite um cartão virtual (Stripe Issuing ou Lithic) com `single_use`, `merchant_lock` e `amount_limit` igual ao total aprovado. O cartão real fica tokenizado no emissor.

## Consequências
- (+) Vazamento do número na loja é inofensivo; escopo PCI reduzido.
- (+) A cobrança divergente é recusada pelo emissor, uma segunda barreira além do policy engine.
- (−) Dependência de um emissor e custo por cartão; alguns lojistas recusam cartões pré-pagos/virtuais.
