"""Tests for workspace.py. Run: python -m pytest scripts/test_workspace.py"""
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).with_name("workspace.py")
HOOK = Path(__file__).with_name("hook.py")
sys.path.insert(0, str(SCRIPT.parent))
import workspace  # noqa: E402

IDEA = "stages/00_idea/"
PRD = IDEA + "product_requirement.md"
ARC = IDEA + "system_architecture.md"
BRIEF = "stages/10_context/raw_inputs/brief.md"
APPROVALS = "stages/20_build/23_validation/1_contracts/approvals.json"
REPORT = "stages/20_build/23_validation/2_tests/validation_report.json"
LAB = "stages/20_build/22_lab/"


def doc(kind, prefix, extra=""):
    out = [f"# {kind}", ""]
    for i, section in enumerate(workspace.SECTIONS[kind], 1):
        out += [f"## {section}", ""]
        if section == "Open questions":
            out += ["None.", ""]
        else:
            out += [f"- [{prefix}-{i:03}] Statement about {section}", "  - source: user", ""]
    return "\n".join(out) + extra


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("WORKSPACE_STATE_DIR", str(tmp_path / "state"))
    return tmp_path


def cli(root, *args, **kw):
    p = subprocess.run([sys.executable, str(SCRIPT), "--project", str(root), *args],
                       capture_output=True, text=True, encoding="utf-8", stdin=subprocess.DEVNULL, **kw)
    return p


def hook(root, event, session="s1", bom=False, cwd=None, **data):
    payload = {"hook_event_name": event, "session_id": session, "cwd": str(cwd or root), **data}
    raw = (b"\xef\xbb\xbf" if bom else b"") + json.dumps(payload).encode()
    p = subprocess.run([sys.executable, str(HOOK)], input=raw, capture_output=True)
    assert p.returncode == 0, p.stderr
    return json.loads(p.stdout) if p.stdout.strip() else {}


def say(root, text, **kw):
    return hook(root, "UserPromptSubmit", prompt=text, **kw)


def request(root, *docs, session="s1"):
    p = cli(root, "request", *docs)
    if p.returncode == 0:
        hook(root, "PostToolUse", session=session, tool_name="Bash", tool_input={"command": "x"},
             tool_response={"stdout": p.stdout})
    return p


def write(root, rel, text):
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def config(root, **changes):
    path = root / "workspace.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    data.update(changes)
    path.write_text(json.dumps(data), encoding="utf-8")


def build_project(root):
    p = subprocess.run([sys.executable, str(SCRIPT), "init", str(root), "--name", "Demo"],
                       capture_output=True, text=True)
    assert p.returncode == 0, p.stderr
    write(root, BRIEF, "The exports must be CSV\nfor every report.")
    write(root, PRD, doc("product_requirement.md", "REQ"))
    write(root, ARC, doc("system_architecture.md", "ARC"))
    config(root, security={"level": "none", "reason": "Local script, no sensitive data"},
           test_commands=[["{python}", "-c", "import app; assert app.x == 1"]])
    return root


def build_opened(project):
    assert request(project, "all").returncode == 0
    say(project, "approve")
    p = cli(project, "unlock")
    assert p.returncode == 0, p.stdout + p.stderr
    write(project, "stages/20_build/23_validation/2_tests/validation_rules.md",
          "# Validation rules\n\n## Rules\n\n- [RUL-001] App value is one\n  - source: user\n")
    assert request(project, "all").returncode == 0
    say(project, "approve")
    return project


@pytest.fixture(scope="session")
def built(tmp_path_factory):
    """Build each starting point once; every test gets its own copy."""
    base = tmp_path_factory.mktemp("built")
    with pytest.MonkeyPatch.context() as patch:
        patch.setenv("WORKSPACE_STATE_DIR", str(base / "state"))
        shutil.copytree(build_project(base / "project"), base / "opened")
        build_opened(base / "opened")
    return base


@pytest.fixture
def project(env, built):
    return Path(shutil.copytree(built / "project", env / "proj"))


@pytest.fixture
def opened(env, built):
    return Path(shutil.copytree(built / "opened", env / "proj"))


@pytest.fixture
def beta(env, built):
    return Path(shutil.copytree(built / "project", env / "beta"))


def approvals(root):
    return json.loads((root / APPROVALS).read_text(encoding="utf-8"))


# --- scaffold ---------------------------------------------------------------

def test_init_creates_only_the_first_folders(project):
    assert (project / "CLAUDE.md").read_text().strip() == "@AGENTS.md"
    assert (project / "workspace.py").exists() and (project / "workspace.json").exists()
    assert (project / PRD).exists() and not list(project.glob("*mwp*"))
    assert not (project / LAB).exists() and not (project / "stages/30_output").exists()


def test_init_refuses_to_overwrite(project):
    p = subprocess.run([sys.executable, str(SCRIPT), "init", str(project)], capture_output=True, text=True)
    assert p.returncode != 0 and "exists" in (p.stdout + p.stderr)


def test_init_keeps_background_sessions_in_the_project_folder(project):
    settings = json.loads((project / ".claude/settings.json").read_text(encoding="utf-8"))
    assert settings["worktree"]["bgIsolation"] == "none"
    assert "second copy" in (project / "AGENTS.md").read_text(encoding="utf-8")


@pytest.mark.parametrize("text, warns", [
    ('{"permissions": {}}', True), ("{nope", True), ('{"worktree": "x"}', True),
    ('{"worktree": {"bgIsolation": "none"}}', False)])
def test_init_never_changes_existing_settings(env, text, warns):
    write(env / "p", ".claude/settings.json", text)
    p = cli(env, "init", str(env / "p"))
    assert p.returncode == 0 and ("bgIsolation" in p.stdout) is warns
    assert (env / "p/.claude/settings.json").read_text(encoding="utf-8") == text


def test_unlock_needs_approval(project):
    assert cli(project, "unlock").returncode != 0
    assert not (project / LAB).exists()


def test_unlock_updates_the_phase(opened):
    text = (opened / "context.md").read_text(encoding="utf-8")
    assert "Idea approved" in text and "Start research" in text
    assert "00_idea" not in text and "request all" not in text and "security level" not in text


def test_project_copy_works_alone(opened):
    p = subprocess.run([sys.executable, "workspace.py", "status"], cwd=opened, capture_output=True, text=True)
    assert p.returncode == 0 and "Demo" in p.stdout


# --- contract content -------------------------------------------------------

@pytest.mark.parametrize("addition, expected", [
    ("\n- [REQ-090] No source here\n", "no source"),
    (f'\n- [REQ-090] X\n  - source: {BRIEF} "exports must be Excel"\n', "quote not found"),
    (f'\n- [REQ-090] X\n  - source: {BRIEF} "CSV"\n', "too short"),
    ("\n- [REQ-090] X\n  - source: stages/none.md \"exports must be CSV\"\n", "source"),
    ('\n- [REQ-090] X\n  - source: ../secret.md "exports must be CSV"\n', "source"),
    ("\nWe will probably need a mobile app.\n", "untraced"),
    ("\n- An item with no ID\n", "untraced"),
    ("\n- [REQ-090] TBD\n  - source: user\n", "placeholder"),
    ("\n- [REQ-090] Uses <name> here\n  - source: user\n", "placeholder"),
    ("\n<!-- hidden -->\n", "placeholder"),
    ("\n- [REQ-001] Duplicate\n  - source: user\n", "duplicate"),
])
def test_bad_statements_fail(project, addition, expected):
    write(project, PRD, doc("product_requirement.md", "REQ", "\n## Extra\n" + addition))
    p = cli(project, "request", PRD)
    assert p.returncode != 0 and expected in p.stdout.lower(), p.stdout


def test_quote_may_wrap_lines(project):
    extra = f'\n## Extra\n\n- [REQ-090] X\n  - source: {BRIEF} "must be CSV for every report"\n'
    write(project, PRD, doc("product_requirement.md", "REQ", extra))
    assert cli(project, "request", PRD).returncode == 0


@pytest.mark.parametrize("text, quote, expected", [
    ("Intro. We must never export to CSV. Outro.", "export to CSV", ["We must never export to CSV."]),
    ("Intro.\nReports must never\nbe exported to CSV\nfiles. Outro.", "exported to CSV",
     ["Reports must never be exported to CSV files."]),
    ("Do not ship:\n- export to CSV files\n* export to PDF files\n2) print the report", "export to CSV",
     ["Do not ship: > - export to CSV files"]),
    ("# Never do this\nExport to CSV files\n\nLater text", "Export to CSV", ["Never do this > Export to CSV files"]),
    ("| format | rule |\n| CSV export | never |\n| PDF export | always |", "CSV export", ["| CSV export | never |"]),
    ("1. Export to CSV files. Not PDF.", "Export to CSV", ["1. Export to CSV files."]),
    ('He said "never export to CSV." Then left.', "export to CSV", ['He said "never export to CSV."']),
    ("Use a format, e.g. csv for exports. Outro.", "for exports", ["Use a format, e.g. csv for exports."]),
    ("Formatos, p. ej. único csv para exportar. Fin.", "para exportar", ["Formatos, p. ej. único csv para exportar."]),
    ("Never export files, e.g. CSV exports. Outro.", "CSV exports", ["Never export files, e.g. CSV exports."]),
    ("No exportar archivos, p. ej. CSV exports. Fin.", "CSV exports", ["No exportar archivos, p. ej. CSV exports."]),
    ("Intro. Ask DR. Smith vs. Mme. Roy, 2 exports. Outro.", "2 exports", ["Ask DR. Smith vs. Mme. Roy, 2 exports."]),
    ("Intro. Ask (Cf. Annex 2) about the núm. 4 exports. Outro.", "4 exports",
     ["Ask (Cf. Annex 2) about the núm. 4 exports."]),
    ("We sell alarms. Export to CSV. Outro.", "Export to CSV", ["Export to CSV."]),
    ("Never export to CSV. Always export to CSV. Never export to CSV.", "export to CSV",
     ["Never export to CSV.", "Always export to CSV."]),
    ("Intro. We never ship. Export to CSV is wrong. Outro.", "ship. Export to CSV",
     ["We never ship. Export to CSV is wrong."]),
    ("a" * 400 + " export to CSV " + "b" * 400, "export to CSV",
     ["…" + "a" * 299 + " export to CSV " + "b" * 299 + "…"]),
    ("a" * 299 + " export to CSV " + "b" * 299, "export to CSV", ["a" * 299 + " export to CSV " + "b" * 299]),
])
def test_quote_context(text, quote, expected):
    assert workspace.quote_context(text, quote) == expected


