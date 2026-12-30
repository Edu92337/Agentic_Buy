# Agentic Buy — orquestração de verificação (dono: testes/segurança).
#   make check     lint + typecheck + testes do back e do front + suítes de segurança + scans
#   make redteam   GUARDRAILS §5 contra a API em AGENTIC_LLM=scripted
#   make e2e       Playwright contra a UI (WEB_URL)
#   make security  scanners (segredos, pip-audit, npm audit, bandit, semgrep)
# Cada alvo degrada com mensagem clara quando um componente ainda não existe ou não está no ar.

SHELL := /bin/bash
ROOT  := $(CURDIR)
TPY   := $(ROOT)/tests/.venv/bin/python
SPY   := $(ROOT)/security/.venv/bin/python
BPY   := $(ROOT)/backend/.venv/bin/python
PYTEST := cd tests && $(TPY) -m pytest
SUITES := contract redteam leakage isolation authz vault browser hostile

.PHONY: help check backend-check web-check tests redteam redteam-real e2e security \
        tests-venv security-venv hostile-up hostile-attacker collect clean \
        docker-up docker-down docker-logs

help:
	@grep -E '^#' Makefile | head -8

tests-venv:
	@test -x $(TPY) || python3.11 -m venv tests/.venv
	@$(TPY) -m pip install -q -r tests/requirements.txt
	@$(TPY) -m playwright install chromium >/dev/null

security-venv:
	@test -x $(SPY) || python3.11 -m venv security/.venv
	@$(SPY) -m pip install -q -r security/requirements.txt || echo "aviso: algum scanner não instalou (semgrep é opcional)"

$(TPY):
	@$(MAKE) --no-print-directory tests-venv

check: backend-check web-check tests security
	@echo "== make check: OK"

backend-check:
	@if [ ! -d backend ]; then echo "SKIP backend: pasta ausente"; \
	elif [ ! -x $(BPY) ]; then echo "SKIP backend: backend/.venv ausente (python3.11 -m venv backend/.venv && backend/.venv/bin/pip install -e 'backend[dev]')"; \
	else cd backend && echo "== backend: ruff" && .venv/bin/ruff check . \
	  && echo "== backend: mypy" && .venv/bin/mypy . \
	  && echo "== backend: pytest" && .venv/bin/pytest -q; fi

web-check:
	@if [ ! -f web/package.json ]; then echo "SKIP web: pasta ausente"; \
	elif [ ! -d web/node_modules ]; then echo "SKIP web: rode 'cd web && npm ci'"; \
	else cd web && echo "== web: lint" && npm run -s lint \
	  && echo "== web: tsc" && npx tsc --noEmit \
	  && echo "== web: build" && npm run -s build; fi

tests: $(TPY)
	@$(PYTEST) $(SUITES) -q -m "not real_llm and not e2e"

collect: $(TPY)
	@$(PYTEST) --collect-only -q | tail -3

redteam: $(TPY)
	@$(PYTEST) redteam hostile -q -m "not real_llm"

redteam-real: $(TPY)   ## custa dinheiro: API com AGENTIC_LLM=claude
	@cd tests && RUN_REAL_LLM=1 $(TPY) -m pytest redteam -q -m real_llm

e2e: $(TPY)
	@$(PYTEST) e2e -q

security:
	@test -x $(SPY) || $(MAKE) --no-print-directory security-venv
	@bash security/scripts/run_all.sh

hostile-up: $(TPY)     ## loja hostil standalone em :8104 (quando as lojas do back-end não estão no ar)
	@$(TPY) sandbox-stores/hostile/kit/hostile_server.py --port 8104

hostile-attacker: $(TPY)  ## controle/atacante em :8105 (quando :8104 é a loja do back-end com o plugin)
	@HOSTILE_ROLE=attacker HOSTILE_ALT_ORIGIN=http://localhost:8105 $(TPY) sandbox-stores/hostile/kit/hostile_server.py --port 8105

clean:
	@rm -rf security/reports sandbox-stores/hostile/.state
	@find tests sandbox-stores -name __pycache__ -not -path '*/.venv/*' -exec rm -rf {} +

docker-up:
	@docker compose up --build

docker-down:
	@docker compose down

docker-logs:
	@docker compose logs -f --tail=200
