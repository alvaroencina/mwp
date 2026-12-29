# Adopting an existing project

For a folder that already has work in it. The original is never changed: its material is **copied** into a new workspace beside the others, and the user decides later what happens to the old folder.

Say so and stop if the project is finished, or if a README inside it already answers what it is and what comes next.

## 1. Inventory, without changing anything

List the files, skipping dependencies, caches and builds. In a repository, `git ls-files` is not enough: also list what is ignored or untracked, because private and runtime data is usually there. Note what each area is and when it last changed. Read the README and the notes; sample the rest. Give every area one role:

| Role | What it is | Goes to |
|---|---|---|
| Source | Briefs, notes, messages and specifications by the user | `stages/10_context/raw_inputs/`, word for word |
| Reference | Material by others that the work relies on | `stages/20_build/21_research/references/` |
| Finding | Analysis, reports and results made from it | `stages/20_build/21_research/outputs/` |
| Product | What runs or gets delivered | `stages/20_build/22_lab/00-baseline/`, same paths as today |
| Test | Checks of the product | Straight into `stages/20_build/23_validation/2_tests/tests/`, without another `tests/` inside |
| Runtime data | Databases, dropped-in files and logs that the product reads or writes as it runs | Stays where it is. Record the path |
| Private | Credentials, `.env` files, personal data | Stays where it is. Name it, never copy it without asking |
| Rules | `AGENTS.md`, `CLAUDE.md`, `.claude/` | Merge what still holds into the new `AGENTS.md`, with the user |
| Leftover | Duplicated, replaced, or generated and not relied on | Stays where it is |

A README or a document written by a model describes the project, but doesn't prove that the user decided it. Confirm its content with them. A README that explains how to run the product travels with the product.

## 2. Find what depends on it

Look for links and relative paths that leave the folder, and absolute paths inside the files. Outside it, check only the parent folder and the scheduled tasks for its name. Then ask the user what else uses it, such as shortcuts, habits or deployments.

Find out where the product keeps its runtime data. If that is beside its own code, a run from `stages/30_output/` would put real data inside the version, and `publish` could upload it. Agree with the user on a place outside the workspace, and how the product is pointed to it. If that needs a code change, make it the first feature after the baseline, and don't run the output with real data before then.

## 3. Propose, then wait

Show the user the map: old path, new path, role and what refers to it, one row per area. Add what stays behind and why, and the open questions. Create nothing until they approve it.

## 4. Create the workspace and copy the sources

Run `init` as "Starting" in `SKILL.md` describes. If the project is a repository, it keeps its history where it is; the workspace gets its own.

Copy only the sources now. Research, lab and validation stay locked until the idea is approved, so references can't be copied or quoted yet.

## 5. Build the idea from what exists

Follow "Building the idea" in `SKILL.md`. Quote the user's own material. What the code or a README says shows how things are, not what the user wants: put it to them as a question, and its source is then `user`. Where the documents and the code disagree, ask which one is right.

Before asking for approval, set the project's existing tests as `test_commands` in `workspace.json`, with `{tests}` in place of the old test folder. If it has none, use `required_files`. `unlock` needs one of the two, and changing it later voids the approval.

## 6. Copy the rest and make it the baseline

1. After `unlock`, copy the remaining rows. On Windows and macOS, `CONTEXT.md` and `context.md` are the same file, so check for such clashes first; a feature can't have a `context.md` at its root.
2. Compare the hash of every copy with its original, and count the files. Do this before any correction.
3. Correct, only in the copies, the paths that the code or the tests need to run, such as tests that find files by their own location. List each correction. Leave broken links in documents for the first feature, and never correct files in `raw_inputs/`.
4. Complete `validation_rules.md` with the user and get the stage contracts approved.
5. Run `validate 00-baseline`, get the user's `approve` of that report, and `promote 00-baseline`. From there on, every change is an ordinary feature.

If the baseline fails its own tests, tell the user. Don't fix it in the same step: the baseline records what exists.

## 7. Finish

Write the first session log entry with the map and the corrections. Run the test in `cold-start.md`. Then ask the user what to do with the original folder. Never delete it yourself, and recommend keeping it until the new workspace has released something. If the live data is still there, the folder can't go.
