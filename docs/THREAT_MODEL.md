# Modelo de ameaças (STRIDE)

Ativos, do mais crítico ao menos: **(1)** dinheiro do usuário / capacidade de pagar, **(2)** dados de cartão, **(3)** PII (endereço, CPF, telefone), **(4)** histórico de compras e preferências, **(5)** disponibilidade do serviço.

Atacantes considerados: loja maliciosa ou comprometida (conteúdo hostil), outro usuário da plataforma, atacante externo na internet, insider com acesso parcial à infra, dependência comprometida.

## Fronteiras de confiança

```
[Navegador do usuário] ─HTTPS─▶ [Gateway] ─▶ [Zona do agente] ─▶ [Zona de navegação] ─▶ [Internet/lojas]
                                                  │
                                                  └─mTLS─▶ [Policy] ─mTLS─▶ [Zona do cofre] ─▶ [Emissor]
```

## Ameaças por componente

| Componente | STRIDE | Ameaça | Mitigação |
|---|---|---|---|
| Gateway | S | Roubo de sessão / credential stuffing | Passkeys; Argon2id; rate limit; cookies `HttpOnly/SameSite=Strict`; detecção de login anômalo |
| Gateway | T | CSRF disparando compra | SameSite + token CSRF; compra exige assinatura WebAuthn de qualquer forma |
| Gateway | D | Abuso de custo de LLM | Cota por usuário, limite de passos, filas |
| Orquestrador | T/E | Prompt injection vinda de página | Dual-LLM, sem tools perigosas, policy engine, aprovação humana ([GUARDRAILS](GUARDRAILS.md)) |
| Orquestrador | I | Vazamento de dados de outro usuário via contexto | Contexto por usuário, RLS, sem memória global, cache só em prefixo estático |
| Orquestrador | I | Exfiltração do system prompt | Nada secreto no prompt; canary tokens; filtro de saída |
| Leitor quarentena | T | Página engana extração (preço/SKU falsos) | Cruzamento com JSON-LD/DOM; policy compara com aprovação; cartão travado no valor |
| Browser runner | E | Exploit do Chromium escapa do sandbox | microVM por sessão, sem credenciais, FS read-only, kernel separado, patching rápido |
| Browser runner | I | SSRF para rede interna / metadata | Proxy de egress, bloqueio de RFC1918 e link-local, DNS pinning |
| Browser runner | I | Cookies/sessões vazando entre usuários | Contexto efêmero por sessão, destruído no fim |
| Policy engine | T | Bypass da regra por input malformado | Código determinístico, schemas Pydantic estritos, testes de propriedade |
| Policy engine | R | Usuário nega ter aprovado | Assinatura WebAuthn sobre hash do intent; audit log encadeado |
| Cofre | I | Dump do banco | Envelope encryption; KEK no HSM; AAD amarra ao usuário |
| Cofre | E | Insider lê dados | KMS com política mínima, decrypt só pelo serviço do cofre, alertas em uso de KEK, break-glass auditado |
| Cofre | S | Serviço falso pede cartão | mTLS com SPIFFE ID; cofre só emite cartão para intent assinado e não expirado |
| Injector | I | Página lê o PAN digitado (skimmer JS) | Cartão virtual uso único + lock de merchant/valor: dado roubado é inútil |
| Injector | T | iframe de pagamento falso | Valida origem do frame e domínio aprovado |
| Emissor | — | Cobrança diferente da aprovada | `amount_limit`, `single_use`, expiração curta; webhooks de autorização em tempo real recusam divergência |
| Audit log | T | Apagar rastros | Append-only + WORM + hash encadeado verificável |
| Supply chain | T | Pacote npm/pip malicioso | Lockfiles, `npm ci`, verificação de proveniência, SCA no CI, componentes copiados (shadcn) revisados |

## Riscos residuais aceitos
- Loja legítima mas com produto falso/golpe: mitigado por reputação de domínio e chargeback, não eliminado.
- Erro de entendimento da intenção do usuário: mitigado pelo resumo determinístico e aprovação; não é ataque, é UX.
- Captchas/antibot impedem a compra: degradação para "link pronto para você finalizar".

## Fora de escopo desta fase
Implementação real dos serviços; pentest; certificação PCI. A UI desta fase usa somente dados mock — nenhum dado real de cartão é coletado.