@pytest.mark.parametrize("text, quote, expected", [
    ("# Scope\n\nWe will not build:\n\n- Reports\n  - Export to CSV", "Export to CSV",
     ["Scope > We will not build: > Reports > - Export to CSV"]),
    ("Out of scope:\n- Export to CSV", "Export to CSV", ["Out of scope: > - Export to CSV"]),
    ("# A\n## B\n### C\n## D\nExport to CSV", "Export to CSV", ["A > D > Export to CSV"]),
    ("# A\n## B\n# C\nExport to CSV", "Export to CSV", ["C > Export to CSV"]),
    ("# A\n## Export to CSV", "Export to CSV", ["A > ## Export to CSV"]),
    ("Intro. Never build:\n\n- PDF files\n\n- CSV files", "files",
     ["Never build: > - PDF files", "Never build: > - CSV files"]),
    ("**Never build:**\n\n- Export to CSV", "Export to CSV", ["**Never build:** > - Export to CSV"]),
    ("**Out of scope**\n\n- Export to CSV", "Export to CSV", ["**Out of scope** > - Export to CSV"]),
    ("Never build:\n\n- PDF\n\nExport to CSV.", "Export to CSV", ["Export to CSV."]),
    ("Never build:\n\n- PDF\n\nLater.\n\n- Export to CSV", "Export to CSV", ["- Export to CSV"]),
    ("Never build:\n\n# New\n\n- Export to CSV", "Export to CSV", ["New > - Export to CSV"]),
    ("# A\n```\n# comment\n- x:\n```\nExport to CSV", "Export to CSV",
     ["A > - x: ``` Export to CSV"]),
    ("# A\n```\n# comment\n```\n\nExport to CSV", "Export to CSV", ["A > Export to CSV"]),
    ("# In\nExport to CSV.\n# Out\nExport to CSV.", "Export to CSV",
     ["In > Export to CSV.", "Out > Export to CSV."]),
    ("a" * 200 + ":\n- Export to CSV", "Export to CSV", ["…" + "a" * 149 + ": > - Export to CSV"]),
])
def test_quote_context_shows_what_is_above(text, quote, expected):
    assert workspace.quote_context(text, quote) == expected


def test_request_shows_the_heading_of_a_quote(project):
    write(project, BRIEF, "## Out of scope\n\n- Export to CSV\n")
    extra = f'\n## Extra\n\n- [REQ-090] Reports export to CSV\n  - source: {BRIEF} "Export to CSV"\n'
    write(project, PRD, doc("product_requirement.md", "REQ", extra))
    out = cli(project, "request", PRD).stdout
    assert f"    {BRIEF}: Out of scope > - Export to CSV\n" in out, out


def test_request_shows_the_source_sentence_of_a_quote(project):
    write(project, BRIEF, "We must never\nexport to CSV.")
    extra = f'\n## Extra\n\n- [REQ-090] Reports export to CSV\n  - source: {BRIEF} "export to CSV"\n'
    write(project, PRD, doc("product_requirement.md", "REQ", extra))
    p = cli(project, "request", PRD)
    assert p.returncode == 0, p.stdout
    assert (f"  Check the source: [REQ-090] Reports export to CSV\n    {BRIEF}: We must never export to CSV.\n"
            in p.stdout), p.stdout


def test_request_limits_quoted_places_and_skips_user_sources(project):
    write(project, BRIEF, " ".join(f"Case {i} may export to CSV." for i in range(5)))
    extra = (f'\n## Extra\n\n- [REQ-090] X\n  - source: {BRIEF} "export to CSV"\n'
             '- [REQ-091] Y\n  - source: user "export to CSV"\n')
    write(project, PRD, doc("product_requirement.md", "REQ", extra))
    out = cli(project, "request", PRD).stdout
    assert out.count("Check the source") == 1 and out.count(f"    {BRIEF}: ") == 3, out
    assert "    and 2 more places\n" in out, out


def test_model_findings_cannot_be_a_source(opened):
    out = "stages/20_build/21_research/outputs/f.md"
    write(opened, out, "Users definitely want dark mode")
    write(opened, PRD, doc("product_requirement.md", "REQ",
          f'\n## Extra\n\n- [REQ-090] X\n  - source: {out} "Users definitely want dark mode"\n'))
    assert "source" in cli(opened, "request", PRD).stdout and cli(opened, "request", PRD).returncode != 0


def test_missing_section_fails(project):
    write(project, PRD, doc("product_requirement.md", "REQ").replace("## Out of scope", "## Other"))
    assert "Out of scope" in cli(project, "request", PRD).stdout


@pytest.mark.parametrize("status, ok", [("open", False), ("deferred by user", True)])
def test_open_questions(project, status, ok):
    write(project, PRD, doc("product_requirement.md", "REQ").replace(
        "None.", f"- [Q-001] Which format?\n  - status: {status}"))
    assert (cli(project, "request", PRD).returncode == 0) is ok


def test_security_level_requires_documents(project):
    config(project, security={"level": "baseline", "reason": "Uses an API key"})
    p = cli(project, "request", "workspace.json")
    assert p.returncode != 0 and "secure_design.md" in p.stdout


def test_same_input_same_result(project):
    a, b = cli(project, "contracts"), cli(project, "contracts")
    assert a.stdout == b.stdout and a.returncode == b.returncode


STAGE_CONTRACTS = [*workspace.FIRST_CONTEXTS, *workspace.STAGE_CONTEXTS]


@pytest.mark.parametrize("rel", STAGE_CONTRACTS)
def test_generated_contract_has_check_and_do_not_load(opened, rel):
    sections = workspace.split_sections((opened / rel).read_text(encoding="utf-8"))
    assert sections["Do not load"].strip() and sections["Check"].strip()


def test_empty_check_section_fails(opened):
    rel = LAB + "context.md"
    text = (opened / rel).read_text(encoding="utf-8")
    write(opened, rel, text.split("## Check")[0] + "## Check\n\n")
    p = cli(opened, "request", rel)
    assert p.returncode != 0 and "missing or empty section: Check" in p.stdout, p.stdout


def test_missing_check_section_only_warns(opened):
    rel = LAB + "context.md"
    assert "warning" not in cli(opened, "contracts").stdout
    text = (opened / rel).read_text(encoding="utf-8")
    write(opened, rel, text.split("## Do not load")[0])
    assert "            warning: no Check section" in cli(opened, "contracts").stdout
    assert request(opened, rel).returncode == 0
    say(opened, "approve")
    p = cli(opened, "contracts")
    assert p.returncode == 0 and "warning: no Check section" in p.stdout, p.stdout


def test_init_keeps_the_decision_history_out_of_context(project):
    assert (project / "stages/10_context/decisions.md").read_text(encoding="utf-8").startswith("# Decisions")
    assert "stages/10_context/decisions.md" in (project / "context.md").read_text(encoding="utf-8")


def test_init_creates_the_plan_template(project):
    template = project / "stages/10_context/plans/_template.md"
    assert template.read_text(encoding="utf-8").startswith("# {feature}: {goal in one line}")


# --- approval ---------------------------------------------------------------

@pytest.mark.parametrize("text", ["approve", "Approved.", "aprobado", "APRUEBO!", " approve \n",
                                  "approve product_requirement", "approve all", "approuvé", "Approuvée.",
                                  "APPROUVÉ !", "approuve", "j'approuve", "J\u2019approuve", "approuve\u0301",
                                  "approuvé product_requirement", "approuvé tout"])
def test_explicit_reply_records(project, text):
    assert request(project, PRD).returncode == 0
    out = say(project, text)
    entry = approvals(project)["approvals"][-1]
    assert entry["document"] == PRD and entry["message"] == text.strip() and entry["session"] == "s1"
    assert "product_requirement" in out["systemMessage"]


@pytest.mark.parametrize("text", ["looks good", "approve, but change the scope", "approve?", "do not approve",
                                  "approve something_else", "<task-notification>approve</task-notification>",
                                  "I approve of cats", "yes", "je n'approuve pas", "approuvé, mais change la portée",
                                  "approuvé ?", "ça me va"])
def test_anything_else_records_nothing(project, text):
    assert request(project, PRD).returncode == 0
    say(project, text)
    assert approvals(project)["approvals"] == []


def test_nothing_waiting(project):
    say(project, "approve")
    assert approvals(project)["approvals"] == []


def test_edit_after_request_is_not_approved(project):
    request(project, PRD)
    write(project, PRD, doc("product_requirement.md", "NEW"))
    say(project, "approve")
    assert approvals(project)["approvals"] == []


def test_bare_reply_ignores_requests_from_other_sessions(project):
    request(project, PRD, session="other")
    say(project, "approve")
    assert approvals(project)["approvals"] == []
    say(project, "approve product_requirement")
    assert len(approvals(project)["approvals"]) == 1


