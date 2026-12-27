# Sibling Plan

Before installing one agent skill from a collection, see which relative
references would stop working. Sibling Plan reads local SKILL.md files,
follows references across sibling directories, and shows source lines.
It can also simulate folder renames. It never installs skills, executes
their commands, fetches URLs or edits the collection.

## Install and try it

Use Python 3.9+ with the standard library. Download the source ZIP from
Releases and extract it. From that folder, run the commands below.
For use elsewhere, copy sibling_plan.py to your tools directory.

```sh
python sibling_plan.py examples report
python sibling_plan.py examples report common
python sibling_plan.py examples report common --rename common=shared --json
```

The first command exits 1 and shows

```text
Candidate additions: common
  common via report
report/SKILL.md:6 not-selected ../common/SKILL.md
1 references, 1 flagged
```

The second exits 0. The third exits 1 because the report still expects
the original folder. Update references or preserve the folder name before
copying. Review each candidate's instructions and provenance yourself.

## Check your collection

Pass the folder containing sibling skill directories, followed by one
or more **source directory names**. Use repeatable `--rename old=new`
for expected destination names, including any derived from front matter
by your installer. Without a mapping the original name is assumed.

```sh
python sibling_plan.py ./skills write-docs review-docs --json
```

- **not-selected** means the source file exists in a sibling skill
  excluded from your selection.
- **no-skill** means the sibling has no regular SKILL.md at that spelling.
  Shared assets outside skills may need a separate copy step.
- **missing-file** means the sibling skill exists but the file is absent.
- **renamed** means the referenced directory would change names.
- **collisions** lists source groups whose proposed destination names
  match after case folding, including candidate additions.

### Check an existing installation

```sh
python sibling_plan.py examples report common --destination examples
python sibling_plan.py examples report common --destination examples --rename report=monthly
```

Use an existing directory where skills would be copied. These examples
reuse the sample folder as the destination, so both names are occupied
in the first command and only common in the second. Both exit 1.
The check compares immediate entry names after case folding, including
files, links and category directories without a SKILL.md. It does not
open those entries or determine whether an update would be safe.
Review matches even on case-sensitive systems. Nothing is overwritten.
Missing or unreadable destinations cause exit 2.

JSON includes selected names, candidates, collisions, references, via
and occupied. Each occupied match records the source, planned destination
name and existing name. Candidates are included. Without --destination,
occupied is empty and existing names are not checked.
Each reference has source, one-based line, target directory, relative
path and issue (null when satisfied). Follow via backwards for one
shortest chain to a selected root, whose parent is null. Cycles terminate.
Candidates are also scanned, so the plan covers indirect references.
Exit 0 means no flagged references, collisions or occupied names, 1 means review, and
2 means invalid input or incomplete scan.

## Limits

This models copying whole sibling folders into a flat destination.
It does not inspect installer behavior, YAML names, installed contents
or ignore rules. It scans literal paths like `../common/data/guide.md`
in UTF-8 SKILL.md files up to 2 MiB each, including examples, front matter
and optional links. An occurrence does not prove a required dependency.
It does not follow links inside companion files.

Use ASCII letters, digits, hyphens or underscores in each path component,
with dots allowed inside. Use forward slashes and exact case. Use simple
paths without spaces, escapes, templating or queries. Unsupported syntax
can be missed or partially matched. Bare skill names are not resolved.
Use a trusted, stable source tree. Symbolic links and Windows reparse
points encountered below the supplied root on checked paths stop the scan.
Reports contain local names and errors may include paths.

Run `python -m unittest -v` in the extracted directory. Tested on Windows.
MIT license.
