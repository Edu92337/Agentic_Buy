# Agentic Buy

E-commerce 100% agêntico: o usuário conversa com um agente que busca, compara e compra em **qualquer loja online**, pagando com um **cartão virtual de uso único** emitido na hora. O agente nunca vê dados de cartão.

> **Fase 1** (este repositório): arquitetura de segurança + UI completa com backend **mock**. Nenhum dado real de pagamento é coletado.

## Estrutura

```
docs/
  ARCHITECTURE.md      componentes, fluxos (mermaid), hash vs. criptografia
  THREAT_MODEL.md      STRIDE por componente
  GUARDRAILS.md        prompt injection, envenenamento de contexto, red team
  adr/                 decisões de arquitetura
contracts/
  agent-events.schema.json   contrato SSE agente → UI (o backend FastAPI deve seguir)
web/                   Next.js 16 · Tailwind v4 · shadcn/ui · cult-ui · motion
```

## Rodando a UI

```bash
cd web
npm install
npm run dev        # http://localhost:3000
```

Roteiro da demo: abra **/app**, peça "um fone bluetooth até R$300". O agente varre 5 lojas, **bloqueia uma loja maliciosa** com instrução escondida, mostra as opções, abre a **aprovação gerada pelo policy engine** e conclui a compra. O evento aparece em **/security**, onde dá para verificar a cadeia de hashes do audit log, e o pedido aparece em **/orders**.

## Rodando com Docker

Docker Desktop (Windows/macOS) ou Docker Engine + Compose (Linux) é suficiente; não é preciso instalar Python, Node ou Postgres no sistema hospedeiro.

```bash
docker compose up --build
```

Depois, abra [http://localhost:3000](http://localhost:3000). O Compose sobe a UI, a API FastAPI com o cofre/emissor/lojas sandbox e um Postgres persistente. A configuração usa `AGENTIC_LLM=scripted` e `AB_REAL_SOURCES=0`, portanto a demo é determinística e não chama serviços externos.

Para parar os containers, use `docker compose down`. Os dados ficam nos volumes `postgres-data` e `backend-secrets`; para apagar também o estado local da demo, use `docker compose down -v`.

## Princípios de segurança (resumo)

1. O LLM nunca vê PAN, CVV, endereço completo ou CPF — só referências `vault://…`.
2. Conteúdo de lojas só entra via um leitor em quarentena sem tools, que devolve JSON validado (padrão dual-LLM).
3. Dinheiro só se move com aprovação assinada por passkey sobre o hash do intent, checada por um policy engine determinístico.
4. Cofre isolado (sem internet, mTLS), envelope encryption AES-256-GCM, KEK em HSM; senhas com Argon2id.
5. Isolamento entre usuários: contexto por sessão, RLS, nenhuma memória compartilhada.

Detalhes em [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Próxima fase

Backend em Python/FastAPI implementando o contrato SSE: orquestrador (`claude-opus-5-5`) com tools por fase, leitor em quarentena (`claude-haiku-5-5`, structured outputs), browser runner Playwright em microVM, cofre e integração com Stripe Issuing/Lithic.
