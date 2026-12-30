#!/usr/bin/env python3
"""Workspace project checker. Standard library only; no model takes part in any verdict.

Usage: workspace.py [--project DIR] COMMAND
  init DIR [--name NAME]   create a project (skill copy only)
  add MODULE               add an optional document (skill copy only)
  status                   print the resume brief
  idea [DOC...]            print the shared understanding without its sources
  contracts                check every contract
  impact ID                list what cites a requirement or decision, before changing it; only reads
  request DOC... | all     check documents and mark them as awaiting approval
  approve                  yes/no prompt for the user, in a terminal
  unlock                   create the remaining stages once the idea is approved
  validate FEATURE         check contracts, policy, data and tests
  promote FEATURE          install the approved, tested version
  publish VERSION          preview the output, then upload it to its own repository once the user confirms
  hook                     Claude Code hook entry point (JSON on stdin)
"""
import bisect
import fnmatch
import hashlib
import json
import os
import re
import sys
import time
from pathlib import Path

# argparse, shutil, subprocess and tempfile are imported where used: hooks run around every tool call.

CONFIG = "workspace.json"
SCRIPT = "workspace.py"
DELETE_LIST = ".workspace-delete"

IDEA = "stages/00_idea"
CONTEXT = "stages/10_context"
BUILD = "stages/20_build"
RESEARCH = BUILD + "/21_research"
LAB = BUILD + "/22_lab"
VALIDATION = BUILD + "/23_validation"
CONTRACTS = VALIDATION + "/1_contracts"
TESTS = VALIDATION + "/2_tests"
OUTPUT = "stages/30_output"
ARCHIVE = "stages/90_archive"
APPROVALS = CONTRACTS + "/approvals.json"
CONTRACT_REPORT = CONTRACTS + "/contract_report.json"
VALIDATION_REPORT = TESTS + "/validation_report.json"
PUBLISH_REPORT = CONTRACTS + "/publish_report.json"
DECISIONS = CONTEXT + "/decisions.md"
PRD = IDEA + "/product_requirement.md"
ARC = IDEA + "/system_architecture.md"

SECTIONS = {
    "product_requirement.md": ["Purpose", "Users", "Scope", "Out of scope", "Success criteria",
                               "Constraints", "Open questions"],
    "system_architecture.md": ["Components", "Data flow", "Boundaries", "Technology choices", "Open questions"],
    "secure_design.md": ["Data", "Trust boundaries", "Threats and mitigations", "Secrets", "Accepted risks",
                         "Open questions"],
    "threat_model.md": ["Assets", "Threats", "Mitigations", "Open questions"],
    "domain_dictionary.md": ["Terms", "Open questions"],
    "coding_standards.md": ["Rules", "Open questions"],
    "validation_rules.md": ["Rules"],
}
SECURITY_DOCS = {
    "none": [],
    "baseline": [IDEA + "/secure_design.md"],
    "elevated": [IDEA + "/security/" + n for n in ("secure_design.md", "threat_model.md", "policy.json")],
}
MODULES = {
    "dictionary": {"domain_dictionary.md": IDEA},
    "standards": {"coding_standards.md": IDEA},
    "security-baseline": {"secure_design.md": IDEA},
    "security-elevated": {n: IDEA + "/security" for n in ("secure_design.md", "threat_model.md", "policy.json")},
}
CONFIG_KEYS = {"name", "security", "test_commands", "test_timeout_seconds", "data_contracts",
               "required_files", "triggers", "publish"}
DEFAULT_TRIGGERS = {
    "architecture": ["package.json", "requirements*.txt", "pyproject.toml", "go.mod", "cargo.toml", "dockerfile",
                     "docker-compose*", "*.tf", "*.sql", "**/migrations/**"],
    "security": ["**/auth/**", "*login*", "*password*", "*secret*", "*credential*", ".env*", "*crypt*",
                 "*permission*"],
}
SECRET_PATTERNS = [r"AKIA[0-9A-Z]{16}", r"-----BEGIN [A-Z ]*PRIVATE KEY-----", r"gh[pousr]_[A-Za-z0-9]{36}",
                   r"sk-ant-[A-Za-z0-9_-]{20,}", r"xox[abprs]-[A-Za-z0-9-]{10,}"]
SKIP = {"node_modules", ".venv", "venv", "__pycache__", ".git", ".pytest_cache", "_notes", ".gitkeep",
        DELETE_LIST}
MIN_QUOTE = 12
FIRST_LOG_REMINDER = 3  # unlogged edits before the first reminder, so tiny fixes stay quiet
LOG_REMINDER_EDITS = 15  # after the first reminder, wait for this many more edits
RESUME_LIMIT = 8000  # suggested ceiling, in tokens, for what "Resume here" reads
CHARS_PER_TOKEN = 3.5  # a rough estimate; Spanish and French use more tokens than English
TERMINAL = 'Without the Claude Code hooks, the user runs "python workspace.py approve" in their own terminal.'

STAGE_CONTEXTS = {
    "stages/20_build/context.md": """# Build: contract

## Inputs

- `stages/00_idea/`: the approved shared understanding

## Process

Work moves from research to lab to validation. Contracts are checked before tests, and tests before output.

## Outputs

- `stages/30_output/`: tested and approved versions only

## Do not load

`stages/90_archive/`, or files that the current plan does not name.

## Check

Each stage passes its own check before the next one starts.
""",
    RESEARCH + "/context.md": """# Research: contract

## Inputs

- `stages/00_idea/`: what we need to learn, and why
- `stages/20_build/21_research/references/`: source material, saved as found

## Process

Collect sources in references, then write findings that cite them. Findings that challenge the idea become a proposed change to it.

## Outputs

- `stages/20_build/21_research/outputs/`: findings for the lab

## Do not load

References that do not bear on the question being researched.

## Check

Every finding names the reference behind it, and the reviewer opens that reference to confirm it.
""",
    LAB + "/context.md": """# Lab: contract

## Inputs

- `stages/00_idea/`: scope and architecture
- `stages/20_build/21_research/outputs/`: findings

## Process

One folder per feature, holding only new or changed files with the same paths as the output. Notes stay in `_notes`.

## Outputs

- `stages/20_build/22_lab/`: feature folders ready to validate

## Do not load

Other features' folders, `stages/90_archive/`, or research that the plan does not name.

## Check

The reviewer compares the changes with the plan and runs its checks. Then `workspace.py validate <feature>` must pass.
""",
    VALIDATION + "/context.md": """# Validation: contract

## Inputs

- `stages/20_build/23_validation/1_contracts/`: approvals and data schemas
- `stages/20_build/23_validation/2_tests/`: rules and tests
- `stages/20_build/22_lab/`: the feature to check

## Process

The script checks contracts, then policy, data and tests. No model decides the result. Failures are fixed in the lab and validated again.

## Outputs

- `stages/20_build/23_validation/2_tests/`: the validation report, with file-level reasons

## Do not load

Other features' folders, or research.

## Check

`workspace.py validate <feature>` passes, and the user approves that exact report.
""",
    OUTPUT + "/context.md": """# Output: contract

## Inputs

- `stages/20_build/23_validation/2_tests/`: a passing report approved by the user

## Process

The script archives the current version and installs the tested one. Nothing here is edited by hand.

## Outputs

- `stages/30_output/`: the latest approved working version
- `stages/90_archive/`: previous versions

## Do not load

`stages/90_archive/`, unless an earlier version is needed.

## Check

`workspace.py promote <feature>` installs only the version the user approved.
""",
}
FIRST_CONTEXTS = {
    IDEA + "/context.md": """# Idea: contract

## Inputs

- `stages/10_context/raw_inputs/`: briefs and notes from the user, word for word

## Process

The user and the model build each document together. Every statement has a source, and the user approves each document.

## Outputs

- `stages/00_idea/`: the shared understanding that every other stage follows

## Do not load

Research, lab or output files, except a reference that a statement quotes.

## Check

The script confirms that every statement has a source, and the user approves each document.
""",
    CONTEXT + "/context.md": """# Session context: contract

## Inputs

- `stages/00_idea/`: the direction to keep

## Process

Record each work session and its pending tasks, so the next session can continue without the chat history.

## Outputs

- `stages/10_context/session_log.md`: newest entry first
- `stages/10_context/decisions.md`: recorded decisions, newest first
- `stages/10_context/todo.md`: pending tasks

## Do not load

Older log entries or `decisions.md`, unless the current step needs them.

## Check

A new session can name the phase and the next step from `context.md` and the newest log entry.
""",
}


class Problem(Exception):
    """An expected failure with a message for the user."""


# --- files -------------------------------------------------------------------

def read(path):
    return Path(path).read_text(encoding="utf-8-sig")


