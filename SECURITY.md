# Security policy

## Report a vulnerability

Report it privately, not in a public issue: open the repository's **Security** tab and choose
**Report a vulnerability**. Include the file, the command you ran and what happened. The
maintainer answers in that private advisory, and credits you when the fix ships unless you ask
not to be named.

Only the latest release gets fixes.

## What runs on your machine

These parts touch your files or your agent's settings, so they are the ones worth a close look:

| Part | What it does | Where it writes |
|---|---|---|
| `install.sh` | Links the skills and the `fp-auditor` agent into your Claude Code folders and makes the scripts in the clone executable. It replaces only links that point into this clone, and moves a hook left at an older path in `settings.json` | `~/.claude/skills`, `~/.claude/agents` and the same under `$CLAUDE_CONFIG_DIR` when it is set; the scripts in the clone; `settings.json` and a backup next to it, only when it moves an old hook |
| `install.sh --hook` | Adds one `UserPromptSubmit` hook to `settings.json` and keeps the other hooks | `settings.json`, plus a backup next to it |
| `skills/debrief-repeat/scripts/repeat_intent.py` | The optional hook. It reads each prompt to spot a repeat and never blocks the prompt | Recent prompts per folder, shortened, under `~/.claude/state/fp-audit/`; the limits are at the top of the script |
| `install.sh --evidence-gate` | Adds one `Stop` hook to `settings.json` and keeps the other hooks | `settings.json`, plus a backup next to it |
| `skills/verify-done/scripts/done_gate.py` | The optional Stop hook and `mark` command. It reads the transcript Claude Code names and runs `git` read-only in the folder a mark named; it blocks a stop at most once | Nothing |
| The other scripts in `skills/*/scripts/` and `scripts/` | Read files and print reports. `scripts/build.py` rewrites the generated files of this repo | Only a path you pass: `inventory.py --out`, `adoption.py --history` |
| `evals/run_triggers.py` | Runs `claude -p` on the trigger cases | A temp folder that is removed after each run |

No part sends data about you anywhere; the optional hook keeps recent prompts in a state file on your machine, and a repeat notice quotes part of an earlier prompt to your agent, which sends it to its model with the chat. Two scripts use the network, and only when you run
them: `scripts/adoption.py` reads GitHub numbers through your own `gh` login (traffic numbers need push
access to the repo), and
`evals/run_triggers.py` runs your own `claude` CLI, which talks to your model provider.

## Out of scope

What an agent does after it reads a skill is up to the agent and its permission settings. A skill
is text, not a sandbox: keep your runtime's own approval prompts on.
