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
APPROVALS = "stages/20_stages/23_validation/1_contracts/approvals.json"
REPORT = "stages/20_stages/23_validation/2_tests/validation_report.json"
LAB = "stages/20_stages/22_lab/"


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
    monkeypatch.setenv("MWP_STATE_DIR", str(tmp_path / "state"))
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
    write(project, "stages/20_stages/23_validation/2_tests/validation_rules.md",
          "# Validation rules\n\n## Rules\n\n- [RUL-001] App value is one\n  - source: user\n")
    assert request(project, "all").returncode == 0
    say(project, "approve")
    return project


@pytest.fixture(scope="session")
def built(tmp_path_factory):
    """Build each starting point once; every test gets its own copy."""
    base = tmp_path_factory.mktemp("built")
    with pytest.MonkeyPatch.context() as patch:
        patch.setenv("MWP_STATE_DIR", str(base / "state"))
        shutil.copytree(build_project(base / "project"), base / "opened")
        build_opened(base / "opened")
    return base


@pytest.fixture
def project(env, built):
    return Path(shutil.copytree(built / "project", env / "proj"))


@pytest.fixture
def opened(env, built):
    return Path(shutil.copytree(built / "opened", env / "proj"))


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
    assert "Idea approved" in (opened / "context.md").read_text(encoding="utf-8")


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


def test_model_findings_cannot_be_a_source(opened):
    out = "stages/20_stages/21_research/outputs/f.md"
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


# --- blocking ---------------------------------------------------------------

def decision(root, tool, **tool_input):
    out = hook(root, "PreToolUse", tool_name=tool, tool_input=tool_input)
    return out.get("hookSpecificOutput", {}).get("permissionDecision")


def test_gate_blocks_until_unlocked(project):
    for rel in (LAB + "f/app.py", "stages/30_output/app.py", "stages/20_stages/21_research/outputs/a.md"):
        assert decision(project, "Write", file_path=str(project / rel)) == "deny"
    assert decision(project, "Write", file_path=str(project / PRD)) is None
    assert decision(project, "Bash", command="mkdir -p stages/20_stages/22_lab/f") == "deny"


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
    ("cp stages/30_output/a.py stages/20_stages/22_lab/f/a.py", False),
    (f"cat {APPROVALS} 2>/dev/null", False),
    ("python workspace.py request all", False),
    ("python workspace.py promote f", False),
    ("grep -n approve workspace.py", False),
    ("git status", False),
])
def test_shell_commands(opened, command, blocked):
    assert (decision(opened, "Bash", command=command) == "deny") is blocked
    assert (decision(opened, "PowerShell", command=command) == "deny") is blocked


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


def test_status_ignores_template_examples(env, tmp_path):
    root = tmp_path / "fresh"
    assert cli(tmp_path, "init", str(root), "--name", "Fresh").returncode == 0
    out = cli(root, "status").stdout
    assert "Purpose: not agreed yet" in out
    assert "One claim per statement" not in out and "Open question [" not in out


# --- projects created before the rename ----------------------------------------

@pytest.fixture
def legacy(opened):
    """The opened project as the skill used to create it: mwp.json and mwp.py, approved under those names."""
    (opened / "workspace.json").rename(opened / "mwp.json")
    (opened / "workspace.py").rename(opened / "mwp.py")
    path = opened / APPROVALS
    path.write_text(path.read_text(encoding="utf-8").replace("workspace.json", "mwp.json"), encoding="utf-8")
    return opened


def test_legacy_approvals_still_hold(legacy):
    p = cli(legacy, "contracts")
    assert p.returncode == 0 and "approved    mwp.json" in p.stdout and "workspace.json" not in p.stdout
    p = subprocess.run([sys.executable, "mwp.py", "status"], cwd=legacy, capture_output=True, text=True)
    assert p.returncode == 0 and "Demo" in p.stdout
    assert "Phase" in say(legacy, "hello")["hookSpecificOutput"]["additionalContext"]


def test_legacy_project_is_still_guarded(legacy):
    assert decision(legacy, "Edit", file_path=str(legacy / "mwp.py")) == "deny"
    assert decision(legacy, "Bash", command="python mwp.py approve") == "deny"
    assert decision(legacy, "Bash", command="echo x > mwp.py") == "deny"
    edit(legacy, LAB + "f/auth/login.py")
    assert "security level in mwp.json" in hook(legacy, "Stop")["reason"]


def test_legacy_script_output_is_still_recognised(legacy):
    write(legacy, PRD, doc("product_requirement.md", "NEW"))
    out = cli(legacy, "request", PRD).stdout.replace("[workspace]", "[mwp]")
    assert "[mwp] awaiting approval" in out
    hook(legacy, "PostToolUse", tool_name="Bash", tool_input={"command": "x"}, tool_response={"stdout": out})
    before = len(approvals(legacy)["approvals"])
    say(legacy, "approve")
    assert len(approvals(legacy)["approvals"]) == before + 1


@pytest.mark.parametrize("name", [".workspace-delete", ".mwp-delete"])
def test_delete_list_removes_from_output(legacy, name):
    feature(legacy)
    write(legacy, LAB + "f/old.py", "y = 1\n")
    assert validated(legacy).returncode == 0
    say(legacy, "approve")
    assert cli(legacy, "promote", "f").returncode == 0
    write(legacy, LAB + f"g/{name}", "old.py\n")
    assert validated(legacy, "g").returncode == 0
    say(legacy, "approve")
    assert cli(legacy, "promote", "g").returncode == 0
    out = legacy / "stages/30_output"
    assert (out / "app.py").exists() and not (out / "old.py").exists() and not (out / name).exists()


def test_init_refuses_a_legacy_project(legacy):
    for name in ("AGENTS.md", "CLAUDE.md", "context.md"):
        (legacy / name).unlink()
    p = cli(legacy, "init", str(legacy))
    assert p.returncode != 0 and "mwp.json already exists" in p.stdout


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
