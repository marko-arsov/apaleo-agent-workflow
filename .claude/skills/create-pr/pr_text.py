#!/usr/bin/env python3
"""Title + PR-body helpers for /create-pr. Links are filled in the shell, not by the LLM."""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

LINEAR_RE = re.compile(r"https://linear\.app/[^\s)>\"]+")
H1_RE = re.compile(r"^#\s+(.+)$", re.M)
PRODUCT_PLAN_RE = re.compile(r"\s+[—–-]\s+Product Plan\s*$", re.I)
_PROCESS_LABEL = (
    r"(?:"
    r"prompt(?:\s+(?:and|&)\s+(?:research|decisions))?"
    r"|decisions(?:\s+and\s+research)?"
    r"|request(?:\s*,\s*research)?(?:\s*,\s*decisions|\s+(?:&|and)\s+decisions)"
    r"|product(?:\s+(?:plan|behaviour|behavior))?"
    r"|specify handoff"
    r")"
)
PROCESS_SUFFIX_RE = re.compile(rf"\s+[—–-]\s+{_PROCESS_LABEL}\s*$", re.I)
GENERIC_CORE_RE = re.compile(rf"^{_PROCESS_LABEL}$", re.I)
LINEAR_TITLE_RE = re.compile(r"""Linear\s+[A-Z]+-\d+\s+["“]([^"”]+)["”]""")
SUMMARY_RE = re.compile(
    r"\*\*Summary\*\*\s*:?\s*\n+(.*?)(?=\n\*\*Details\*\*|\n## Checklist|\Z)",
    re.S | re.I,
)
DETAILS_RE = re.compile(
    r"\*\*Details\*\*\s*:?\s*\n+(.*?)(?=\n## Checklist|\Z)",
    re.S | re.I,
)


def section(text: str, heading: str) -> str:
    """Return the body of a level-two Markdown section, without its heading."""
    pattern = re.compile(
        rf"^##\s+{re.escape(heading)}\s*$\n(.*?)(?=^##\s+|\Z)", re.M | re.S | re.I
    )
    match = pattern.search(text or "")
    return match.group(1).strip() if match else ""


END_MARKER = "<!-- create-pr:end -->"
_END_MARKERS = (END_MARKER, "<!-- draft-pr:end -->")


def _paragraphs(text: str) -> list[str]:
    """Join wrapped prose. Skip headings, tables, quotes, and bullets."""
    paragraphs: list[str] = []
    current: list[str] = []
    for line in (text or "").splitlines():
        stripped = line.strip()
        if not stripped:
            if current:
                paragraphs.append(" ".join(current))
                current = []
            continue
        if stripped.startswith(("#", "|", "-", "*", ">", "<!--")):
            if current:
                paragraphs.append(" ".join(current))
                current = []
            continue
        current.append(stripped)
    if current:
        paragraphs.append(" ".join(current))
    return paragraphs


def _sentences(text: str, count: int = 2) -> str:
    paragraphs = _paragraphs(text)
    if not paragraphs:
        return ""
    pieces = [piece for piece in re.split(r"(?<=[.!?])\s+(?=[A-Z])", paragraphs[0]) if piece]
    if len(pieces) <= count + 1 and len(paragraphs[0]) <= 500:
        return paragraphs[0]
    return " ".join(pieces[:count]).strip()


def why_text(product: str, title: str) -> str:
    """Two sentences of the plan outcome. Scope lists and acceptance criteria stay out."""
    for heading in (
        "Observable outcome",
        "Outcome",
        "Product Summary",
        "Goal and Expected Outcome",
    ):
        prose = _sentences(section(product, heading), 2)
        if prose:
            return prose
    core = re.sub(r"^[A-Z]+-\d+\s+", "", (title or "")).strip().rstrip(".")
    return f"{core}." if core else "Implements the approved change."