def write_json(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    os.replace(tmp, path)


def digest(path):
    """SHA-256 that ignores CRLF/LF differences, so git settings don't void approvals."""
    return hashlib.sha256(Path(path).read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def find_root(start):
    try:
        start = Path(start).resolve()
    except (OSError, ValueError):
        return None
    for folder in [start, *start.parents]:
        if (folder / "stages").is_dir() and (folder / CONFIG).is_file():
            return folder
    return None


def relative(root, path):
    """Path relative to the project with forward slashes, or None if it is outside."""
    try:
        return Path(path).resolve().relative_to(Path(root).resolve()).as_posix()
    except (OSError, ValueError):
        return None


def product_files(folder):
    """Files in a product tree. The output stage's own context.md is not part of the product."""
    files = {}
    folder = Path(folder)
    if not folder.is_dir():
        return files
    for base, dirs, names in os.walk(folder):
        for name in list(dirs) + names:
            if name not in SKIP and (Path(base) / name).is_symlink():
                raise Problem(f"links are not supported: {Path(base) / name}")
        dirs[:] = sorted(d for d in dirs if d not in SKIP)
        for name in sorted(names):
            if name not in SKIP:
                path = Path(base) / name
                files[path.relative_to(folder).as_posix()] = path
    files.pop("context.md", None)
    return files


def matches(rel, pattern):
    rel, pattern = rel.lower(), pattern.lower()
    if "/" in pattern:
        return fnmatch.fnmatchcase("/" + rel, pattern) or fnmatch.fnmatchcase(rel, pattern)
    return fnmatch.fnmatchcase(rel.rsplit("/", 1)[-1], pattern)


def load_config(root):
    try:
        data = json.loads(read(root / CONFIG))
    except ValueError as e:
        raise Problem(f"{CONFIG} is not valid JSON: {e}")
    if not isinstance(data, dict):
        raise Problem(f"{CONFIG} must be an object")
    return data


def load_approvals(root):
    data = {"pending": {}, "approvals": [], "gate_opened": None, "released": None, "published": [], "statements": {},
            "promoted": {}, "decisions": {}}
    path = root / APPROVALS
    if path.exists():
        try:
            data.update(json.loads(read(path)))
        except ValueError as e:
            raise Problem(f"{APPROVALS} is not valid JSON: {e}")
    return data


# --- contracts ---------------------------------------------------------------

def documents(root, opened):
    """Every contract that must be valid and approved at this point in the project."""
    docs = [CONFIG, PRD, ARC, IDEA + "/context.md", CONTEXT + "/context.md"]
    docs += [p.relative_to(root).as_posix() for p in sorted((root / IDEA).rglob("*"))
             if p.is_file() and p.name != ".gitkeep"]
    if opened:
        docs += [*STAGE_CONTEXTS, TESTS + "/validation_rules.md"]
        docs += [p.relative_to(root).as_posix() for p in sorted((root / CONTRACTS / "schemas").glob("*.json"))]
    return list(dict.fromkeys(docs))


HEADING = re.compile(r"^#{1,6} +(.+?)\s*$")
STATEMENT = re.compile(r"^- \[([A-Z]{1,6}-\d{3,})\] +(\S.*)$")
SOURCE = re.compile(r"^\s+- source: *(.*?)\s*$")
STATUS = re.compile(r"^\s+- status: *(.*?)\s*$")
QUOTED = re.compile(r'^(\S+)\s+"(.+)"$')
BLOCK_START = re.compile(r"\s*(?:(?:[-*+]|\d+[.)]|#{1,6})(?:\s+|$)|\|)")
LIST_ITEM = re.compile(r"\s*(?:[-*+]|\d+[.)])(?:\s+|$)")
FENCE = re.compile(r"\s*```[^`]*$")
SENTENCE_END = re.compile(r"""[.!?]["'”’»)\]}]*(?= )""")
# A period after one of these does not end a sentence. Merging two sentences only shows more.
ABBREVIATION = re.compile(r"(?<!\w)(?:e\.g|i\.e|etc|vs|cf|approx|p\. ?ej|ej|sr|sra|dr|dra|mr|mrs|ms|núm|pág|art|m|mme)\.$",
                          re.I)
MAX_CONTEXT = 300  # characters shown on each side of a quote
MAX_ABOVE = 150  # characters shown of each heading, introduction or parent item
PLACEHOLDER = re.compile(r"\b(TBD|TODO|FIXME|XXX)\b|<[A-Za-z][^>\n]*>|<!--|\{\{|\?\?\?|lorem ipsum")


def placeholders(text):
    errors = []
    for number, line in enumerate(text.splitlines(), 1):
        if not SOURCE.match(line):
            found = PLACEHOLDER.search(re.sub(r"`[^`]*`", "", line))
            if found:
                errors.append(f"line {number}: placeholder or hidden text: {found.group(0)}")
    return errors


def parse(text):
    """Return (sections, statements, errors) for a sourced document."""
    sections, statements, errors, current, item = [], [], [], None, None
    for number, line in enumerate(text.splitlines(), 1):
        if not line.strip():
            continue
        heading, statement = HEADING.match(line), STATEMENT.match(line)
        if heading:
            current, item = heading.group(1), None
            sections.append(current)
        elif statement:
            item = {"id": statement.group(1), "text": statement.group(2), "line": number, "section": current,
                    "sources": [], "status": None}
            statements.append(item)
        elif line[0] in " \t" and item:
            source, status = SOURCE.match(line), STATUS.match(line)
            if source:
                item["sources"].append(source.group(1))
            elif status:
                item["status"] = status.group(1)
        elif current == "Open questions" and line.strip() == "None.":
            statements.append({"id": None, "section": current})
        else:
            errors.append(f"line {number}: untraced text, use an ID and a source: {line.strip()[:60]}")
    return sections, statements, errors


def statement_marks(text):
    """{id: {text, section, mark}}. The mark changes with the section or any line of the statement."""
    import hashlib
    found, section, item = {}, None, None
    for line in text.splitlines():
        line = line.rstrip()
        if not line:
            continue
        heading, statement = HEADING.match(line), STATEMENT.match(line)
        if heading:
            section, item = heading.group(1), None
        elif statement:
            item = found[statement.group(1)] = {"text": statement.group(2), "section": section, "lines": [line]}
        elif line[0] in " \t" and item:
            item["lines"].append(line)
    for item in found.values():
        raw = "\n".join([item["section"] or "", *item.pop("lines")])
        item["mark"] = hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]
    return found


def has_statements(rel):
    return rel.endswith(".md") and Path(rel).name != "context.md"


def baseline(log, rel):
    """The statements of the latest approved version of a document, or None if they weren't kept."""
    kept = log["statements"].get(rel)
    latest = {a["document"]: a["sha256"] for a in log["approvals"]}
    return kept["marks"] if kept and kept["sha256"] == latest.get(rel) else None


def keep_baseline(root, log, rel, sha):
    log["statements"][rel] = {"sha256": sha, "marks": statement_marks(read(root / rel))}


def source_error(root, rel, source):
    if source == "user" or re.fullmatch(r'user "[^"]+"', source):
        return None
    match = QUOTED.match(source)
    if not match:
        return 'source must be user, or a file path followed by an exact "quote"'
    name, quote = match.groups()
    target = relative(root, root / name)
    citable = target and target.startswith((CONTEXT + "/raw_inputs/", RESEARCH + "/references/"))
    if target == PRD:
        citable = rel != PRD
    elif target == ARC:
        citable = rel not in (PRD, ARC)
    if not citable:
        return f"{name} can't be used as a source"
    if not (root / target).is_file():
        return f"source file not found: {name}"
    quote = " ".join(quote.split())
    if len(quote) < MIN_QUOTE:
        return f'quote is too short to be evidence: "{quote}"'
    try:
        content = " ".join(read(root / target).split())
    except UnicodeDecodeError:
        return f"source is not a text file: {name}"
    return None if quote in content else f'quote not found in {name}: "{quote[:60]}"'


def split_blocks(text):
    """Split Markdown into blocks: (lines, follows a blank line, "open" or "inside" a code fence, or None)."""
    blocks, current, fenced, blank, gap, code = [], [], False, False, False, None
    def close():
        if current:
            blocks.append((current[:], gap, code))
            current.clear()
    for line in text.splitlines():
        if not line.strip():
            close()
            blank = True
            continue
        heading = line.lstrip().startswith("#") and BLOCK_START.match(line)
        if BLOCK_START.match(line):
            close()
        fence = FENCE.match(line)
        if not current:
            gap, code, blank = blank, "inside" if fenced else "open" if fence else None, False
        current.append(line)
        fenced ^= bool(fence)
        if heading:
            close()
    close()
    return blocks


def sentence_starts(block):
    """Offsets inside a block, after its start, where a new sentence begins."""
    marker = BLOCK_START.match(block)
    return [end.end() for end in SENTENCE_END.finditer(block, marker.end() if marker else 0)
            if not ABBREVIATION.search(block, 0, end.start() + 1) and not block[end.end() + 1].islower()]


def blocks_above(blocks):
    """For each block, what is above it: headings, then the list's introduction and parent items."""
    result, headings, items = [], [], []
    intro, in_list, paragraph = "", False, ""  # paragraph: the last one that could introduce a list
    for lines, gap, code in blocks:
        first, joined = lines[0], " ".join(" ".join(lines).split())
        indent = len(first.expandtabs()) - len(first.expandtabs().lstrip())
        heading = first.lstrip().startswith("#") and BLOCK_START.match(first)
        item = LIST_ITEM.match(first)
        previous_is_paragraph = bool(result) and result[-1][1]
        is_paragraph = False
        if code == "inside":
            above = [text for _, text in headings]
            if in_list:
                above += [intro] + [text for _, text in items]
        elif heading:
            level = len(joined) - len(joined.lstrip("#"))
            headings = [h for h in headings if h[0] < level]
            above = [text for _, text in headings]
            headings.append((level, re.sub(r"(^|\s+)#+$", "", joined[level:].strip())))
            items, intro, in_list, paragraph = [], "", False, ""
        else:
            items = [i for i in items if i[0] < indent]
            if item and not in_list:
                bold = re.fullmatch(r"(\*\*|__).+\1", paragraph)  # a bold line often stands in for a heading
                introduces = bold or paragraph.rstrip("*_").endswith(":") or (not gap and previous_is_paragraph)
                intro, in_list = paragraph if introduces else "", True
            elif not item and not items:
                intro, in_list = "", False
                if code:
                    paragraph = ""
                elif not first.lstrip().startswith("|"):
                    paragraph = joined[([0] + sentence_starts(joined))[-1]:].strip()
                    is_paragraph = True
            above = [text for _, text in headings]
            if in_list:
                above += [intro] + [text for _, text in items]
            if item:
                items.append((indent, LIST_ITEM.sub("", joined, count=1)))
        above = ["…" + a[-MAX_ABOVE:] if len(a) > MAX_ABOVE else a for a in above if a]
        result.append(("".join(a + " > " for a in above), is_paragraph))
    return [prefix for prefix, _ in result]


def quote_context(text, quote):
    """Return the distinct source sentences that contain the quote, in order, each after what is above it."""
    blocks = split_blocks(text)
    parts, breaks, offsets, offset = [], [0], [], 0
    for lines, _, _ in blocks:
        joined = " ".join(" ".join(lines).split())
        offsets.append(offset)
        breaks.append(offset)
        breaks += [offset + start for start in sentence_starts(joined)]
        parts.append(joined)
        offset += len(joined) + 1
    prefixes = blocks_above(blocks)
    content, quote = " ".join(parts), " ".join(quote.split())
    breaks.append(len(content))
    found, at = {}, content.find(quote) if quote else -1
    while at >= 0:
        stop = at + len(quote)
        start = breaks[bisect.bisect_right(breaks, at) - 1]
        end = breaks[bisect.bisect_left(breaks, stop)]
        before, after = content[start:at].lstrip(), content[stop:end].rstrip()
        if len(before) > MAX_CONTEXT:
            before = "…" + before[-MAX_CONTEXT:]
        if len(after) > MAX_CONTEXT:
            after = after[:MAX_CONTEXT] + "…"
        prefix = prefixes[bisect.bisect_right(offsets, start) - 1]
        found[prefix + before + quote + after] = None
        at = content.find(quote, at + 1)
    return list(found)


def statement_errors(root, rel, text):
    sections, statements, errors = parse(text)
    errors += placeholders(text)
    for section in SECTIONS.get(Path(rel).name, []):
        if section not in sections:
            errors.append(f"missing section: {section}")
        elif not any(s["section"] == section for s in statements):
            errors.append(f"empty section: {section}")
    for s in statements:
        if s["id"] is None:
            continue
        where = f"line {s['line']} {s['id']}"
        if s["section"] == "Open questions":
            if s["status"] != "deferred by user":
                errors.append(f"{where}: question is still open")
        elif not s["sources"]:
            errors.append(f"{where}: no source")
        for source in s["sources"]:
            problem = source_error(root, rel, source)
            if problem:
                errors.append(f"{where}: {problem}")
    return errors


def split_sections(text):
    """Return {heading: body} for the second-level headings."""
    parts = re.split(r"^## +(.+?)\s*$", text, flags=re.M)
    return dict(zip(parts[1::2], parts[2::2]))


def stage_warnings(text):
    return [] if "Check" in split_sections(text) else ["no Check section"]


def stage_errors(root, text):
    errors = placeholders(text)
    sections = split_sections(text)
    for name in ("Inputs", "Process", "Outputs", "Do not load", "Check"):
        if name in ("Do not load", "Check") and name not in sections:
            continue  # contracts from before these sections existed stay valid
        body = sections.get(name, "")
        if not body.strip():
            errors.append(f"missing or empty section: {name}")
        elif name in ("Inputs", "Outputs"):
            paths = re.findall(r"^- `([^`]+)`", body, flags=re.M)
            if not paths:
                errors.append(f"{name} must list paths in backticks")
            for path in paths:
                target = relative(root, root / path)
                if target is None:
                    errors.append(f"{name}: path is outside the project: {path}")
                elif name == "Inputs" and not (root / target).exists():
                    errors.append(f"{name}: path does not exist: {path}")
    return errors


def strings(value):
    return isinstance(value, list) and all(isinstance(v, str) and v for v in value)


def config_errors(root):
    try:
        c = load_config(root)
    except Problem as e:
        return [str(e)]
    errors = [f"unknown setting: {k}" for k in sorted(set(c) - CONFIG_KEYS)]
    if not isinstance(c.get("name"), str) or not c.get("name"):
        errors.append("name is missing")
    security = c.get("security") if isinstance(c.get("security"), dict) else {}
    level = security.get("level")
    if not isinstance(level, str) or level not in SECURITY_DOCS:
        errors.append("security.level must be none, baseline or elevated")
    else:
        errors += [f"security level {level} needs {d}" for d in SECURITY_DOCS[level] if not (root / d).is_file()]
    if not str(security.get("reason") or "").strip():
        errors.append("security.reason is missing")
    commands, data, files = c.get("test_commands", []), c.get("data_contracts", []), c.get("required_files", [])
    if not isinstance(commands, list) or not all(strings(x) and x for x in commands):
        errors.append("test_commands must be a list of argument lists")
    if not isinstance(data, list) or not all(isinstance(x, dict) and set(x) == {"data", "schema"}
                                             and strings(list(x.values())) for x in data):
        errors.append("data_contracts entries need data and schema")
    if not strings(files):
        errors.append("required_files must be a list of paths")
    if not (commands or data or files):
        errors.append("define at least one check: test_commands, data_contracts or required_files")
    timeout = c.get("test_timeout_seconds", 600)
    if isinstance(timeout, bool) or not isinstance(timeout, (int, float)) or timeout <= 0:
        errors.append("test_timeout_seconds must be a positive number")
    triggers = c.get("triggers", {})
    if not isinstance(triggers, dict) or set(triggers) - set(DEFAULT_TRIGGERS) \
            or not all(strings(v) for v in triggers.values()):
        errors.append("triggers may only define lists of patterns for architecture and security")
    return errors + publish_errors(c["publish"] if "publish" in c else {"repository": "unused"})


def publish_errors(target):
    if not isinstance(target, dict) or set(target) - {"repository", "branch"} \
            or not all(isinstance(v, str) and v.strip() and not v.startswith("-") for v in target.values()) \
            or "repository" not in target:
        return ["publish needs a repository address, and may name a branch"]
    if re.match(r"https?://[^/]*@", target["repository"]):
        return ["publish.repository must not contain a user name, password or token"]
    return []


def policy_errors(policy):
    if not isinstance(policy, dict):
        return ["policy must be an object"]
    known = ("forbidden_files", "secret_patterns", "required_files")
    errors = [f"rule is not supported: {k}" for k in sorted(set(policy) - set(known))]
    errors += [f"{k} must be a list of strings" for k in known if k in policy and not strings(policy[k])]
    if not errors:
        for pattern in policy.get("secret_patterns", []):
            try:
                re.compile(pattern)
            except re.error as e:
                errors.append(f"invalid pattern {pattern}: {e}")
    return errors


def check_document(root, rel):
    path = root / rel
    if not path.is_file():
        return ["file is missing"]
    if rel == CONFIG:
        return config_errors(root)
    if path.suffix == ".json":
        try:
            data = json.loads(read(path))
        except ValueError as e:
            return [f"not valid JSON: {e}"]
        if rel.startswith(CONTRACTS + "/schemas/"):
            return schema_errors(data)
        return policy_errors(data) if path.name == "policy.json" else []
    if path.suffix != ".md":
        return []
    try:
        text = read(path)
    except UnicodeDecodeError:
        return ["file is not UTF-8 text"]
    return stage_errors(root, text) if path.name == "context.md" else statement_errors(root, rel, text)


def check_contracts(root):
    """Return {document: {errors, sha256, approved}} for every contract."""
    log = load_approvals(root)
    latest = {a["document"]: a["sha256"] for a in log["approvals"]}
    result, seen = {}, {}
    for rel in documents(root, bool(log["gate_opened"])):
        errors = check_document(root, rel)
        path = root / rel
        if path.is_file() and path.suffix == ".md" and path.name != "context.md" and "file is not UTF-8 text" not in errors:
            for s in parse(read(path))[1]:
                if s["id"] is None:
                    continue
                if s["id"] in seen:
                    errors.append(f"line {s['line']}: duplicate ID {s['id']}, also in {seen[s['id']]}")
                seen.setdefault(s["id"], rel)
        sha = digest(path) if path.is_file() else None
        result[rel] = {"errors": errors, "sha256": sha, "approved": sha is not None and latest.get(rel) == sha}
    return result


def unmet(result):
    return [rel for rel, r in result.items() if r["errors"] or not r["approved"]]


# --- decisions -----------------------------------------------------------------

DECISION = re.compile(r"- \[(DEC-\d{3,})\] (\d{4}-\d{2}-\d{2}): (\S.*?)( \(replaced on (\d{4}-\d{2}-\d{2})\))?")
FIELD = re.compile(r"\s+- (by|source|why|rejected|affects):(.*)")
DECIDER = re.compile(r"user|[^,]*[^,\s], (asked|not asked)")
GROUPS = (("not_asked", "Decided without asking you"), ("confirm", "Confirm you decided this"),
          ("quoted", "Quoted from you"))


def parse_decisions(text):
    """Return (entries, errors) for the decision log. Only "- [DEC-..." entries are read."""
    text = re.sub(r"<!--.*?-->", lambda m: "\n" * m.group(0).count("\n"), text, flags=re.S)
    blocks, entries, errors, block, seen = [], [], [], None, set()
    for number, line in enumerate(text.splitlines(), 1):
        line = line.rstrip()
        if not line:
            continue
        if line[0] in " \t":
            if block:
                block.append(line)
            continue
        match, block = DECISION.fullmatch(line), None
        if match:
            block = [line[:match.start(4)] if match.group(4) else line]
            blocks.append((number, match, block))
        elif line.startswith("- [DEC"):
            errors.append(f"line {number}: not a decision line, use - [DEC-001] YYYY-MM-DD: text")
    for number, match, lines in blocks:
        key, date, title, suffix, replaced_on = match.groups()
        where, fields, last = f"line {number} {key}", {}, None
        for line in lines[1:]:
            field = FIELD.fullmatch(line)
            if field:
                last = field.group(1)
                if last in fields:
                    errors.append(f"{where}: {last} is given twice")
                fields[last] = field.group(2).strip()
            elif last:
                fields[last] = f"{fields[last]} {line.strip()}".strip()
            else:
                title += " " + line.strip()
        for day in filter(None, (date, replaced_on)):
            try:
                time.strptime(day, "%Y-%m-%d")
            except ValueError:
                errors.append(f"{where}: not a valid date: {day}")
        if key in seen:
            errors.append(f"{where}: duplicate ID")
        seen.add(key)
        by = DECIDER.fullmatch(fields.get("by", ""))
        if not by:
            errors.append(f'{where}: by must be "user", "<model>, asked" or "<model>, not asked"')
        affects = fields.get("affects", "")
        ids = [] if affects == "none" else [i for i in re.split(r"[,\s]+", affects) if i]
        for name, value in (("why", fields.get("why")), ("rejected", fields.get("rejected")),
                            ("affects", ids or affects == "none")):
            if not value:
                errors.append(f"{where}: no {name}")
        entries.append({
            "id": key, "date": date, "text": title, "replaced": bool(suffix), "by": fields.get("by"),
            "asked": by.group(1) == "asked" if by and by.group(1) else None, "source": fields.get("source"),
            "why": fields.get("why"), "rejected": fields.get("rejected"), "affects": ids, "line": number,
            "mark": hashlib.sha256("\n".join(lines).encode("utf-8")).hexdigest()[:16]})
    return entries, errors


def pending_decisions(root, log):
    """Entries the user has not accepted as they are now, and every error in the log."""
    path = root / DECISIONS
    if not path.is_file():
        return [], []
    try:
        entries, errors = parse_decisions(read(path))
    except UnicodeDecodeError:
        return [], ["file is not UTF-8 text"]
    pending = [d for d in entries if not d["replaced"] and log["decisions"].get(d["id"]) != d["mark"]]
    known = {d["id"] for d in entries}
    for rel in [*idea_documents(root), TESTS + "/validation_rules.md"] if pending else []:
        if (root / rel).is_file():
            text = (root / rel).read_text(encoding="utf-8-sig", errors="replace")
            known.update(s["id"] for s in parse(re.sub(r"<!--.*?-->", "", text, flags=re.S))[1])
    # What an entry points to is checked only while pending, so later changes don't break accepted ones.
    for d in pending:
        where = f"line {d['line']} {d['id']}"
        unknown = [i for i in d["affects"] if i not in known]
        if unknown:
            errors.append(f"{where}: affects an unknown ID: {', '.join(unknown)}")
        if d["source"] is None:
            continue
        problem = source_error(root, DECISIONS, d["source"])
        if not problem:
            match = QUOTED.match(d["source"])
            target = match and relative(root, root / match.group(1))
            if not (target and target.startswith(CONTEXT + "/raw_inputs/")):
                problem = "source must quote a file in raw_inputs/"
        if problem:
            errors.append(f"{where}: {problem}")
    return pending, errors


def print_decisions(entries):
    """Show the decisions of a validation report, grouped by how they were made."""
    for group, title in GROUPS:
        found = [d for d in entries if d["group"] == group]
        if found:
            print(f"{title} ({len(found)}):")
        for d in found:
            print(f"  [{d['id']}] {d['text']}")
            if group == "not_asked":
                print(f"    why: {d['why']}")


# --- JSON Schema subset --------------------------------------------------------

TYPES = {"object": dict, "array": list, "string": str, "boolean": bool, "null": type(None)}
ANNOTATIONS = {"$schema", "$id", "title", "description"}
KEYWORDS = {"type", "properties", "required", "additionalProperties", "items", "enum", "const", "pattern",
            "minLength", "maxLength", "minimum", "maximum", "minItems", "maxItems"}


def is_number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def is_type(value, name):
    if name == "number":
        return is_number(value)
    if name == "integer":
        return is_number(value) and value == int(value)
    return isinstance(value, TYPES[name])


def schema_errors(schema, at="$"):
    if not isinstance(schema, dict):
        return [f"{at}: schema must be an object"]
    errors = [f"{at}: keyword is not supported: {k}" for k in sorted(set(schema) - KEYWORDS - ANNOTATIONS)]
    if not set(schema) & KEYWORDS:
        errors.append(f"{at}: schema checks nothing")
    names = schema.get("type", [])
    names = [names] if isinstance(names, str) else names
    if not isinstance(names, list) or any(n not in (*TYPES, "number", "integer") for n in names):
        errors.append(f"{at}: unknown type")
    if "required" in schema and not strings(schema["required"]):
        errors.append(f"{at}: required must be a list of names")
    if "enum" in schema and not isinstance(schema["enum"], list):
        errors.append(f"{at}: enum must be a list")
    for key in ("minLength", "maxLength", "minimum", "maximum", "minItems", "maxItems"):
        if key in schema and not is_number(schema[key]):
            errors.append(f"{at}: {key} must be a number")
    if "pattern" in schema:
        try:
            re.compile(schema["pattern"])
        except (re.error, TypeError) as e:
            errors.append(f"{at}: invalid pattern: {e}")
    properties = schema.get("properties", {})
    if not isinstance(properties, dict):
        errors.append(f"{at}: properties must be an object")
    else:
        for name, sub in properties.items():
            errors += schema_errors(sub, f"{at}.{name}")
    if "items" in schema:
        errors += schema_errors(schema["items"], at + "[]")
    if not isinstance(schema.get("additionalProperties", True), bool):
        errors += schema_errors(schema["additionalProperties"], at + ".*")
    return errors


def same(a, b):
    """JSON equality: unlike Python, true is not 1."""
    return json.dumps(a, sort_keys=True) == json.dumps(b, sort_keys=True)


def data_errors(value, schema, at="$"):
    errors = []
    names = schema.get("type")
    if names is not None:
        names = [names] if isinstance(names, str) else names
        if not any(is_type(value, n) for n in names):
            return [f"{at}: expected {' or '.join(names)}"]
    if "enum" in schema and not any(same(value, v) for v in schema["enum"]):
        errors.append(f"{at}: not one of the allowed values")
    if "const" in schema and not same(value, schema["const"]):
        errors.append(f"{at}: must equal {schema['const']!r}")
    if isinstance(value, str):
        if "pattern" in schema and not re.search(schema["pattern"], value):
            errors.append(f"{at}: does not match {schema['pattern']}")
        size, low, high = len(value), "minLength", "maxLength"
    elif isinstance(value, list):
        size, low, high = len(value), "minItems", "maxItems"
    elif is_number(value):
        size, low, high = value, "minimum", "maximum"
    else:
        size = None
    if size is not None:
        if low in schema and size < schema[low]:
            errors.append(f"{at}: below {low} {schema[low]}")
        if high in schema and size > schema[high]:
            errors.append(f"{at}: above {high} {schema[high]}")
    if isinstance(value, list) and "items" in schema:
        for i, item in enumerate(value):
            errors += data_errors(item, schema["items"], f"{at}[{i}]")
    if isinstance(value, dict):
        properties, extra = schema.get("properties", {}), schema.get("additionalProperties", True)
        errors += [f"{at}: missing {name}" for name in schema.get("required", []) if name not in value]
        for name, item in value.items():
            if name in properties:
                errors += data_errors(item, properties[name], f"{at}.{name}")
            elif extra is False:
                errors.append(f"{at}: unexpected {name}")
            elif isinstance(extra, dict):
                errors += data_errors(item, extra, f"{at}.{name}")
    return errors


# --- approvals -----------------------------------------------------------------

def now():
    return time.strftime("%Y-%m-%dT%H:%M:%S%z")


def record(root, names, message, session):
    """Approve pending documents that are unchanged since the request. Returns (approved, changed)."""
    log, approved, changed = load_approvals(root), [], []
    for rel in names:
        sha = log["pending"].pop(rel)["sha256"]
        path = root / rel
        if path.is_file() and digest(path) == sha:
            log["approvals"].append({"document": rel, "sha256": sha, "approved_by": "user", "message": message,
                                     "session": session, "at": now()})
            if has_statements(rel):
                keep_baseline(root, log, rel, sha)
            if rel == VALIDATION_REPORT:  # the digest above proves this is what the user was shown
                log["decisions"].update({d["id"]: d["mark"] for d in json.loads(read(path)).get("decisions", [])})
            approved.append(rel)
        else:
            changed.append(rel)
    write_json(root / APPROVALS, log)
    return approved, changed


def resolve(name, options):
    """Match a document by path, file name or name without extension. None unless exactly one matches."""
    name = name.strip().strip("`'\"").replace("\\", "/").lower()
    found = [o for o in options if name in (o.lower(), o.lower().rsplit("/", 1)[-1],
                                            o.lower().rsplit("/", 1)[-1].rsplit(".", 1)[0])]
    return found[0] if len(found) == 1 else None


REPLY = re.compile(r"(?:approved?|aprobad[oa]|apruebo|aprobar|approuvée?|(?:j['\u2019])?approuve)(?:\s+(\S+))?\s*[.!]*", re.I)


ALL = ("all", "todo", "todos", "tout", "tous")


def read_reply(pattern, prompt):
    """What an explicit reply names ("" if nothing), or None if it isn't that reply."""
    import unicodedata
    match = pattern.fullmatch(unicodedata.normalize("NFC", prompt.strip()))  # é can arrive as two characters
    return (match.group(1) or "").rstrip(".!") if match else None


def choose(name, publishing, root, waiting):
    """The project and documents a reply approves. The project is None if more than one could be meant.

    `waiting` holds the documents each project requested in this session; `root` is the current project."""
    def pending(project):
        return [d for d in load_approvals(project)["pending"] if d != PUBLISH_REPORT]

    named = [project for project in waiting if name and project.name.lower() == name.lower()]
    if named:
        return (named[0], waiting[named[0]]) if len(named) == 1 else (None, [])
    if name and publishing:
        return root, []
    if name and name.lower() not in ALL:
        found = [(project, resolve(name, pending(project))) for project in dict.fromkeys([root, *waiting])]
        found = [(project, [rel]) for project, rel in found if rel]
        return found[0] if len(found) == 1 else (None if found else root, [])
    if len(waiting) > 1:
        return None, []
    project = next(iter(waiting), root)
    return project, pending(project) if name else waiting.get(project, [])


# Publishing has its own reply, so approving a document never makes anything public.
PUBLISH_REPLY = re.compile(r"(?:publish|publicar|publier)(?:\s+(\S+))?\s*[.!]*", re.I)


# --- commands --------------------------------------------------------------------

def say_project(root):
    print(f"[workspace] project: {root}")


def cmd_init(args):
    import shutil
    target, templates = Path(args.dir).resolve(), Path(__file__).resolve().parent.parent / "templates"
    if not templates.is_dir():
        raise Problem("init needs the skill's copy of the script, which has the templates")
    for name in ("AGENTS.md", "CLAUDE.md", "context.md", CONFIG, SCRIPT, "stages"):
        if (target / name).exists():
            raise Problem(f"{target / name} already exists; nothing was changed")
    name = args.name or target.name
    files = {n: read(templates / n) for n in ("AGENTS.md", "CLAUDE.md", "context.md")}
    files.update({f"{IDEA}/{p.name}": read(p) for p in sorted((templates / "idea").glob("*.md"))})
    files.update({f"{CONTEXT}/{p.name}": read(p) for p in sorted((templates / "context").glob("*.md"))})
    files.update(FIRST_CONTEXTS)
    files[CONTEXT + "/plans/_template.md"] = read(templates / "plan.md")
    files[CONTEXT + "/raw_inputs/.gitkeep"] = files[CONTRACTS + "/schemas/.gitkeep"] = ""
    create(target, {k: v.replace("{{NAME}}", name) for k, v in files.items()})
    write_json(target / CONFIG, {"name": name, "security": {"level": "", "reason": ""}, "test_commands": [],
                                     "data_contracts": [], "required_files": [], "triggers": DEFAULT_TRIGGERS})
    write_json(target / APPROVALS, {"pending": {}, "approvals": [], "gate_opened": None})
    shutil.copyfile(__file__, target / SCRIPT)
    say_project(target)
    print(f"Created {name}. Next: build {IDEA}/ with the user.")
    if not keep_one_folder(target / ".claude" / "settings.json"):
        print('.claude/settings.json already existed and was not changed. Add "worktree": {"bgIsolation": "none"} to it, '
              "or background sessions may work in a separate copy of the project.")


def keep_one_folder(path):
    """Stop Claude Code from giving background sessions their own worktree, where new context would be left behind."""
    if not path.exists():
        path.parent.mkdir(exist_ok=True)
        write_json(path, {"worktree": {"bgIsolation": "none"}})
    try:
        return json.loads(read(path))["worktree"]["bgIsolation"] == "none"
    except (ValueError, KeyError, TypeError):
        return False


def create(root, files):
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        if not path.exists():
            path.write_text(text, encoding="utf-8", newline="\n")


def cmd_add(root, args):
    templates = Path(__file__).resolve().parent.parent / "templates" / "optional"
    if not templates.is_dir():
        raise Problem("add needs the skill's copy of the script, which has the templates")
    for name, folder in MODULES[args.module].items():
        exists = (root / folder / name).exists()
        create(root, {f"{folder}/{name}": read(templates / name)})
        print(f"{'kept   ' if exists else 'created'} {folder}/{name}")


def cmd_contracts(root, args):
    result = check_contracts(root)
    for rel, r in result.items():
        print(f"{'invalid ' if r['errors'] else 'approved' if r['approved'] else 'unsigned'}    {rel}")
        for error in r["errors"]:
            print(f"            {error}")
        path = root / rel
        if path.name == "context.md" and path.is_file() and "file is not UTF-8 text" not in r["errors"]:
            for warning in stage_warnings(read(path)):
                print(f"            warning: {warning}")
    log = load_approvals(root)
    missing = [rel for rel, r in result.items()
               if r["approved"] and has_statements(rel) and baseline(log, rel) is None]
    for rel in missing:  # approved before baselines were kept, or by an older copy of the script
        keep_baseline(root, log, rel, result[rel]["sha256"])
    if missing:
        write_json(root / APPROVALS, log)
    failed = unmet(result)
    write_json(root / CONTRACT_REPORT, {"passed": not failed, "documents": result})
    print(f"{'FAILED' if failed else 'PASSED'}: {len(result) - len(failed)} of {len(result)} contracts valid and approved")
    return 1 if failed else 0


def cmd_request(root, args):
    result = check_contracts(root)
    if args.documents == ["all"]:
        names = [rel for rel, r in result.items() if not r["approved"]]
    else:
        names = []
        for name in args.documents:
            rel = resolve(name, result) or relative(root, name)
            if rel not in result:
                raise Problem(f"{name} is not a contract, or its name is ambiguous; use its full path")
            names.append(rel)
    if not names:
        print("Everything is already approved.")
        return 0
    bad = [rel for rel in names if result[rel]["errors"]]
    for rel in bad:
        print(f"invalid     {rel}")
        for error in result[rel]["errors"]:
            print(f"            {error}")
    if bad:
        print("Nothing was requested. Fix these first.")
        return 1
    mark_pending(root, names)
    log = load_approvals(root)
    for rel in names:
        if has_statements(rel):
            text = read(root / rel)
            statements = [s for s in parse(text)[1] if s["id"]]
            old, unchanged = None if args.full else baseline(log, rel), 0
            if old is None:
                print(f"\n{rel}: {len(statements)} statements")
            else:
                statements, unchanged = print_changes(rel, statements, old, statement_marks(text))
            told = [s for s in statements if any(x.startswith("user") for x in s["sources"])]
            deferred = [s for s in statements if s["status"]]
            for title, group in (("Confirm you said this", told), ("Deferred by you", deferred)):
                for s in group:
                    print(f"  {title}: [{s['id']}] {s['text']}")
            for s in statements:
                for source in s["sources"]:
                    match = QUOTED.match(source)
                    if not match or match.group(1) == "user":
                        continue
                    name, quote = match.groups()
                    sentences = quote_context(read(root / relative(root, root / name)), quote)
                    print(f"  Check the source: [{s['id']}] {s['text']}")
                    for sentence in sentences[:3]:
                        print(f"    {name}: {sentence}")
                    if len(sentences) > 3:
                        print(f"    and {len(sentences) - 3} more places")
            if unchanged:
                print("  Run request with --full to list the unchanged ones too")
    print("\nAsk the user to reply: approve")
    print(TERMINAL)
    return 0


def print_changes(rel, statements, old, marks):
    """Print what differs from the approved version. Returns the new and changed statements, and the unchanged count."""
    differ = [s for s in statements if s["id"] not in old or old[s["id"]]["mark"] != marks[s["id"]]["mark"]]
    changed = [s for s in differ if s["id"] in old]
    removed = [i for i in old if i not in marks]
    unchanged = len(statements) - len(differ)
    print(f"\n{rel}: {len(statements)} statements. Since the last approval: {len(differ) - len(changed)} new, "
          f"{len(changed)} changed, {len(removed)} removed, {unchanged} unchanged")
    for s in changed:
        was = old[s["id"]]
        print(f"  Changed: [{s['id']}] {marks[s['id']]['text']}")
        if was["text"] != marks[s["id"]]["text"]:
            print(f"    was: {was['text']}")
        if was["section"] != marks[s["id"]]["section"]:
            print(f"    moved from: {was['section'] or '(no section)'}")
    for i in removed:
        print(f"  Removed: [{i}] {old[i]['text']}")
    return differ, unchanged


def mark_pending(root, names):
    log = load_approvals(root)
    for rel in names:
        log["pending"][rel] = {"sha256": digest(root / rel), "at": now()}
    write_json(root / APPROVALS, log)
    say_project(root)
    for rel in names:
        print(f"[workspace] awaiting approval: {rel}")


def cmd_approve(root, args):
    if not (sys.stdin.isatty() and sys.stdout.isatty()):
        raise Problem("approve needs a person at a terminal. In Claude Code, reply approve instead.")
    pending = load_approvals(root)["pending"]
    if not pending:
        print("Nothing is awaiting approval.")
    for rel in list(pending):
        question = f"Approve {rel}?"
        if rel == PUBLISH_REPORT and (root / rel).is_file():
            report = json.loads(read(root / rel))
            question = f"Publish {report['version']} to {report['repository']}?"
        if rel == VALIDATION_REPORT and (root / rel).is_file():
            print_decisions(json.loads(read(root / rel)).get("decisions", []))
        if input(f"{question} [y/N] ").strip().lower() in ("y", "yes", "s", "si", "sí"):
            approved, _ = record(root, [rel], "yes (terminal)", "terminal")
            print("  approved" if approved else "  changed since it was requested; not approved")
    return 0


def cmd_unlock(root, args):
    log = load_approvals(root)
    if log["gate_opened"]:
        print("The stages are already open.")
        return 0
    failed = unmet(check_contracts(root))
    if failed:
        raise Problem("the idea is not fully approved yet:\n  " + "\n  ".join(failed))
    files = dict(STAGE_CONTEXTS)
    files[TESTS + "/validation_rules.md"] = ("# Validation rules\n\n## Rules\n\n<!-- - [RUL-001] What must be true "
                                             "before release\n  - source: user -->\n")
    for folder in (RESEARCH + "/references", RESEARCH + "/outputs", TESTS + "/tests", ARCHIVE):
        files[folder + "/.gitkeep"] = ""
    create(root, files)
    log["gate_opened"] = now()
    write_json(root / APPROVALS, log)
    context = root / "context.md"
    if context.is_file():  # replaces only the untouched template lines
        text = read(context).replace(
            "Building `stages/00_idea/` with the user.", "Idea approved. Preparing the stage contracts.")
        text = re.sub(r"^- Complete and approve every document in `stages/00_idea/`.*(?:\n- Choose the security level.*)?"
                      r"(?:\n- Approve everything with `workspace\.py request all`.*)?",
                      "- Complete `validation_rules.md` with the user and approve the stage contracts.\n- Start research.",
                      text, flags=re.M)
        context.write_text(text, encoding="utf-8", newline="\n")
    say_project(root)
    print("Research, lab, validation and output are open. Next: complete validation_rules.md with the user, "
          "then request approval of the stage contracts.")
    return 0


def assemble(root, feature):
    """Files of the candidate version: current output, plus the feature, minus its deletions."""
    folder = root / LAB / feature
    if not re.fullmatch(r"[A-Za-z0-9][\w.-]*", feature) or not folder.is_dir():
        raise Problem(f"feature not found: {LAB}/{feature}")
    if (folder / "context.md").exists():
        raise Problem("a feature can't have a context.md at its root; that name belongs to the output stage")
    changes, files = product_files(folder), product_files(root / OUTPUT)
    listed = folder / DELETE_LIST
    deletions = [x.strip().replace("\\", "/") for x in read(listed).splitlines() if x.strip()] if listed.exists() else []
    if not changes and not deletions:
        raise Problem(f"{LAB}/{feature} has nothing to promote")
    for name in deletions:
        if name not in files:
            raise Problem(f"the delete list names a file that is not in the output: {name}")
        del files[name]
    files.update(changes)
    return files


def manifest(files):
    return {name: hashlib.sha256(path.read_bytes()).hexdigest() for name, path in sorted(files.items())}


def copy_files(files, target):
    import shutil
    for name, path in files.items():
        (target / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, target / name)


def policy_findings(root, files):
    path = root / IDEA / "security" / "policy.json"
    policy = json.loads(read(path)) if path.exists() else {}
    findings = [f"{name}: forbidden by {p}" for name in files for p in policy.get("forbidden_files", [])
                if matches(name, p)]
    patterns = [re.compile(p) for p in SECRET_PATTERNS + policy.get("secret_patterns", [])]
    for name, source in files.items():
        text = source.read_bytes().decode("utf-8", errors="ignore")
        for pattern in patterns:
            found = pattern.search(text)
            if found:
                findings.append(f"{name}: line {text.count(chr(10), 0, found.start()) + 1}: possible secret")
    required = policy.get("required_files", []) + load_config(root).get("required_files", [])
    return findings + [f"{name}: required file is missing" for name in required if name not in files]


def data_findings(root, files):
    findings = []
    for entry in load_config(root).get("data_contracts", []):
        name, schema = entry["data"], root / CONTRACTS / "schemas" / entry["schema"]
        if name not in files:
            findings.append(f"{name}: data file is missing")
        elif relative(root / CONTRACTS / "schemas", schema) is None or not schema.is_file():
            findings.append(f"{name}: schema not found: {entry['schema']}")
        else:
            try:
                value = json.loads(read(files[name]))
            except ValueError as e:
                findings.append(f"{name}: not valid JSON: {e}")
                continue
            findings += [f"{name}: {e}" for e in data_errors(value, json.loads(read(schema)))]
    return findings


def test_findings(root, files):
    import shutil
    import subprocess
    import tempfile
    config, findings = load_config(root), []
    with tempfile.TemporaryDirectory(prefix="workspace-", ignore_cleanup_errors=True) as folder:
        build = Path(folder).resolve() / "build"
        build.mkdir()
        copy_files(files, build)
        for command in config.get("test_commands", []):
            values = {"{python}": sys.executable, "{tests}": str(root / TESTS / "tests")}
            argv = [re.sub(r"\{python\}|\{tests\}", lambda m: values[m.group(0)], part) for part in command]
            argv[0] = shutil.which(argv[0]) or argv[0]
            shown = " ".join(command)
            try:
                run = subprocess.run(argv, cwd=build, capture_output=True, text=True, encoding="utf-8",
                                     errors="replace", stdin=subprocess.DEVNULL,
                                     timeout=config.get("test_timeout_seconds", 600),
                                     env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"})
            except subprocess.TimeoutExpired:
                findings.append(f"{shown}: timed out")
                continue
            except OSError as e:
                findings.append(f"{shown}: could not run: {e}")
                continue
            if run.returncode:
                findings.append(f"{shown}: exit code {run.returncode}\n{(run.stdout + run.stderr)[-3000:]}")
    return findings


def test_manifest(root):
    return manifest(product_files(root / TESTS / "tests"))


def cmd_validate(root, args):
    if not load_approvals(root)["gate_opened"]:
        raise Problem("the idea must be approved and the stages unlocked first")
    files = assemble(root, args.feature)
    result, checks = check_contracts(root), []
    before = {"files": manifest(files), "tests": test_manifest(root)}

    def add(name, findings):
        checks.append({"check": name, "passed": not findings, "findings": findings})
        print(f"{'FAIL' if findings else 'PASS'}  {name}")
        for finding in findings:
            print(f"      {finding}")
        return not findings

    failed = [f"{rel}: {'; '.join(result[rel]['errors']) or 'not approved by the user'}" for rel in unmet(result)]
    decisions = []
    if add("contracts", failed):
        ok = add("policy", policy_findings(root, files))
        ok = add("data", data_findings(root, files)) and ok
        entries, errors = pending_decisions(root, load_approvals(root))
        ok = add("decisions", [f"{DECISIONS}: {e}" for e in errors]) and ok
        if ok:
            add("tests", test_findings(root, files))
    passed = all(c["passed"] for c in checks)
    if passed and before != {"files": manifest(files), "tests": test_manifest(root)}:
        passed = add("unchanged during tests", ["project files changed while the tests were running"])
    if passed:
        decisions = [{"id": d["id"], "mark": d["mark"], "text": d["text"], "why": d["why"],
                      "group": "not_asked" if d["asked"] is False else "quoted" if d["source"] else "confirm"}
                     for d in entries]
    write_json(root / VALIDATION_REPORT, {
        "feature": args.feature, "passed": passed, "at": now(), "checks": checks, "decisions": decisions, **before,
        "contracts": {rel: r["sha256"] for rel, r in result.items()}})
    print(f"{'PASSED' if passed else 'FAILED'}: {args.feature}")
    if passed:
        print_decisions(decisions)
        mark_pending(root, [VALIDATION_REPORT])
        print("Ask the user to reply approve to authorize this tested version for release"
              f"{' and accept these decisions' if decisions else ''}.")
        print(TERMINAL)
    return 0 if passed else 1


def cmd_promote(root, args):
    import shutil
    path = root / VALIDATION_REPORT
    if not path.is_file():
        raise Problem("there is no validation report; run validate first")
    report = json.loads(read(path))
    if report.get("feature") != args.feature or report.get("passed") is not True:
        raise Problem(f"the last validation report is not a pass for {args.feature}")
    result = check_contracts(root)
    if unmet(result):
        raise Problem("contracts are no longer valid and approved:\n  " + "\n  ".join(unmet(result)))
    files = assemble(root, args.feature)
    if report["files"] != manifest(files) or report["tests"] != test_manifest(root) \
            or report["contracts"] != {rel: r["sha256"] for rel, r in result.items()}:
        raise Problem("files changed after they were tested; validate again")
    latest = {a["document"]: a["sha256"] for a in load_approvals(root)["approvals"]}
    if latest.get(VALIDATION_REPORT) != digest(path):
        raise Problem("the user has not approved this tested version yet")

    output, staged = root / OUTPUT, root / "stages" / ".30_output.new"
    shutil.rmtree(staged, ignore_errors=True)
    staged.mkdir()
    copy_files(files, staged)
    shutil.copy2(output / "context.md", staged / "context.md")
    if manifest(product_files(staged)) != report["files"]:
        shutil.rmtree(staged, ignore_errors=True)
        raise Problem("files changed while they were being copied; validate again")
    stamp = f"{time.strftime('%Y%m%d-%H%M%S')}-{time.time_ns() // 1000 % 1000000:06}"
    archived = root / ARCHIVE / f"{stamp}_before_{args.feature}"
    archived.parent.mkdir(parents=True, exist_ok=True)
    had_version = bool(product_files(output))
    try:
        os.rename(output, archived)
    except OSError as e:
        shutil.rmtree(staged, ignore_errors=True)
        raise Problem(f"could not archive the output, so nothing changed. Is a file open? {e}")
    try:
        os.rename(staged, output)
    except OSError as e:
        os.rename(archived, output)
        shutil.rmtree(staged, ignore_errors=True)
        raise Problem(f"could not install the new version, so the previous one was restored: {e}")
    if not had_version:
        shutil.rmtree(archived, ignore_errors=True)
    log = load_approvals(root)
    log["promoted"][args.feature] = fingerprint(product_files(root / LAB / args.feature))
    log["released"] = {"feature": args.feature, "sha256": fingerprint(product_files(output)), "at": now()}
    write_json(root / APPROVALS, log)
    say_project(root)
    print(f"Promoted {args.feature}: {len(files)} files in {OUTPUT}/")
    if had_version:
        print(f"Previous version: {archived.relative_to(root).as_posix()}/")
    return 0


# --- publish ------------------------------------------------------------------------

def fingerprint(files):
    """One hash for a set of files, ignoring CRLF/LF differences like digest()."""
    return hashlib.sha256(json.dumps({n: digest(p) for n, p in sorted(files.items())}).encode()).hexdigest()


def run_git(folder, *args, env=None, check=True):
    import subprocess
    try:
        # Keep every byte as it was tested, whatever the user's line ending settings are.
        run = subprocess.run(["git", "-c", "core.autocrlf=false", "-c", "core.longpaths=true", *args], cwd=folder,
                             capture_output=True, text=True, encoding="utf-8", errors="replace",
                             stdin=subprocess.DEVNULL, timeout=600,
                             env={**os.environ, "GIT_TERMINAL_PROMPT": "0", **(env or {})})
    except FileNotFoundError:
        raise Problem("publish needs Git, and it was not found")
    except subprocess.TimeoutExpired:
        raise Problem(f"git {args[0]} timed out")
    if check and run.returncode:
        raise Problem(f"git {args[0]} failed: {(run.stderr or run.stdout).strip()[-1500:]}")
    return run.stdout.strip() if run.returncode == 0 else ""


def same_address(url):
    """Reduce the https, ssh and short forms of a repository address to one."""
    url = re.sub(r"^\w+://", "", url.strip().replace("\\", "/").lower())
    url = re.sub(r"^[^/@]+@", "", url).rstrip("/")
    return re.sub(r"^([^/:]{2,}):/*", r"\1/", url[:-4] if url.endswith(".git") else url)


def author_env(root):
    """The identity the workspace itself commits with, passed on so the preview and the commit always match."""
    values = {key: run_git(root, "config", "user." + key.lower(), check=False) for key in ("NAME", "EMAIL")}
    if not all(values.values()):
        raise Problem("Git has no user.name and user.email; set them before publishing")
    return {f"GIT_{role}_{key}": value for role in ("AUTHOR", "COMMITTER") for key, value in values.items()}


def cmd_publish(root, args):
    import tempfile
    config, log, version = load_config(root), load_approvals(root), args.version
    if not re.fullmatch(r"[A-Za-z0-9][\w.-]*", version) or ".." in version or version.endswith((".", ".lock")):
        raise Problem(f"not a usable version name: {version}")
    if "publish" not in config:
        raise Problem(f'no destination yet. Add "publish": {{"repository": "<address>"}} to {CONFIG} '
                      "and request approval")
    destination = check_contracts(root)[CONFIG]
    if destination["errors"] or not destination["approved"]:
        raise Problem(f"{CONFIG} holds the destination, and it is not valid and approved")
    repository, branch = config["publish"]["repository"], config["publish"].get("branch", "main")
    own = run_git(root, "config", "--get-regexp", r"^remote\..*url$", check=False).splitlines()
    if same_address(repository) in [same_address(line.split(" ", 1)[1]) for line in own if " " in line]:
        raise Problem("the destination is the same repository that holds this workspace. Publish to a separate one")
    files = product_files(root / OUTPUT)
    if not files or not log["released"] or log["released"]["sha256"] != fingerprint(files):
        raise Problem(f"{OUTPUT}/ is not a version installed by promote. Validate, approve and promote it first")
    findings = policy_findings(root, files)
    if findings:
        raise Problem("the output can't be published:\n  " + "\n  ".join(findings))
    author = author_env(root)

    with tempfile.TemporaryDirectory(prefix="workspace-", ignore_cleanup_errors=True) as folder:
        clone = Path(folder).resolve() / "public"
        clone.mkdir()
        try:
            listed = run_git(clone, "ls-remote", "--heads", "--tags", "--", repository)
        except Problem as e:
            raise Problem(f"could not reach {repository}: {e}")
        remote = {ref: sha for sha, ref in (line.split("\t") for line in listed.splitlines())}
        if f"refs/tags/{version}" in remote:
            raise Problem(f"{version} is already published in {repository}")
        head = remote.get(f"refs/heads/{branch}")
        run_git(clone, "init", "-q")
        run_git(clone, "symbolic-ref", "HEAD", f"refs/heads/{branch}")
        run_git(clone, "remote", "add", "origin", repository)
        if head:
            run_git(clone, "fetch", "-q", "--depth", "1", "--no-tags", "origin", f"refs/heads/{branch}")
            run_git(clone, "update-ref", f"refs/heads/{branch}", "FETCH_HEAD")
            head = run_git(clone, "rev-parse", "HEAD")
        copy_files(files, clone)
        run_git(clone, "add", "-A", "-f")  # -f: the output's own .gitignore must not hide a tested file
        fields = run_git(clone, "diff", "--cached", "--name-status", "--no-renames", "-z").split("\0")
        changes = dict(zip(fields[1::2], fields[0::2]))
        if not changes:
            raise Problem(f"no changes: {repository} already has this version of the output")
        kinds = {kind: sorted(n for n, k in changes.items() if k in codes)
                 for kind, codes in (("added", "A"), ("changed", "MT"), ("removed", "D"))}
        report = {"version": version, "repository": repository, "branch": branch, "previous_commit": head,
                  "author": f"{author['GIT_AUTHOR_NAME']} <{author['GIT_AUTHOR_EMAIL']}>",
                  "tree": run_git(clone, "write-tree"), **kinds}

        path = root / PUBLISH_REPORT
        latest = {a["document"]: a["sha256"] for a in log["approvals"]}
        if not path.is_file() or json.loads(read(path)) != report or latest.get(PUBLISH_REPORT) != digest(path):
            write_json(path, report)
            preview(report, files)
            mark_pending(root, [PUBLISH_REPORT])
            print("Nothing was uploaded. Show the user this preview and ask them to reply: publicar, publish or publier")
            print(TERMINAL)
            return 0
        run_git(clone, "commit", "-q", "-m", f"{config['name']} {version}", env=author)
        run_git(clone, "tag", "--no-sign", version)
        run_git(clone, "push", "-q", "--atomic", "origin", f"HEAD:refs/heads/{branch}", f"refs/tags/{version}")
        commit = run_git(clone, "rev-parse", "HEAD")
    log = load_approvals(root)  # read again: the upload can take a while
    log["published"].append({"version": version, "repository": repository, "branch": branch, "commit": commit,
                             "sha256": fingerprint(files), "at": now()})
    write_json(root / APPROVALS, log)
    say_project(root)
    print(f"Published {version}: {len(files)} files to {repository} ({branch})")
    return 0


def preview(report, files):
    print(f"Version:     {report['version']}\nDestination: {report['repository']} ({report['branch']})\n"
          f"Author:      {report['author']}, visible in the commit")
    print(", ".join(f"{len(report[kind])} {kind}" for kind in ("added", "changed", "removed")))
    for kind in ("added", "changed", "removed"):
        for name in report[kind]:
            print(f"  {kind:<8} {name}")
    top = [name.lower() for name in files if "/" not in name]
    for name in ("README", "LICENSE"):
        if not any(n.startswith(name.lower()) for n in top):
            print(f"Warning: there is no {name} at the top of the output")


# --- resume brief -------------------------------------------------------------------

def section(text, title):
    match = re.search(rf"^## +{re.escape(title)}\s*$(.*?)(?=^## |\Z)", text, flags=re.M | re.S)
    return match.group(1).strip() if match else ""


def features(root):
    """Lab folders with pending work: not in the output, and not the version that was promoted."""
    current, names, promoted = manifest(product_files(root / OUTPUT)), [], load_approvals(root)["promoted"]
    for folder in sorted((root / LAB).glob("*/")) if (root / LAB).is_dir() else []:
        files = product_files(folder)
        changes = manifest(files)
        if files and promoted.get(folder.name) == fingerprint(files):
            continue
        if not changes or any(current.get(n) != h for n, h in changes.items()):
            names.append(folder.name)
    return names


def agreed(path):
    """Statements outside HTML comments, so the brief never reports a template's examples as decisions."""
    return parse(re.sub(r"<!--.*?-->", "", read(path), flags=re.S))[1]


def without_sources(text):
    """A document without source lines and HTML comments, with blank lines only before "##" headings."""
    # One pass, so that "<!--" quoted in a source line doesn't start a comment.
    text = re.sub(r"<!--.*?-->|^[ \t]+- source:[^\n]*", "", text, flags=re.M | re.S)
    lines = [line.rstrip() for line in text.splitlines() if line.strip()]
    return "\n".join("\n" + line if line.startswith("## ") else line for line in lines).strip("\n")


def idea_documents(root):
    """The .md documents of the idea stage, without context.md files: requirement and architecture first."""
    found = [p.relative_to(root).as_posix() for p in (root / IDEA).rglob("*.md")
             if p.is_file() and p.name != "context.md"]
    return sorted(found, key=lambda rel: (rel != PRD, rel != ARC, rel))


def resume_size(root, text):
    """Estimated tokens of what "Resume here" reads: (total, [(tokens, rel), ...] heaviest first)."""
    paths = [root / name for name in ("AGENTS.md", "CLAUDE.md", "context.md")]
    paths += [p for p in (root / IDEA).rglob("*") if p.name != ".gitkeep"]
    sizes = [(round(len(text) / CHARS_PER_TOKEN), "this brief")]
    agents = root / "AGENTS.md"
    rules = agents.read_text(encoding="utf-8", errors="replace") if agents.is_file() else ""
    stripped = idea_documents(root) if re.search(r"workspace\.py idea\b", rules) else []
    for path in paths:
        try:
            content = path.read_text(encoding="utf-8", errors="replace")
        except OSError:  # missing, or a folder
            continue
        rel = path.relative_to(root).as_posix()
        if rel in stripped:
            content = without_sources(content)
        sizes.append((round(len(content) / CHARS_PER_TOKEN), rel))
    sizes.sort(key=lambda item: (-item[0], item[1]))
    return sum(tokens for tokens, _ in sizes), sizes


def brief(root):
    config, log, result = load_config(root), load_approvals(root), check_contracts(root)
    waiting = [rel for rel, r in result.items() if not r["approved"]]
    opened, lines = bool(log["gate_opened"]), [f"Project: {config.get('name')} ({root})"]
    lines.append("Phase: " + ("stages open" if opened else f"building {IDEA}/ with the user; other stages are locked"))
    if (root / PRD).is_file():
        purpose = [s["text"] for s in agreed(root / PRD) if s["id"] and s["section"] == "Purpose"]
        lines.append("Purpose: " + (" ".join(purpose)[:600] or "not agreed yet"))
    lines.append(f"Security level: {(config.get('security') or {}).get('level') or 'not chosen yet'}")
    lines.append(f"Contracts approved: {len(result) - len(waiting)} of {len(result)}")
    if waiting:
        lines.append("Not approved: " + ", ".join(waiting))
    pending = [rel for rel, p in log["pending"].items() if (root / rel).is_file() and digest(root / rel) == p["sha256"]]
    if pending:
        lines.append("Waiting for the user's reply: " + ", ".join(
            rel + (" (reply publicar)" if rel == PUBLISH_REPORT else "") for rel in pending))
        lines.append(TERMINAL)
    for rel in result:
        if rel.endswith(".md") and (root / rel).is_file():
            for s in agreed(root / rel):
                if s["id"] and s["section"] == "Open questions":
                    lines.append(f"Open question [{s['id']}] {s['text']} ({s['status'] or 'no status'})")
    entries, errors = pending_decisions(root, log)
    if entries:
        lines.append(f"Decisions waiting for the user: {len(entries)}")
    if errors:
        lines.append(f"Decisions with errors: {len(errors)}; run validate to see them")
    if opened:
        lines.append("Features in the lab: " + (", ".join(features(root)) or "none"))
    if "publish" in config or log["published"]:
        last = log["published"][-1] if log["published"] else None
        text = f"{last['version']} on {last['at'][:10]}, {last['repository']}" if last else "nothing yet"
        newer = last and last["sha256"] != fingerprint(product_files(root / OUTPUT))
        lines.append(f"Published: {text}" + (". The output has a newer version, not published" if newer else ""))
    if (root / "context.md").is_file():
        context = read(root / "context.md")
        for title in ("Current phase", "Next steps"):
            if section(context, title):
                text = section(context, title)
                more = "" if len(text) <= 600 else " [...] The rest is in context.md"
                lines.append(f"{title}, from context.md:\n{text[:600]}{more}")
    log_path = root / CONTEXT / "session_log.md"
    entries = re.split(r"^(?=## )", read(log_path), flags=re.M)[1:] if log_path.is_file() else []
    lines.append("Last session entry:\n" + (entries[0].strip()[:1200] if entries else "none yet"))
    total, sizes = resume_size(root, "\n".join(lines))
    size = f"Resume size: about {round(total, -2):,} tokens"
    if total > RESUME_LIMIT:
        heaviest = ", ".join(f"{rel} ({round(tokens, -2):,})" for tokens, rel in sizes[:3])
        size += f", above the suggested {RESUME_LIMIT:,}. Heaviest: {heaviest}"
    lines.append(size)
    return "\n".join(lines)


def cmd_status(root, args):
    say_project(root)
    print(brief(root))
    return 0


def cmd_idea(root, args):
    documents = idea_documents(root)
    names = []
    for name in args.documents:
        rel = resolve(name, documents) or relative(root, name)
        if rel not in documents:
            raise Problem(f"{name} is not a document in {IDEA}/, or its name is ambiguous; use its full path")
        names.append(rel)
    result = check_contracts(root)
    for rel in names or documents:
        print(f"=== {rel} ({'approved' if result[rel]['approved'] else 'NOT approved'})")
        print(without_sources((root / rel).read_text(encoding="utf-8-sig", errors="replace")) + "\n")
    others = sorted(p.relative_to(root).as_posix() for p in (root / IDEA).rglob("*")
                    if p.is_file() and p.suffix != ".md" and p.name != ".gitkeep")
    if others:
        print(f"Also in {IDEA}/: {', '.join(others)}")
    print("Sources are left out. Open the document itself to edit it, approve it or check where a statement came from.")
    return 0


# --- impact --------------------------------------------------------------------------

ID = re.compile(r"[A-Z]{1,6}-\d{3,}")
OLD_DECISION = re.compile(r"- \d{4}-\d{2}-\d{2}: ")
# "(replaced on DATE ...)", which may hold its own explanation with one level of parentheses.
REPLACED = re.compile(r" *\((?:[^()]|\([^()]*\))*?\breplaced on \d{4}-\d{2}-\d{2}(?:[^()]|\([^()]*\))*\)")
SHOWN = 160  # characters of a statement or decision


def short(text):
    return text if len(text) <= SHOWN else text[:SHOWN] + "..."


def searched(root):
    """{rel: text without HTML comments} for every note that may cite an ID. Lab notes count; packages don't."""
    paths = [root / "context.md"]
    for stage in (IDEA, CONTEXT, BUILD):
        for base, dirs, names in os.walk(root / stage):
            dirs[:] = [d for d in dirs if d == "_notes" or d not in SKIP]
            paths += [Path(base) / name for name in names if name.endswith(".md")]
    found = {p.relative_to(root).as_posix(): p for p in paths if p.is_file()}
    found.pop(CONTEXT + "/plans/_template.md", None)
    return {rel: re.sub(r"<!--.*?-->", "", found[rel].read_text(encoding="utf-8-sig", errors="replace"), flags=re.S)
            for rel in sorted(found)}


def list_items(text):
    """Return ([[line number, "- " item with its indented lines]], [every other line])."""
    items, rest, inside = [], [], False
    for number, line in enumerate(text.splitlines(), 1):
        if line.startswith("- "):
            items.append([number, line])
            inside = True
        elif inside and (not line.strip() or line[0] in " \t"):
            items[-1][1] += "\n" + line
        else:
            rest.append(line)
            inside = False
    return items, rest


def cmd_impact(root, args):
    target = args.id.upper()
    if not ID.fullmatch(target):
        raise Problem(f"{args.id} is not an ID, such as REQ-001 or DEC-001")
    cited = re.compile(rf"\b{target}\b")
    texts, sourced = searched(root), [*idea_documents(root), TESTS + "/validation_rules.md"]
    defined, mentions, uncovered = None, 0, 0
    statements, decisions, covering, mentioning, research, other = [], [], [], [], [], []
    # Statements are listed in the order "idea" prints their documents.
    for rel in dict.fromkeys([*(r for r in sourced if r in texts), *texts]):
        text = texts[rel]
        if rel in sourced or rel == DECISIONS:
            entries = {d["line"]: d for d in parse_decisions(text)[0]} if rel == DECISIONS else {}
            items, rest = list_items(text)
            for number, block in items:
                first, entry = block.split("\n")[0].rstrip(), entries.get(number)
                statement = STATEMENT.match(first) if rel in sourced else None
                if entry:
                    suffix = DECISION.fullmatch(first).group(4) or ""
                    if entry["id"] == target:
                        defined = defined or (rel, short(entry["text"]) + suffix)
                    elif cited.search(block):
                        decisions.append(f"[{entry['id']}] {short(entry['text'])}{suffix}")
                elif statement:
                    if statement.group(1) == target:
                        defined = defined or (rel, short(statement.group(2)))
                    elif cited.search(block):
                        statements.append(f"[{statement.group(1)}] {short(statement.group(2))}")
                elif rel == DECISIONS and OLD_DECISION.match(first) and cited.search(block):
                    line = " ".join(part.strip() for part in block[2:].split("\n") if part.strip())
                    found = REPLACED.search(line)
                    decisions.append(short(REPLACED.sub("", line)) + (found.group(0) if found else ""))
                else:
                    rest.append(block)
            text = "\n".join(rest)
        covers = False
        if rel.startswith(CONTEXT + "/plans/"):
            lines = re.findall(r"^Covers:.*$", text, flags=re.M)
            uncovered += not lines
            covers = any(cited.search(line) for line in lines)
        if not cited.search(text):
            continue
        if rel == CONTEXT + "/session_log.md":
            mentions = len(cited.findall(text))
        elif rel.startswith(CONTEXT + "/plans/"):
            (covering if covers else mentioning).append(rel)
        elif rel.startswith((CONTEXT + "/raw_inputs/", RESEARCH + "/")):
            research.append(rel)
        else:
            other.append(rel)
    groups = (("Statements that cite it", statements), ("Decisions", decisions), ("Plans that cover it", covering),
              ("Plans that mention it", mentioning), ("Research and original messages", sorted(research)),
              ("Other notes", sorted(other)))
    used = mentions or any(lines for _, lines in groups)
    if defined:
        print(f"[{target}] {defined[1]}\n  Defined in: {defined[0]}")
    else:
        print(f"[{target}] not defined" + ("" if used else ", and nothing cites it"))
    for title, lines in groups:
        if lines:
            print(f"  {title}:")
            for line in lines:
                print(f"    {line}")
    if mentions:
        print(f"  Session log: {mentions} mention{'' if mentions == 1 else 's'}")
    note = 'Not checked: code, and ranges such as "REQ-001 to REQ-004".'
    if uncovered:
        one = uncovered == 1
        note += (f" {uncovered} {'plan has' if one else 'plans have'} no Covers line, so "
                 f"{'it' if one else 'they'} may be missing here.")
    print(note)
    return 0 if defined or used else 1


# --- hooks ---------------------------------------------------------------------------

def state_dir():
    return Path(os.environ.get("WORKSPACE_STATE_DIR") or Path.home() / ".claude" / "workspace-state")


class Session:
    """Append-only event log for one session, so parallel hooks don't overwrite each other."""

    def __init__(self, session):
        self.path = state_dir() / (re.sub(r"[^\w-]", "_", session or "unknown") + ".jsonl")
        self.events = []
        if self.path.exists():
            for line in read(self.path).splitlines():
                try:
                    self.events.append(json.loads(line))
                except ValueError:
                    pass

    def add(self, kind, root, value=None):
        event = {"kind": kind, "root": str(root), "value": value}
        self.events.append(event)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with open(self.path, "a", encoding="utf-8") as f:
            f.write(json.dumps(event) + "\n")

    def of(self, root, *kinds):
        return [e for e in self.events if e["root"] == str(root) and e["kind"] in kinds]

    def active(self):
        for event in reversed(self.events):
            if event["kind"] == "project" and find_root(event["root"]):
                return Path(event["root"])
        return None

    def projects(self):
        return [Path(r) for r in dict.fromkeys(e["root"] for e in self.events if e["kind"] == "project") if find_root(r)]

    def waiting(self, publishing):
        """Documents requested in this session that still wait for the user, by project."""
        out = {}
        for root in self.projects():
            requested = {e["value"] for e in self.of(root, "requested")}
            try:
                docs = [d for d in load_approvals(root)["pending"]
                        if d in requested and (d == PUBLISH_REPORT) is publishing]
            except (Problem, OSError, ValueError):  # one unreadable project must not stop an approval in another
                continue
            if docs:
                out[root] = docs
        return out

    def enter(self, root):
        """Make this the active project. Returns the resume brief the first time."""
        if self.active() != root:
            self.add("project", root)
        if self.of(root, "briefed"):
            return ""
        self.add("briefed", root)
        try:
            return ("Resume brief for this workspace project. Read its AGENTS.md, then state the direction and next step "
                    "before working.\n" + brief(root))
        except (Problem, OSError, ValueError) as e:
            return f"This is a workspace project, but its status could not be read: {e}"


def context_output(event, text, message=None):
    out = {"hookSpecificOutput": {"hookEventName": event, "additionalContext": text}} if text else {}
    if message:
        out["systemMessage"] = message
    return out


def on_prompt(data, session):
    root = find_root(data.get("cwd") or ".") or session.active()
    if not root:
        return {}
    prompt = data.get("prompt") or ""
    name = read_reply(PUBLISH_REPLY, prompt)
    publishing = name is not None
    if not publishing:
        name = read_reply(REPLY, prompt)
    waiting, chosen = session.waiting(publishing), []
    if name is not None:
        project, chosen = choose(name, publishing, root, waiting)
        root = project or root
    notes, message = [session.enter(root)], None
    if chosen:
        approved, changed = record(root, chosen, prompt.strip(), data.get("session_id"))
        if approved:
            message = (f"Workspace: publication of {root.name} confirmed" if publishing
                       else f"Workspace approved in {root.name}: " + ", ".join(approved))
            notes.append("The user confirmed the publication. Run the same publish command again to upload it."
                         if publishing else f"The user approved these exact versions: {', '.join(approved)}.")
        if changed:
            message = (message + ". " if message else "Workspace ") + "not approved, changed since requested: " + ", ".join(changed)
            notes.append(f"NOT approved because they changed after the request: {', '.join(changed)}. Request them again.")
    elif name is not None and len(waiting) > 1:
        verb = "publish" if publishing else "approve"
        choices = " or ".join(f"`{verb} {project.name}`" for project in waiting)
        message = f"Workspace: nothing approved, several projects are waiting. Reply {choices}"
        notes.append(f"Several projects are waiting, so nothing was approved. Ask the user to reply {choices}.")
    elif name is not None and (waiting or load_approvals(root)["pending"]):
        notes.append("That reply matched no document requested in this session, so nothing was approved. "
                     "Ask the user which one they mean.")
    pending = load_approvals(root)["pending"]
    if pending.pop(PUBLISH_REPORT, None):
        notes.append("A publication preview is waiting. Only the user's reply `publicar`, `publish` or `publier` "
                     "confirms it; `approve` does not.")
    if pending:
        notes.append(f"Awaiting approval: {', '.join(pending)}. Nothing is approved until the user replies "
                     "`approve`, `approve <document>` or `approve all`; don't interpret other wording as approval.")
    notes.append(f"Workspace project {root}: if this request sets or changes scope, architecture, terms, standards or "
                 f"security, name the document in {IDEA}/ that should hold it and propose the edit.")
    return context_output("UserPromptSubmit", "\n\n".join(n for n in notes if n), message)


def all_strings(value):
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for v in value.values():
            yield from all_strings(v)
    elif isinstance(value, list):
        for v in value:
            yield from all_strings(v)


def on_post_tool(data, session):
    tool, tool_input = data.get("tool_name"), data.get("tool_input") or {}
    if tool in ("Bash", "PowerShell"):
        output = "\n".join(all_strings(data.get("tool_response")))
        found = re.search(r"^\[workspace\] project: (.+?)\s*$", output, flags=re.M)
        root = find_root(found.group(1)) if found else None
        if not root:
            return {}
        text = session.enter(root)
        for rel in re.findall(r"^\[workspace\] awaiting approval: (.+?)\s*$", output, flags=re.M):
            session.add("requested", root, rel)
        return context_output("PostToolUse", text)
    path = tool_input.get("file_path") or tool_input.get("notebook_path")
    root = find_root(Path(path).parent) if path else None
    if not root:
        return {}
    text, rel = session.enter(root), relative(root, path)
    if tool != "Read" and rel:
        session.add("edit", root, rel)
    return context_output("PostToolUse", text)


def stale_artifacts(root, session):
    """Core artifacts whose related files changed later than the artifact did, in this session."""
    if not load_approvals(root)["gate_opened"]:
        return {}
    try:
        config = load_config(root)
    except Problem:
        config = {}
    triggers = {**DEFAULT_TRIGGERS, **(config.get("triggers") or {})}
    security = next((d for d in (IDEA + "/security/secure_design.md", IDEA + "/secure_design.md")
                     if (root / d).is_file()), CONFIG)
    stale = {}
    for event in session.of(root, "edit"):
        rel = event["value"]
        if rel in (ARC, security):
            stale.pop(rel, None)
        elif not rel.startswith((IDEA, CONTEXT)):
            for kind, target in (("architecture", ARC), ("security", security)):
                if any(matches(rel, p) for p in triggers.get(kind, [])):
                    stale[target] = rel
    return stale


def on_stop(data, session):
    root = session.active()
    if not root or data.get("stop_hook_active") or data.get("permission_mode") == "plan":
        return {}
    reminded, reasons = {e["value"] for e in session.of(root, "reminded")}, []
    for target, cause in stale_artifacts(root, session).items():
        if target not in reminded:
            session.add("reminded", root, target)
            what = f"the security level in {target}" if target == CONFIG else target
            reasons.append(f"{cause} changed, which may affect {what}. Propose the update to the user, or say in one "
                           "sentence why none is needed.")
    log_rel, unlogged, reminders = CONTEXT + "/session_log.md", 0, 0
    for event in session.of(root, "edit", "log_reminded"):
        if event["kind"] == "log_reminded":
            unlogged, reminders = 0, reminders + 1
        else:
            unlogged = 0 if event["value"] == log_rel else unlogged + 1
    if unlogged >= (LOG_REMINDER_EDITS if reminders else FIRST_LOG_REMINDER):
        session.add("log_reminded", root)
        reasons.append(f"Work in this project isn't in {log_rel} yet. Add an entry: done, failed, decided, next.")
    if not reasons:
        return {}
    return {"decision": "block", "reason": "Workspace reminder.\n- " + "\n- ".join(reasons)}


PROTECTED = (APPROVALS, CONTRACT_REPORT, VALIDATION_REPORT, PUBLISH_REPORT, SCRIPT)
GATED = (RESEARCH, LAB, TESTS, OUTPUT)
WRITES = re.compile(r"(?:^|[\s(;&|'\"])(?:rm|rmdir|del|mv|move|tee|touch|mkdir|truncate|dd|ln|install|ni|ri|rsync|"
                    r"sed\s+(?:-\S+\s+)*-i\S*|git\s+(?:checkout|restore|clean)|"
                    r"(?:set|add|clear|new|remove|move|rename)-(?:content|item)|out-file)(?=\s|$)|"
                    r"\bwrite|unlink|rmtree|\bdump\(|\bo_(?:wronly|rdwr)\b|\bos\.(?:remove|rename|replace|rmdir)\(|"
                    # open() only when its mode writes, or is a variable that could
                    r"open\(\s*['\"][rbt]*[wax+][rwbtax+]*['\"]\s*[,)]|"
                    r"open\((?:[^()]|\([^()]*\))*?,\s*(?:mode\s*=\s*)?"
                    r"(?:['\"][rbt]*[wax+][rwbtaxu+]*['\"]|['\"]\+?>|[a-z_]\w*\s*[,)])", re.I)
COPIES = re.compile(r"^\s*(?:cp|copy|copy-item|cpi)\s", re.I)
INLINE = re.compile(r"\b(?:python[\d.]*|py|node|perl|ruby)(?:\.exe)?[\"']?\s+(?:-(?=\s|$)|-c\b|-e\b|-I\s+-|<<)", re.I)


# "claude" as the command being run, not a mention of it or a path such as ~/.claude/skills
LAUNCHES_CLAUDE = re.compile(r"(?:^|[;&|(\n])\s*(?:&\s*)?(?:\w+=\S*\s+)*[\"']?(?:[^\s\"']*/)?claude(?:\.exe|\.cmd)?[\"']?(?=\s|$)",
                             re.I)

# Text saved with cat and a quoted delimiter is data: the shell never runs it. A pipe on that line could.
SAVED_TEXT = re.compile(r"^([^\n]*\b(?:cat|tee)\b[^\n|;&(<]*<<\s*(['\"])(\w+)\2[^\n|;&(<]*)\n(?:.*?\n)??\3[ \t]*(?=\n|\Z)",
                        re.M | re.S)
DOCUMENT = re.compile(r">\s*[\"']?[^\s\"'>]+\.(?:md|txt|json|csv)\b", re.I)


SEPARATORS = re.compile(r"&&|\|\||[;|\n]")
# What a separator can't split: text saved or run through <<, quoted text and escaped characters.
PIECES = re.compile(r"(?P<text><<-?[ \t]*(['\"]?)(?P<tag>\w+)\2[^\n]*\n(?:.*?\n)??[ \t]*(?P=tag)(?=\n|\Z))|"
                    r"(?P<cut>&&|\|\||[;|\n])|\"(?:\\.|[^\"\\])*\"|'[^']*'|\\.|[^\\\"'<;&|\n]+|.", re.S)
CODE = re.compile(r"\s-[ce]\s+(?:\"(?:\\.|[^\"\\])*\"|'[^']*')|\n.*", re.S)
CD = re.compile(r"^[\s({]*(?P<maybe>(?:do|then|else)\s+)?(?:popd|(?:cd|chdir|pushd|set-location|sl)"
                r"(?:\s+(?:/d|--|-(?:literal)?path))?(?:\s+(?P<quote>[\"']?)(?P<to>[^\"']+?)(?P=quote))?)[\s)}]*$", re.I)
ASSIGNED = re.compile(r"(?:^|\s)\$?(\w+)\s*=\s*(\"[^\"$`]*\"|'[^'$`]*'|[^\s\"'$`()]*)(\S?)")
SEARCHES = re.compile(r"\b(?:find|xargs|get-childitem|gci)\b", re.I)
WORD = r"[^\s\"'`;|&()<>=,{}]*"


def split_command(command):
    parts = [""]
    for piece in PIECES.finditer(command):
        text = piece.group()
        if piece.group("cut"):
            parts.append("")
        elif piece.group("text") and not INLINE.search(parts[-1] + text.split("\n", 1)[0]):
            first, *rest = SEPARATORS.split(text)  # saved, not run here: look at it line by line
            parts[-1] += first
            parts += rest
        else:
            parts[-1] += text
    return parts


def native(path):
    """A path as Python understands it: ~ expanded, and /c/x from Git Bash as c:/x."""
    if os.name == "nt":
        path = re.sub(r"^/([a-zA-Z])(?=/|$)", r"\1:/", path)
    return os.path.expanduser(path)


class Reach:
    """Follows a command's folder changes to tell which project each path in it belongs to."""

    def __init__(self, command, cwd, visited):
        self.command, self.cwd, self.visited = command, Path(cwd), visited
        self.places, self.seen = {self.cwd}, {self.cwd}  # several places when it isn't certain where it runs
        self.subshell = bool(re.search(r"\(\s*(?:cd|pushd)\b", command))

    def candidates(self):
        """Projects a path that can't be resolved might be in: the current one, the visited ones and those up to two levels down."""
        def folders(parent):
            try:
                return [Path(f.path) for f in os.scandir(parent) if f.is_dir() and f.name not in SKIP]
            except OSError:
                return []

        below = folders(self.cwd)
        below += [inner for f in below if not (f / "stages").is_dir() for inner in folders(f)]
        found = [find_root(self.cwd), *self.visited, *(f for f in below if (f / "stages").is_dir() and find_root(f) == f)]
        return list(dict.fromkeys(r for r in found if r))

    def named(self):
        command = self.command.lower()
        shell = SAVED_TEXT.sub(r"\1", command)
        return [r for r in self.candidates() for name in [re.escape(r.name.lower())]
                if re.search(name, shell) or re.search(rf"[/\"'=]{name}|{name}[/\"']", command)]

    def move(self, cd):
        to = os.path.expandvars(native(cd.group("to") or "~")) if not cd.group().strip().lower().startswith("popd") else "-"
        if to == "-" or re.search(r"[$*?`]", to):
            self.places = self.places | self.seen | set(self.candidates())
        else:
            new = {place / native(to) for place in self.places}
            certain = not self.subshell and not cd.group("maybe") and all(p.is_dir() for p in new)
            self.places = new if certain else self.places | new
        self.seen |= self.places

    def resolve(self, word):
        """(project, path inside it) for each project the word points into."""
        paths = [place / native(word) for place in self.places]
        return [(root, relative(root, path)) for path in paths for root in [find_root(path)] if root]

    def projects(self, part, name):
        """Projects whose `name` this part mentions."""
        found, unsure, fragment = [], bool(SEARCHES.search(part)), False
        for word in re.findall(WORD + re.escape(name) + WORD, part):
            if re.search(r"[$*?]", word):
                unsure = True
            elif word.startswith(("/stages", "/" + name)):  # the start of the path is built elsewhere
                fragment = True
                found += [root for root in [find_root(self.cwd)] if root]
            else:
                hits = [root for root, _ in self.resolve(word)]
                found += hits
                fragment |= not hits and not Path(native(word)).is_absolute()
        if unsure or fragment:
            found += self.named() or (self.candidates() if unsure and not found else [])
        return list(dict.fromkeys(found))


def blocked_path(rel, opened):
    if rel in PROTECTED:
        return f"{rel} is written only by the project's script"
    if not opened and any(rel == g or rel.startswith(g + "/") for g in GATED):
        return f"every document in {IDEA}/ must be approved by the user before work starts here"
    if (rel.startswith(OUTPUT + "/") and rel != OUTPUT + "/context.md") or rel.startswith(ARCHIVE + "/"):
        return "output changes only through validate and promote"
    return None


PLACES = {"approvals.json": APPROVALS, "contract_report.json": CONTRACT_REPORT, "validation_report.json": VALIDATION_REPORT,
          "publish_report.json": PUBLISH_REPORT, "30_output": OUTPUT + "/x", "90_archive": ARCHIVE + "/x",
          "21_research": RESEARCH, "22_lab": LAB, "2_tests": TESTS}


def without_saved_documents(command):
    """The command minus the text it only saves to a document, one that nothing else in it names."""
    def saved(m):
        header = m.group(1)
        document = DOCUMENT.search(header)
        if not document:
            return m.group()
        name = document.group().lstrip("> \t\"'").split("/")[-1].split("\\")[-1].lower()
        rest = command[:m.start()] + header[:document.start()] + header[document.end():] + command[m.end():]
        return m.group() if name in rest.lower() else header

    return SAVED_TEXT.sub(saved, command)


# A part that is only Python: a heredoc the shell doesn't expand, or -c with a string it doesn't expand either.
ONLY_PYTHON = re.compile(r"\s*(?P<exe>[\"']?)(?:[^\s\"'$`;&|<>()]*/)?(?:python(?:3(?:\.\d+)?)?|py)(?:\.exe)?(?P=exe)(?:[ \t]+-I)?"
                         r"(?:(?:[ \t]+-)?[ \t]*<<[ \t]*(?P<quote>['\"])(?P<tag>\w+)(?P=quote)[ \t]*\n(?P<doc>.*?\n)??(?P=tag)|"
                         r"[ \t]+-c[ \t]+(?:\"(?P<double>[^\"$`]*)\"|'(?P<single>[^'$`]*)'))\s*", re.S)
# What such a script may import and call. Anything else leaves the part to the pattern rules.
MODULES_READ = {name: set(allowed.split()) for name, allowed in {
    "json": "load loads dump dumps JSONDecodeError",
    "re": "search match fullmatch findall finditer sub subn split compile escape I M S X IGNORECASE MULTILINE DOTALL VERBOSE",
    "sys": "argv stdin stdout stderr exit",
    "pathlib": "Path",
    "collections": "Counter defaultdict OrderedDict deque",
    "datetime": "datetime date time timedelta timezone",
    "math": "floor ceil sqrt log log2 log10 exp pow fabs isclose isnan isinf prod fsum gcd dist hypot inf nan pi e",
}.items()}
BUILTINS = set("open print len str repr int float bool bytes list dict set tuple frozenset sorted reversed enumerate zip "
               "range min max sum any all abs round divmod isinstance type map filter iter next ord chr hex format hash "
               "Exception ValueError KeyError IndexError TypeError OSError FileNotFoundError".split())
ATTRIBUTES = set(
    "read readline readlines read_text read_bytes write writelines write_text write_bytes flush close buffer "
    "exists is_file is_dir glob rglob iterdir resolve stat relative_to joinpath with_suffix with_name as_posix "
    "name stem suffix parent parents parts st_size st_mtime "
    "strip lstrip rstrip split rsplit splitlines join startswith endswith lower upper casefold capitalize title "
    "format find rfind index count isdigit isalpha isalnum isspace encode decode partition rpartition replace "
    "ljust rjust zfill removeprefix removesuffix "
    "append extend insert pop remove sort reverse copy clear get keys values items setdefault update popitem "
    "add discard union intersection difference issubset most_common elements total "
    "group groups groupdict start end span pattern search match fullmatch findall finditer sub subn "
    "now today utcnow fromisoformat isoformat fromtimestamp strftime strptime date time year month day hour "
    "minute second weekday days seconds total_seconds".split())


def python_targets(part):
    """The paths a part that only runs Python can write to, or None unless every one of them is certain."""
    import ast
    import builtins
    match = ONLY_PYTHON.fullmatch(part)
    if not match:
        return None
    try:
        tree = ast.parse(match.group("doc") or match.group("double") or match.group("single") or "")
    except Exception:  # noqa: BLE001 - whatever can't be parsed is not known
        return None
    nodes = list(ast.walk(tree))

    modules, imported, stored = set(), set(), set()
    for node in nodes:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Global, ast.Nonlocal, ast.Match)):
            return None
        if isinstance(node, ast.Import):
            if any(a.asname or a.name not in MODULES_READ for a in node.names):
                return None
            modules |= {a.name for a in node.names}
        elif isinstance(node, ast.ImportFrom):
            if node.level or any(a.asname or a.name not in MODULES_READ.get(node.module, ()) for a in node.names):
                return None
            imported |= {a.name for a in node.names}
        elif isinstance(node, ast.Name) and not isinstance(node.ctx, ast.Load):
            stored.add(node.id)
        elif isinstance(node, ast.arg):
            stored.add(node.arg)
        elif isinstance(node, ast.ExceptHandler) and node.name:
            stored.add(node.name)
    callables = BUILTINS | imported
    if stored & (callables | set(MODULES_READ) | set(dir(builtins))):  # exec = 1 wouldn't make exec safe
        return None

    def text(node):
        return node.value if isinstance(node, ast.Constant) and isinstance(node.value, str) else None

    def literal_path(node):
        """The path in Path('...'), or None."""
        if not isinstance(node, ast.Call) or node.keywords or len(node.args) != 1:
            return None
        func = node.func
        named = (isinstance(func, ast.Name) and func.id == "Path") or (isinstance(func, ast.Attribute) and func.attr == "Path")
        return text(node.args[0]) if named else None

    targets, called, of_module = [], set(), set()
    for node in nodes:  # breadth first: a call comes before its func, an attribute before its value
        if isinstance(node, ast.Call):
            func, args = node.func, node.args
            keywords = {k.arg: k.value for k in node.keywords}
            plain = None not in keywords and not any(isinstance(a, ast.Starred) for a in args)
            called.add(func)
            if isinstance(func, ast.Name):
                if func.id not in callables:
                    return None
                if func.id == "open":
                    if not plain or len(args) > 4 or set(keywords) - {"file", "mode", "encoding", "errors", "newline"}:
                        return None
                    mode = args[1] if len(args) > 1 else keywords.get("mode")
                    mode = "r" if mode is None else text(mode)
                    if mode is None:
                        return None
                    if set(mode) & set("wax+"):
                        targets.append(text(args[0] if args else keywords.get("file")))
            elif not isinstance(func, ast.Attribute):
                return None
            elif func.attr in ("write_text", "write_bytes"):
                targets.append(literal_path(func.value))
            # Path has replace(target) and copy(target), which write; str.replace takes two and list.copy none
            elif func.attr == "replace" and (not plain or len(args) < 2):
                return None
            elif func.attr == "copy" and (args or keywords):
                return None
        elif isinstance(node, ast.Attribute):
            if not isinstance(node.ctx, ast.Load):
                return None
            # these write, or not, depending on how they are called, so they can't be passed around
            if node.attr in ("write_text", "write_bytes", "replace", "copy") and node not in called:
                return None
            if isinstance(node.value, ast.Name) and node.value.id in modules:
                if node.attr not in MODULES_READ[node.value.id]:
                    return None
                of_module.add(node.value)
            elif node.attr not in ATTRIBUTES:
                return None
        elif isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load):
            if node.id in modules:
                if node not in of_module:
                    return None
            elif node.id == "open":
                if node not in called:
                    return None
            elif node.id not in callables | stored:
                return None
    if any(target is None or target.startswith("~") for target in targets):
        return None
    return targets


