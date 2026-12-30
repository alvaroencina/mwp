---
name: workspace
description: Creates and runs a project workspace whose folders hold the shared context, so any model or session can resume with the same direction. Builds the project idea with the user first, then research, lab, validation and output, with contracts only the user can approve, and publishes approved versions to a separate repository. Use when the user invokes /workspace <project-name> [description], asks to scaffold or set up a new project with context, "arma el workspace para X", or asks to add a module, approve a contract, validate, promote, publish, share or resume in a folder containing workspace.json.
argument-hint: "<project-name> [description]"
license: MIT
compatibility: Needs Python 3, and Git Bash on Windows. The hooks, chat approval, bgIsolation and CLAUDE.md are for Claude Code only; elsewhere the protections are written rules. No other tool has been tested.
metadata:
  author: alvaroencina
  version: "2.8.1"
  repository: https://github.com/alvaroencina/workspace
  based-on: "Van Clief and McDermott, Interpretable Context Methodology (arXiv:2603.16021)"
---

# Project workspace

A project's folders are its memory. Any model, in any session, should be able to read them and continue in the same direction. `stages/00_idea/` is the shared understanding between the user and the model: build it first, together. All other work follows from it.

**Keep everything, load little.** Nothing is deleted from the history, but a session loads only what is current and pending: `status`, `context.md`, `idea`, and the plan for its chunk. Go further back (older session log entries, `decisions.md`, finished plans, full documents, raw inputs, the archive) only when the user asks or the task needs it, and then search for the part needed instead of reading whole files.

A throwaway one-off task doesn't need this. Say so and just do the task.

## Commands

The script is `scripts/workspace.py` in this skill, and each project gets its own copy at the root. Run it with Python 3. On Windows, use `py` or the interpreter's full path, because a bare `python` can open the Microsoft Store instead.

| Command | Does |
|---|---|
| `init <dir> --name "<name>"` | Creates the first folders. Skill copy only |
| `add <module>` | Adds `dictionary`, `standards`, `security-baseline` or `security-elevated`. Skill copy only |
| `status` | Prints the resume brief |
| `idea [document...]` | Prints the documents of `00_idea/` without their sources, for reading |
| `contracts` | Checks every contract and writes `contract_report.json` |
| `request <document...>` or `request all` | Checks documents and marks them as awaiting approval. Lists what changed since the last approval; `--full` lists every statement |
| `unlock` | Creates research, lab, validation and output once the idea is approved |
| `validate <feature>` | Checks contracts and decisions, then policy, data and tests |
| `promote <feature>` | Archives the current output and installs the tested version |
| `publish <version>` | Previews the output, then uploads it to its own repository once the user confirms |
| `impact <ID>` | Lists what cites a requirement or decision, before changing it. Only reads |
| `approve` | Yes/no prompt for the user in their own terminal. Never run it yourself |

Commands find the project from the current folder. Use `--project <dir>` before the command to run from elsewhere.

## Structure

```
<project>/
├── .claude/settings.json     Claude Code only: keeps background sessions in this folder
├── AGENTS.md, CLAUDE.md      identity and how to resume (Claude Code only: CLAUDE.md imports AGENTS.md)
├── context.md                current phase, live decisions, next steps
├── workspace.json            tests, security level, triggers, publish destination
├── workspace.py              the checker
└── stages/
    ├── 00_idea/              shared understanding, approved first
    ├── 10_context/           session_log.md, decisions.md, todo.md, raw_inputs/, plans/
    ├── 20_build/
    │   ├── 21_research/      references/ (source material), outputs/ (findings)
    │   ├── 22_lab/<feature>/ one folder per feature
    │   └── 23_validation/    1_contracts/, 2_tests/
    ├── 30_output/            latest approved working version
    └── 90_archive/           previous approved versions
```

A project with `mwp.json` or `stages/20_stages/` predates 2.8 and has to be migrated first; version 2.7.0 of this skill still reads it.

Every project has all of these stages. What scales is the content: a small project may have one page of research and one feature.

## Creating a project