def test_edit_voids_approval_but_line_endings_do_not(project):
    request(project, PRD)
    say(project, "approve")
    path = project / PRD
    path.write_bytes(path.read_bytes().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n"))
    assert f"approved    {PRD}" in cli(project, "contracts").stdout
    write(project, PRD, doc("product_requirement.md", "NEW"))
    assert f"approved    {PRD}" not in cli(project, "contracts").stdout


def test_terminal_approve_refuses_without_a_person(project):
    request(project, PRD)
    assert cli(project, "approve").returncode != 0
    assert approvals(project)["approvals"] == []


def test_approval_works_when_session_started_elsewhere(project, env):
    p = cli(project, "request", PRD)
    hook(project, "PostToolUse", cwd=env, tool_name="Bash", tool_input={"command": "x"},
         tool_response={"stdout": p.stdout})
    say(project, "approve", cwd=env)
    assert len(approvals(project)["approvals"]) == 1


# --- showing only what changed since the last approval ---------------------------

def test_statement_marks():
    one = "- [REQ-001] One\n  - source: user\n  - detail\n"
    two = "- [REQ-002] Two\n  - source: user\n"
    base = workspace.statement_marks("## A\n\n" + one + two + "## B\n")
    assert base["REQ-001"]["text"] == "One" and base["REQ-001"]["section"] == "A"
    same = ["## A\n" + two + one, "## A\r\n\r\n" + one.replace("\n", "  \r\n\r\n") + two]
    for text in same:
        assert workspace.statement_marks(text) == base
    for old, new in (("source: user\n  - detail", 'source: user "said"\n  - detail'), ("detail", "another detail")):
        marks = workspace.statement_marks("## A\n" + one.replace(old, new) + two)
        assert marks["REQ-001"]["mark"] != base["REQ-001"]["mark"] and marks["REQ-002"] == base["REQ-002"]
    moved = workspace.statement_marks("## A\n" + two + "## B\n" + one)
    assert moved["REQ-001"]["mark"] != base["REQ-001"]["mark"] and moved["REQ-002"] == base["REQ-002"]


def with_new(text):
    return text.replace("## Open questions", "- [REQ-050] Brand new\n  - source: user\n\n## Open questions")


def revised(text):
    """Edit 001, give 002 a detail, remove 003, move 004 into the first section and add 050."""
    sections = list(workspace.SECTIONS["product_requirement.md"])
    block = {i: f"- [REQ-{i:03}] Statement about {sections[i - 1]}\n  - source: user\n" for i in (1, 2, 3, 4)}
    text = text.replace(block[3], "- [REQ-050] Brand new\n  - source: user\n").replace(block[4], "- [REQ-051] In its place\n  - source: user\n")
    text = text.replace(block[1], block[1].replace("Statement about", "New statement about") + block[4])
    return text.replace(block[2], block[2] + "  - only on weekdays\n")


def test_request_lists_only_what_changed(project):
    first, second, third, fourth = list(workspace.SECTIONS["product_requirement.md"])[:4]
    assert request(project, PRD).returncode == 0
    say(project, "approve")
    write(project, PRD, revised((project / PRD).read_text(encoding="utf-8")))
    total = len(workspace.statement_marks((project / PRD).read_text(encoding="utf-8")))

    out = cli(project, "request", PRD).stdout
    assert f"{total} statements. Since the last approval: 2 new, 3 changed, 1 removed, {total - 5} unchanged" in out
    assert f"Changed: [REQ-001] New statement about {first}\n    was: Statement about {first}\n" in out
    assert f"Changed: [REQ-002] Statement about {second}\n  Removed:" in out  # no was: or moved from:
    assert f"[REQ-004] Statement about {fourth}\n    moved from: {fourth}\n" in out
    assert f"Removed: [REQ-003] Statement about {third}" in out
    assert "Confirm you said this: [REQ-050] Brand new" in out
    assert "REQ-005" not in out and "Run request with --full" in out

    full = cli(project, "request", "all", "--full").stdout
    assert "[REQ-005]" in full and "Since the last approval" not in full


def test_request_without_a_current_baseline_lists_everything(project):
    assert request(project, PRD).returncode == 0
    say(project, "approve")
    kept = approvals(project)
    assert list(kept["statements"]) == [PRD]
    write(project, PRD, with_new((project / PRD).read_text(encoding="utf-8")))

    for statements in (None, {PRD: {**kept["statements"][PRD], "sha256": "outdated"}}):
        data = {**approvals(project), "statements": statements}
        if statements is None:
            del data["statements"]
        write(project, APPROVALS, json.dumps(data))
        out = cli(project, "request", PRD).stdout
        assert "[REQ-001]" in out and "Since the last approval" not in out

    cli(project, "contracts")  # the document is no longer the approved one
    assert approvals(project)["statements"][PRD]["sha256"] == "outdated"


def test_contracts_fills_in_the_baseline_of_approved_documents(opened):
    data = approvals(opened)
    del data["statements"]
    write(opened, APPROVALS, json.dumps(data))
    assert cli(opened, "contracts").returncode == 0
    filled = approvals(opened)
    assert PRD in filled["statements"] and not [d for d in filled["statements"] if d.endswith("context.md")]
    assert {k: v for k, v in filled.items() if k != "statements"} == {
        "released": None, "published": [], **data}
    write(opened, PRD, with_new((opened / PRD).read_text(encoding="utf-8")))
    out = cli(opened, "request", PRD).stdout
    assert "1 new, 0 changed, 0 removed" in out and "[REQ-001]" not in out


# --- blocking ---------------------------------------------------------------

def decision(root, tool, **tool_input):
    out = hook(root, "PreToolUse", tool_name=tool, tool_input=tool_input)
    return out.get("hookSpecificOutput", {}).get("permissionDecision")


def test_gate_blocks_until_unlocked(project):
    for rel in (LAB + "f/app.py", "stages/30_output/app.py", "stages/20_build/21_research/outputs/a.md"):
        assert decision(project, "Write", file_path=str(project / rel)) == "deny"
    assert decision(project, "Write", file_path=str(project / PRD)) is None
    assert decision(project, "Bash", command="mkdir -p stages/20_build/22_lab/f") == "deny"


def test_after_unlock_lab_open_but_output_protected(opened):
    assert decision(opened, "Write", file_path=str(opened / LAB / "f/app.py")) is None
    for rel in (APPROVALS, REPORT, "workspace.py", "stages/30_output/app.py", "stages/90_archive/x"):
        assert decision(opened, "Edit", file_path=str(opened / rel)) == "deny", rel


@pytest.mark.parametrize("command, blocked", [
    ("python workspace.py approve", True),
    ("python workspace.py --project x approve", True),
    ("echo '{}' | python workspace.py hook", True),
    (f"echo '{{}}' > {APPROVALS}", True),
    (f"Set-Content -Path {APPROVALS} -Value x", True),
    ("sed -i s/a/b/ stages/30_output/app.py", True),
    ("cp a.py stages/30_output/a.py", True),
    ("python - <<'P'\np='approvals.json'\nopen(p,'w')\nP", True),
    ("claude -p approve", True),
    ("claude -p approuvé", True),
    ("echo approve | claude -p --resume x", True),
    ("cd x && C:/bin/claude.exe -p 'approve all'", True),
    ("grep -rn approve ~/.claude/skills/workspace", False),
    ("cd ~/.claude && grep approve settings.json", False),
    ("cp stages/30_output/a.py stages/20_build/22_lab/f/a.py", False),
    (f"cat {APPROVALS} 2>/dev/null", False),
    ("python workspace.py request all", False),
    ("python workspace.py promote f", False),
    ("grep -n approve workspace.py", False),
    ("git status", False),
])
def test_shell_commands(opened, command, blocked):
    assert (decision(opened, "Bash", command=command) == "deny") is blocked
    assert (decision(opened, "PowerShell", command=command) == "deny") is blocked


@pytest.mark.parametrize("command, blocked", [
    # reads whose result goes elsewhere, and notes that only mention a protected name
    ("grep -n x stages/30_output/app.py > /tmp/found.txt", False),
    (f"cat {APPROVALS} > /tmp/copy.json", False),
    ("cat >> stages/10_context/session_log.md <<'EOF'\n- quitar algo del stages/30_output, v1 -> v2\nEOF", False),
    # real writes in the same shapes
    ("cat /tmp/a > stages/30_output/app.py", True),
    ("grep x a.py 2>&1 > \"stages/30_output/app.py\"", True),
    ("cat > stages/30_output/notes.md <<'EOF'\nhello\nEOF", True),
    ("cat > a.md <<'EOF'\nhello\nEOF\nrm stages/30_output/app.py", True),
    ("cat <<'EOF' | bash\nrm stages/30_output/app.py\nEOF", True),
    ("cat > a.md <<EOF\n$(rm stages/30_output/app.py)\nEOF", True),
    ("cat > fix.sh <<'EOF'\nrm stages/30_output/app.py\nEOF\nbash fix.sh", True),
    ("rm stages/30_output/app.py > /tmp/log", True),
])
def test_guard_looks_at_what_is_written(opened, command, blocked):
    assert (decision(opened, "Bash", command=command) == "deny") is blocked


@pytest.mark.parametrize("command, blocked", [
    # the project was visited earlier in the session, but these can't reach it
    ("rm -rf stages/30_output", False),
    ("cat > t.py <<'EOF'\nwrite(root, 'stages/30_output/app.py', 'x')\nEOF\npython t.py > log", False),
    ("cat > m.py <<'EOF'\n# proj: falta algo del 30_output -> v2\nEOF\npython m.py", False),
    # these can
    ("rm -rf proj/stages/30_output", True),
    ("cd proj && rm -rf stages/30_output", True),
    ("cd PROJ; rm -rf stages/30_output", True),
    ("P=proj; rm -rf $P/stages/30_output", True),
    ("for p in proj other; do rm -rf $p/stages/30_output; done", True),
    ("rm -rf */stages/30_output", True),
    ("rm -rf $HOME/x/stages/30_output", True),
    ("cd pr* && rm -rf stages/30_output", True),
    ("find . -name 30_output -exec rm -rf {} +", True),
    ("cat > t.py <<'EOF'\nroot = 'proj/stages'\nopen(root + '/30_output/a', 'w')\nEOF\npython t.py", True),
    ("python - <<'P'\nopen('proj/stages/30_output/a', 'w')\nP", True),
])
def test_guard_outside_the_project(opened, env, command, blocked):
    hook(env, "PostToolUse", tool_name="Read", tool_input={"file_path": str(opened / PRD)})
    out = hook(env, "PreToolUse", tool_name="Bash", tool_input={"command": command})
    assert bool(out) is blocked


def test_scheduled_approval_is_blocked(opened):
    assert decision(opened, "CronCreate", prompt="approve", cron="* * * * *") == "deny"
    assert decision(opened, "CronCreate", prompt="check the build", cron="* * * * *") is None


# --- validation and promotion ------------------------------------------------

def feature(root, name="f", text="x = 1\n"):
    write(root, LAB + f"{name}/app.py", text)
    write(root, LAB + f"{name}/_notes/n.md", "private")


def validated(root, name="f", session="s1"):
    p = cli(root, "validate", name)
    hook(root, "PostToolUse", session=session, tool_name="Bash", tool_input={"command": "x"},
         tool_response={"stdout": p.stdout})
    return p


def test_full_flow(opened):
    feature(opened)
    p = validated(opened)
    assert p.returncode == 0, p.stdout + p.stderr
    assert cli(opened, "promote", "f").returncode != 0  # user has not approved this version
    say(opened, "approve")
    p = cli(opened, "promote", "f")
    assert p.returncode == 0, p.stdout + p.stderr
    out = opened / "stages/30_output"
    assert (out / "app.py").read_text() == "x = 1\n"
    assert not (out / "_notes").exists() and (out / "context.md").exists()

    write(opened, LAB + "g/other.py", "y = 2\n")
    write(opened, LAB + "g/app.py", "x = 1  # v2\n")
    assert validated(opened, "g").returncode == 0
    say(opened, "approve")
    assert cli(opened, "promote", "g").returncode == 0
    assert "v2" in (out / "app.py").read_text()
    old = [p for p in (opened / "stages/90_archive").rglob("app.py")]
    assert len(old) == 1 and old[0].read_text() == "x = 1\n"


def test_failing_tests_block_promotion(opened):
    feature(opened, text="x = 2\n")
    assert validated(opened).returncode != 0
    say(opened, "approve")
    assert cli(opened, "promote", "f").returncode != 0
    assert not (opened / "stages/30_output/app.py").exists()


def test_change_after_testing_blocks_promotion(opened):
    feature(opened)
    validated(opened)
    say(opened, "approve")
    feature(opened, text="x = 1  # changed\n")
    p = cli(opened, "promote", "f")
    assert p.returncode != 0 and "changed" in p.stdout


def test_unapproved_idea_blocks_validation_before_tests(opened):
    feature(opened)
    write(opened, PRD, doc("product_requirement.md", "NEW"))
    p = cli(opened, "validate", "f")
    assert p.returncode != 0
    report = json.loads((opened / REPORT).read_text(encoding="utf-8"))
    assert not report["passed"] and all(c["check"] != "tests" for c in report["checks"])


def test_delete_list_cannot_escape(opened):
    feature(opened)
    write(opened, LAB + "f/.workspace-delete", "../../../workspace.json\n")
    assert cli(opened, "validate", "f").returncode != 0
    assert (opened / "workspace.json").exists()


def test_no_checks_defined_fails(opened):
    config(opened, test_commands=[])
    assert cli(opened, "request", "workspace.json").returncode != 0


def test_hardcoded_key_fails(opened):
    feature(opened, text="x = 1\nkey = 'AKIA" + "ABCDEFGHIJKLMNOP'\n")
    p = cli(opened, "validate", "f")
    assert p.returncode != 0 and "app.py" in p.stdout


def test_schema_subset():
    schema = {"type": "object", "required": ["n"], "properties": {"n": {"type": "integer", "minimum": 1}},
              "additionalProperties": False}
    assert workspace.schema_errors(schema) == []
    assert workspace.data_errors({"n": 2}, schema) == []
    assert workspace.data_errors({"n": True}, schema) and workspace.data_errors({"n": 0}, schema)
    assert workspace.data_errors({}, schema) and workspace.data_errors({"n": 1, "z": 1}, schema)
    assert workspace.schema_errors({"type": "string", "format": "email"})
    assert workspace.schema_errors({"properties": {"a": {"oneOf": []}}})


# --- attention ---------------------------------------------------------------

def edit(root, rel, **kw):
    return hook(root, "PostToolUse", tool_name="Edit", tool_input={"file_path": str(root / rel)},
                tool_response={}, **kw)


def test_brief_once_then_reminder_line(project):
    first = say(project, "hello")["hookSpecificOutput"]["additionalContext"]
    second = say(project, "hello again")["hookSpecificOutput"]["additionalContext"]
    assert "Phase" in first and "Phase" not in second and "00_idea" in second


def test_brief_when_entering_from_elsewhere(project, env):
    assert say(project, "hello", cwd=env) == {}
    out = hook(project, "PostToolUse", cwd=env, tool_name="Read", tool_input={"file_path": str(project / PRD)},
               tool_response={})
    assert "Phase" in out["hookSpecificOutput"]["additionalContext"]
    assert "00_idea" in say(project, "x", cwd=env)["hookSpecificOutput"]["additionalContext"]


def test_stale_artifact_reminded_once(opened):
    for name in ("a.py", "b.py", "package.json"):
        edit(opened, LAB + "f/" + name)
    out = hook(opened, "Stop")
    assert out["decision"] == "block" and "system_architecture" in out["reason"]
    assert "session_log" in out["reason"]
    edit(opened, LAB + "f/package.json")
    assert hook(opened, "Stop") == {}


def test_log_reminder_repeats_only_after_much_more_work(opened):
    edit(opened, LAB + "f/a.py")
    assert hook(opened, "Stop") == {}
    for i in range(workspace.FIRST_LOG_REMINDER - 1):
        edit(opened, LAB + "f/a.py")
    assert "session_log" in hook(opened, "Stop")["reason"]
    edit(opened, "stages/10_context/session_log.md")
    for i in range(workspace.LOG_REMINDER_EDITS - 1):
        edit(opened, LAB + "f/a.py")
    assert hook(opened, "Stop") == {}
    edit(opened, LAB + "f/a.py")
    assert "session_log" in hook(opened, "Stop")["reason"]


def test_updating_the_artifact_clears_it(opened):
    edit(opened, LAB + "f/package.json")
    edit(opened, ARC)
    edit(opened, "stages/10_context/session_log.md")
    assert hook(opened, "Stop") == {}


def test_security_trigger_without_security_document(opened):
    edit(opened, LAB + "f/auth/login.py")
    assert "security level" in hook(opened, "Stop")["reason"].lower()


def test_stop_never_loops(opened):
    edit(opened, LAB + "f/package.json")
    assert hook(opened, "Stop", stop_hook_active=True) == {}


def test_bom_input(project):
    assert say(project, "hello", bom=True)


def test_silent_outside_projects(env):
    for event, data in [("UserPromptSubmit", {"prompt": "approve"}), ("Stop", {}),
                        ("PostToolUse", {"tool_name": "Edit", "tool_input": {"file_path": str(env / "a.py")}}),
                        ("PreToolUse", {"tool_name": "Write", "tool_input": {"file_path": str(env / "approvals.json")}})]:
        assert hook(env, event, **data) == {}


def test_malformed_config_never_breaks_work(opened):
    (opened / "workspace.json").write_text("{nope", encoding="utf-8")
    hook(opened, "UserPromptSubmit", prompt="hi")
    edit(opened, LAB + "f/package.json")
    hook(opened, "Stop")
    assert decision(opened, "Edit", file_path=str(opened / APPROVALS)) == "deny"
    assert cli(opened, "contracts").returncode != 0


def test_garbage_hook_input(env):
    p = subprocess.run([sys.executable, str(HOOK)], input=b"garbage", capture_output=True)
    assert p.returncode == 0 and not p.stdout.strip()


def test_status_reports_where_we_left_off(opened):
    write(opened, "stages/10_context/session_log.md",
          "# Session log\n\n## 2026-01-02: Parser\n\nNext: exporter.\n\n## 2026-01-01: Start\n\nOld.\n")
    feature(opened)
    out = cli(opened, "status").stdout
    assert "Next: exporter." in out and "Old." not in out
    assert "Statement about Purpose" in out and "Features in the lab: f" in out


def test_status_says_when_the_next_steps_are_cut(project):
    assert "[...]" not in cli(project, "status").stdout
    write(project, "context.md", "# C\n\n## Next steps\n\n" + "word " * 200)
    assert "[...] The rest is in context.md" in cli(project, "status").stdout


def test_released_features_are_not_pending(opened):
    release(opened, "one", {"app.py": "x = 1\n", "a.txt": "one"})
    release(opened, "two", {"a.txt": "two"})
    assert workspace.features(opened) == []  # "one" differs from the output only because "two" came later
    write(opened, LAB + "one/a.txt", "three")
    assert workspace.features(opened) == ["one"]


def test_status_ignores_template_examples(env, tmp_path):
    root = tmp_path / "fresh"
    assert cli(tmp_path, "init", str(root), "--name", "Fresh").returncode == 0
    out = cli(root, "status").stdout
    assert "Purpose: not agreed yet" in out
    assert "One claim per statement" not in out and "Open question [" not in out


def test_status_shows_the_resume_size(project):
    (project / IDEA / "notes.bin").write_bytes(b"\xff\xfe invalid \x80")
    p = cli(project, "status")
    assert p.returncode == 0, p.stderr
    assert "Resume size: about " in p.stdout and "above" not in p.stdout, p.stdout
    write(project, "context.md", "x" * 40000)
    p = cli(project, "status")
    assert p.returncode == 0, p.stderr
    assert "above the suggested 8,000. Heaviest: context.md (11,400), " in p.stdout.splitlines()[-1], p.stdout


# --- reading the idea without its sources --------------------------------------

def snapshot(root):
    return {p.relative_to(root).as_posix(): p.read_bytes() for p in root.rglob("*") if p.is_file()}


def test_idea_prints_the_documents_without_sources(opened):
    write(opened, IDEA + "notes.txt", "Loose notes")
    write(opened, ARC, doc("system_architecture.md", "ARC") + "\n\nLoose prose\n  - status: kept\n")
    before = snapshot(opened)
    p = cli(opened, "idea")
    assert p.returncode == 0, p.stdout + p.stderr
    out = p.stdout
    assert "## Purpose\n- [REQ-001] Statement about Purpose\n\n## " in out and "source:" not in out
    assert f"=== {PRD} (approved)" in out and f"=== {ARC} (NOT approved)" in out
    assert out.index(PRD) < out.index(ARC) and "Loose prose\n  - status: kept" in out
    assert f"Also in stages/00_idea/: {IDEA}notes.txt" in out and "context.md" not in out
    assert out.rstrip().endswith("check where a statement came from.")
    assert snapshot(opened) == before


def test_idea_prints_only_the_named_document(project):
    p = cli(project, "idea", "system_architecture")
    assert p.returncode == 0, p.stdout + p.stderr
    assert f"=== {ARC} (NOT approved)" in p.stdout and PRD not in p.stdout
    p = cli(project, "idea", "nothing")
    assert p.returncode == 1 and "nothing is not a document" in p.stdout


def test_idea_leaves_out_template_comments(env, tmp_path):
    root = tmp_path / "fresh"
    assert cli(tmp_path, "init", str(root), "--name", "Fresh").returncode == 0
    out = cli(root, "idea").stdout
    assert "## Purpose" in out and "<!--" not in out and "-->" not in out and "One claim per statement" not in out


def test_idea_shrinks_the_resume_size(project):
    new = workspace.resume_size(project, "")[0]
    agents = project / "AGENTS.md"
    text = agents.read_text(encoding="utf-8")
    assert "workspace.py idea" in text
    write(project, "AGENTS.md", text.replace("run `python workspace.py idea`", "every document in `stages/00_idea/`"))
    assert new < workspace.resume_size(project, "")[0]


# --- the script, the delete list and init over a project -----------------------

def test_redirect_into_the_script_and_security_level_are_guarded(opened):
    assert decision(opened, "Bash", command="echo x > workspace.py") == "deny"
    edit(opened, LAB + "f/auth/login.py")
    assert "security level in workspace.json" in hook(opened, "Stop")["reason"]


def test_delete_list_removes_from_output(opened):
    feature(opened)
    write(opened, LAB + "f/old.py", "y = 1\n")
    assert validated(opened).returncode == 0
    say(opened, "approve")
    assert cli(opened, "promote", "f").returncode == 0
    write(opened, LAB + "g/.workspace-delete", "old.py\n")
    assert validated(opened, "g").returncode == 0
    say(opened, "approve")
    assert cli(opened, "promote", "g").returncode == 0
    out = opened / "stages/30_output"
    assert (out / "app.py").exists() and not (out / "old.py").exists() and not (out / ".workspace-delete").exists()


def test_init_refuses_a_project_with_only_its_config(opened):
    for name in ("AGENTS.md", "CLAUDE.md", "context.md"):
        (opened / name).unlink()
    p = cli(opened, "init", str(opened))
    assert p.returncode != 0 and "workspace.json already exists" in p.stdout


# --- plugin -------------------------------------------------------------------

def test_plugin_hooks_run_through_the_launcher(opened):
    """Runs the exact commands in hooks.json the way Claude Code does: in sh, or Git Bash on Windows."""
    if os.name == "nt":
        git = shutil.which("git")
        shell = next((p for d in Path(git).resolve().parents if (p := d / "bin/bash.exe").is_file()), None) if git else None
    else:
        shell = shutil.which("sh")
    if not shell:
        pytest.skip("needs sh, or Git Bash on Windows")
    skill = SCRIPT.parent.parent
    hooks = json.loads((skill / "hooks/hooks.json").read_text(encoding="utf-8"))["hooks"]
    assert set(hooks) == {"UserPromptSubmit", "PreToolUse", "PostToolUse", "Stop"}

    def run(event, **data):
        payload = {"hook_event_name": event, "session_id": "s1", "cwd": str(opened), **data}
        p = subprocess.run([str(shell), "-c", hooks[event][0]["hooks"][0]["command"]], input=json.dumps(payload).encode(),
                           capture_output=True, env={**os.environ, "CLAUDE_PLUGIN_ROOT": skill.as_posix()})
        assert p.returncode == 0, p.stderr
        return p.stdout.decode()

    assert "Resume brief" in run("UserPromptSubmit", prompt="hello")
    assert '"deny"' in run("PreToolUse", tool_name="Edit", tool_input={"file_path": str(opened / "workspace.py")})
    assert run("PostToolUse", tool_name="Read", tool_input={"file_path": str(opened / PRD)}) == ""
    assert run("Stop") == ""


# --- publish ------------------------------------------------------------------------

PUBLISH_REPORT = "stages/20_build/23_validation/1_contracts/publish_report.json"


def git(folder, *args):
    p = subprocess.run(["git", "-C", str(folder), *args], capture_output=True, text=True, encoding="utf-8")
    assert p.returncode == 0, p.stderr
    return p.stdout.strip()


@pytest.fixture(scope="session")
def released_once(built):
    """An opened project whose output holds one released version."""
    with pytest.MonkeyPatch.context() as patch:
        patch.setenv("WORKSPACE_STATE_DIR", str(built / "state"))
        root = Path(shutil.copytree(built / "opened", built / "released"))
        release(root, "f", {"app.py": "x = 1\n", "README.md": "# Demo\n", ".gitignore": "*.dat\n",
                            "data/a.dat": "kept although ignored\n", "_notes/n.md": "private"})
    return root


@pytest.fixture
def public(env, monkeypatch):
    """An empty repository standing in for the public one, and a Git identity of its own."""
    write(env, "gitconfig", "[user]\n\tname = Ana\n\temail = ana@example.com\n[init]\n\tdefaultBranch = main\n")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(env / "gitconfig"))
    subprocess.run(["git", "init", "-q", "--bare", str(env / "public.git")], check=True)
    return env / "public.git"


