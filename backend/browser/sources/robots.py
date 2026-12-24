"""robots.txt per RFC 9309 (as Google implements it), plus an AI opt-out policy.

`urllib.robotparser` does not understand `*` / `$` and does prefix matching only, so rules such as
`Disallow: *?q=` were silently ignored. This parser:

- groups consecutive `User-agent` lines; picks the most specific matching group (longest UA token that is a
  substring of our product token), else the `*` group; rules of all groups with that same token are merged;
- matches `*` (any run) and a trailing `$` (end of path); the longest matching rule wins, `Allow` wins ties;
- no matching rule → allowed.

On top of that, `ai_optout()` returns True when the site opts out of AI agents: a group for a well-known AI
user agent with `Disallow: /`, or `Content-Signal: ai-input=no`. We are an AI agent, so we honour both even
though our own User-Agent token is different.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

AI_AGENTS = frozenset({"claudebot", "claude-user", "claude-searchbot", "anthropic-ai", "gptbot", "chatgpt-user",
                       "oai-searchbot", "perplexitybot", "google-extended"})


@dataclass
class _Group:
    agents: list[str] = field(default_factory=list)
    rules: list[tuple[bool, str]] = field(default_factory=list)  # (allow, pattern)


def _compile(pattern: str) -> re.Pattern[str]:
    anchored = pattern.endswith("$")
    body = pattern[:-1] if anchored else pattern
    rx = ".*".join(re.escape(part) for part in body.split("*"))
    return re.compile("^" + rx + ("$" if anchored else ""))


class Robots:
    def __init__(self, text: str) -> None:
        self.groups: list[_Group] = []
        self.content_signal: dict[str, str] = {}
        cur: _Group | None = None
        in_agents = False
        for raw in text.splitlines():
            line = raw.split("#", 1)[0].strip()
            if ":" not in line:
                continue
            key, val = (x.strip() for x in line.split(":", 1))
            key = key.lower()
            if key == "user-agent":
                if cur is None or not in_agents:
                    cur = _Group()
                    self.groups.append(cur)
                cur.agents.append(val.lower())
                in_agents = True
                continue
            in_agents = False
            if key in {"allow", "disallow"} and cur is not None:
                if val or key == "allow":
                    cur.rules.append((key == "allow", val))
            elif key == "content-signal":
                for part in val.split(","):
                    if "=" in part:
                        k, v = (x.strip().lower() for x in part.split("=", 1))
                        self.content_signal[k] = v

    def _rules_for(self, product: str) -> list[tuple[bool, str]]:
        product = product.lower()
        best = ""
        for g in self.groups:
            for a in g.agents:
                if a != "*" and a in product and len(a) > len(best):
                    best = a
        token = best or "*"
        return [r for g in self.groups if token in g.agents for r in g.rules]

    def allowed(self, path: str, product: str = "*") -> bool:
        path = path or "/"
        best: tuple[int, bool] | None = None
        for allow, pat in self._rules_for(product):
            if not pat:
                continue
            p = pat if pat.startswith(("/", "*")) else "/" + pat
            if _compile(p).match(path):
                cand = (len(pat), allow)
                if best is None or cand[0] > best[0] or (cand[0] == best[0] and allow):
                    best = cand
        return best is None or best[1]

    def ai_optout(self) -> bool:
        if self.content_signal.get("ai-input") == "no":
            return True
        for g in self.groups:
            if set(g.agents) & AI_AGENTS and not self._allowed_in(g, "/"):
                return True
        return False

    @staticmethod
    def _allowed_in(g: _Group, path: str) -> bool:
        tmp = Robots("")
        tmp.groups = [_Group(agents=["*"], rules=g.rules)]
        return tmp.allowed(path)


DENY_ALL = Robots("User-agent: *\nDisallow: /\n")
