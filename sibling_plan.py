"""Review relative sibling references before or after copying selected agent skills."""
import argparse
from collections import deque
from functools import lru_cache
import json
from pathlib import Path
import re
import stat
import sys


NAME = r"[A-Za-z0-9_-][A-Za-z0-9_.-]*"
REF = re.compile(r"(?<![\w./\\:-])\.\./(" + NAME + r")/(" + NAME +
                 r"(?:/" + NAME + r")*)(?=$|[\s\]>'\x22\x60,;#)])")
LIMIT = 2 * 1024 * 1024


def validate(name):
    if not re.fullmatch(NAME, name) or name.endswith("."):
        raise ValueError(f"Unsupported folder name {name!r}")
    return name


def available(root, parts, names):
    path = root
    for i, part in enumerate(parts):
        if part not in names(path):
            return False
        path = path / part
        try:
            info = path.lstat()
        except FileNotFoundError:
            return False
        if stat.S_ISLNK(info.st_mode) or (getattr(info, "st_file_attributes", 0)
                                        & stat.FILE_ATTRIBUTE_REPARSE_POINT):
            raise ValueError(f"Linked path requires manual review: {path}")
        if i == len(parts) - 1:
            return stat.S_ISREG(info.st_mode)
        if not stat.S_ISDIR(info.st_mode):
            return False


def declared_folder(lines, source):
    try:
        import yaml
    except ImportError:
        raise ValueError("--declared-names requires PyYAML 6") from None
    error = f"Unsupported front matter in {source}/SKILL.md; use --rename for this source"
    if not lines or lines[0] != "---" or "---" not in lines[1:]:
        raise ValueError(error)
    header = "\n".join(lines[1:lines.index("---", 1)])
    try:
        root = yaml.compose(header, Loader=yaml.SafeLoader)
    except (yaml.YAMLError, RecursionError):
        raise ValueError(error) from None
    if not isinstance(root, yaml.MappingNode):
        raise ValueError(error)
    names = [v for k, v in root.value if k.value == "name"]
    if (len(names) != 1 or not isinstance(names[0], yaml.ScalarNode)
            or names[0].tag != "tag:yaml.org,2002:str"):
        raise ValueError(error)
    raw = names[0].value
    if not re.fullmatch(r"[A-Za-z0-9_. -]+", raw):
        raise ValueError(error)
    folder = re.sub(r"[ -]+", "-", raw.lower()).strip(".-")
    if len(folder) > 255 or not re.search("[a-z0-9]", folder):
        raise ValueError(error)
    return folder


def same_bytes(source, installed):
    with source.open("rb") as left, installed.open("rb") as right:
        while True:
            data = left.read(65536)
            if data != right.read(65536):
                return False
            if not data:
                return True


def inventory(root, destinations, names):
    rows = []
    for source in sorted(destinations):
        folder = root / source
        pending = [folder / entry for entry in ("scripts", "references", "assets")
                   if entry in names(folder)]
        while pending:
            path = pending.pop()
            info = path.lstat()
            if stat.S_ISLNK(info.st_mode) or (getattr(info, "st_file_attributes", 0)
                                            & stat.FILE_ATTRIBUTE_REPARSE_POINT):
                kind = "linked"
            elif stat.S_ISDIR(info.st_mode):
                pending.extend(path.iterdir())
                continue
            elif stat.S_ISREG(info.st_mode):
                kind = "file"
            else:
                kind = "special"
            rows.append(dict(source=source, path=path.relative_to(folder).as_posix(), kind=kind))
    return sorted(rows, key=lambda item: (item["source"], item["path"]))


def verify(root, installed, destinations, edges, names, resources):
    installed = Path(installed).resolve(strict=True)
    if not installed.is_dir():
        raise ValueError("Installed root must be a directory")
    expected = {(name, "SKILL.md") for name in destinations}
    expected.update((edge["target"], edge["path"]) for edge in edges
                    if edge["issue"] not in ("missing-file", "no-skill"))
    expected.update((item["source"], item["path"]) for item in resources
                    if item["kind"] == "file")
    checks = []
    for source, relative in sorted(expected):
        parts = [destinations[source]] + relative.split("/")
        if not available(installed, parts, names):
            status = "missing"
        elif same_bytes(root / source / relative, installed.joinpath(*parts)):
            status = "ok"
        else:
            status = "changed"
        checks.append(dict(source=source, installed="/".join(parts), status=status))
    return checks


