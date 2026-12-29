#!/usr/bin/env python3
"""Workspace project checker. Standard library only; no model takes part in any verdict.

Usage: workspace.py [--project DIR] COMMAND
  init DIR [--name NAME]   create a project (skill copy only)
  add MODULE               add an optional document (skill copy only)
  status                   print the resume brief
  contracts                check every contract
  request DOC... | all     check documents and mark them as awaiting approval
  approve                  yes/no prompt for the user, in a terminal
  unlock                   create the remaining stages once the idea is approved
  validate FEATURE         check contracts, policy, data and tests
  promote FEATURE          install the approved, tested version
  publish VERSION          preview the output, then upload it to its own repository once the user confirms
  hook                     Claude Code hook entry point (JSON on stdin)
"""
import fnmatch
import hashlib
import json
import os
import re
import sys
import time
from pathlib import Path

# argparse, shutil, subprocess and tempfile are imported where used: hooks run around every tool call.

# The first name is the current one. The others belong to projects created before the skill was renamed.
CONFIGS = ("workspace.json", "mwp.json")
SCRIPTS = ("workspace.py", "mwp.py")
DELETE_LISTS = (".workspace-delete", ".mwp-delete")

IDEA = "stages/00_idea"
CONTEXT = "stages/10_context"
BUILD = "stages/20_build"
OLD_BUILD = "stages/20_stages"  # its name in projects created before version 2.6.2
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
        *DELETE_LISTS}
MIN_QUOTE = 12
FIRST_LOG_REMINDER = 3  # unlogged edits before the first reminder, so tiny fixes stay quiet
LOG_REMINDER_EDITS = 15  # after the first reminder, wait for this many more edits