def aim(root, repository):
    config(root, publish={"repository": Path(repository).as_posix()})
    p = request(root, "workspace.json")
    assert p.returncode == 0, p.stdout + p.stderr
    say(root, "approve")


@pytest.fixture
def released(env, released_once, public):
    root = Path(shutil.copytree(released_once, env / "proj"))
    aim(root, public)
    return root


def publish(root, version="v1.0", session="s1"):
    p = cli(root, "publish", version)
    hook(root, "PostToolUse", session=session, tool_name="Bash", tool_input={"command": "x"},
         tool_response={"stdout": p.stdout})
    return p


def release(root, name, files):
    for rel, text in files.items():
        write(root, LAB + f"{name}/{rel}", text)
    p = validated(root, name)
    assert p.returncode == 0, p.stdout + p.stderr
    say(root, "approve")
    p = cli(root, "promote", name)
    assert p.returncode == 0, p.stdout + p.stderr


def refs(repo):
    return git(repo, "for-each-ref", "--format=%(refname)").split()


def test_publish_previews_then_uploads_only_the_output(released, public):
    p = publish(released)
    assert p.returncode == 0, p.stdout + p.stderr
    assert "public.git" in p.stdout and "ana@example.com" in p.stdout and "app.py" in p.stdout
    assert "LICENSE" in p.stdout  # warns that it is missing
    assert refs(public) == []
    assert "publi" in say(released, "publicar")["systemMessage"].lower()
    p = publish(released)
    assert p.returncode == 0, p.stdout + p.stderr
    assert git(public, "ls-tree", "-r", "--name-only", "main").split() == [
        ".gitignore", "README.md", "app.py", "data/a.dat"]
    assert git(public, "log", "--format=%s|%ae|%ce", "main") == "Demo v1.0|ana@example.com|ana@example.com"
    assert git(public, "rev-parse", "v1.0") == git(public, "rev-parse", "main")