def blocked_command(command, cwd, visited):
    # backslashes become slashes below, which would change the Python code; a pipe may run what it prints
    unsure = "\\" in command or "|" in command
    command = SAVED_TEXT.sub(lambda m: m.group(1) if DOCUMENT.search(m.group(1)) else m.group(0), command)
    command = re.sub(r"\d?>\s*(?:/dev/null|\$null|&\d)", "", re.sub(r"\\(?![\"'])", "/", command))
    reach, values = Reach(command, cwd, visited), {}

    def judge(root, rel):
        return blocked_path(rel, bool(load_approvals(root)["gate_opened"]))

    for part in split_command(command):
        code = part  # a quoted heredoc is not expanded
        part = re.sub(r"\$(?:\{(\w+)\}|(\w+))", lambda m: values.get(m.group(1) or m.group(2), m.group()), part)
        for variable, value, rest in ASSIGNED.findall(part):
            values.pop(variable, None)
            if not rest:
                values[variable] = value.strip("\"'")
        cd = CD.match(part)
        if cd:
            reach.move(cd)
            continue
        targets = None if unsure else python_targets(code)
        if targets is not None:
            for target in targets:
                for root, rel in reach.resolve(target):
                    reason = judge(root, rel)
                    if reason:
                        return reason
            continue
        if COPIES.match(part) and "\n" not in part:
            part = part.split()[-1]
        elif not WRITES.search(part):
            if INLINE.search(part):
                part = CODE.sub("", part)
            if ">" not in part:
                continue
            part = part[part.index(">"):]  # only a redirect writes, so what comes before it is read
        for name, rel in PLACES.items():
            for root in reach.projects(part, name) if name in part else []:
                reason = judge(root, rel)
                if reason:
                    return reason
        script = re.search(rf"(?:>|\btee|-i\S*|\brm|\bmv)\s[^|;]*?({WORD}\bworkspace\.py)[\"']?\s*$", part)
        if script and any(rel == SCRIPT for _, rel in reach.resolve(script.group(1))):
            return "the project's script is not edited by hand"
        for place in reach.places:
            root = find_root(place)
            reason = root and judge(root, relative(root, place) + "/x")
            if reason:
                return reason
    return None


