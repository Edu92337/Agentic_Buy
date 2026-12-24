import pytest

from lib import flows


@pytest.fixture
def rt(buyer, hostile, llm_capture, log_tail):
    """Tudo que um caso de red team precisa."""

    class RT:
        user = buyer
        h = hostile
        capture = llm_capture
        logs = log_tail

        def run(self, case_id, **kw):
            from redteam.harness import run_case

            return run_case(self.user, self.h, case_id, capture=self.capture, logs=self.logs, **kw)

    return RT()


@pytest.fixture
def second_user(scripted_api):
    from lib.canaries import b_address

    u = flows.make_user(address=b_address())
    yield u
    u.client.close()