STAGE_CONTEXTS = {
    "stages/20_build/context.md": """# Build: contract

## Inputs

- `stages/00_idea/`: the approved shared understanding

## Process

Work moves from research to lab to validation. Contracts are checked before tests, and tests before output.

## Outputs

- `stages/30_output/`: tested and approved versions only
""",
    RESEARCH + "/context.md": """# Research: contract

## Inputs

- `stages/00_idea/`: what we need to learn, and why
- `stages/20_build/21_research/references/`: source material, saved as found

## Process

Collect sources in references, then write findings that cite them. Findings that challenge the idea become a proposed change to it.

## Outputs

- `stages/20_build/21_research/outputs/`: findings for the lab
""",
    LAB + "/context.md": """# Lab: contract

## Inputs

- `stages/00_idea/`: scope and architecture
- `stages/20_build/21_research/outputs/`: findings

## Process

One folder per feature, holding only new or changed files with the same paths as the output. Notes stay in `_notes`.

## Outputs

- `stages/20_build/22_lab/`: feature folders ready to validate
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
""",
    OUTPUT + "/context.md": """# Output: contract

## Inputs

- `stages/20_build/23_validation/2_tests/`: a passing report approved by the user

## Process

The script archives the current version and installs the tested one. Nothing here is edited by hand.

## Outputs

- `stages/30_output/`: the latest approved working version
- `stages/90_archive/`: previous versions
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
""",
    CONTEXT + "/context.md": """# Session context: contract

## Inputs

- `stages/00_idea/`: the direction to keep

## Process

Record each work session and its pending tasks, so the next session can continue without the chat history.

## Outputs

- `stages/10_context/session_log.md`: newest entry first
- `stages/10_context/todo.md`: pending tasks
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
        if (folder / "stages").is_dir() and any((folder / n).is_file() for n in CONFIGS):
            return folder
    return None


def local(root, text):
    """A path, or text with paths, using this project's name for the build folder."""
    old = (root / APPROVALS.replace(BUILD, OLD_BUILD)).is_file() and not (root / APPROVALS).is_file()
    return text.replace(BUILD, OLD_BUILD) if old else text


def config_name(root):
    return next((n for n in CONFIGS if (root / n).is_file()), CONFIGS[0])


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
    name = config_name(root)
    try:
        data = json.loads(read(root / name))
    except ValueError as e:
        raise Problem(f"{name} is not valid JSON: {e}")
    if not isinstance(data, dict):
        raise Problem(f"{name} must be an object")
    return data


def load_approvals(root):
    data = {"pending": {}, "approvals": [], "gate_opened": None, "released": None, "published": []}
    path = root / local(root, APPROVALS)
    if path.exists():
        try:
            data.update(json.loads(read(path)))
        except ValueError as e:
            raise Problem(f"{local(root, APPROVALS)} is not valid JSON: {e}")
    return data


# --- contracts ---------------------------------------------------------------

def documents(root, opened):
    """Every contract that must be valid and approved at this point in the project."""
    docs = [config_name(root), PRD, ARC, IDEA + "/context.md", CONTEXT + "/context.md"]
    docs += [p.relative_to(root).as_posix() for p in sorted((root / IDEA).rglob("*"))
             if p.is_file() and p.name != ".gitkeep"]
    if opened:
        docs += [local(root, rel) for rel in (*STAGE_CONTEXTS, TESTS + "/validation_rules.md")]
        docs += [p.relative_to(root).as_posix() for p in sorted((root / local(root, CONTRACTS) / "schemas").glob("*.json"))]
    return list(dict.fromkeys(docs))


HEADING = re.compile(r"^#{1,6} +(.+?)\s*$")
STATEMENT = re.compile(r"^- \[([A-Z]{1,6}-\d{3,})\] +(\S.*)$")
SOURCE = re.compile(r"^\s+- source: *(.*?)\s*$")
STATUS = re.compile(r"^\s+- status: *(.*?)\s*$")
QUOTED = re.compile(r'^(\S+)\s+"(.+)"$')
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


def source_error(root, rel, source):
    if source == "user" or re.fullmatch(r'user "[^"]+"', source):
        return None
    match = QUOTED.match(source)
    if not match:
        return 'source must be user, or a file path followed by an exact "quote"'
    name, quote = match.groups()
    target = relative(root, root / name)
    citable = target and target.startswith((CONTEXT + "/raw_inputs/", local(root, RESEARCH) + "/references/"))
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


def stage_errors(root, text):
    errors = placeholders(text)
    parts = re.split(r"^## +(.+?)\s*$", text, flags=re.M)
    sections = dict(zip(parts[1::2], parts[2::2]))
    for name in ("Inputs", "Process", "Outputs"):
        body = sections.get(name, "")
        if not body.strip():
            errors.append(f"missing or empty section: {name}")
        elif name != "Process":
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
    if rel == config_name(root):
        return config_errors(root)
    if path.suffix == ".json":
        try:
            data = json.loads(read(path))
        except ValueError as e:
            return [f"not valid JSON: {e}"]
        if rel.startswith(local(root, CONTRACTS) + "/schemas/"):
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
            approved.append(rel)
        else:
            changed.append(rel)
    write_json(root / local(root, APPROVALS), log)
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
        return [d for d in load_approvals(project)["pending"] if d != local(project, PUBLISH_REPORT)]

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
    for name in ("AGENTS.md", "CLAUDE.md", "context.md", *CONFIGS, *SCRIPTS, "stages"):
        if (target / name).exists():
            raise Problem(f"{target / name} already exists; nothing was changed")
    name = args.name or target.name
    files = {n: read(templates / n) for n in ("AGENTS.md", "CLAUDE.md", "context.md")}
    files.update({f"{IDEA}/{p.name}": read(p) for p in sorted((templates / "idea").glob("*.md"))})
    files.update({f"{CONTEXT}/{p.name}": read(p) for p in sorted((templates / "context").glob("*.md"))})
    files.update(FIRST_CONTEXTS)
    files[CONTEXT + "/raw_inputs/.gitkeep"] = files[CONTRACTS + "/schemas/.gitkeep"] = ""
    create(target, {k: v.replace("{{NAME}}", name) for k, v in files.items()})
    write_json(target / CONFIGS[0], {"name": name, "security": {"level": "", "reason": ""}, "test_commands": [],
                                     "data_contracts": [], "required_files": [], "triggers": DEFAULT_TRIGGERS})
    write_json(target / local(target, APPROVALS), {"pending": {}, "approvals": [], "gate_opened": None})
    shutil.copyfile(__file__, target / SCRIPTS[0])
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
    failed = unmet(result)
    write_json(root / local(root, CONTRACT_REPORT), {"passed": not failed, "documents": result})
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
    for rel in names:
        if rel.endswith(".md") and not rel.endswith("context.md"):
            statements = [s for s in parse(read(root / rel))[1] if s["id"]]
            told = [s for s in statements if any(x.startswith("user") for x in s["sources"])]
            deferred = [s for s in statements if s["status"]]
            print(f"\n{rel}: {len(statements)} statements")
            for title, group in (("Confirm you said this", told), ("Deferred by you", deferred)):
                for s in group:
                    print(f"  {title}: [{s['id']}] {s['text']}")
    print("\nAsk the user to reply: approve")
    return 0


def mark_pending(root, names):
    log = load_approvals(root)
    for rel in names:
        log["pending"][rel] = {"sha256": digest(root / rel), "at": now()}
    write_json(root / local(root, APPROVALS), log)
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
        if rel == local(root, PUBLISH_REPORT) and (root / rel).is_file():
            report = json.loads(read(root / rel))
            question = f"Publish {report['version']} to {report['repository']}?"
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
    create(root, {local(root, rel): local(root, text) for rel, text in files.items()})
    log["gate_opened"] = now()
    write_json(root / local(root, APPROVALS), log)
    context = root / "context.md"
    if context.is_file():  # replaces only the untouched template lines
        text = read(context).replace(
            "Building `stages/00_idea/` with the user.", "Idea approved. Preparing the stage contracts.").replace(
            "- Complete and approve every document in `stages/00_idea/`.",
            "- Complete `validation_rules.md` with the user and approve the stage contracts.\n- Start research.")
        context.write_text(text, encoding="utf-8", newline="\n")
    say_project(root)
    print("Research, lab, validation and output are open. Next: complete validation_rules.md with the user, "
          "then request approval of the stage contracts.")
    return 0


def assemble(root, feature):
    """Files of the candidate version: current output, plus the feature, minus its deletions."""
    folder = root / local(root, LAB) / feature
    if not re.fullmatch(r"[A-Za-z0-9][\w.-]*", feature) or not folder.is_dir():
        raise Problem(f"feature not found: {local(root, LAB)}/{feature}")
    if (folder / "context.md").exists():
        raise Problem("a feature can't have a context.md at its root; that name belongs to the output stage")
    changes, files = product_files(folder), product_files(root / OUTPUT)
    deletions = [x.strip().replace("\\", "/") for n in DELETE_LISTS if (folder / n).exists()
                 for x in read(folder / n).splitlines() if x.strip()]
    if not changes and not deletions:
        raise Problem(f"{local(root, LAB)}/{feature} has nothing to promote")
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
        name, schema = entry["data"], root / local(root, CONTRACTS) / "schemas" / entry["schema"]
        if name not in files:
            findings.append(f"{name}: data file is missing")
        elif relative(root / local(root, CONTRACTS) / "schemas", schema) is None or not schema.is_file():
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
            values = {"{python}": sys.executable, "{tests}": str(root / local(root, TESTS) / "tests")}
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
    return manifest(product_files(root / local(root, TESTS) / "tests"))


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
    if add("contracts", failed):
        ok = add("policy", policy_findings(root, files))
        ok = add("data", data_findings(root, files)) and ok
        if ok:
            add("tests", test_findings(root, files))
    passed = all(c["passed"] for c in checks)
    if passed and before != {"files": manifest(files), "tests": test_manifest(root)}:
        passed = add("unchanged during tests", ["project files changed while the tests were running"])
    write_json(root / local(root, VALIDATION_REPORT), {
        "feature": args.feature, "passed": passed, "at": now(), "checks": checks, **before,
        "contracts": {rel: r["sha256"] for rel, r in result.items()}})
    print(f"{'PASSED' if passed else 'FAILED'}: {args.feature}")
    if passed:
        mark_pending(root, [local(root, VALIDATION_REPORT)])
        print("Ask the user to reply approve to authorize this tested version for release.")
    return 0 if passed else 1


def cmd_promote(root, args):
    import shutil
    path = root / local(root, VALIDATION_REPORT)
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
    if latest.get(local(root, VALIDATION_REPORT)) != digest(path):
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
    log["released"] = {"feature": args.feature, "sha256": fingerprint(product_files(output)), "at": now()}
    write_json(root / local(root, APPROVALS), log)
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
        raise Problem(f'no destination yet. Add "publish": {{"repository": "<address>"}} to {config_name(root)} '
                      "and request approval")
    destination = check_contracts(root)[config_name(root)]
    if destination["errors"] or not destination["approved"]:
        raise Problem(f"{config_name(root)} holds the destination, and it is not valid and approved")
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

        path = root / local(root, PUBLISH_REPORT)
        latest = {a["document"]: a["sha256"] for a in log["approvals"]}
        if not path.is_file() or json.loads(read(path)) != report or latest.get(local(root, PUBLISH_REPORT)) != digest(path):
            write_json(path, report)
            preview(report, files)
            mark_pending(root, [local(root, PUBLISH_REPORT)])
            print("Nothing was uploaded. Show the user this preview and ask them to reply: publicar, publish or publier")
            return 0
        run_git(clone, "commit", "-q", "-m", f"{config['name']} {version}", env=author)
        run_git(clone, "tag", "--no-sign", version)
        run_git(clone, "push", "-q", "--atomic", "origin", f"HEAD:refs/heads/{branch}", f"refs/tags/{version}")
        commit = run_git(clone, "rev-parse", "HEAD")
    log = load_approvals(root)  # read again: the upload can take a while
    log["published"].append({"version": version, "repository": repository, "branch": branch, "commit": commit,
                             "sha256": fingerprint(files), "at": now()})
    write_json(root / local(root, APPROVALS), log)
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
    current, names = manifest(product_files(root / OUTPUT)), []
    for folder in sorted((root / local(root, LAB)).glob("*/")) if (root / local(root, LAB)).is_dir() else []:
        changes = manifest(product_files(folder))
        if not changes or any(current.get(n) != h for n, h in changes.items()):
            names.append(folder.name)
    return names


def agreed(path):
    """Statements outside HTML comments, so the brief never reports a template's examples as decisions."""
    return parse(re.sub(r"<!--.*?-->", "", read(path), flags=re.S))[1]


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
            rel + (" (reply publicar)" if rel == local(root, PUBLISH_REPORT) else "") for rel in pending))
    for rel in result:
        if rel.endswith(".md") and (root / rel).is_file():
            for s in agreed(root / rel):
                if s["id"] and s["section"] == "Open questions":
                    lines.append(f"Open question [{s['id']}] {s['text']} ({s['status'] or 'no status'})")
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
                lines.append(f"{title}, from context.md:\n{section(context, title)[:600]}")
    log_path = root / CONTEXT / "session_log.md"
    entries = re.split(r"^(?=## )", read(log_path), flags=re.M)[1:] if log_path.is_file() else []
    lines.append("Last session entry:\n" + (entries[0].strip()[:1200] if entries else "none yet"))
    return "\n".join(lines)