def plan(root, selected, renames=(), destination=None, declared_names=False, installed=None,
         resources=False):
    root = Path(root).resolve(strict=True)

    @lru_cache(maxsize=256)
    def names(folder):
        return {p.name for p in folder.iterdir()}

    chosen = sorted(set(map(validate, selected)))
    mapping = {}
    for spec in renames:
        old, _, new = spec.partition("=")
        if validate(old) in mapping:
            raise ValueError(f"Repeated mapping for {old}")
        mapping[old] = validate(new)
    for name in chosen + sorted(mapping):
        if not available(root, [name, "SKILL.md"], names):
            raise ValueError(f"No SKILL.md in {name}")

    queue = deque(chosen)
    parent = dict.fromkeys(chosen)
    edges = []
    while queue:
        name = queue.popleft()
        with (root / name / "SKILL.md").open("rb") as stream:
            raw = stream.read(LIMIT + 1)
        if len(raw) > LIMIT:
            raise ValueError(f"{name}/SKILL.md exceeds 2 MiB")
        lines = raw.decode("utf-8-sig").splitlines()
        if declared_names and name not in mapping:
            mapping[name] = declared_folder(lines, name)
        for number, line in enumerate(lines, 1):
            for match in REF.finditer(line):
                target, path = match.groups()
                if path.endswith("."):
                    path = path[:-1]
                parts = [target] + path.split("/")
                for part in parts:
                    validate(part)
                if not available(root, [target, "SKILL.md"], names):
                    issue = "no-skill"
                else:
                    if target not in parent:
                        parent[target] = name
                        queue.append(target)
                    if not available(root, parts, names):
                        issue = "missing-file"
                    elif target not in chosen:
                        issue = "not-selected"
                    else:
                        issue = None
                edges.append(dict(source=name, line=number, target=target, path=path, issue=issue))

    # A target's declared name may only become known later in the traversal.
    for edge in edges:
        target = edge["target"]
        if edge["issue"] in (None, "not-selected") and mapping.get(target, target) != target:
            edge["issue"] = "renamed"
    destinations = {}
    for name in sorted(parent):
        dest = mapping.get(name, name)
        destinations.setdefault(dest.casefold(), []).append(name)
    occupied = []
    if destination is not None:
        for existing in sorted(names(Path(destination))):
            for source in destinations.get(existing.casefold(), ()):
                occupied.append(dict(source=source, destination=mapping.get(source, source),
                                     existing=existing))
    report = dict(selected=chosen, candidates=sorted(set(parent) - set(chosen)), occupied=occupied,
                destinations={name: mapping.get(name, name) for name in sorted(parent)},
                via=parent, references=edges,
                collisions=[items for items in destinations.values() if len(items) > 1])
    if resources:
        report["resources"] = inventory(root, report["destinations"], names)
    if installed is not None:
        report["installed"] = verify(root, installed, report["destinations"], edges, names,
                                     report.get("resources", []))
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("skills", nargs="+")
    parser.add_argument("--rename", action="append", default=[], metavar="OLD=NEW")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--declared-names", action="store_true",
                        help="Model folder names from YAML front matter (requires PyYAML)")
    parser.add_argument("--resources", action="store_true",
                        help="Include scripts, references and assets of reachable skills")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--verify-installed", type=Path, metavar="DIR",
                      help="Compare installed skill documents and sibling targets with source")
    mode.add_argument("--destination", type=Path, help="Check names in an existing folder")
    args = parser.parse_args()
    try:
        report = plan(args.root, args.skills, args.rename, args.destination, args.declared_names,
                      args.verify_installed, args.resources)
    except (ValueError, OSError, RuntimeError) as exc:
        print("Cannot plan:", ascii(str(exc)), file=sys.stderr)
        return 2
    problems = [e for e in report["references"] if e["issue"]]
    drift = [item for item in report.get("installed", []) if item["status"] != "ok"]
    hazards = [item for item in report.get("resources", []) if item["kind"] != "file"]
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        print("Candidate additions:", ", ".join(report["candidates"]) or "(none)")
        if args.declared_names:
            for source, target in report["destinations"].items():
                if source != target:
                    print("Planned name:", source, "->", target)
        for candidate in report["candidates"]:
            print(" ", candidate, "via", report["via"][candidate])
        for group in report["collisions"]:
            print("Destination collision:", ", ".join(group))
        for entry in report["occupied"]:
            print("Occupied: {source} -> {destination} matches {existing!a}".format(**entry))
        for edge in problems:
            print("{source}/SKILL.md:{line} {issue} ../{target}/{path}".format(**edge))
        print(len(report["references"]), "references,", len(problems), "flagged")
        if args.destination is not None:
            print(len(report["occupied"]), "existing name matches")
        if args.resources:
            for item in hazards:
                print(item["kind"], ascii(item["source"] + "/" + item["path"]))
            print(len(report["resources"]), "resource entries,", len(hazards), "flagged")
        if args.verify_installed is not None:
            for item in drift:
                print(item["status"], ascii(item["installed"]) if args.resources else
                      item["installed"], "(from " + item["source"] + ")")
            print(len(report["installed"]), "installed paths checked,", len(drift), "flagged")
    return int(bool(hazards or drift or problems or report["collisions"] or report["occupied"]))


if __name__ == "__main__":
    sys.exit(main())