1. **Name and place.** Get the name, and a one-line description if it's missing. Projects live side by side in one parent folder, such as `workspaces/<project>`. The parent is a plain folder, not a repository: branches and staged changes belong to a whole repository, so projects sharing one would mix. Confirm the target folder. `init` refuses to overwrite existing files.
2. **Run `init`.** Save any brief, notes or messages the user supplies in `stages/10_context/raw_inputs/`, word for word, so contracts can quote them. Ask which models plan and build (see "Who does what"), and write them on the `Models:` line of `AGENTS.md`.
3. **Prepare the folder sessions are opened from.** If the user opens Claude Code in a parent folder, that folder needs the two additions below. Check whether it has them; if not, show them to the user and add them once they agree.
4. **Build the idea with the user.** See below. This is the most important step.
5. **Run `unlock`** once every document is approved. Complete `validation_rules.md` with the user, then request approval of the new stage contracts.

### The folder sessions are opened from (Claude Code only)

Claude Code reads `worktree.bgIsolation` from the folder where the session was opened, so the project's own setting doesn't apply to a session opened above it. Merge both additions into what is already there, and never add them to the user's home folder.

- In `.claude/settings.local.json`: `"worktree": {"bgIsolation": "none"}`. Tell the user that it covers every project under that folder.
- In `CLAUDE.md`, with the real path to the projects:

  ```
  ## workspaces/

  Projects made with the `/workspace` skill are in `workspaces/<project>/`. List the folder to find them.

  Before working on one, change to its folder and read its `AGENTS.md` and `context.md`. They hold its rules, current state and next steps. Only one session at a time works on each project.
  ```

Don't list the projects by name or copy their status there: each project already holds its own, and a second copy goes out of date.

To bring in a folder that already has work in it, follow `references/adopt.md`. The original is copied, never changed.

## Building the idea

Work through `product_requirement.md`, then `system_architecture.md`, then security, then any optional document.

- Ask **one question at a time**, and give every section the same depth. Finish one document before starting the next.
- Restate what you understood and let the user correct it before you write it down.
- Always cover what is **out of scope**.
- Choose the security level with the user, using `references/security.md`.
- Add a dictionary when terms are ambiguous, and coding standards when rules go beyond the linter.
- Put unknowns in Open questions. Never fill a gap with a guess, even a likely one.
- Fill in `workspace.json` and the marked parts of `AGENTS.md`.

### Statement format

Every statement in these documents needs an ID and a source:

```
- [REQ-004] Reports export to CSV
  - source: stages/10_context/raw_inputs/brief.md "exports must be CSV"
- [REQ-005] Reports are generated weekly
  - source: user
```

- A quote must appear exactly in the file, be at least 12 characters long, and come from `raw_inputs/` or `21_research/references/`. Later documents may also quote `product_requirement.md`, and other optional documents may quote `system_architecture.md`.
- `source: user` means the user told you this directly. It is listed separately when you request approval.
- Your own research findings in `outputs/` can't be a source. Cite the reference behind them, or confirm the point with the user.
- Headings, statements and their indented details are the only content allowed. Other prose fails the check because nothing traces it.

## Approvals

Approving in the chat works only in Claude Code, where a hook records the user's reply. Elsewhere there are no hooks: the user runs `python workspace.py approve` in their own terminal, every protection is only a written rule, and no other tool has been tested.

1. Show the user the document, or, if it was approved before, what changed in it. Point out the `source: user` items and deferred questions.
2. Run `request <document>`. For a document approved before, it lists only what is new, changed or removed since then: tell the user how many statements are unchanged, and add `--full` when they want everything. Show the user its "Check the source" lines, pointing out any sentence that says something different from its statement (such as a negation left out of the quote, or an item listed as out of scope), and ask the user to reply **`approve`** (`aprobado` and `approuvé` also work). When several are waiting, that approves everything requested in this session; `approve <document>` and `approve all` also work. If several projects are waiting in the same session, nothing is approved until the user names one: `approve <project folder>`, or `publicar <project folder>` for a publication.
3. A hook records the approval from the user's own message. Check the confirmation before continuing.

