# Brief for a page-writer agent (copy it, fill the three TODO lines, send it with the plan)

You write documentation pages for the site in `<workdir>/aiworker_robot/website`. The agent does not see the conversation;
this file is all it knows. Read first: `references/house-style.md` of the skill `make-doc-site`.

TODO 1. Pages you own (write only these files): ...
TODO 2. Diagram name prefix: `xx-` ; builds file: `tools/diagrams/builds/<unit>.txt`
TODO 3. The repositories you read, and the real example that runs through your figures: ...

## Rules
- Read the code first (the Makefiles, the main modules, the tests). Never describe from memory.
- Few words: sentences of about 15 words, paragraphs of 3 lines. A diagram or table in every `##`.
- Page starts with `**Level: Use|Understand|Internals.**` and `**In one sentence:**`.
- A third tab `=== "Config"` only where a real config file exists.
- Internals / Demo / How-to pages: every `##` has `=== "Idea"` and `=== "Real code"` (embedded lines).
  Everything the Idea tab names as `` `name`:LINE `` lies inside an embed of that section.
- Re-read the lines you embed and check the range with `sed -n 'A,Bp' file` before you write it.
- Mark what you did not run: **Not run**. When docs and code disagree, follow the code and say so.
- Replace private paths with `<workdir>`, `<user>`, `<home>`.
- Read-only on the repositories. Allowed: `make -n`, `make help`, `--help`, `grep`, `sed`, `ls`, `git log`,
  short `python3 -I -c` reads. Never start a server, robot, simulator, container, GPU or network job.

## Done check
`cd <workdir>/aiworker_robot/website && REPOS_DIR=.. python3 -B tools/check_refs.py docs` shows no BROKEN line for your pages.
Do not run `make ci` or `make snapshot` (the integrator does).

## Report (at most 10 lines)
Pages (old -> new lines); diagrams added; what moved into Details boxes; facts you re-checked and any you
corrected; doubts.
