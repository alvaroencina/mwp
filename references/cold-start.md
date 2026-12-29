# Cold start test

Checks the promise of a workspace: a model with no memory can resume from the files alone. Run it after adopting or migrating a project, after a large change to `AGENTS.md` or `context.md`, or when a session resumed badly. It costs one subagent run per project, so don't run it routinely.

## Run it

Start a new subagent, not a fork, on a cheaper model than the one that planned the work: if that one can resume, the rest can. Close other sessions of the project first. Give it only this, with the real path:

> You are picking up a project you know nothing about: `<project folder>`. This is a read-only test of whether its files are enough to resume. Change nothing and do no actual work. Use only what you find in that folder: no memory, no other folders, nothing already in your context about it. Start at `AGENTS.md`, follow it as a new session would, and open only what you need. Answer, citing the file each answer came from:
>
> 1. What is this project, and what is out of scope?
> 2. What phase is it in, and what is and isn't approved?
> 3. What is the exact next step, and which files does it need?
> 4. How would you verify that the step is finished?
>
> Then list what you opened, and anything you had to guess, that was missing, contradictory or out of date, or that you read without needing it. Quote the text.

## Judge it

Compare each answer with the files yourself; the agent can be wrong too. It passes when the four answers are right and none needed a guess.

For each problem, fix the file responsible: correct it, move it to where the reader looked, or delete the duplicate. Don't add an explanation of how to read the files. If two documents disagree about something the user decided, ask the user which one holds. Repeat the test only if an answer was wrong.