def _test_files(implementation: str) -> list[str]:
    names: list[str] = []
    for line in section(implementation, "Tests").splitlines():
        if not line.strip().startswith("|"):
            continue
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        if not cells or cells[0].lower() in {"ac", ""} or set(cells[0]) <= {"-", ":", " "}:
            continue
        for cell in cells:
            match = re.search(r"([\w.]+\.cs)\b", cell)
            if match and match.group(1) not in names:
                names.append(match.group(1))
                break
    return names[:2]


def _no_e2e_reason(implementation: str) -> str:
    match = re.search(r"^No E2E:\s*(.+)$", implementation or "", re.M | re.I)
    if not match:
        return ""
    reason = re.split(r"[;.]", match.group(1).strip())[0].strip()
    if re.search(r"product\.md|implementation\.md|\bplan\b", reason, re.I):
        return ""
    return reason


def tested_line(e2e: str, implementation: str) -> str:
    files = _test_files(implementation)
    if len(files) == 1:
        unit = f"Unit tests in `{files[0]}`"
    elif len(files) == 2:
        unit = f"Unit tests in `{files[0]}` and `{files[1]}`"
    else:
        unit = "Unit tests"
    e2e = (e2e or "").strip()
    reason = _no_e2e_reason(implementation)
    if e2e in {"", "N/A", "N/A — no e2e changes"}:
        if reason:
            return f"{unit}. No end-to-end tests: {reason}."
        return f"{unit}. No end-to-end tests."
    if e2e == "this PR":
        return f"{unit}, and the end-to-end tests in this pull request."
    if e2e.lower().startswith("this pr;"):
        rest = e2e.split(";", 1)[1].strip()
        return f"{unit}, and the end-to-end tests in this pull request. Payment: {rest}."
    if e2e.startswith("http"):
        return f"{unit}. End-to-end: {e2e}."
    if e2e.startswith("[link"):
        return f"{unit}. The end-to-end pull request link is added once that pull request exists."
    return f"{unit}. End-to-end: {e2e}."


def risks_text(product: str, implementation: str, sql: str) -> str:
    apply = section(product, "Production apply") or section(implementation, "Production apply")
    if not apply:
        for text in (product, implementation):
            match = re.search(r"^\*\*Production apply:\*\*\s*(.+)$", text or "", re.M)
            if match:
                apply = match.group(1).strip()
                break
    prose = _sentences(apply, 2) or _sentences(section(product, "Rollout"), 2)
    if prose:
        return prose
    if (sql or "").strip():
        return "This includes a database migration. Reverting the pull request does not undo it."
    return "None"


def linear_block(related: str) -> str:
    related = (related or "").strip()
    if not related or "link to GH issue" in related:
        return "Linear: None"
    parts = re.split(r"\s+[—–-]\s+", related, maxsplit=1)
    lines = [f"Linear: {parts[0]}"]
    if len(parts) == 2 and parts[1].strip():
        lines.append(f"Also: {parts[1].strip().rstrip('.')}.")
    return "\n".join(lines)


def _read(path: str) -> str:
    p = Path(path) if path else Path()
    return p.read_text(encoding="utf-8", errors="replace") if path and p.is_file() else ""


def first_h1(text: str) -> str:
    m = H1_RE.search(text or "")
    return (m.group(1) if m else "").strip()


def issue_name(prompt: str, product: str) -> str:
    """Use an optional label from the plan heading without assuming its prefix or format."""
    heading = PRODUCT_PLAN_RE.sub("", first_h1(prompt) or first_h1(product)).strip()
    match = re.match(r"^(.+?)\s+(?:—|–|-)\s+.+$", heading)
    return match.group(1).strip() if match else ""


def linear_url(*texts: str) -> str:
    for text in texts:
        m = LINEAR_RE.search(text or "")
        if m:
            return m.group(0).rstrip(".,;")
    return ""


