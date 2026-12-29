# {{NAME}}: context

## Current phase

Building `stages/00_idea/` with the user.

## Decisions

Only the ones that affect the current step and that no other document holds. Every decision, with its date, is in `stages/10_context/decisions.md`.

## Next steps

Only what is pending. What is done goes in the session log.

- Complete and approve every document in `stages/00_idea/`, with the user. Start from what they gave in `stages/10_context/raw_inputs/`.
- Choose the security level with the user, and define at least one check in `workspace.json`.
- Approve everything with `workspace.py request all`, then run `workspace.py unlock`.