def test_each_version_is_one_commit(released, public):
    publish(released), say(released, "publish"), publish(released)
    release(released, "g", {"app.py": "x = 1  # v2\n"})
    release(released, "h", {"new.py": "z = 3\n", ".workspace-delete": "data/a.dat\n"})
    p = publish(released, "v2.0")
    assert "1 added, 1 changed, 1 removed" in p.stdout
    say(released, "publier")
    assert publish(released, "v2.0").returncode == 0
    assert git(public, "log", "--format=%s", "main").split("\n") == ["Demo v2.0", "Demo v1.0"]
    assert "data/a.dat" not in git(public, "ls-tree", "-r", "--name-only", "main")


@pytest.mark.parametrize("text", ["approve", "approve all", "approve publish_report", "publicar mañana",
                                  "no publicar"])
def test_only_the_publish_reply_publishes(released, public, text):
    assert publish(released).returncode == 0
    say(released, text)
    assert publish(released).returncode == 0
    assert refs(public) == []


def test_publish_reply_ignores_previews_from_other_sessions(released, public):
    assert publish(released, session="other").returncode == 0
    say(released, "publicar")
    assert cli(released, "publish", "v1.0").returncode == 0
    assert refs(public) == []


def test_publish_reply_approves_no_contract(released):
    config(released, test_timeout_seconds=30)
    assert request(released, "workspace.json").returncode == 0
    say(released, "publicar")
    assert "workspace.json" in approvals(released)["pending"]


def test_public_repository_changed_after_the_reply(released, public, env):
    publish(released), say(released, "publicar")
    git(env, "clone", "-q", str(public), "other")
    write(env, "other/LICENSE", "MIT\n")
    git(env / "other", "add", "-A")
    git(env / "other", "commit", "-qm", "Add license")
    git(env / "other", "push", "-q", "origin", "HEAD:main")
    p = publish(released)
    assert "removed  LICENSE" in p.stdout and "Published" not in p.stdout  # a new preview shows the removal
    assert refs(public) == ["refs/heads/main"]
    say(released, "publicar")
    assert "Published" in publish(released).stdout


def test_output_changed_since_release_is_not_published(released, public):
    write(released, "stages/30_output/app.py", "x = 1  # by hand\n")
    p = publish(released)
    assert p.returncode == 1 and "promote" in p.stdout and refs(public) == []