Only an explicit reply counts. If the user says "looks good" or "approve, but change X", nothing is recorded: make the change if there is one, request again, and ask for a clear answer. Never write to `approvals.json`, and never describe something as approved or closed before the script confirms it.

A passing `validate` also lists the decisions the user has not accepted yet, and their `approve` accepts them with the version. Show the user every one. If they want one changed, nothing is approved: change it and validate again.

Any edit voids a document's approval. Say so when you propose one.

After updating the script of an older project, run `contracts` once: it records the statements of the documents that are still as approved, so the next `request` can list only the changes.

## Who does what

**The planner defines and reviews; the builder builds.** The user picks the models, and one can do both. Suggest the strongest to plan and review and a cheaper one to build (in Claude Code, for example, Opus and Sonnet). This applies to every chunk of work:

1. **The planner defines it.** Research what it needs, settle the open decisions with the user, and write a brief as a copy of `stages/10_context/plans/_template.md` (projects without it: copy the skill's `templates/plan.md`), saved as `stages/10_context/plans/<feature>.md`. It holds the goal, the IDs it covers, the exact files to read, what not to load, the files to change, the expected behavior, what is out of scope, and the checks that prove it is done.
2. **The builder builds it.** Start a new subagent on the builder's model for each chunk (in Claude Code, its `model` setting), and give it only that brief. Without subagents, the builder is a new conversation that receives only the plan. If something would change the scope or contradicts `00_idea/`, it stops and asks. It declares its other choices under "Decided while building" in the plan.
3. **The planner reviews it.** Read the changes against the brief and run the checks yourself; the builder's report is not proof. Send corrections back to the builder. Compare the real changes with the plan, add the decisions it did not declare, and write the entries in `decisions.md` before `validate`. Only then request the user's approval.

If the brief can't be made complete, the chunk is too big or needs more research: split it or go back to step 1. If the session itself runs on the builder's model and the planner is another, tell the user before planning or reviewing.

## Research, lab, validation, output

Stage contracts name folders and stay stable; the exact files for a chunk go in its plan, so they don't void an approval. Older projects show a "no Check section" warning only when `contracts` runs with a 2.7 or later script; don't rewrite their approved contracts only to remove it.

- **Research:** save source material in `references/` and findings in `outputs/`. If a finding challenges the idea, propose a change to `00_idea/`.
- **Lab:** each feature folder holds only new or changed files, using the same paths they will have in `30_output/`. Keep notes in `_notes/`, which is never promoted. List paths to remove in `.workspace-delete`, one per line.
- **Validation:** `workspace.json` must define at least one real check:
  - `test_commands`: lists of arguments, run in a temporary build of the output plus the feature. `{python}` is the interpreter and `{tests}` is the `2_tests/tests/` folder.
  - `data_contracts`: `{"data": "<path in output>", "schema": "<file in 1_contracts/schemas/>"}`
  - `required_files`: paths that must exist in the output
- **Output:** a passing `validate` marks its report as awaiting approval. The user's `approve` authorizes that exact tested version, and then `promote` installs it.

If validation fails, fix the cause in the lab and validate again. Never weaken a test or rule to make it pass without the user's agreement.

JSON Schema support is limited to `type`, `properties`, `required`, `additionalProperties`, `items`, `enum`, `const`, `pattern`, `minLength`, `maxLength`, `minimum`, `maximum`, `minItems` and `maxItems`, plus `$schema`, `$id`, `title` and `description`. Any other keyword fails.

## Spending less, showing first

- Take screenshots at the smallest size that still lets you judge the result.
- From test runs, keep only the summary and the failures.
- Before building something visual, show the user an image or sketch and wait for their answer.

## Publishing

The workspace and the published product live in **two repositories**. The workspace holds research, drafts, old versions and the user's own words, so its repository is private. Another repository receives only released versions of `30_output/`, with its own history.

- **Names:** the private repository is `<project>-workspace`, which leaves `<project>` free for the public one. The public one exists only if the user wants the product public.
- **Workspace on GitHub:** create its repository as private. If an existing one is public, tell the user before pushing. Never make a workspace repository public to share the product: deleting folders doesn't remove them from the history.
- **Destination:** the user chooses it and creates the empty repository, or asks you to. Add it to `workspace.json` and request approval: `"publish": {"repository": "https://github.com/user/product", "branch": "main"}`. The branch is optional.
- **README and license:** they go through the lab and approval like any other file. Suggest both before the first publication. The README is for people who have never seen the workspace.

1. `publish v1.0` uploads nothing. It shows the destination, the author and every file added, changed or removed. Show all of that to the user.
2. The user replies **`publicar`**, `publish` or `publier`; an `approve` reply never publishes. Without the hooks, their terminal `approve` asks about the publication.
3. Run the same command again. It uploads one commit and a tag. If anything changed since the preview, it shows a new preview instead.

Publish only when the user asks: approving or promoting a version is not a request to publish it. Never push to the public repository by hand. A published version can be copied by others at once, so deleting it later doesn't make it private.

## Keeping the idea current

The idea changes as the project does. When the user sets or changes scope, architecture, terms, standards or security, even in passing, name the document that should hold it and propose the edit. In Claude Code, hooks remind you, but don't wait for them. If a reminder doesn't apply, say why in one sentence.

Before proposing a change to an existing statement, run `impact <ID>` and tell the user what it found.

After `00_idea/` changes, lab work can continue, but validation and promotion wait for the new approval.

## Resuming and ending a session

- **Start:** follow "Resume here" in the project's `AGENTS.md`. State the direction and next step before you work.
- **One step, one conversation:** when a feature or plan step is done, finish the log and next steps, then ask the user to start a fresh conversation. A long conversation is re-read on every call; the folders already hold what the next one needs. Subagents that build get one task each, not a whole step.
- **Planner and builder:** see "Who does what" above.
- **One folder, one session:** never work in a second copy of the project (a git worktree or a clone) without asking the user, because context written there doesn't reach the main folder. In Claude Code, `init` sets `worktree.bgIsolation` to `none` so background sessions stay in it. That also means two sessions at once can overwrite each other, so run one at a time.
- **Open-ended searches:** stop after about 10 minutes, say what wasn't found, and ask the user how to continue.
- **When a decision is made:** if it changes scope, design or behavior, or is costly to undo, add it at the top of `stages/10_context/decisions.md`; leave out names and small details. Follow the format in that file (older projects: in the skill's `templates/context/decisions.md`). Never credit the user with a decision they did not make, and quote their message when it is saved in `raw_inputs/`. If it replaces an earlier one, mark that one "(replaced on YYYY-MM-DD)" instead of deleting it. Put it in `context.md` too only while it affects the current step and no other document holds it.
- **Projects with their decision history in `context.md`:** offer to move it. Once the user agrees, move every line to `decisions.md` word for word, mark the replaced ones, update the project's `AGENTS.md` rule, and check that no line was lost.
- **End:** add an entry at the top of `session_log.md` as `## YYYY-MM-DD: title`, with what was done, what failed, what was decided and what's next. Update the phase and next steps in `context.md`, and remove what is done: it holds only what is current.
- **Cold start test:** to check that a model with no memory can resume from the files alone, follow `references/cold-start.md`. Use it after adopting or migrating a project, or when a session resumed badly.
- **Resume size:** if `status` says it is above 8,000 tokens, tell the user and propose moving detail out of the heaviest files or shortening `context.md`. It is an estimate and blocks nothing; never cut an approved document without asking. A project whose `AGENTS.md` still asks to read every document in `00_idea/` can be moved to `idea` by updating its `workspace.py` copy and that step, once the user agrees.

## What the checks can't do

Tell the user when it matters: the script proves a quote exists, not that it supports the statement. `request` shows the sentence with its headings and list introduction, but meaning can also depend on text further away. Stage contracts are checked for format and approval, not for sources. For decisions it checks that the fields exist, not that a reason is true or who really decided, and a model may fail to declare one. The secret search before publishing knows only common key formats, and the script can't see whether a repository is public. The approval log protects against model mistakes, not deliberate forgery. The hooks match shell commands by text, so they can miss an unusual one.
