# {{NAME}}

<!-- Two or three sentences: what this project is, and the role the model takes in it. -->

## Resume here

Do this at the start of every session, whatever model or tool you are:

1. Run `python workspace.py status`. It is read-only, and reports the phase, approvals, open questions and next step.
2. Read `context.md`, then run `python workspace.py idea`. It prints `stages/00_idea/`, the shared understanding with the user, without its sources, and that drives all other work. Open a document itself before editing it, or when where a statement came from matters.
3. Read the `context.md` of the stage you are about to work in.
4. Tell the user the project's direction and next step in your own words. Flag anything that conflicts with `stages/00_idea/` before continuing.

## Commands

<!-- Build, test, lint and run commands. Only the ones that exist. -->

Workspace commands, all through `python workspace.py`: `status`, `idea`, `request <document>` (asks for approval; the user replies `approve`), `validate <feature>` and `promote <feature>`. `--help` lists the rest.

Optional: if the `uso-tokens` skill is available, use it with `--project .` when the user asks about usage. It is informational and never affects a contract, approval or validation.

## Map

| Path | Holds |
|---|---|
| `context.md` | Current phase, decisions that affect the current step, next steps |
| `workspace.json` | Test commands, security level, triggers, publish destination |
| `stages/00_idea/` | What we agreed to build |
| `stages/10_context/` | Session log, decision history, to-dos, plans, raw inputs from the user |
| `stages/20_build/` | Research, then lab, then validation |
| `stages/30_output/` | Latest approved working version |
| `stages/90_archive/` | Previous approved versions |

## Which document owns what

| If the user sets or changes... | Propose an edit to |
|---|---|
| Purpose, users, scope, success criteria, constraints | `stages/00_idea/product_requirement.md` |
| Components, data flow, technology, boundaries | `stages/00_idea/system_architecture.md` |
| Data sensitivity, access, secrets, threats | The security documents in `stages/00_idea/` |
| The meaning of a term | `stages/00_idea/domain_dictionary.md` |
| Code conventions | `stages/00_idea/coding_standards.md` |

## Rules

- Keep everything, load little: a session reads only what is current and pending. Go further back only when the user asks or the task needs it, and search for the part needed instead of reading whole files.
- Never infer a requirement. Quote its source, or ask the user.
- Never treat something as approved unless the user said so explicitly. Only `workspace.py` writes `approvals.json`.
- Never edit `stages/30_output/` or the reports by hand. Use `workspace.py validate` and `workspace.py promote`.
- This folder is private work. If it goes to a Git host, its repository is private. Share the product only with `workspace.py publish`, which sends `stages/30_output/` to a separate repository after the user replies `publicar`. Never push there by hand, and never publish unless the user asks.
- Editing an approved document voids its approval. Say so, and request approval again.
- End each work session with an entry in `stages/10_context/session_log.md`.
- `context.md` holds only what is current. When a next step is done, remove it there; the session log keeps the history. Every decision gets a dated line in `stages/10_context/decisions.md`, and stays in `context.md` only while it affects the current step and no other document holds it.
- Work only in this folder. Never make a second copy of the project (a git worktree or a clone) without asking the user: context written there does not reach this folder. Only one session at a time works on this project.
- An open-ended search, such as for sources or images, gets about 10 minutes. Then stop, say what was not found, and ask the user whether to go on, use a stand-in or leave it out.
- Use a new conversation for each feature or plan step. When one is done, write the log and next steps, then ask the user to start a fresh conversation: the folders carry the context, and a long conversation is re-read on every call.
- Opus plans and reviews, Sonnet builds. Opus researches and defines each chunk of work in a brief, a new Sonnet subagent builds only that chunk, and Opus checks the result against the brief before asking for approval. In other tools, use the strongest model to plan and review and a cheaper one to build.