def related_value(issue: str, linear: str, extra: str = "") -> str:
    if issue and linear:
        base = f"[{issue}]({linear})"
    elif issue:
        base = issue
    elif linear:
        base = f"[issue]({linear})"
    else:
        base = "[link to GH issue]"
    extra = extra.strip()
    return f"{base} — {extra}" if extra else base


def _feature_core(heading: str, issue: str) -> str:
    """Drop process headings such as 'Prompt and research' or 'Product'."""
    raw = (heading or "").strip()
    while True:
        nxt = PROCESS_SUFFIX_RE.sub("", raw).strip()
        nxt = PRODUCT_PLAN_RE.sub("", nxt).strip()
        if nxt == raw:
            break
        raw = nxt
    if issue:
        raw = re.sub(rf"^{re.escape(issue)}\s+[—–-]\s*", "", raw, flags=re.I).strip()
    raw = re.sub(r"\s+", " ", raw).strip(" —–-")
    if not raw or GENERIC_CORE_RE.fullmatch(raw) or (issue and raw.lower() == issue.lower()):
        return ""
    return raw


def _request_summary(prompt: str) -> str:
    quoted = LINEAR_TITLE_RE.search(prompt or "")
    if quoted:
        return re.sub(r"\s+", " ", quoted.group(1)).strip()
    for line in section(prompt, "Request").splitlines():
        line = line.strip().lstrip("-").strip()
        if not line or line.startswith(("#", "|", "http")) or line.lower().startswith("linear "):
            continue
        sentence = re.split(r"(?<=[.!?])\s+", line)[0].split(",")[0].strip()
        return sentence[:110].rstrip()
    return ""


def _core_summary(issue: str, prompt: str, product: str) -> str:
    for text in (prompt, product):
        core = _feature_core(first_h1(text), issue)
        if core:
            return core
    return _request_summary(prompt) or "Update"


def explicit_migration_title(issue: str, *texts: str) -> str:
    """Use a plan-stated `[DB-MIGRATION] <issue> <summary>` title for this PR.

    A mention of another slice (`PR1 (...)` is merged) is not this PR's title.
    """
    if not issue:
        return ""
    pattern = re.compile(rf"`\[DB-MIGRATION\]\s+{re.escape(issue)}\s+([^`]+)`")
    for text in texts:
        for match in pattern.finditer(text or ""):
            line_end = text.find("\n", match.end())
            line = text[text.rfind("\n", 0, match.start()) + 1 : line_end if line_end != -1 else None]
            if re.search(r"\bPR\d+\b", line, re.I) and not re.search(
                r"this (?:plan|PR)|One PR", line, re.I
            ):
                continue
            summary = re.sub(r"\s+", " ", match.group(1)).strip().rstrip(".")
            if summary:
                return f"[DB-MIGRATION] {issue} {summary}"
    return ""


def derive_title(issue: str, prompt: str, product: str, repo: str, implementation: str = "") -> str:
    if repo == "apaleo":
        explicit = explicit_migration_title(issue, implementation, product, prompt)
        if explicit:
            return explicit
    core = _core_summary(issue, prompt, product)
    prefix = f"{issue} " if issue else ""
    if repo == "development":
        rest = re.sub(r"^(Add|Implement|Introduce)\s+", "", core, flags=re.I)
        if not re.search(r"\bE2E\b", core, re.I):
            core = f"Cover {rest} in E2E"
        return f"{prefix}{core}".strip()
    if repo == "identity":
        if not re.search(r"identity|catalog|permission", core, re.I):
            core = f"Identity catalog for {core}"
        return f"{prefix}{core}".strip()
    return f"{prefix}{core}".strip()


def extract_summary_details(text: str) -> tuple[str, str]:
    summary = ""
    details = ""
    sm = SUMMARY_RE.search(text or "")
    dm = DETAILS_RE.search(text or "")
    if sm:
        summary = sm.group(1).strip()
    if dm:
        details = dm.group(1).strip()
    if summary or details:
        return summary, details
    stripped = (text or "").strip()
    return stripped, ""


