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

### Preview folder names from skill metadata

If your installer uses the YAML name instead of the source directory,
install the optional dependency in your virtual environment and try:

```sh
python -m pip install "PyYAML>=6,<7"
python sibling_plan.py examples report common --declared-names --json
```

In a scratch copy, change `name: common` to `name: Shared Docs` in
`examples/common/SKILL.md`. Run the check again. The proposed folder is
`shared-docs`, so the link from report to common is flagged as renamed.
Add `--rename common=common` to simulate preserving the original folder.
An explicit mapping supplies the final spelling and bypasses header
parsing for that source. The preview also covers indirect candidates.

This models a subset of [Skills CLI folder naming](https://github.com/vercel-labs/skills/blob/cf40f6eb937e8ec9212250622e95d59b276f6802/src/skills/sanitize.ts).
Start with a YAML mapping between two exact `---` lines. Provide one
top-level string name using ASCII letters, digits, spaces, dots, hyphens
or underscores. Quote YAML booleans and numbers. Names are lowercased,
runs of spaces and hyphens become one hyphen, and leading and trailing
dots and hyphens are removed. Results must contain a letter or digit
and fit in 255 characters. Unsupported names or missing headers cause
exit 2. Use explicit mappings for other naming conventions. Single-file
installations and nested categories are outside this model.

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

JSON includes selected names, candidates, destinations (source to folder),
collisions, references, via
and occupied. Each occupied match records the source, planned destination
name and existing name. Candidates are included. Without --destination,
occupied is empty and existing names are not checked.
Each reference has source, one-based line, target directory, relative
path and issue (null when satisfied). Follow via backwards for one
shortest chain to a selected root, whose parent is null. Cycles terminate.
Candidates are also scanned, so the plan covers indirect references.
Exit 0 means no flagged references, collisions or occupied names, 1 means review, and
2 means invalid input or incomplete scan.

## Verify a copy

After copying, point `--verify-installed` at the folder containing installed skills.
List all intended source skills, including dependencies. Try the bundled examples
with a separate copy of examples in a folder called installed.

```sh
python sibling_plan.py examples report common --verify-installed installed --json
```

Each installed row reports a source folder, destination path and status.
The checker compares every reachable SKILL.md and each distinct existing
literal sibling target byte by byte. A wrong type, spelling or absent file
is missing. Different bytes (including line endings) are changed.
Either finding exits 1. Renames affect the comparison paths but do not
rewrite references. All planning findings still apply, including not-selected
for dependencies left out of the command. Use --destination separately
before installation. By default no unrelated files are inventoried.

Useful for [incomplete plugin caches](https://github.com/openai/codex/issues/42733).
Use trusted directories that are stable during the comparison.


## Include internal resources

```sh
python sibling_plan.py ./skills report common --resources --json
python sibling_plan.py ./skills report common --resources --verify-installed ./installed
```

Use this option to catch [helpers missed during import](https://github.com/openai/codex/issues/60955)
even when no sibling mentions them. It recursively inventories scripts, references
and assets under each reachable skill, including candidates. JSON lists paths
and kinds. Source links, Windows reparse points and special files found
by the inventory cause exit 1 without reading their targets. Review them manually.
The stricter exit 2 still applies to linked paths encountered when resolving
SKILL.md files, literal sibling references or installed comparison paths.

With --verify-installed each inventoried regular file is compared once,
including nested or hidden files. Empty directories, extra installed files
and permission changes are outside the comparison. The inventory can be large.
Only share reports after reviewing the names they contain.


## Limits

This models copying whole sibling folders into a flat destination.
It does not inspect installer behavior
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

Run `python -m unittest -v` in the extracted directory. Tests for
declared names skip without PyYAML. Tested on Windows.
MIT license.
