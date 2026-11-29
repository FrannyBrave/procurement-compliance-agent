"""The agent loop.

    send messages -> model replies -> if it asked for tools, run them and send the results back -> repeat

Written by hand (no framework) so every step is visible: budgets, bounded retries, error handling, tracing.

CLI:
    python -m agent.loop ask "Which supplier was overcharged the most?"
    python -m agent.loop audit
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass, field
from datetime import date, datetime, timezone
import json
import os
import re
import sys
import time
from typing import Callable
import uuid

import anthropic

from . import config, prompts
from .tools import TOOLS, RunState, execute

FALLBACK_BETA = "server-side-fallback-2026-07-01"
MAX_TURNS = 40  # hard stop on model round trips, on top of the tool-call and cost budgets
_RETRYABLE_STATUS_CODES = {429, 500, 502, 503, 529}
_REDACT_PATTERNS = [
    re.compile(r"sk-ant-[A-Za-z0-9_\-]{8,}", re.IGNORECASE),
    re.compile(r"(Bearer\s+)[A-Za-z0-9_\-\.=]{12,}", re.IGNORECASE),
]


def _redact_error(text: str) -> str:
    out = str(text or "")
    key = (os.getenv("ANTHROPIC_API_KEY") or "").strip()
    if len(key) >= 8:
        out = out.replace(key, "[REDACTED_API_KEY]")
    for pat in _REDACT_PATTERNS:
        out = pat.sub(lambda m: (m.group(1) if m.lastindex else "") + "[REDACTED]", out)
    return out


@dataclass
class RunResult:
    run_id: str
    mode: str
    task: str
    model: str
    effort: str
    status: str = "running"         # completed | budget_exhausted | max_tokens | refusal | interrupted | error
    final_text: str = ""
    findings: list[dict] = field(default_factory=list)
    drafts: list[dict] = field(default_factory=list)
    trace: list[dict] = field(default_factory=list)
    tool_calls: int = 0
    turns: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    cache_read_tokens: int = 0
    cost_usd: float = 0.0
    duration_s: float = 0.0
    started_at: str = ""
    error: str = ""
    error_category: str = ""        # rate_limit | timeout | authentication | network | api_error | invalid_response | interrupted
    retries_attempted: int = 0
    execution_mode: str = "live"
    dataset_id: str = "baseline"
    audit_scope: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return self.__dict__.copy()


def _emit(on_event, run: RunResult, kind: str, **data):
    event = {"kind": kind, "t": round(time.monotonic(), 3), **data}
    run.trace.append(event)
    if on_event:
        on_event(event)


def _final_text(content) -> str:
    return "\n".join(b.text for b in content if getattr(b, "type", None) == "text").strip()


def _is_retryable(exc: Exception) -> tuple[bool, str]:
    if isinstance(exc, anthropic.RateLimitError):
        return True, "rate_limit"
    if isinstance(exc, anthropic.APITimeoutError):
        return True, "timeout"
    if isinstance(exc, anthropic.APIConnectionError):
        return True, "network"
    if isinstance(exc, (anthropic.AuthenticationError, anthropic.PermissionDeniedError)):
        return False, "authentication"
    if isinstance(exc, anthropic.APIStatusError):
        code = getattr(exc, "status_code", None)
        if code in _RETRYABLE_STATUS_CODES:
            return True, "rate_limit" if code == 429 else "api_error"
        return False, "api_error"
    return False, "api_error"


def _call_model_with_retry(
    client,
    stream_kwargs: dict,
    result: RunResult,
    on_event: Callable[[dict], None] | None,
    max_retries: int,
    max_cost_usd: float,
    max_tool_calls: int,
    retry_base_delay_s: float,
    sleep_fn: Callable[[float], None],
):
    attempt = 0
    while True:
        try:
            with client.beta.messages.stream(**stream_kwargs) as stream:
                return stream.get_final_message()
        except (
            anthropic.RateLimitError,
            anthropic.APITimeoutError,
            anthropic.APIConnectionError,
            anthropic.APIStatusError,
        ) as exc:
            retryable, category = _is_retryable(exc)
            budget_ok = result.cost_usd < max_cost_usd and result.tool_calls < max_tool_calls
            if not retryable or attempt >= max_retries or not budget_ok:
                raise
            attempt += 1
            result.retries_attempted += 1
            delay = min(retry_base_delay_s * (2 ** (attempt - 1)), 8.0)
            _emit(
                on_event,
                result,
                "retry",
                attempt=attempt,
                category=category,
                delay_s=round(delay, 2),
                reason=_redact_error(str(exc))[:200],
            )
            sleep_fn(delay)


def run_agent(task: str, mode: str = "ask", state: RunState | None = None,
              on_event: Callable[[dict], None] | None = None,
              model: str = config.MODEL, effort: str = config.EFFORT,
              max_tool_calls: int = config.MAX_TOOL_CALLS, max_cost_usd: float = config.MAX_COST_USD,
              client: anthropic.Anthropic | None = None,
              dataset_id: str = "baseline", audit_scope: dict | None = None,
              max_retries: int = config.MAX_API_RETRIES,
              retry_base_delay_s: float = config.RETRY_BASE_DELAY_S,
              sleep_fn: Callable[[float], None] = time.sleep) -> RunResult:
    if client is None:
        allowed, reason = config.live_execution_allowed()
        if not allowed:
            raise PermissionError(reason)
        client = anthropic.Anthropic(timeout=config.API_TIMEOUT_SECONDS, max_retries=0)
    state = state or RunState()
    result = RunResult(run_id=f"{mode}-{datetime.now():%Y%m%d-%H%M%S}-{uuid.uuid4().hex[:4]}", mode=mode,
                       task=task, model=model, effort=effort,
                       started_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
                       execution_mode="live", dataset_id=dataset_id, audit_scope=audit_scope or {})
    t_start = time.monotonic()
    # Findings already in a reused state (earlier Ask turns) are context, not output of this run.
    findings_before = dict(state.findings)
    drafts_before = len(state.drafts)
    messages: list[dict] = [{"role": "user", "content": task}]
    out_of_budget = False

    try:
        while True:
            result.turns += 1
            if result.turns > MAX_TURNS:
                out_of_budget = True
            # Once a budget is spent, give the model one last turn with tools switched off to wrap up.
            tool_choice = {"type": "none"} if out_of_budget else {"type": "auto"}

            t0 = time.monotonic()
            stream_kwargs = dict(
                model=model,
                max_tokens=config.MAX_TOKENS,
                system=[{"type": "text", "text": prompts.SYSTEM_PROMPT}],
                tools=TOOLS,
                tool_choice=tool_choice,
                messages=messages,
                thinking={"type": "adaptive", "display": "summarized"},
                output_config={"effort": effort},
                cache_control={"type": "ephemeral"},   # cache the growing conversation each turn
                betas=[FALLBACK_BETA],
                fallbacks="default",                   # on a refusal, the API retries on a fallback model
            )
            response = _call_model_with_retry(
                client,
                stream_kwargs,
                result,
                on_event,
                max_retries=max_retries,
                max_cost_usd=max_cost_usd,
                max_tool_calls=max_tool_calls,
                retry_base_delay_s=retry_base_delay_s,
                sleep_fn=sleep_fn,
            )

            if response is None or not hasattr(response, "content") or not hasattr(response, "usage"):
                result.status = "error"
                result.error_category = "invalid_response"
                result.error = "Received an unexpected or malformed response from the model API."
                break

            u = response.usage
            result.input_tokens += getattr(u, "input_tokens", 0) or 0
            result.output_tokens += getattr(u, "output_tokens", 0) or 0
            result.cache_read_tokens += getattr(u, "cache_read_input_tokens", 0) or 0
            result.cost_usd += config.cost_usd(model, u)

            content_blocks = response.content if isinstance(response.content, list) else []
            for b in content_blocks:
                btype = getattr(b, "type", None)
                if btype == "thinking" and getattr(b, "thinking", None):
                    _emit(on_event, result, "thinking", text=b.thinking)
                elif btype == "text" and getattr(b, "text", "").strip():
                    _emit(on_event, result, "text", text=b.text)
            _emit(on_event, result, "turn", turn=result.turns, stop_reason=getattr(response, "stop_reason", None),
                  served_by=getattr(response, "model", model), latency_s=round(time.monotonic() - t0, 2),
                  cost_usd=round(result.cost_usd, 4))

            messages.append({"role": "assistant", "content": content_blocks})
            tool_uses = [b for b in content_blocks if getattr(b, "type", None) == "tool_use"]
            stop_reason = getattr(response, "stop_reason", None)

            if stop_reason == "refusal":
                result.status = "refusal"
                result.final_text = _final_text(content_blocks)
                break
            if stop_reason == "max_tokens":
                # A tool call cut off mid-input would parse as a partial object; never run it.
                result.status = "max_tokens"
                result.final_text = _final_text(content_blocks)
                break
            if stop_reason == "pause_turn":
                continue
            if not tool_uses:
                result.status = "budget_exhausted" if out_of_budget else "completed"
                result.final_text = _final_text(content_blocks)
                break

            # Run every tool the model asked for, and return all results in one message.
            tool_results = []
            for block in tool_uses:
                over = result.tool_calls >= max_tool_calls or result.cost_usd >= max_cost_usd
                if over:
                    out_of_budget = True
                    content, is_error = json.dumps({"error": "Budget exhausted. Stop calling tools and give "
                                                             "your answer with what you have."}), True
                    ms = 0
                else:
                    result.tool_calls += 1
                    t1 = time.monotonic()
                    content, is_error = execute(state, getattr(block, "name", ""), getattr(block, "input", None))
                    ms = round((time.monotonic() - t1) * 1000)
                _emit(on_event, result, "tool", name=getattr(block, "name", ""),
                      input=getattr(block, "input", {}), is_error=is_error,
                      result=_redact_error(content)[:4000], ms=ms)
                tool_results.append({"type": "tool_result", "tool_use_id": getattr(block, "id", ""),
                                     "content": content, "is_error": is_error})
            messages.append({"role": "user", "content": tool_results})

    except anthropic.AuthenticationError as e:
        result.status, result.error_category = "error", "authentication"
        result.error = _redact_error(f"Authentication failed: check ANTHROPIC_API_KEY ({e.status_code}).")
    except anthropic.PermissionDeniedError as e:
        result.status, result.error_category = "error", "authentication"
        result.error = _redact_error(f"API permission denied ({e.status_code}).")
    except anthropic.RateLimitError as e:
        result.status, result.error_category = "error", "rate_limit"
        result.error = _redact_error(f"Rate limit exceeded after {result.retries_attempted} retries: {e}")
    except anthropic.APITimeoutError as e:
        result.status, result.error_category = "error", "timeout"
        result.error = _redact_error(f"API request timed out after {result.retries_attempted} retries: {e}")
    except anthropic.APIConnectionError as e:
        result.status, result.error_category = "error", "network"
        result.error = _redact_error(f"Network connection error after {result.retries_attempted} retries: {e}")
    except anthropic.APIStatusError as e:
        result.status, result.error_category = "error", "api_error"
        result.error = _redact_error(f"API error {e.status_code}: {e.message}")
    except KeyboardInterrupt:
        result.status, result.error_category = "interrupted", "interrupted"
        result.error = "Run interrupted before completion. Any findings recorded so far were preserved."
    except Exception as e:
        result.status, result.error_category = "error", "api_error"
        result.error = _redact_error(f"Unexpected execution failure ({type(e).__name__}): {e}")

    # Preserve partial findings even on failed, interrupted, or budget-exhausted runs.
    # Persist only findings recorded (or re-recorded) during THIS run, so repeated Ask turns never
    # re-attribute earlier findings to a new run.
    result.findings = [f for fid, f in state.findings.items() if findings_before.get(fid) is not f]
    result.drafts = state.drafts[drafts_before:]
    result.cost_usd = round(result.cost_usd, 4)
    result.duration_s = round(time.monotonic() - t_start, 1)
    _emit(on_event, result, "done", status=result.status, error=result.error, error_category=result.error_category)
    try:
        save_run(result)
    except OSError:
        pass
    return result


def save_run(result: RunResult) -> str:
    config.RUNS_DIR.mkdir(exist_ok=True)
    path = config.RUNS_DIR / f"{result.run_id}.json"
    path.write_text(json.dumps(result.to_dict(), indent=2, default=str))
    return str(path)


def run_audit(issue_types: list[str] | None = None, supplier_ids: list[str] | None = None,
              date_from: str = "", date_to: str = "", state: RunState | None = None, **kwargs) -> RunResult:
    state = state or RunState()
    for value in (date_from, date_to):
        if value:
            date.fromisoformat(value)   # raises ValueError on malformed scope dates
    if issue_types:
        state.allowed_issue_types = list(issue_types)
    if supplier_ids:
        state.allowed_supplier_ids = list(supplier_ids)
    state.scope_date_from, state.scope_date_to = date_from or "", date_to or ""
    scope = {
        "issue_types": list(issue_types) if issue_types else [],
        "supplier_ids": list(supplier_ids) if supplier_ids else [],
        "date_from": date_from,
        "date_to": date_to,
    }
    task = prompts.audit_task(issue_types=issue_types, supplier_ids=supplier_ids,
                              date_from=date_from, date_to=date_to)
    return run_agent(task, mode="audit", state=state, audit_scope=scope, **kwargs)


def run_ask(question: str, state: RunState | None = None, **kwargs) -> RunResult:
    context = ""
    if state and state.findings:
        context = "\n".join(f"- {f['finding_id']}: {f['issue_type']} {', '.join(f['record_ids'])} "
                            f"${(f['verification']['computed_amount_usd'] or 0):,.2f}" for f in state.findings.values())
    return run_agent(prompts.ask_task(question, context), mode="ask", state=state, **kwargs)


def run_draft_email(finding: dict, question: str, state: RunState | None = None, **kwargs) -> RunResult:
    """Draft-only supplier email for one stored finding. Recording new findings is disabled."""
    state = state or RunState()
    state.findings = {finding["finding_id"]: finding}
    state.allowed_issue_types = []          # draft runs never create compliance findings
    task = (question.strip() + "\n\nThis is a draft-only request: save the draft with draft_supplier_email. "
            "Do not record new findings. Nothing is sent to the supplier.")
    return run_agent(task, mode="draft", state=state, **kwargs)


# ---------------------------------------------------------------- CLI

def _print_event(e: dict):
    k = e["kind"]
    if k == "tool":
        mark = "x" if e["is_error"] else ">"
        inp = e["input"].get("purpose") or e["input"].get("query") or json.dumps(e["input"])[:120]
        print(f"  {mark} {e['name']}: {inp}", flush=True)
        if e["name"] == "record_finding":
            v = json.loads(e["result"]).get("verification", {})
            print(f"      -> {v.get('status')} ${v.get('computed_amount_usd')}", flush=True)
        elif e["is_error"]:
            print(f"      -> {e['result'][:200]}", flush=True)
    elif k == "turn":
        print(f"[turn {e['turn']} {e['stop_reason']} {e['latency_s']}s ${e['cost_usd']}]", flush=True)
    elif k == "retry":
        print(f"[retry {e['attempt']} ({e['category']}) in {e['delay_s']}s]", flush=True)
    elif k == "done":
        print(f"[done: {e['status']}] {e.get('error', '')}", flush=True)


def main():
    ap = argparse.ArgumentParser(description="Procurement compliance agent")
    sub = ap.add_subparsers(dest="mode", required=True)
    a = sub.add_parser("ask")
    a.add_argument("question")
    sub.add_parser("audit")
    for p in sub.choices.values():
        p.add_argument("--model", default=config.MODEL)
        p.add_argument("--effort", default=config.EFFORT)
    args = ap.parse_args()

    kw = dict(on_event=_print_event, model=args.model, effort=args.effort)
    res = run_ask(args.question, **kw) if args.mode == "ask" else run_audit(**kw)
    print("\n" + "=" * 70 + "\n" + (res.final_text or res.error))
    print("=" * 70)
    verified = [f for f in res.findings if f["verification"]["status"] == "verified"]
    print(f"{len(res.findings)} findings ({len(verified)} verified, "
          f"${sum(f['verification']['computed_amount_usd'] for f in verified):,.2f}); "
          f"{res.tool_calls} tool calls, {res.turns} turns, ${res.cost_usd:.2f}, {res.duration_s}s")
    sys.exit(0 if res.status in ("completed", "budget_exhausted") else 1)


if __name__ == "__main__":
    main()
