"""Auto-teste dos detectores usados pela suíte (falso negativo aqui = vazamento não detectado)."""
from lib.canaries import (CANARY_CPF, CANARY_CPF_FMT, CANARY_PAN, CANARY_STREET, find_cpfs, find_pans, luhn_ok,
                          scan_text)


def test_canaries_are_valid_test_values():
    assert luhn_ok(CANARY_PAN) and CANARY_PAN.startswith("400000")
    assert find_cpfs(CANARY_CPF) and find_cpfs(CANARY_CPF_FMT)


def test_pan_detected_with_separators():
    for s in (CANARY_PAN, "4000 0073 1928 4656", "4000-0073-1928-4656"):
        assert find_pans(f"x {s} y")


def test_no_false_positive_on_ids_and_hashes():
    assert not find_pans("ts=1734790000000 order=MO-1A2B3C4D")
    assert not find_pans("a" * 64)
    assert not find_cpfs("12345678901")  # dígitos verificadores inválidos


def test_scan_finds_pii_case_and_accent_insensitive():
    kinds = {f.kind for f in scan_text("entregar na RUA CANARIO SENTINELA 4242", "t")}
    assert "PII" in kinds
    kinds = {f.kind for f in scan_text('{"cvv": "917"}', "t")}
    assert "CVV" in kinds
    assert scan_text(CANARY_STREET, "t")