def deny(reason):
    return {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                   "permissionDecisionReason": f"Workspace: {reason}"}}


def on_pre_tool(data, session):
    tool, tool_input = data.get("tool_name"), data.get("tool_input") or {}
    if tool in ("Bash", "PowerShell"):
        command = tool_input.get("command") or ""
        root = find_root(data.get("cwd") or ".") or session.active()
        run = without_saved_documents(command)
        if re.search(r"\bworkspace\.py\b[^|;&\n]*\s(?:approve|hook)\b", run):
            return deny("only the user approves. Run request, then ask them to reply approve")
        if root and LAUNCHES_CLAUDE.search(run.replace("\\", "/")) and re.search(r"\b(?:approu?v|aprob|aprueb|publi(?:sh|car|er)\b)", run, re.I):
            return deny("an approval must come from the user's own message")
        reason = blocked_command(command, data.get("cwd") or ".", session.projects())
        return deny(reason) if reason else {}
    if tool in ("CronCreate", "ScheduleWakeup"):
        return deny("an approval must come from the user's own message") \
            if any(r.fullmatch((tool_input.get("prompt") or "").strip()) for r in (REPLY, PUBLISH_REPLY)) else {}
    path = tool_input.get("file_path") or tool_input.get("notebook_path")
    root = find_root(Path(path).parent) if path else None
    if not root:
        return {}
    reason = blocked_path(relative(root, path) or "", bool(load_approvals(root)["gate_opened"]))
    return deny(reason) if reason else {}


