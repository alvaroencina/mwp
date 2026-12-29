# workspace

[Español](README.md) · **English** · [Français](README.fr.md)

> Translated from the [Spanish README](README.md), which prevails if they differ.

A [Claude Code](https://claude.com/claude-code) skill for project workspaces. The folders hold the shared context, so any model, in any session, can pick up where the last one stopped and keep the same direction.

- **Idea first.** You and the model write down what you're building, and you approve it, before research or code starts.
- **Contracts with sources.** Every statement in the idea documents needs a source: an exact quote from your material, or you. A script checks this; no model takes part in the verdict.
- **Approvals from you.** Reply `approve` and a hook records it from your own message, tied to that exact version. Any later edit voids it.
- **Documents that stay current.** Hooks remind the model to propose an update when your request, or a changed file, affects the scope, architecture or security.
- **The work is private; the product is shared.** The workspace goes in a private repository. `publish` takes only approved versions to another repository, with its own history.
- **Security that fits the project.** Six questions decide whether it needs no security document, a short one, or a threat model and policy.
- **Opus plans and reviews, Sonnet builds.** Opus researches and defines each chunk of work in writing, a Sonnet subagent builds it, and Opus checks the result before asking for your approval. The most expensive model is used where it helps most.
- **Keep everything, load little.** Nothing is deleted from the history, but each session reads only what is current and pending. It goes further back when you or the task need it. `status` estimates how many tokens it takes to resume.

It builds on the Interpretable Context Methodology by Jake Van Clief and David McDermott. The classic system of files and folders. Basically, files and folders that guide the model and keep it up to date, along with some improvements I've added based on my own work with the model. See [Credits](#credits).

## Why

Long projects with an AI assistant tend to fail in the same ways: a new session forgets what was decided, the architecture document describes a project that no longer exists, and the model fills a gap with something plausible that nobody asked for. This skill keeps the decisions in files, checks where each one came from, and asks you before any of them change.

It's meant for projects that last more than one session. For a one-off task, it's more structure than you need.

So far I've used it to design agent workflows, and to build little games and apps for personal use.

## How it works

```mermaid
flowchart LR
    idea["00_idea<br/>shared understanding"] -->|you approve| research["21_research"]
    research --> lab["22_lab<br/>one folder per feature"]
    lab --> validation["23_validation<br/>contracts and tests"]
    validation -->|checks fail| lab
    validation -->|checks pass,<br/>you approve| output["30_output<br/>approved version"]
    output -->|previous version| archive["90_archive"]
    output -->|publish,<br/>you confirm| public["public repository<br/>product only"]
```

Every statement in the idea documents has an ID and a source:

```
- [REQ-004] Reports export to CSV
  - source: stages/10_context/raw_inputs/brief.md "exports must be CSV"
- [REQ-005] Reports are generated weekly
  - source: user
```

If the quote isn't in that file, word for word, the check fails. Statements marked `source: user` are listed separately before you approve, so you can confirm you really said them. An inferred requirement has no source, so the model has to find one or ask you.

When asking for your approval, `request` shows the full sentence around each quote, with its heading and list introduction. That way you can see if the original said "never", or was listed as out of scope. For a document approved before, it shows only what is new, changed or removed; `--full` shows everything.

Each stage has a short contract that says what to read, what not to load and how the result is checked. Each chunk of work starts from a plan with the exact files, what is out of scope and the checks that prove it is done.

## Requirements

- Python 3, standard library only. Tested with Python 3.14 on Windows 11, not yet on macOS or Linux.
- On Windows, Git Bash, which comes with [Git for Windows](https://git-scm.com/downloads/win). The hooks need it.
- Git, only for `publish`.
- Claude Code, for the skill and its hooks. In other tools the checks still work from the terminal, but the hooks don't run.

## Install

```
git clone https://github.com/alvaroencina/workspace.git ~/.claude/skills/workspace
```

Open a new Claude Code session, and that's it. The folder is also a plugin, so the hooks turn on by themselves, with no changes to `settings.json`. To check, run `claude plugin details workspace@skills-dir`: it should show four hooks.

If you registered the hooks by hand in an earlier version, remove those four entries from `~/.claude/settings.json`. Otherwise each one runs twice.

The hooks are global so they also work when a session starts in a parent folder. Outside workspace projects they have almost nothing to do, but on Windows each one still adds about 0.3 seconds per call.

### Update

```
git -C ~/.claude/skills/workspace pull
```

Your existing projects keep their own copy of `workspace.py`. To give them the new one, copy it yourself from `scripts/workspace.py`; approvals still hold.

Since version 2.8 the old names are no longer recognized: `mwp.json`, `mwp.py`, `.mwp-delete` and `stages/20_stages/`. Before updating, change them to `workspace.json`, `workspace.py`, `.workspace-delete` and `stages/20_build/`, and correct the paths that mention them. Documents whose name, path or text changes need your approval again. Version 2.7 still reads both sets of names.

## Use

In Claude Code:

```
/workspace my-project A short description
```

1. **Build the idea.** The model asks one question at a time and fills in `stages/00_idea/`.
2. **Approve it.** Reply `approve` (or `aprobado`) when a document is ready. "Looks good" doesn't count. Research, lab, validation and output open once every idea document is approved.
3. **Research, then build.** Each feature gets its own folder in the lab. Each chunk of work starts from a plan written by Opus, and Sonnet builds it.
4. **Validate and install.** The script checks the contracts, policy, data and tests. If they pass, your `approve` authorizes that exact version. Installing it in `30_output/` archives the previous one.
5. **Publish, if you want to.** See the next section.

To resume later, open a session in the project. The model gets a short brief with the phase, open questions and next step.

The idea documents grow, and much of them is sources. So the model resumes with `workspace.py idea`, which prints them without the sources, and opens the full document only to edit or check it. Every decision is kept with its date in `decisions.md`, which is not read at the start.

### Bring in a project that already exists

Ask in your own words: "bring `my-folder` into a workspace". The model takes an inventory, proposes a map of what goes to each stage and waits for your approval. Then it copies the material and compares each copy with its original, which is never changed. What already works becomes the first approved version. Credentials, personal data and data the program generates stay where they are.

### Check that the work can be resumed

Ask it to "run the cold start test". An agent with no memory reads only the project's files and says what the project is, what phase it is in, what comes next and how to check that step is done. If it has to guess, the file responsible gets fixed. Run it after bringing in a project or after a large change, not every session.

### Where to keep your projects

Keep them side by side in one folder, each with its own repository:

| On your computer | On GitHub | Visibility |
|---|---|---|
| `workspaces/my-project/` | `my-project-workspace` | Private |
| Its `stages/30_output/`, through `publish` | `my-project` | Public, only if you want |

The `workspaces/` folder isn't a repository. Projects sharing one would also share its branches and staged changes, and work from one could end up in another's commit.

You can open a session in the project or in a parent folder. The hooks work out which project each path belongs to. If you use a parent folder, the skill suggests two additions to it: a note in `CLAUDE.md` saying where the projects are, and the setting that prevents worktrees.

### Publish without showing the workspace

The workspace holds research, drafts, old versions and your own notes. If you put it on GitHub, use a private repository. To share the product, create another, empty repository and name it in `workspace.json`:

```json
"publish": { "repository": "https://github.com/your-user/your-product", "branch": "main" }
```

That file is a contract, so you approve the destination like any other decision. Then ask to "publish v1.0". First you see what would go out, and nothing is uploaded:

```
Version:     v1.0
Destination: https://github.com/your-user/your-product (main)
Author:      your-user <your-user@users.noreply.github.com>, visible in the commit
3 added, 0 changed, 0 removed
  added    README.md
  added    index.html
  added    src/app.js
Warning: there is no LICENSE at the top of the output
```

Once you reply `publish` (or `publicar`), a single commit tagged `v1.0` is uploaded. If anything changed since the preview, you get a new one instead. Approving a document or a version never publishes it.

If several projects are waiting for a reply in the same session, name the folder: `approve my-project` or `publish my-project`.

The script uploads only what `promote` installed, and refuses if the destination is the workspace's own repository. The product's README and license go through the lab and your approval, like any other file.

### Security levels

You choose the level with the model while building the idea, and approve it like any other decision.

| Level | When | Adds |
|---|---|---|
| `none` | No sensitive data, credentials, untrusted input or other users | The reason, in `workspace.json` |
| `baseline` | Any of those apply | A secure design document |
| `elevated` | Exposed personal data, regulated or financial use, or an LLM that can act | Secure design, threat model and a policy the script checks |

## Project layout

```
<project>/
├── .claude/settings.json     keeps background sessions in this folder
├── AGENTS.md, CLAUDE.md      identity and how to resume
├── context.md                current phase, live decisions, next steps
├── workspace.json            tests, security level, triggers, publish destination
├── workspace.py              the checker
└── stages/
    ├── 00_idea/              shared understanding, approved first
    ├── 10_context/           session log, decisions, plans, to-dos, raw inputs
    ├── 20_build/             research, lab, validation
    ├── 30_output/            latest approved working version
    └── 90_archive/           previous approved versions
```

Each project gets its own copy of `workspace.py`, so the checks don't depend on the skill once the project exists. Only adding optional documents does. Outside Claude Code, run `python workspace.py status` to see where things stand and `python workspace.py approve` to approve from a terminal.

[`SKILL.md`](SKILL.md) has the full specification. The guides are in `references/`: [security levels](references/security.md), [bringing in an existing project](references/adopt.md) and the [cold start test](references/cold-start.md).

## Limits

- The script proves that a quote exists, not that it supports the statement. Your approval covers that. Its meaning can also depend on text further away than what `request` shows.
- The size shown by `status` is an estimate. It warns above 8,000 tokens, but blocks nothing.
- Stage contracts are checked for format and approval, not for sources.
- `publish` has been tested with local Git repositories, not yet with GitHub. Try it first with a private repository.
- Before publishing, the script looks for secrets, but only in common key formats. It also can't tell whether a repository is public or private.
- The approval log protects against model mistakes, not deliberate forgery.
- Work with one session at a time in each project. Claude Code can give each background session its own copy (a worktree), and new context would be left there. New projects turn that off, so two sessions at once could overwrite each other's changes. Claude Code reads that setting from the folder where you open the session, so open background sessions inside the project, or add the setting to the parent folder.
- The hooks match shell commands by text. An unusual one can get past them, and a harmless one that mentions a blocked command can be stopped. They also can't see what a script the model runs does inside.
- The guide for bringing in a project was rehearsed on a small one, up to the approvals. It has not been used from start to finish yet.

## Tests

```
python -m pip install pytest
python -m pytest scripts/test_workspace.py
```

## Credits

The core idea, using folder structure to give agents their context, with numbered stages and Markdown contracts, comes from:

> Jake Van Clief and David McDermott. *Interpretable Context Methodology: Folder Structure as Agentic Architecture*. 2026. [arXiv:2603.16021](https://arxiv.org/abs/2603.16021). Licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).

This skill is an independent adaptation for software projects. The source checks, recorded approvals, hooks, security levels and publishing to a separate repository are additions, and the authors haven't reviewed or endorsed it.

The cold start test and the 8,000-token warning come from [icm-architect](https://github.com/RinDig/icm-architect), Jake Van Clief's skill for applying that methodology.

## License

[MIT](LICENSE). The paper has its own license, listed above.
