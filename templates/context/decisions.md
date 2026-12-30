# Decisions

Newest first. Not read at the start of a session: open it to find out when or why something was decided.

Record what changes scope, design or behavior, or is costly to undo. Leave out names and small details. Name the document that holds the detail, if one does.

`by` says who decided, and is exactly one of:

- `user`: the user defined it.
- `<model>, asked`: the model proposed it and the user agreed.
- `<model>, not asked`: the model decided alone.

<!-- Format of an entry:

- [DEC-001] YYYY-MM-DD: batteries are stored in their own file
  - by: Sonnet, not asked
  - source: stages/10_context/raw_inputs/brief.md "exact words of the user"
  - why: the main file was too long
  - rejected: keeping them in the main file
  - affects: REQ-087

IDs are never reused. `source` is optional: an exact quote of at least 12 characters from a file in raw_inputs/. `rejected` is `none considered` if there were no alternatives. `affects` is IDs separated by commas, or `none`.
-->

When a decision replaces an earlier one, add "(replaced on YYYY-MM-DD)" to the end of the first line of the earlier one. Never delete an entry.

Lines without an ID predate this format: leave them, and never invent who decided or why.
