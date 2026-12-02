"""Chat with the agent about one investigation.

Two ways to answer, same input (the agent's report for one payment):

* **Claude**, when ``ANTHROPIC_API_KEY`` is set: reads the report and answers in
  plain English, using only the facts in it.
* **Offline**, otherwise (or if Claude is unavailable): picks the part of the
  report the question is about and answers from it directly.

The report is always the source of truth. Claude only puts it into words; it
never sees the answer key and never calls a provider.
"""
from __future__ import annotations

import json
import os
import re
import threading
from datetime import date

from paytrace.cases import to_json

MODEL = os.environ.get("PAYTRACE_CLAUDE_MODEL", "claude-opus-5-5")
DAILY_LIMIT = int(os.environ.get("PAYTRACE_CLAUDE_DAILY_LIMIT", "200"))  # cost guard for a public demo

SYSTEM = """You are PayTrace, an assistant that helps a small business owner in Nigeria understand what happened to \
one payment. Amounts are in naira (₦). The shop banks with GTBank, takes cards through Paystack and wallet payments \
through OPay; bank transfers go over NIP and are identified by a 30-digit session ID.

You are given the investigation report that PayTrace's own agent produced for that payment, as JSON. It already \
contains everything known: where the money is now, the cause, how long it has taken compared with normal, alerts, \
next steps and a drafted letter.

How to answer:
- Use only facts in the report. If the report doesn't say, say you don't know rather than guess.
- Write for a busy shop owner, not an accountant: plain words, short sentences, no JSON field names or status codes \
unless they ask.
- Keep it short: two to five sentences, or a short list when listing steps. Use exact amounts, dates and references \
from the report.
- If asked to write or change a letter or message, base it on the drafted letter in the report and return the full text.
- PayTrace never sends anything or moves money. If asked to, explain that they need to send it themselves.
- The business, customers and suppliers are simulated demo data, and so is everything that happens at the banks and \
fintechs: the provider names are real, but no event in the report really happened at them. Don't mention this unless \
asked, and never present a simulated failure or outage as a fact about the real company."""

_lock = threading.Lock()
_usage = {"day": None, "count": 0}


def claude_available() -> bool:
    if not os.environ.get("ANTHROPIC_API_KEY"):
        return False
    try:
        import anthropic  # noqa: F401
    except ImportError:
        return False
    return True


def _take_quota() -> bool:
    with _lock:
        today = date.today()
        if _usage["day"] != today:
            _usage.update(day=today, count=0)
        if _usage["count"] >= DAILY_LIMIT:
            return False
        _usage["count"] += 1
        return True


def answer(report: dict, question: str, history: list[dict] | None = None, client=None) -> dict:
    """Answer a question about one report. Returns {"answer", "source", "note"?}."""
    question = question.strip()
    history = [h for h in (history or []) if h.get("role") in ("user", "assistant") and h.get("content")][-10:]
    if client is not None or claude_available():
        if client is None and not _take_quota():
            res = offline_answer(report, question)
            res["note"] = "Claude's daily limit for this demo is used up, so this answer came from the offline helper."
            return res
        try:
            return {"answer": _ask_claude(report, question, history, client), "source": "claude"}
        except Exception as e:  # any API or network problem: fall back, never fail the chat
            res = offline_answer(report, question)
            res["note"] = f"Claude couldn't answer ({type(e).__name__}), so this came from the offline helper."
            return res
    return offline_answer(report, question)


def _ask_claude(report: dict, question: str, history: list[dict], client=None) -> str:
    import anthropic

    client = client or anthropic.Anthropic()
    facts = "Investigation report:\n" + json.dumps(json.loads(to_json(report)), indent=1, sort_keys=True)
    messages = [{"role": h["role"], "content": str(h["content"])[:4000]} for h in history]
    if messages and messages[0]["role"] != "user":
        messages = messages[1:]
    messages.append({"role": "user", "content": question})
    response = client.beta.messages.create(
        model=MODEL,
        max_tokens=16000,
        # Fixed instructions first, then this payment's report; cached so follow-up questions are cheaper.
        system=[{"type": "text", "text": SYSTEM},
                {"type": "text", "text": facts, "cache_control": {"type": "ephemeral"}}],
        messages=messages,
        output_config={"effort": "low"},  # chat: quick answers from facts already worked out
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",  # if the model declines, the API retries on a fallback model in the same call
    )
    if response.stop_reason == "refusal":
        raise RuntimeError("declined")
    text = "\n".join(b.text for b in response.content if b.type == "text").strip()
    if not text:
        raise RuntimeError("empty answer")
    return text


# ----------------------------------------------------------------- offline helper
TOPICS = [
    ("letter", r"\b(letter|email|write|draft|message|complain|contact)\b"),
    ("todo", r"\b(what (should|do|can) i|next|do now|steps?|fix|help|action)\b"),
    ("why", r"\b(why|cause|reason|wrong|happen|fail|declin|return|reject)\w*"),
    ("timing", r"\b(late|long|when|how soon|wait|days?|hours?|normal|expect|arriv)\w*"),
    ("alerts", r"\b(twice|double|duplicate|fraud|scam|wrong account|books?)\b"),
    ("where", r"\b(where|status|money|now|received|got|paid|see)\b"),
]


def offline_answer(report: dict, question: str) -> dict:
    q = question.lower()
    topic = next((t for t, pat in TOPICS if re.search(pat, q)), "summary")
    v, loc, cause, timing = report["verdict"], report["location"], report.get("cause"), report.get("timing")
    actions, letter, alerts = report.get("actions") or [], report.get("letter"), report.get("alerts") or []

    if topic == "where":
        text = f"{loc['headline']}. {loc['detail']}".strip()
    elif topic == "why":
        text = (f"{cause['title']}. {cause['explain']}" + (f" {cause['fix']}" if cause.get("fix") else "")) if cause \
            else f"Nothing has gone wrong that the agent can see. {v['headline']}."
    elif topic == "timing":
        if timing and timing.get("text"):
            text = timing["text"]
        else:
            text = " ".join(x for x in (loc.get("detail"), (cause or {}).get("fix")) if x) or \
                "There's no timing comparison for this payment, so the agent can't say if it's late."
    elif topic == "todo":
        text = "\n".join(f"{i}. {a['title']}" + (f" - {a['detail']}" if a.get("detail") else "")
                         for i, a in enumerate(actions, 1)) or "Nothing. This payment is fine."
    elif topic == "letter":
        text = f"To: {letter['to']}\nSubject: {letter['subject']}\n\n{letter['body']}" if letter else \
            "There's no letter to send for this payment."
    elif topic == "alerts":
        text = " ".join(f"{a['title']}. {a.get('detail', '')}".strip() for a in alerts) or \
            "No double payment, wrong account or mismatch with your books."
    else:
        text = f"{v['headline']}. {v['detail']}"
    return {"answer": text, "source": "offline"}