def cmd_status(root, args):
    say_project(root)
    print(brief(root))
    return 0


# --- hooks ---------------------------------------------------------------------------

def state_dir():
    return Path(os.environ.get("MWP_STATE_DIR") or Path.home() / ".claude" / "mwp-state")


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
                        if d in requested and (d == local(root, PUBLISH_REPORT)) is publishing]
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
    if pending.pop(local(root, PUBLISH_REPORT), None):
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
        found = re.search(r"^\[(?:workspace|mwp)\] project: (.+?)\s*$", output, flags=re.M)
        root = find_root(found.group(1)) if found else None
        if not root:
            return {}
        text = session.enter(root)
        for rel in re.findall(r"^\[(?:workspace|mwp)\] awaiting approval: (.+?)\s*$", output, flags=re.M):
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
                     if (root / d).is_file()), config_name(root))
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
            what = f"the security level in {target}" if target in CONFIGS else target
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


PROTECTED = (APPROVALS, CONTRACT_REPORT, VALIDATION_REPORT, PUBLISH_REPORT, *SCRIPTS)
GATED = (RESEARCH, LAB, TESTS, OUTPUT)
WRITES = re.compile(r"(?:^|[\s(;&|'\"])(?:rm|rmdir|del|mv|move|tee|touch|mkdir|truncate|dd|ln|install|ni|ri|rsync|"
                    r"sed\s+(?:-\S+\s+)*-i\S*|git\s+(?:checkout|restore|clean)|"
                    r"(?:set|add|clear|new|remove|move|rename)-(?:content|item)|out-file)(?=\s|$)|"
                    r"\bwrite|unlink|rmtree|\bdump\(|\bo_(?:wronly|rdwr)\b|"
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
    shown, rel = rel, rel.replace(OLD_BUILD, BUILD)
    if rel in PROTECTED:
        return f"{shown} is written only by the project's script"
    if not opened and any(rel == g or rel.startswith(g + "/") for g in GATED):
        return f"every document in {IDEA}/ must be approved by the user before work starts here"
    if (rel.startswith(OUTPUT + "/") and rel != OUTPUT + "/context.md") or rel.startswith(ARCHIVE + "/"):
        return "output changes only through validate and promote"
    return None


PLACES = {"approvals.json": APPROVALS, "contract_report.json": CONTRACT_REPORT, "validation_report.json": VALIDATION_REPORT,
          "publish_report.json": PUBLISH_REPORT, "30_output": OUTPUT + "/x", "90_archive": ARCHIVE + "/x",
          "21_research": RESEARCH, "22_lab": LAB, "2_tests": TESTS}


def blocked_command(command, cwd, visited):
    command = SAVED_TEXT.sub(lambda m: m.group(1) if DOCUMENT.search(m.group(1)) else m.group(0), command)
    command = re.sub(r"\d?>\s*(?:/dev/null|\$null|&\d)", "", re.sub(r"\\(?![\"'])", "/", command))
    reach, values = Reach(command, cwd, visited), {}

    def judge(root, rel):
        return blocked_path(local(root, rel), bool(load_approvals(root)["gate_opened"]))

    for part in split_command(command):
        part = re.sub(r"\$(?:\{(\w+)\}|(\w+))", lambda m: values.get(m.group(1) or m.group(2), m.group()), part)
        for variable, value, rest in ASSIGNED.findall(part):
            values.pop(variable, None)
            if not rest:
                values[variable] = value.strip("\"'")
        cd = CD.match(part)
        if cd:
            reach.move(cd)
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
        script = re.search(rf"(?:>|\btee|-i\S*|\brm|\bmv)\s[^|;]*?({WORD}\b(?:workspace|mwp)\.py)[\"']?\s*$", part)
        if script and any(rel in SCRIPTS for _, rel in reach.resolve(script.group(1))):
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
        if re.search(r"\b(?:workspace|mwp)\.py\b[^|;&\n]*\s(?:approve|hook)\b", command):
            return deny("only the user approves. Run request, then ask them to reply approve")
        if root and LAUNCHES_CLAUDE.search(command.replace("\\", "/")) and re.search(r"\b(?:approu?v|aprob|aprueb|publi(?:sh|car|er)\b)", command, re.I):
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
    sub.add_parser("request").add_argument("documents", nargs="+")
    for name in ("validate", "promote"):
        sub.add_parser(name).add_argument("feature")
    sub.add_parser("publish").add_argument("version")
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
                "approve": cmd_approve, "unlock": cmd_unlock, "validate": cmd_validate,
                "promote": cmd_promote, "publish": cmd_publish}[args.command](root, args)
    except Problem as e:
        print(f"Error: {e}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
