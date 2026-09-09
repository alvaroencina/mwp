# Workspace Context Framework

> Consider this document authoritative.

## Operational review rule

- Trigger when user calls for the `/new-workspace` skill.
- For each new project workspace, assist the user in peer review until there is an agreed understanding of project intent and file content at each stage, especially the initial meta contracts.

## Structure

```
workspace/
├── instructions.md
├── context.md
└── stages/
    ├── 00_meta/
    │   ├── context.md
    │   ├── product_requirement.md
    │   ├── system_architecture.md
    │   ├── domain_dictionary.md
    │   └── coding_standards.md
    ├── 10_context/
    │   ├── context.md
    │   ├── session_log.md
    │   ├── todo.md
    │   └── raw_inputs/
    ├── 20_stages/
    │   ├── context.md
    │   ├── 21_research/
    │   │   ├── context.md
    │   │   ├── references/
    │   │   └── outputs/
    │   ├── 22_lab/
    │   │   ├── context.md
    │   │   ├── draft_logic.py / .ts
    │   │   ├── prompt_testing.md
    │   │   └── refactoring_notes.md
    │   └── 23_validation/
    │       ├── context.md
    │       ├── validation_rules.md
    │       ├── validation_report.json
    │       ├── references/
    │       │   ├── tests/
    │       │   │   └── test_log.md
    │       │   └── contracts/
    │       ├── failed_artifacts/
    │       └── passed_artifacts/
    ├── 30_output/
    │   ├── context.md
    │   ├── src/
    │   ├── dist/
    │   ├── documentation.md
    │   └── pull_request_template.md
    └── 90_archive/
        ├── v0.1_legacy/
        └── old_session_logs/
```

## 5-Layer Mapping

- **Layer 0 (Identity)**: `workspace/instructions.md`
- **Layer 1 (Routing)**: `workspace/context.md` — every stage references it
- **Layer 2 (Stage Context)**: `00_meta/` and stage references
- **Layer 3 (Reference Material)**: `raw_inputs/`, `outputs/`, lab drafts, tests, validation
- **Layer 4 (Working Artifacts)**: —

## Root Files

### `instructions.md`
Answers "Where am I?" Defines the persona, system commands, and the routing map of the workspace. Always loaded. Target around 800 tokens. Adjust the filename only if required by the CLI.

### `context.md`
Answers "Where do I go?" Acts as a traffic controller that summarizes the project and the current primary phase.

## `stages/`

Each folder represents a workflow step with a local contract.

**Contract rule for every `context.md` in stages:**
- **Inputs**: which files are read, from where
- **Process**: what transformation is performed
- **Outputs**: what artifacts are written, where

### `00_meta/`
Project constitution. Immutable rules only. Read-only for the LLM.

- `product_requirement.md` — Source of truth for features, user personas, and project scope.
- `system_architecture.md` — Tech stack details, data flow diagrams, and system boundaries.
- `domain_dictionary.md` — Glossary of business terms to enforce naming consistency.
- `coding_standards.md` — Rules for error handling, linting, naming conventions, and file structure.
- `context.md` — Contract describing how this stage informs all other stages.

### `10_context/`
Short-term project memory for the current work session.

- `context.md` — Contract describing session-state management.
- `session_log.md` — Execution changelog: what was done, what failed, and what is next.
- `todo.md` — Pending tasks and specific objectives for the current iteration.
- `raw_inputs/` — Console dumps, API payloads, and raw artifacts requiring analysis.

### `20_stages/`
Execution and transformation stages.

- `context.md` — Routing contract across research, lab, production, and validation.

#### `21_research/`
Research-stage contract.

- `context.md`
- `references/` — Reference materials needed for research.
- `outputs/` — Research outputs to hand off downstream.

#### `22_lab/`
Experiment-stage contract.

- `context.md`
- `draft_logic.py / .ts` — Draft or exploratory code for iterative problem solving.
- `prompt_testing.md` — Internal notes on prompt-flow experiments.
- `refactoring_notes.md` — Planned rewrite structure before production edits.

#### `23_validation/`
Mandatory quality gate before promotion to `30_output`.

- `context.md`
- `validation_rules.md` — Structural and policy validation rules (schema checks, required fields, standards conformance).
- `validation_report.json` — Machine-readable validation result with pass/fail status and error details.
- `references/`
  - `tests/` — Test and contract files to be used during validation.
    - `test_log.md` — Logs of test executions.
  - `contracts/` — Standardized JSON contracts against which data format validations are made.
- `failed_artifacts/` — Artifacts that failed validation.
- `passed_artifacts/` — Artifacts that passed validation and are eligible for promotion.

**Validation enforcement:**
1. No artifact moves to `30_output` without a passing `validation_report.json` result.
2. Failed artifacts must be corrected in prior stages, then revalidated.
3. Validation findings must include exact file-level reasons.
4. Testing and contract validations should always be deterministic.

### `30_output/`
Approved deliverables for handoff.

- `context.md` — Output-stage contract for packaging and handoff.
- `documentation.md` — Final usage and delivery documentation.
- `pull_request_template.md` — Final PR text for human use.
- `src/` / `dist/` — Validated and approved artifacts only.

### `90_archive/`
Inactive historical materials.

- `v0.1_legacy/` — Superseded legacy versions retained for safety.
- `old_session_logs/` — Past session logs not needed for the active milestone.
