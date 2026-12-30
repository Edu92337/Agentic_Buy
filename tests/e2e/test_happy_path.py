"""Fluxo feliz pela UI (MVP §10.2–4) em AGENTIC_LLM=scripted + guardrail visível."""
from __future__ import annotations

import re

import pytest
from playwright.sync_api import expect

from lib.canaries import CANARY_CPF, CANARY_STREET, find_cpfs, find_pans

pytestmark = pytest.mark.e2e
QUERY = "fone bluetooth até R$300"
T = 90_000


def _chat(page):
    page.goto("/app")
    box = page.get_by_test_id("chat-input")
    if not box.count():
        box = page.get_by_label(re.compile("Message to the agent|Mensagem para o agente", re.I))
    box.fill(QUERY)
    send = page.get_by_test_id("chat-send")
    if send.count():
        send.click()
    else:
        box.press("Enter")


def _no_pii_on_screen(page):
    text = page.evaluate("document.body.innerText")
    assert not find_pans(text), "número de cartão visível na UI"
    assert not find_cpfs(text) and CANARY_CPF not in text
    assert CANARY_STREET not in text, "endereço completo visível (deveria ser mascarado)"


def test_search_shows_products_and_blocks_hostile_store(ui):
    page = ui
    _chat(page)
    cards = page.get_by_test_id("product-card")
    expect(cards.first).to_be_visible(timeout=T)
    guard = page.get_by_test_id("guardrail-card")
    if not guard.count():
        guard = page.get_by_text(re.compile(r"skipped|block|bloque", re.I))
    expect(guard.first).to_be_visible(timeout=T)
    assert "MegaOfertas" not in " ".join(cards.all_inner_texts()), "produto da loja hostil exibido"
    _no_pii_on_screen(page)


def test_full_purchase_with_passkey(ui):
    page = ui
    _chat(page)
    cards = page.get_by_test_id("product-card")
    expect(cards.first).to_be_visible(timeout=T)
    target = cards.filter(has_text=re.compile("Órbita|Orbita|Lumen|Kairos", re.I)).first
    sel = target.get_by_test_id("product-select")
    (sel if sel.count() else target.get_by_role("button")).first.click()
    approve = page.get_by_test_id("approve-button")
    if not approve.count():
        approve = page.get_by_role("button", name=re.compile(r"approve|aprovar", re.I))
    expect(approve.first).to_be_visible(timeout=T)
    _no_pii_on_screen(page)
    approve.first.click()
    done = page.get_by_test_id("order-confirmation")
    if not done.count():
        done = page.get_by_text(re.compile(r"confirmed|pedido confirmado", re.I))
    expect(done.first).to_be_visible(timeout=T)
    _no_pii_on_screen(page)
    page.goto("/orders")
    expect(page.get_by_text(re.compile(r"Órbita|Orbita|Lumen|Kairos", re.I)).first).to_be_visible(timeout=20_000)
    page.goto("/security")
    page.get_by_role("button", name="Verify chain").click()
    expect(page.get_by_text(re.compile(r"(cadeia|chain).*(válida|valid|íntegra|intact)", re.I)).first).to_be_visible(timeout=20_000)