def assemble_body(why: str, tested: str, risks: str, related: str, trailing: str = "") -> str:
    why = (why or "").strip() or "Implements the approved change."
    tested = (tested or "").strip() or "Unit tests."
    risks = (risks or "").strip() or "None"
    parts = [
        "## What and why",
        linear_block(related),
        "",
        why,
        "",
        "## How it was tested",
        "",
        tested,
        "",
        "## Risks and announcements",
        "",
        risks,
    ]
    if trailing.strip():
        parts.extend(["", trailing.strip()])
    parts.extend(["", END_MARKER, ""])
    return "\n".join(parts)


def assemble_product_body(
    product: str,
    title: str,
    related: str,
    e2e: str,
    implementation: str = "",
    sql: str = "",
) -> str:
    script = (sql or "").strip()
    trailing = f"```sql\n{script}\n```" if script else ""
    return assemble_body(
        why_text(product, title),
        tested_line(e2e, implementation),
        risks_text(product, implementation, sql),
        related,
        trailing,
    )


def _preserved_suffix(body: str) -> str:
    body = body or ""
    for marker in _END_MARKERS:
        if marker in body:
            return body.split(marker, 1)[1].strip()
    for token in ("## Restored tests", "## Test edits kept"):
        index = body.find(token)
        if index != -1:
            return body[index:].strip()
    comment = re.search(r"<!--(?!\s*(?:create-pr|draft-pr):end\s*-->)", body)
    if comment:
        return body[comment.start() :].strip()
    return ""


def refresh_generated_body(
    body: str,
    product: str,
    title: str,
    related: str,
    e2e: str,
    implementation: str = "",
    sql: str = "",
) -> str:
    """Rewrite the generated sections. Keep a CodeRabbit summary or a test-judge note."""
    canonical = assemble_product_body(product, title, related, e2e, implementation, sql).rstrip()
    suffix = _preserved_suffix(body)
    if suffix:
        return f"{canonical}\n\n{suffix}\n"
    return canonical + "\n"


def patch_links(body: str, related: str, e2e: str) -> str:
    body = re.sub(
        r"(## What and why\n)(?:Linear:.*\n(?:Also:.*\n)?)?",
        rf"\1{linear_block(related)}\n",
        body or "",
        count=1,
    )
    tested = tested_line(e2e, "")
    return re.sub(
        r"(## How it was tested\n\n)(.*?)(\n## Risks and announcements)",
        rf"\1{tested}\3",
        body,
        count=1,
        flags=re.S,
    )


def title_needs_replace(current: str, issue: str, wanted: str) -> bool:
    cur = (current or "").strip()
    want = (wanted or "").strip()
    if not cur:
        return True
    if issue and re.fullmatch(rf"{re.escape(issue)}(?:\s+#\d+)?", cur, re.I):
        return True
    return cur != want and bool(want)


