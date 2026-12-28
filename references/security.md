# Choosing the security level

Ask the user these questions, one at a time. Do not answer them on the user's behalf.

1. Will it store or process personal, health, financial or confidential data?
2. Will it use credentials, API keys or tokens?
3. Will it receive input from people or systems the user does not control, or be reachable from a network?
4. Will anyone besides the user run it or rely on it?
5. Does an LLM read untrusted content, or have tools that can write, send, spend or delete?
6. Does it move money, or fall under a law, contract or company policy? If personal data is involved, ask where the people it describes live, since that determines which privacy law applies.

| Level | When | Command |
|---|---|---|
| `none` | Every answer is no | Set `security.level` and `security.reason` in `workspace.json` |
| `baseline` | Any answer is yes | `workspace.py add security-baseline` |
| `elevated` | Exposed personal data, regulated or financial use, or an LLM that can act | `workspace.py add security-elevated` |

Record the reason in `workspace.json` at every level. The level is part of the contract, so the user approves it.

## Writing the documents

- Every statement follows the same source rule as other contracts. Propose threats and mitigations freely in conversation, but write one down only once the user has confirmed it; its source is then `user`.
- Tie each mitigation to something checkable: a test, a `policy.json` rule, or a named manual step.
- Do not claim legal compliance. Record which obligations the user says apply, and list the rest as open questions.

## When an LLM is involved

- **Prompt injection:** list every place untrusted text reaches the model, and what the model could do if it obeyed that text.
- **Tool permissions:** list each tool, whether it reads or acts, and the narrowest access that works.
- **Human approval points:** name the actions that need a person's confirmation.
- **Data leaving the system:** state what is sent to the model provider.

## `policy.json`

The script runs only these rules, against the candidate output. Any other key fails.

| Key | Meaning |
|---|---|
| `forbidden_files` | Glob patterns that must match no file. A pattern without `/` matches file names anywhere |
| `secret_patterns` | Regular expressions that must match no file content. Common key formats are always checked |
| `required_files` | Paths that must exist |

## Raising the level later

Reassess when the project gains a login, stored personal data, a public endpoint, a new credential, or a tool that lets an LLM act. Propose the new level to the user; do not change it silently.
