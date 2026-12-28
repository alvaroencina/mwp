# workspace

[Español](README.md) · **English** · [Français](README.fr.md)

> Translated from the [Spanish README](README.md), which prevails if they differ.

A [Claude Code](https://claude.com/claude-code) skill for project workspaces. The folders hold the shared context, so any model, in any session, can pick up where the last one stopped and keep the same direction.

- **Idea first.** You and the model write down what you're building, and you approve it, before research or code starts.
- **Contracts with sources.** Every statement in the idea documents needs a source: an exact quote from your material, or you. A script checks this; no model takes part in the verdict.
- **Approvals from you.** Reply `approve` and a hook records it from your own message, tied to that exact version. Any later edit voids it.
- **Documents that stay current.** Hooks remind the model to propose an update when your request, or a changed file, affects the scope, architecture or security.
- **Security that fits the project.** Six questions decide whether it needs no security document, a short one, or a threat model and policy.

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
```

Every statement in the idea documents has an ID and a source:

```
- [REQ-004] Reports export to CSV
  - source: stages/10_context/raw_inputs/brief.md "exports must be CSV"
- [REQ-005] Reports are generated weekly
  - source: user
```

If the quote isn't in that file, word for word, the check fails. Statements marked `source: user` are listed separately before you approve, so you can confirm you really said them. An inferred requirement has no source, so the model has to find one or ask you.

## Requirements

- Python 3, standard library only. Tested with Python 3.14 on Windows 11.
- Claude Code, for the skill and its hooks. In other tools the checks still work from the terminal, but the hooks don't run.

## Install

### 1. Clone it into your skills folder

```
git clone https://github.com/alvaroencina/workspace.git ~/.claude/skills/workspace
```

### 2. Register the hooks

Without them, approving by reply, the blocks and the reminders don't work.

Merge these entries into `hooks` in `~/.claude/settings.json`. If an event already has entries, add this one to its list instead of replacing them. Change both paths, in all four places:

- `/path/to/python3`: full path to your Python. On Windows, write it as `C:\\Path\\to\\python.exe`. Avoid a bare `python`, which can open the Microsoft Store instead.
- `/path/to/.claude`: full path to your `.claude` folder.

```json
{
  "hooks": {
    "UserPromptSubmit": [
      {
        "hooks": [
          {
            "type": "command",
            "command": "/path/to/python3",
            "args": ["-E", "-S", "/path/to/.claude/skills/workspace/scripts/hook.py"],
            "timeout": 15
          }
        ]
      }
    ],
    "PreToolUse": [
      {
        "matcher": "Edit|Write|NotebookEdit|Bash|PowerShell|CronCreate|ScheduleWakeup",
        "hooks": [
          {
            "type": "command",
            "command": "/path/to/python3",
            "args": ["-E", "-S", "/path/to/.claude/skills/workspace/scripts/hook.py"],
            "timeout": 15
          }
        ]
      }
    ],
    "PostToolUse": [
      {
        "matcher": "Read|Edit|Write|NotebookEdit|Bash|PowerShell",
        "hooks": [
          {
            "type": "command",
            "command": "/path/to/python3",
            "args": ["-E", "-S", "/path/to/.claude/skills/workspace/scripts/hook.py"],
            "timeout": 15
          }
        ]
      }
    ],
    "Stop": [
      {
        "hooks": [
          {
            "type": "command",
            "command": "/path/to/python3",
            "args": ["-E", "-S", "/path/to/.claude/skills/workspace/scripts/hook.py"],
            "timeout": 15
          }
        ]
      }
    ]
  }
}
```

The hooks are global so they also work when a session starts in a parent folder. Outside workspace projects they have almost nothing to do, but each one still adds about 0.15 seconds per call.

## Use

In Claude Code:

```
/workspace my-project A short description
```

1. **Build the idea.** The model asks one question at a time and fills in `stages/00_idea/`.
2. **Approve it.** Reply `approve` (or `aprobado`) when a document is ready. "Looks good" doesn't count. Research, lab, validation and output open once every idea document is approved.
3. **Research, then build.** Each feature gets its own folder in the lab.
4. **Validate and release.** The script checks the contracts, policy, data and tests. If they pass, your `approve` authorizes that exact version. Releasing it archives the previous one.

To resume later, open a session in the project. The model gets a short brief with the phase, open questions and next step.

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
├── AGENTS.md, CLAUDE.md      identity and how to resume
├── context.md                current phase, decisions, next steps
├── workspace.json            tests, security level, triggers
├── workspace.py              the checker
└── stages/
    ├── 00_idea/              shared understanding, approved first
    ├── 10_context/           session log, to-dos, raw inputs
    ├── 20_stages/            research, lab, validation
    ├── 30_output/            latest approved working version
    └── 90_archive/           previous approved versions
```

Each project gets its own copy of `workspace.py`, so the checks don't depend on the skill once the project exists. Only adding optional documents does. Outside Claude Code, run `python workspace.py status` to see where things stand and `python workspace.py approve` to approve from a terminal.

[`SKILL.md`](SKILL.md) has the full specification, and [`references/security.md`](references/security.md) the security levels.

## Limits

- The script proves that a quote exists, not that it supports the statement. Your approval covers that.
- Stage contracts are checked for format and approval, not for sources.
- The approval log protects against model mistakes, not deliberate forgery.
- The hooks match shell commands by text. An unusual one can get past them, and a harmless one that mentions a blocked command can be stopped.

## Update or uninstall

- **Update:** run `git pull` in `~/.claude/skills/workspace`. Existing projects keep the copy of `workspace.py` they were created with.
- **Uninstall:** remove the four hook entries from `settings.json`, then delete `~/.claude/skills/workspace` and `~/.claude/mwp-state`. Your projects aren't affected.

## Tests

```
python -m pip install pytest
python -m pytest scripts/test_workspace.py
```

## Credits

The core idea, using folder structure to give agents their context, with numbered stages and Markdown contracts, comes from:

> Jake Van Clief and David McDermott. *Interpretable Context Methodology: Folder Structure as Agentic Architecture*. 2026. [arXiv:2603.16021](https://arxiv.org/abs/2603.16021). Licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).

This skill is an independent adaptation for software projects. The source checks, recorded approvals, hooks and security levels are additions, and the authors haven't reviewed or endorsed it.

## License

[MIT](LICENSE). The paper has its own license, listed above.