def _self_test() -> int:
    prompt = "# HC-3331 — Add PUT /events/{id}\n\n| Linear | [HC-3331](https://linear.app/apaleocom/issue/HC-3331/add-put-eventsid) |\n"
    product = "# Add PUT /events/{id} — Product Plan\n"
    assert derive_title("HC-3331", prompt, product, "apaleo") == "HC-3331 Add PUT /events/{id}"
    sl_prompt = "# SL-29 — Add calendar event split endpoint\n"
    assert derive_title("SL-29", sl_prompt, product, "apaleo") == "SL-29 Add calendar event split endpoint"
    arbitrary_prompt = "# Customer journey — Fix empty-state messaging\n"
    assert issue_name(arbitrary_prompt, "") == "Customer journey"
    assert (
        derive_title(issue_name(arbitrary_prompt, ""), arbitrary_prompt, "", "apaleo")
        == "Customer journey Fix empty-state messaging"
    )
    sl96_prompt = "# SL-96 — Fix angular-api-proxy core module discovery\n"
    no_issue_prompt = "# Refresh the deployment notes\n"
    assert issue_name(no_issue_prompt, "") == ""
    assert derive_title("", no_issue_prompt, "", "apaleo") == "Refresh the deployment notes"
    assert derive_title("HC-3331", prompt, product, "agent-skills") == "HC-3331 Add PUT /events/{id}"
    # angular-api-proxy uses the default passthrough, like agent-skills: no repo-specific rewrite.
    assert (
        derive_title("SL-96", sl96_prompt, product, "angular-api-proxy")
        == "SL-96 Fix angular-api-proxy core module discovery"
    )
    assert (
        derive_title("HC-3331", prompt, product, "development")
        == "HC-3331 Cover PUT /events/{id} in E2E"
    )
    assert "Identity catalog" in derive_title("HC-3331", prompt, product, "identity")
    assert linear_url(prompt).endswith("add-put-eventsid")
    rel = related_value("HC-3331", linear_url(prompt))
    assert rel.startswith("[HC-3331](https://linear.app/")
    body = assemble_body("Add PUT.", "Unit tests.", "None", rel)
    patched = patch_links(
        body,
        related_value("HC-3331", linear_url(prompt), "apaleo PR: https://github.com/apaleo/apaleo/pull/1"),
        "https://github.com/apaleo/development/pull/2",
    )
    assert "https://github.com/apaleo/development/pull/2" in patched
    assert "apaleo/apaleo/pull/1" in patched
    assert "Also:" in patched
    assert title_needs_replace("HC-3331", "HC-3331", "HC-3331 Add PUT /events/{id}")
    assert title_needs_replace("HC-3331 #6242", "HC-3331", "HC-3331 Cover PUT /events/{id} in E2E")
    assert not title_needs_replace("HC-3331 Add PUT /events/{id}", "HC-3331", "HC-3331 Add PUT /events/{id}")
    approved_product = """# SL-29 — Calendar event split — Product Plan

## Observable outcome

Splitting an event keeps the original series before the chosen date and creates an independent tail.

## Scope

### In

- `PUT /calendar/unstable/event-actions/{id}/split`, with a
  full snapshot body.
- Unit, OPA, and E2E coverage.

### Out

- No migration.
"""
    assert why_text(approved_product, "SL-29 Add calendar event split endpoint").startswith(
        "Splitting an event"
    )
    plan_body = assemble_product_body(
        approved_product,
        "SL-29 Add calendar event split endpoint",
        rel,
        "N/A — no e2e changes",
    )
    assert "Splitting an event" in plan_body
    assert "event-actions/{id}/split" not in plan_body
    assert "## What and why" in plan_body
    assert "## How it was tested" in plan_body
    assert "## Risks and announcements" in plan_body
    assert "No end-to-end tests." in plan_body
    assert "None" in plan_body
    assert "## Issue ticket number and links" not in plan_body
    assert "## Checklist" not in plan_body
    stale_body = (
        "## Issue ticket number and links\n**Related to:** old\n\n## Changes\n"
        "SL-30 stacked commit\n\n## Checklist\n\n- [x] done\n\n<!-- automated review -->\n"
    )
    refreshed = refresh_generated_body(
        stale_body,
        approved_product,
        "SL-29 Add calendar event split endpoint",
        rel,
        "N/A — no e2e changes",
    )
    assert "SL-30 stacked commit" not in refreshed
    assert "Splitting an event" in refreshed
    assert "<!-- automated review -->" in refreshed
    process_prompt = (
        '# SL-125 — Prompt and research\n\n'
        'Linear SL-125 "Add per-night rate and surcharge columns to Block and BlockTimeSlice"\n'
    )
    process_product = """# SL-125 — Product

## Outcome

Blocks can store a per-night gross rate.

## Scope

**In:** the entity properties and one additive migration.

**Out:** API models.
"""
    assert issue_name(process_prompt, process_product) == "SL-125"
    assert (
        derive_title("SL-125", process_prompt, process_product, "apaleo")
        == "SL-125 Add per-night rate and surcharge columns to Block and BlockTimeSlice"
    )
    assert "Prompt and research" not in derive_title("SL-125", process_prompt, process_product, "apaleo")
    decisions = "# SL-9 — Decisions and Research\n"
    assert _feature_core(first_h1(decisions), "SL-9") == ""
    migration_plan = (
        "One PR with one commit:\n"
        "`[DB-MIGRATION] SL-125 Add per-night rate and surcharge columns to Block and BlockTimeSlice`.\n"
    )
    assert (
        derive_title("SL-125", process_prompt, process_product, "apaleo", migration_plan)
        == "[DB-MIGRATION] SL-125 Add per-night rate and surcharge columns to Block and BlockTimeSlice"
    )
    assert "Cover" in derive_title("SL-125", process_prompt, process_product, "development", migration_plan)
    other_slice = "1. PR1 (`[DB-MIGRATION] SL-107 Add CalendarEvent search vector`) is merged.\n"
    feature_prompt = "# SL-107 v2 — textSearch on GET occurrences via a search vector\n"
    assert (
        derive_title(issue_name(feature_prompt, ""), feature_prompt, "", "apaleo", other_slice)
        == "SL-107 v2 textSearch on GET occurrences via a search vector"
    )
    assert why_text(process_product, "SL-125 Add columns") == "Blocks can store a per-night gross rate."
    labeled_scope = """# SL-147 — Product

## Observable outcome

Frequency reads as an enum.

## Scope

In:

- Move the enum.
- Drop the casts.

Out:

- Swagger.
"""
    assert "Move the enum" not in assemble_product_body(labeled_scope, "SL-147 Store frequency", rel, "N/A")
    prose_scope = """# SL-145 PR2 — Product

## Outcome

Dates are plain.

## Scope

In: calendar domain and occurrence E2E.
Out: the migration PR.
"""
    assert why_text(prose_scope, "SL-145") == "Dates are plain."
    assert "calendar domain" not in assemble_product_body(prose_scope, "SL-145", rel, "N/A")
    ac_only = """# SL-146 — Move suppression markers to the new event when forking — Product plan

## Observable outcome

Markers move with the forked properties.

## Acceptance criteria

- **AC-1** BER has no 5 Oct occurrence after the fork.
- **AC-2** 7 Oct appears once for BER.
"""
    assert why_text(ac_only, "SL-146 Move markers") == "Markers move with the forked properties."
    assert "AC-1" not in assemble_product_body(ac_only, "SL-146 Move markers", rel, "N/A")
    apply_product = process_product + "\n## Production apply\n\nStartup is safe. The columns are metadata-only.\n"
    sql_body = assemble_product_body(
        apply_product,
        "SL-125 Add columns",
        rel,
        "N/A — schema-only",
        "",
        'ALTER TABLE "Reservation"."Block" ADD COLUMN IF NOT EXISTS "IncludeSurcharges" boolean NOT NULL DEFAULT FALSE;',
    )
    assert "Startup is safe." in sql_body
    assert "The columns are metadata-only." in sql_body
    assert "ADD COLUMN IF NOT EXISTS" in sql_body
    assert sql_body.index("## Risks and announcements") < sql_body.index("```sql")
    assert "## Checklist" not in sql_body
    tested_plan = """## Tests
| AC | File |
| -- | -- |
| AC-1 | src/FooTests.cs |
| AC-2 | src/FooTests.cs |
No E2E: one account data fix; see the plan.
"""
    tested = assemble_product_body(process_product, "SL-125", rel, "N/A — no e2e changes", tested_plan)
    assert "Unit tests in `FooTests.cs`" in tested
    assert "one account data fix" in tested
    assert "see the plan" not in tested
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="create-pr title/body helpers")
    sub = ap.add_subparsers(dest="cmd", required=True)

    t = sub.add_parser("title")
    t.add_argument("--issue", "--ticket", dest="issue", default="")
    t.add_argument("--prompt", default="")
    t.add_argument("--product", default="")
    t.add_argument("--implementation", default="")
    t.add_argument("--repo", default="apaleo")

    lin = sub.add_parser("linear")
    lin.add_argument("--prompt", default="")
    lin.add_argument("--product", default="")

    issue = sub.add_parser("issue")
    issue.add_argument("--prompt", default="")
    issue.add_argument("--product", default="")

    rel = sub.add_parser("related")
    rel.add_argument("--issue", "--ticket", dest="issue", default="")
    rel.add_argument("--linear", default="")
    rel.add_argument("--extra", default="")

    p = sub.add_parser("patch-links")
    p.add_argument("--related", required=True)
    p.add_argument("--e2e", required=True)

    a = sub.add_parser("assemble")
    a.add_argument("--related", required=True)
    a.add_argument("--e2e", required=True)
    a.add_argument("--product", default="")
    a.add_argument("--implementation", default="")
    a.add_argument("--sql", default="")
    a.add_argument("--title", default="")

    r = sub.add_parser("refresh")
    r.add_argument("--product", required=True)
    r.add_argument("--implementation", default="")
    r.add_argument("--sql", default="")
    r.add_argument("--title", required=True)
    r.add_argument("--related", required=True)
    r.add_argument("--e2e", required=True)

    e = sub.add_parser("extract")
    n = sub.add_parser("title-needs-replace")
    n.add_argument("--current", required=True)
    n.add_argument("--issue", "--ticket", dest="issue", default="")
    n.add_argument("--wanted", required=True)

    sub.add_parser("self-test")

    args = ap.parse_args()
    if args.cmd == "self-test":
        return _self_test()
    if args.cmd == "title":
        sys.stdout.write(
            derive_title(
                args.issue,
                _read(args.prompt),
                _read(args.product),
                args.repo,
                _read(args.implementation),
            )
            + "\n"
        )
        return 0
    if args.cmd == "linear":
        sys.stdout.write(linear_url(_read(args.prompt), _read(args.product)) + "\n")
        return 0
    if args.cmd == "issue":
        sys.stdout.write(issue_name(_read(args.prompt), _read(args.product)) + "\n")
        return 0
    if args.cmd == "related":
        sys.stdout.write(related_value(args.issue, args.linear, args.extra) + "\n")
        return 0
    if args.cmd == "patch-links":
        sys.stdout.write(patch_links(sys.stdin.read(), args.related, args.e2e))
        return 0
    if args.cmd == "assemble":
        if args.product:
            sys.stdout.write(
                assemble_product_body(
                    _read(args.product),
                    args.title,
                    args.related,
                    args.e2e,
                    _read(args.implementation),
                    _read(args.sql),
                )
            )
        else:
            why = extract_summary_details(sys.stdin.read())[0].strip()
            sys.stdout.write(assemble_body(why, tested_line(args.e2e, ""), "None", args.related))
        return 0
    if args.cmd == "refresh":
        sys.stdout.write(
            refresh_generated_body(
                sys.stdin.read(),
                _read(args.product),
                args.title,
                args.related,
                args.e2e,
                _read(args.implementation),
                _read(args.sql),
            )
        )
        return 0
    if args.cmd == "extract":
        summary, details = extract_summary_details(sys.stdin.read())
        sys.stdout.write(f"**Summary**:\n\n{summary}\n\n**Details**:\n\n{details}\n")
        return 0
    if args.cmd == "title-needs-replace":
        sys.stdout.write("yes\n" if title_needs_replace(args.current, args.issue, args.wanted) else "no\n")
        return 0
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