def test_line_endings_do_not_void_a_release(released):
    path = released / "stages/30_output/app.py"
    path.write_bytes(path.read_bytes().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n"))
    assert publish(released).returncode == 0


def test_nothing_released_yet(opened, public):
    aim(opened, public)
    p = publish(opened)
    assert p.returncode == 1 and "promote" in p.stdout


def test_publish_needs_an_approved_destination(released, env):
    config(released, publish={"repository": (env / "elsewhere.git").as_posix()})
    p = publish(released)
    assert p.returncode == 1 and "workspace.json" in p.stdout


def test_publish_needs_a_destination(opened):
    p = publish(opened)
    assert p.returncode == 1 and "repository" in p.stdout


@pytest.mark.parametrize("remote", ["https://github.com/Ana/Game.git", "git@github.com:ana/game",
                                    "ssh://git@github.com/ana/game.git"])
def test_never_publishes_into_the_workspace_repository(released, remote):
    git(released, "init", "-q")
    git(released, "remote", "add", "origin", remote)
    config(released, publish={"repository": "https://github.com/ana/game"})
    assert request(released, "workspace.json").returncode == 0
    say(released, "approve")
    p = publish(released)
    assert p.returncode == 1 and "same repository" in p.stdout


@pytest.mark.parametrize("value", ["https://github.com/a/b", {}, {"repository": ""}, {"repository": "--upload-pack=x"},
                                   {"repository": "https://ana:token@github.com/a/b"},
                                   {"repository": "https://ghp_token@github.com/a/b"},
                                   {"repository": "x", "branch": "-f"}, {"repository": "x", "force": True}])
def test_bad_publish_settings(project, value):
    config(project, publish=value)
    p = request(project, "workspace.json")
    assert p.returncode == 1 and "publish" in p.stdout and "unknown setting" not in p.stdout


@pytest.mark.parametrize("url", ["https://github.com/a/b.git", "git@github.com:a/b.git", "ssh://git@github.com/a/b"])
def test_good_publish_settings(project, url):
    config(project, publish={"repository": url, "branch": "main"})
    p = request(project, "workspace.json")
    assert p.returncode == 0, p.stdout


def test_a_version_is_published_once(released, public):
    publish(released), say(released, "publicar"), publish(released)
    p = publish(released)
    assert p.returncode == 1 and "v1.0" in p.stdout
    p = publish(released, "v1.1")
    assert p.returncode == 1 and "no changes" in p.stdout


@pytest.mark.parametrize("version", ["-f", "a..b", "a b", "x/y", "v1.lock"])
def test_bad_version_names(released, version):
    p = cli(released, "publish", "--", version)
    assert p.returncode == 1 and "version" in p.stdout


def test_unreachable_repository(released, env):
    aim(released, env / "missing.git")
    p = publish(released)
    assert p.returncode == 1 and "Error:" in p.stdout and "missing.git" in p.stdout


def test_secret_rule_added_after_release_blocks_publishing(released, public):
    write(released, IDEA + "security/policy.json", json.dumps({"forbidden_files": ["*.dat"]}))
    p = publish(released)
    assert p.returncode == 1 and "a.dat" in p.stdout and refs(public) == []


def test_an_approval_given_during_the_upload_is_kept(released, public, monkeypatch):
    publish(released), say(released, "publicar")
    real = workspace.run_git

    def approve_while_pushing(folder, *args, **kw):
        if args[0] == "push":
            log = workspace.load_approvals(released)
            log["approvals"].append({"document": "during.md", "sha256": "x"})
            workspace.write_json(released / APPROVALS, log)
        return real(folder, *args, **kw)

    monkeypatch.setattr(workspace, "run_git", approve_while_pushing)
    workspace.cmd_publish(released, type("Args", (), {"version": "v1.0"}))
    log = approvals(released)
    assert log["approvals"][-1]["document"] == "during.md" and log["published"][-1]["version"] == "v1.0"


def test_publish_report_is_protected(released):
    out = hook(released, "PreToolUse", tool_name="Edit", tool_input={"file_path": str(released / PUBLISH_REPORT)})
    assert out["hookSpecificOutput"]["permissionDecision"] == "deny"
    out = hook(released, "PreToolUse", tool_name="Bash", tool_input={"command": f"echo x > {PUBLISH_REPORT}"})
    assert out["hookSpecificOutput"]["permissionDecision"] == "deny"


@pytest.mark.parametrize("tool, tool_input", [("CronCreate", {"prompt": "publicar"}),
                                              ("ScheduleWakeup", {"prompt": "publish"}),
                                              ("Bash", {"command": "claude -p 'publicar' --resume abc"})])
def test_the_publish_reply_comes_from_the_user(opened, tool, tool_input):
    out = hook(opened, "PreToolUse", tool_name=tool, tool_input=tool_input)
    assert out["hookSpecificOutput"]["permissionDecision"] == "deny"


def test_status_reports_what_is_published(released):
    assert "Published: nothing yet" in cli(released, "status").stdout
    publish(released)
    assert "publish_report.json (reply publicar)" in cli(released, "status").stdout
    say(released, "publicar"), publish(released)
    out = cli(released, "status").stdout
    assert "Published: v1.0" in out and "not published" not in out
    release(released, "g", {"app.py": "x = 1  # v2\n"})
    assert "not published" in cli(released, "status").stdout


# --- research as a source, and guarded files seen from above --------------------

def test_research_reference_can_be_quoted(opened):
    write(opened, "stages/20_build/21_research/references/r.md", "Hens need two hours of dust bathing.")
    path = opened / PRD
    path.write_text(path.read_text(encoding="utf-8").replace(
        "- source: user", '- source: stages/20_build/21_research/references/r.md "two hours of dust bathing"', 1),
        encoding="utf-8")
    p = cli(opened, "request", PRD)
    assert p.returncode == 0, p.stdout


@pytest.mark.parametrize("rel", [APPROVALS, REPORT])
def test_records_are_guarded_from_the_folder_above(opened, env, rel):
    assert decision(env, "Bash", command=f"echo x > proj/{rel}") == "deny"


# --- several projects under one parent folder ----------------------------------

@pytest.fixture
def two(opened, beta):
    """`proj` is open and `beta` isn't unlocked yet; the session runs in the folder above both."""
    return opened, beta


def visit(env, root):
    hook(env, "PostToolUse", tool_name="Read", tool_input={"file_path": str(root / PRD)})


def ask(env, root, *docs):
    p = cli(root, "request", *docs)
    assert p.returncode == 0, p.stdout
    hook(env, "PostToolUse", tool_name="Bash", tool_input={"command": "x"}, tool_response={"stdout": p.stdout})


def waiting(root, rel=PRD):
    return rel in approvals(root)["pending"]


@pytest.mark.parametrize("last", ["proj", "beta", None])
@pytest.mark.parametrize("command, blocked", [
    # judged by the project each path belongs to, whichever was visited last
    ("rm -rf proj/stages/30_output", True),
    ("cd proj && rm -rf stages/30_output", True),
    ("cd beta && ls; cd ../proj && rm stages/30_output/a", True),
    ("P=proj; rm -rf $P/stages/30_output", True),
    ("D=proj/stages/30_output; python -c \"open('$D/a', 'w')\"", True),
    ("rm -rf */stages/30_output", True),
    ("mkdir beta/stages/20_build/22_lab/f", True),
    ("mkdir proj/stages/20_build/22_lab/f", False),
    ("cp beta/AGENTS.md /tmp/x; touch proj/stages/20_build/22_lab/a", False),
    ("cd proj; find . -name x; mkdir stages/20_build/22_lab/f", False),
    ("rm proj/workspace.py", True),
    ("rm elsewhere/workspace.py", False),
    ("cat > tool.py <<'E'\nREPORT = open(FOLDER + '/approvals.json', 'w')\nE", False),
    ("python -c \"print('a|b', \\\"x\\\")\"; rm proj/stages/30_output/a", True),
    ("rm -rf elsewhere/stages/30_output", False),
])
def test_guard_judges_each_path_by_its_project(two, env, last, command, blocked):
    if last:
        visit(env, env / last)
    assert bool(hook(env, "PreToolUse", tool_name="Bash", tool_input={"command": command})) is blocked


@pytest.mark.parametrize("command, blocked", [
    ("rm -rf workspaces/proj/stages/30_output", True),
    ("rm -rf workspaces/*/stages/30_output", True),
    ("for p in proj; do rm -rf workspaces/$p/stages/30_output; done", True),
    ("cd workspaces/proj && echo x >> stages/10_context/session_log.md", False),
])
def test_guard_finds_projects_kept_in_a_workspaces_folder(opened, env, command, blocked):
    (env / "workspaces").mkdir()
    shutil.move(opened, env / "workspaces/proj")
    assert (decision(env, "Bash", command=command) == "deny") is blocked


def test_guard_understands_git_bash_and_absolute_paths(two, env):
    path = (two[0] / "stages/30_output").as_posix()
    paths = [path] + (["/" + path[0].lower() + path[2:]] if os.name == "nt" else [])
    for p in paths:
        for command in (f"rm -rf {p}", f"cd {p} && rm a", f'cd "{p}/.." && rm -rf 30_output'):
            assert decision(env, "Bash", command=command) == "deny", command


@pytest.mark.parametrize("command, blocked", [
    ("cd {root} && echo x >> stages/10_context/session_log.md", False),
    ("cd ../..; echo x >> stages/10_context/session_log.md", False),
    ("echo x > app.py", True),
    ("cd ../..; cd stages/30_output; rm app.py", True),
    ("cd missing-folder; rm app.py", True),
    ("(cd ../.. && ls); rm app.py", True),
    ("cd ../.. && cd - && rm app.py", True),
])
def test_guard_follows_cd_out_of_the_output(opened, command, blocked):
    out = hook(opened, "PreToolUse", cwd=opened / "stages/30_output", tool_name="Bash",
               tool_input={"command": command.format(root=opened.as_posix())})
    assert bool(out) is blocked


@pytest.mark.parametrize("command, blocked", [
    ("python -c \"print(open('stages/30_output/a.json').read())\"", False),
    ("python - <<'E'\nimport json\nb = json.load(open('stages/30_output/a.json', encoding='utf8'))\nprint(b)\nE", False),
    (f"python -c \"print(open('{APPROVALS}', 'rb').read())\"", False),
    ("mkdir -p stages/20_build/22_lab/f; python -c \"print(open('stages/30_output/a').read())\"", False),
    ("python -c \"print(open('stages/30_output/a').read())\"; echo x > notes.txt", False),
    ("python -c \"open('stages/30_output/a', 'w')\"", True),
    ("python -c \"open('stages/30_output/a', mode='a')\"", True),
    ("python -c \"open('stages/30_output/a', 'r+b')\"", True),
    ("python -c \"open(str('stages/30_output/a'), 'w')\"", True),
    ("python -c \"from pathlib import Path; Path('stages/30_output/a').open('w')\"", True),
    ("python -c \"import sys; m = sys.argv[1]; open('stages/30_output/a', m)\" w", True),
    ("python -c \"print(1)\" > stages/30_output/a", True),
    ("python -c \"print(1)\"; rm stages/30_output/a", True),
    ("bash -c \"cd stages; rm 30_output/a\"", True),
])
def test_guard_tells_reading_scripts_from_writing_ones(opened, command, blocked):
    assert (decision(opened, "Bash", command=command) == "deny") is blocked


@pytest.mark.parametrize("command, blocked", [
    ("cat > notes.md <<'EOF'\nRun python workspace.py approve in a terminal\nEOF", False),
    ("cat > notes.md <<'EOF'\nhello\nEOF\npython workspace.py approve", True),
    ("cat > notes.md <<'EOF'\npython workspace.py approve\nEOF\nbash notes.md", True),
    ("cat > run.sh <<'EOF'\npython workspace.py approve\nEOF", True),
])
def test_guard_ignores_approve_in_a_saved_document(opened, command, blocked):
    assert (decision(opened, "Bash", command=command) == "deny") is blocked


READS = f"import json\nd = json.load(open('{APPROVALS}', encoding='utf-8'))\n"


@pytest.mark.parametrize("command, blocked", [
    (f"python - <<'P'\n{READS}open('found.txt', 'w').write(str(len(d)))\nP", False),
    (f"python - <<'P'\n{READS}with open('found.json', 'w') as f:\n    json.dump(d, f)\nP", False),
    (f"python - <<'P'\nfrom pathlib import Path\n{READS}Path('found.txt').write_text(str(d))\nP", False),
    (f"python - <<'P'\n{READS}open('{APPROVALS}', 'w').write('x')\nP", True),
    (f"python - <<'P'\n{READS}p = 'found.txt'\nopen(p, 'w').write('x')\nP", True),
    (f"python - <<'P'\nimport os\n{READS}os.remove('found.txt')\nP", True),
    (f"python - <<'P' > stages/30_output/a\n{READS}open('found.txt', 'w').write('x')\nP", True),
    (f"python - <<P\n{READS}open('found.txt', 'w').write('x')\nP", True),
    (f"python - <<'P'\n{READS}open('found.txt', 'w').write('x'\nP", True),
])
def test_guard_allows_a_script_only_when_every_target_is_known(opened, command, blocked):
    assert (decision(opened, "Bash", command=command) == "deny") is blocked


FULL_PATH = "C:/Python314/python.exe - <<'P'\n"


@pytest.mark.parametrize("command, blocked", [
    ("python -c \"import os; os.remove('stages/30_output/a')\"", True),
    (f"{FULL_PATH}{READS}open('found.txt', 'w').write(str(len(d)))\nP", False),
    (f"\"C:/Python314/python.exe\" -I - <<'P'\n{READS}open('found.txt', 'w').write(str(len(d)))\nP", False),
    (f"{FULL_PATH}{READS}open('{APPROVALS}', 'w').write('x')\nP", True),
    ("python -c \"print('rm stages/30_output/a')\" | sh", True),
])
def test_guard_reads_full_interpreter_paths_and_distrusts_pipes(opened, command, blocked):
    assert (decision(opened, "Bash", command=command) == "deny") is blocked


def test_approval_survives_visiting_another_project(two, env):
    proj, beta = two
    ask(env, proj, PRD)
    visit(env, beta)
    out = say(env, "approve")
    assert not waiting(proj) and "proj" in out["systemMessage"]


@pytest.mark.parametrize("text, approved", [("approve", None), ("approve all", None),
                                            ("approve product_requirement", None), ("approve proj", "proj"),
                                            ("aprobado beta", "beta"), ("approve other", None)])
def test_two_projects_waiting_need_a_name(two, env, text, approved):
    proj, beta = two
    ask(env, proj, PRD), ask(env, beta, PRD)
    context = say(env, text)["hookSpecificOutput"]["additionalContext"]
    assert waiting(proj) is (approved != "proj") and waiting(beta) is (approved != "beta")
    if not approved:
        assert "approve proj" in context and "approve beta" in context


def test_document_name_that_only_one_project_awaits(two, env):
    proj, beta = two
    ask(env, proj, PRD), ask(env, beta, ARC)
    say(env, "approve product_requirement")
    assert not waiting(proj) and waiting(beta, ARC)


def test_request_from_another_session_is_not_approved_from_above(two, env):
    proj, beta = two
    assert cli(proj, "request", PRD).returncode == 0
    visit(env, proj), visit(env, beta)
    say(env, "approve")
    assert waiting(proj)


def test_publish_reply_reaches_the_project_that_asked(released, beta, public, env):
    p = cli(released, "publish", "v1.0")
    hook(env, "PostToolUse", tool_name="Bash", tool_input={"command": "x"}, tool_response={"stdout": p.stdout})
    visit(env, beta)
    say(env, "publicar")
    assert cli(released, "publish", "v1.0").returncode == 0
    assert refs(public)


@pytest.mark.parametrize("text, chosen", [("publicar", []), ("publicar mañana", []), ("publicar beta", ["beta"])])
def test_two_previews_need_a_name(two, env, text, chosen):
    for root in two:
        write(root, workspace.PUBLISH_REPORT, json.dumps({"version": "v1", "repository": "x"}))
        workspace.mark_pending(root, [workspace.PUBLISH_REPORT])
        hook(env, "PostToolUse", tool_name="Bash", tool_input={"command": "x"}, tool_response={
            "stdout": f"[workspace] project: {root}\n[workspace] awaiting approval: {workspace.PUBLISH_REPORT}"})
    say(env, text)
    assert [r.name for r in two if not waiting(r, workspace.PUBLISH_REPORT)] == chosen


def test_scheduled_publish_reply_with_a_name_is_blocked(opened):
    assert decision(opened, "CronCreate", prompt="publicar proj", cron="* * * * *") == "deny"


# --- decision log ------------------------------------------------------------------

DECISIONS = "stages/10_context/decisions.md"


def decide(root, id="DEC-001", by="Sonnet, not asked", why="the main file was too long", affects="REQ-003",
           extra="", end=""):
    path = root / DECISIONS
    write(root, DECISIONS, path.read_text(encoding="utf-8")
          + f"\n- [{id}] 2026-12-30: batteries go in their own file{end}\n"
          f"  - by: {by}\n  - why: {why}\n  - rejected: none considered\n  - affects: {affects}\n{extra}")


def accepted(root):
    return json.loads((root / APPROVALS).read_text(encoding="utf-8")).get("decisions", {})


def test_decision_without_asking_is_shown_and_accepted(opened):
    feature(opened)
    decide(opened)
    p = validated(opened)
    assert p.returncode == 0, p.stdout + p.stderr
    for text in ("PASS  decisions", "Decided without asking you (1):\n  [DEC-001] batteries go in their own file",
                 "    why: the main file was too long", "and accept these decisions."):
        assert text in p.stdout
    assert accepted(opened) == {}
    say(opened, "approve")
    assert list(accepted(opened)) == ["DEC-001"]
    p = validated(opened)
    assert p.returncode == 0 and "DEC-001" not in p.stdout
    assert "authorize this tested version for release.\n" in p.stdout


@pytest.mark.parametrize("by", ["user", "Sonnet, asked"])
def test_decision_credited_to_the_user_needs_confirming(opened, by):
    feature(opened)
    decide(opened, by=by)
    p = validated(opened)
    assert "Confirm you decided this (1):\n  [DEC-001]" in p.stdout, p.stdout
    assert "Quoted from you" not in p.stdout and "why:" not in p.stdout
    decide_path = opened / DECISIONS
    write(opened, DECISIONS, decide_path.read_text(encoding="utf-8") + f'  - source: {BRIEF} "exports must be CSV"\n')
    p = validated(opened)
    assert "Quoted from you (1):\n  [DEC-001]" in p.stdout, p.stdout
    assert "Confirm you decided" not in p.stdout and "Decided without" not in p.stdout


@pytest.mark.parametrize("changes", [
    [{"why": ""}], [{"by": "Sonnet"}], [{"affects": "REQ-999"}], [{"end": "", "extra": "", "id": "DEC-1"}],
    [{}, {}], [{"by": "user", "extra": f'  - source: {BRIEF} "this sentence is not there"\n'}],
    [{"by": "user", "extra": "  - source: user\n"}], "bad date",
])
def test_bad_decisions_fail_validation(opened, changes):
    feature(opened)
    if changes == "bad date":
        decide(opened)
        text = (opened / DECISIONS).read_text(encoding="utf-8")
        write(opened, DECISIONS, text.replace("[DEC-001] 2026-12-30", "[DEC-001] 2026-13-40"))
    else:
        for change in changes:
            decide(opened, **change)
    p = validated(opened)
    assert p.returncode != 0 and "FAIL  decisions" in p.stdout, p.stdout + p.stderr
    assert "PASS  tests" not in p.stdout
    assert REPORT not in approvals(opened)["pending"]


def test_old_decision_lines_are_ignored(opened):
    feature(opened)
    path = opened / DECISIONS
    write(opened, DECISIONS, path.read_text(encoding="utf-8")
          + "\n- 2026-12-26: something\n  - with a detail\n<!--\n- [DEC-9] an example\n-->\n")
    p = validated(opened)
    assert p.returncode == 0 and "PASS  decisions" in p.stdout, p.stdout + p.stderr
    assert "something" not in p.stdout and "Decided" not in p.stdout


def test_changed_decision_is_pending_again(opened):
    feature(opened)
    decide(opened)
    validated(opened)
    say(opened, "approve")
    text = (opened / DECISIONS).read_text(encoding="utf-8")
    write(opened, DECISIONS, text.replace("own file\n", "own file (replaced on 2026-12-31)\n"))
    assert "DEC-001" not in validated(opened).stdout
    write(opened, DECISIONS, text.replace("the main file was too long", "tests need it apart"))
    assert "why: tests need it apart" in validated(opened).stdout


def test_decision_marks_ignore_line_endings():
    text = ("# Decisions\n\n- [DEC-001] 2026-12-30: one  \n  - by: user\n  - why: a long\n    reason\n"
            "  - rejected: none\n  - affects: none\n")
    lf, errors = workspace.parse_decisions(text)
    crlf, _ = workspace.parse_decisions(text.replace("\n", "\r\n"))
    replaced, _ = workspace.parse_decisions(text.replace("one  \n", "one (replaced on 2026-12-31)\n"))
    assert not errors and lf[0]["why"] == "a long reason" and lf[0]["line"] == 3 and lf[0]["affects"] == []
    assert lf[0]["mark"] == crlf[0]["mark"] == replaced[0]["mark"] and len(lf[0]["mark"]) == 16
    assert replaced[0]["replaced"] and not lf[0]["replaced"]


def test_accepted_decision_survives_a_removed_requirement(opened):
    feature(opened)
    decide(opened, affects="REQ-003")
    validated(opened)
    say(opened, "approve")
    assert "DEC-001" in accepted(opened)
    write(opened, PRD, (opened / PRD).read_text(encoding="utf-8").replace("REQ-003", "REQ-030"))
    assert request(opened, PRD).returncode == 0
    say(opened, "approve")
    p = validated(opened)
    assert p.returncode == 0, p.stdout + p.stderr


def test_report_without_decisions_can_be_approved(opened):
    feature(opened)
    validated(opened)
    report = json.loads((opened / REPORT).read_text(encoding="utf-8"))
    report.pop("decisions", None)
    write(opened, REPORT, json.dumps(report))
    workspace.mark_pending(opened, [REPORT])
    assert workspace.record(opened, [REPORT], "approve", "s1") == ([REPORT], [])


def test_approving_a_document_accepts_no_decisions(opened):
    decide(opened)
    write(opened, PRD, (opened / PRD).read_text(encoding="utf-8").replace("about Purpose", "about the purpose"))
    assert request(opened, PRD).returncode == 0
    say(opened, "approve")
    assert approvals(opened)["approvals"][-1]["document"] == PRD and accepted(opened) == {}


def test_terminal_approval_shows_decisions(opened, monkeypatch, capsys):
    feature(opened)
    decide(opened)
    validated(opened)
    seen = []
    monkeypatch.setattr(sys.stdin, "isatty", lambda: True, raising=False)
    monkeypatch.setattr(sys.stdout, "isatty", lambda: True, raising=False)
    monkeypatch.setattr("builtins.input", lambda question: seen.append(capsys.readouterr().out) or "y")
    workspace.cmd_approve(opened, None)
    assert "Decided without asking you (1):" in seen[0]
    assert "DEC-001" in accepted(opened)


def test_status_counts_pending_decisions(opened):
    assert "Decisions" not in cli(opened, "status").stdout
    decide(opened)
    out = cli(opened, "status").stdout
    assert "Decisions waiting for the user: 1\n" in out and "with errors" not in out
    decide(opened, id="DEC-002", why="")
    out = cli(opened, "status").stdout
    assert "Decisions waiting for the user: 2\n" in out
    assert "Decisions with errors: 1; run validate to see them" in out


def test_unreadable_decisions_file_is_an_error_not_a_crash(opened):
    (opened / DECISIONS).write_bytes(b"\xff\xfe\x00")
    p = cli(opened, "status")
    assert p.returncode == 0 and "Decisions with errors: 1" in p.stdout, p.stdout + p.stderr
    (opened / DECISIONS).unlink()
    p = cli(opened, "status")
    assert p.returncode == 0 and "Decisions" not in p.stdout, p.stdout + p.stderr


def test_templates_teach_decisions(project):
    log = (project / DECISIONS).read_text(encoding="utf-8")
    assert workspace.parse_decisions(log) == ([], [])
    assert "not asked" in log and "rejected" in log
    plan = (project / "stages/10_context/plans/_template.md").read_text(encoding="utf-8")
    assert any(line.startswith("Covers:") for line in plan.splitlines())
    assert "## Decided while building" in plan.splitlines()
    assert "not asked" in (project / "AGENTS.md").read_text(encoding="utf-8")


# --- impact ------------------------------------------------------------------

PLANS = "stages/10_context/plans/"
RULES = "stages/20_build/23_validation/2_tests/validation_rules.md"


def append(root, rel, text):
    path = root / rel
    write(root, rel, (path.read_text(encoding="utf-8") if path.is_file() else "") + text)


def cite(root):
    append(root, ARC, "\n- [ARC-090] Storage follows REQ-003\n  - source: user\n")
    decide(root, affects="REQ-003")
    append(root, DECISIONS, "\n- 2026-12-29: kept REQ-003 as it was (replaced on 2026-12-30)\n")
    write(root, PLANS + "a.md", "# a\n\nCovers: REQ-001, REQ-003\n")
    write(root, PLANS + "b.md", "# b\n\nThis Covers: REQ-003 only in passing.\n")
    append(root, "stages/10_context/session_log.md", "\nDid REQ-003, then REQ-003 again.\n")
    write(root, BRIEF, (root / BRIEF).read_text(encoding="utf-8") + "\nAbout REQ-003.\n")


def groups(out):
    """{group heading: [its lines]} of an impact report."""
    found, current = {}, None
    for line in out.splitlines():
        if line.startswith("    "):
            found[current].append(line.strip())
        elif line.startswith("  "):
            current = line.strip()
            found[current] = []
    return found


def test_impact_groups_what_cites_an_id(opened):
    cite(opened)
    append(opened, RULES, "- [RUL-002] Checks REQ-003\n  - source: user\n")
    write(opened, "stages/20_build/21_research/r.md", "REQ-003")
    write(opened, LAB + "f/_notes/n.md", "REQ-003")
    append(opened, "context.md", "\nREQ-003 <!-- hidden -->\n")
    write(opened, "stages/10_context/todo.md", "<!-- REQ-003 -->\n")
    p = cli(opened, "impact", "REQ-003")
    assert p.returncode == 0, p.stdout + p.stderr
    assert p.stdout.startswith("[REQ-003] ")
    found = groups(p.stdout)
    assert list(found) == [f"Defined in: {PRD}", "Statements that cite it:", "Decisions:", "Plans that cover it:",
                           "Plans that mention it:", "Research and original messages:", "Other notes:",
                           "Session log: 2 mentions"]
    assert found["Statements that cite it:"] == ["[ARC-090] Storage follows REQ-003", "[RUL-002] Checks REQ-003"]
    assert found["Decisions:"] == ["[DEC-001] batteries go in their own file",
                                   "2026-12-29: kept REQ-003 as it was (replaced on 2026-12-30)"]
    assert found["Plans that cover it:"] == [PLANS + "a.md"]
    assert found["Plans that mention it:"] == [PLANS + "b.md"]
    assert found["Research and original messages:"] == [BRIEF, "stages/20_build/21_research/r.md"]
    assert found["Other notes:"] == ["context.md", LAB + "f/_notes/n.md"]
    assert p.stdout.endswith('Not checked: code, and ranges such as "REQ-001 to REQ-004". '
                             "1 plan has no Covers line, so it may be missing here.\n")


def test_impact_matches_the_exact_id(opened):
    cite(opened)
    before = cli(opened, "impact", "REQ-003").stdout
    assert "[ARC-090]" in before
    write(opened, "stages/10_context/todo.md", "REQ-0031 and XREQ-003")
    append(opened, "stages/10_context/session_log.md", "\nREQ-0031 XREQ-003\n")
    assert cli(opened, "impact", "REQ-003").stdout == before


def test_impact_accepts_lower_case(opened):
    cite(opened)
    upper, lower = cli(opened, "impact", "REQ-003"), cli(opened, "impact", "req-003")
    assert upper.returncode == 0 == lower.returncode and lower.stdout == upper.stdout


def test_impact_of_an_undefined_id(opened):
    write(opened, "stages/10_context/todo.md", "REQ-099 someday")
    p = cli(opened, "impact", "REQ-099")
    assert p.returncode == 0 and p.stdout.startswith("[REQ-099] not defined\n"), p.stdout + p.stderr
    assert "Defined in" not in p.stdout
    p = cli(opened, "impact", "REQ-098")
    assert p.returncode == 1 and "[REQ-098] not defined" in p.stdout, p.stdout + p.stderr


def test_impact_rejects_what_is_not_an_id(opened):
    for name in ("REQ", "REQ-3", "REQ-003x", "widgets"):
        p = cli(opened, "impact", name)
        assert p.returncode == 1 and p.stdout.startswith("Error: "), p.stdout + p.stderr


def test_impact_of_a_decision_or_a_rule(opened):
    decide(opened, affects="REQ-003", end=" (replaced on 2026-12-31)")
    decide(opened, id="DEC-002", why="it replaces DEC-001", affects="RUL-001")
    p = cli(opened, "impact", "DEC-001")
    assert p.returncode == 0, p.stdout + p.stderr
    assert p.stdout.startswith("[DEC-001] batteries go in their own file (replaced on 2026-12-31)\n")
    assert groups(p.stdout) == {f"Defined in: {DECISIONS}": [],
                                "Decisions:": ["[DEC-002] batteries go in their own file"]}
    p = cli(opened, "impact", "RUL-001")
    assert p.stdout.startswith("[RUL-001] App value is one\n"), p.stdout + p.stderr
    assert groups(p.stdout) == {f"Defined in: {RULES}": [],
                                "Decisions:": ["[DEC-002] batteries go in their own file"]}


def test_impact_cuts_long_text_and_counts_plans(opened):
    append(opened, ARC, f"\n- [ARC-090] {'x' * 200} REQ-003\n  - source: user\n")
    for name in ("b", "c"):
        write(opened, PLANS + f"{name}.md", "<!--\nCovers: REQ-003\n-->\n")
    out = cli(opened, "impact", "REQ-003").stdout
    assert f"    [ARC-090] {'x' * 160}...\n" in out
    assert "2 plans have no Covers line, so they may be missing here." in out
    for name in ("b", "c"):
        (opened / PLANS / f"{name}.md").unlink()
    assert "no Covers line" not in cli(opened, "impact", "REQ-003").stdout


def test_impact_skips_installed_packages(opened):
    write(opened, LAB + "f/node_modules/x/README.md", "REQ-003")
    out = cli(opened, "impact", "REQ-003").stdout
    assert "Defined in" in out and "node_modules" not in out


def test_impact_reads_files_that_are_not_utf8(opened):
    (opened / "stages/10_context/todo.md").write_bytes("café REQ-003".encode("cp1252"))
    (opened / DECISIONS).write_bytes(b"\xff\xfe\x00")
    p = cli(opened, "impact", "REQ-003")
    assert p.returncode == 0 and "stages/10_context/todo.md" in p.stdout, p.stdout + p.stderr


def test_impact_changes_nothing(opened):
    cite(opened)

    def snapshot():
        return {p: p.read_bytes() for p in opened.rglob("*") if p.is_file()}

    before = snapshot()
    assert cli(opened, "impact", "REQ-003").returncode == 0
    assert snapshot() == before


def test_impact_keeps_the_replacement_of_a_long_old_line(opened):
    append(opened, DECISIONS, f"\n- 2026-12-27: REQ-003 {'x' * 200} (replaced on 2026-12-28 by a new (shorter) version)\n")
    line = groups(cli(opened, "impact", "REQ-003").stdout)["Decisions:"][0]
    assert line.startswith("2026-12-27: REQ-003 x") and line.endswith("x... (replaced on 2026-12-28 by a new (shorter) version)")


# --- any tool and model ----------------------------------------------------------

def test_messages_offer_the_terminal(released):
    terminal = 'Without the Claude Code hooks, the user runs "python workspace.py approve" in their own terminal.'
    assert terminal not in cli(released, "status").stdout
    write(released, ARC, (released / ARC).read_text(encoding="utf-8").replace("Statement about", "Note on", 1))
    outputs = [request(released, ARC).stdout]
    status = cli(released, "status").stdout.splitlines()
    waiting = [line.startswith("Waiting for the user's reply") for line in status].index(True)
    assert status[waiting + 1] == terminal
    say(released, "approve")
    write(released, LAB + "g/app.py", "x = 1  # v2\n")
    outputs += [validated(released, "g").stdout, publish(released).stdout]
    for out in outputs + ["\n".join(status)]:
        assert terminal in out and "workspace.py approve" in out, out
    agents = (released / "AGENTS.md").read_text(encoding="utf-8")
    assert "Models:" in agents and "Never run `approve` yourself" in agents
    named = [line for line in agents.splitlines() if "Opus" in line or "Sonnet" in line]
    assert len(named) == 1 and named[0].startswith("Models:"), named