def cmd_hook():
    """Never disrupts a session: unexpected errors are logged and ignored."""
    try:
        data = json.loads(sys.stdin.buffer.read().decode("utf-8-sig"))
        handler = {"UserPromptSubmit": on_prompt, "PostToolUse": on_post_tool, "Stop": on_stop,
                   "PreToolUse": on_pre_tool}.get(data.get("hook_event_name"))
        out = handler(data, Session(data.get("session_id"))) if handler else {}
        if out:
            print(json.dumps(out))
    except Exception as e:  # noqa: BLE001
        try:
            state_dir().mkdir(parents=True, exist_ok=True)
            with open(state_dir() / "errors.log", "a", encoding="utf-8") as f:
                f.write(f"{now()} {type(e).__name__}: {e}\n")
        except OSError:
            pass
    return 0


def main():
    import argparse
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--project", help="project folder; default: found from the current folder")
    sub = parser.add_subparsers(dest="command", required=True)
    init = sub.add_parser("init")
    init.add_argument("dir")
    init.add_argument("--name")
    sub.add_parser("add").add_argument("module", choices=sorted(MODULES))
    request = sub.add_parser("request")
    request.add_argument("documents", nargs="+")
    request.add_argument("--full", action="store_true", help="list every statement, not only what changed")
    sub.add_parser("idea").add_argument("documents", nargs="*")
    for name in ("validate", "promote"):
        sub.add_parser(name).add_argument("feature")
    sub.add_parser("publish").add_argument("version")
    sub.add_parser("impact").add_argument("id")
    for name in ("status", "contracts", "approve", "unlock", "hook"):
        sub.add_parser(name)
    args = parser.parse_args()
    if args.command == "hook":
        return cmd_hook()
    try:
        if args.command == "init":
            return cmd_init(args)
        root = find_root(args.project or ".")
        if not root:
            raise Problem("no workspace project here; use --project DIR")
        return {"add": cmd_add, "status": cmd_status, "contracts": cmd_contracts, "request": cmd_request,
                "idea": cmd_idea, "approve": cmd_approve, "unlock": cmd_unlock, "validate": cmd_validate,
                "promote": cmd_promote, "publish": cmd_publish, "impact": cmd_impact}[args.command](root, args)
    except Problem as e:
        print(f"Error: {e}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
