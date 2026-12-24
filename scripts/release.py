"""Prepare one stable SDK release or validate a tagged checkout."""

import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import tomllib

PREFIX = {
    "go": "v",
    "python": "python/v",
    "typescript": "typescript/v",
    "blood": "blood/v",
}
FILES = {
    "go": [],
    "blood": [Path("blood/package.blood")],
    "python": [Path("python/pyproject.toml")],
    "typescript": [
        Path("typescript/package.json"),
        Path("typescript/package-lock.json"),
    ],
}
SEMVER = r"(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)"
BLOOD_VERSION = re.compile(rf'^(\s*version: ")({SEMVER})(")$', re.M)


def require(ok, message):
    if not ok:
        raise SystemExit("release: " + message)


def git(*args):
    return subprocess.check_output(["git", *args], text=True).strip()


def version(text):
    require(re.fullmatch(SEMVER, text), f"expected X.Y.Z, got {text!r}")
    return tuple(map(int, text.split(".")))


def manifest(sdk):
    if sdk == "go":
        return None
    source = FILES[sdk][0].read_text()
    if sdk == "blood":
        matches = BLOOD_VERSION.findall(source)
        require(len(matches) == 1, "expected one Blood package version")
        return version(matches[0][1])
    if sdk == "python":
        return version(tomllib.loads(source)["project"]["version"])
    declared = json.loads(source)["version"]
    lock = json.loads(FILES[sdk][1].read_text())
    require(
        declared == lock["version"] == lock["packages"][""]["version"],
        "npm lockfile mismatch",
    )
    return version(declared)


def update(sdk, old, new):
    if sdk == "typescript":
        subprocess.run(
            ["npm", "version", new, "--no-git-tag-version", "--ignore-scripts"],
            cwd=sdk,
            check=True,
        )
        return
    path = FILES[sdk][0]
    source = path.read_text()
    if sdk == "python":
        line = f'version = "{old}"'
        require(source.count(line) == 1, "expected one Python project version")
        source = source.replace(line, f'version = "{new}"')
    else:
        source = BLOOD_VERSION.sub(lambda m: m[1] + new + m[3], source)
    path.write_text(source)


def check_tag(sdk, tag):
    require(tag.startswith(PREFIX[sdk]), f"wrong tag for {sdk}: {tag}")
    number = version(tag.removeprefix(PREFIX[sdk]))
    require(sdk == "go" or manifest(sdk) == number, "manifest does not match tag")
    if sdk == "go":
        require(number[0] < 2, "Go v2 requires a new module path")
    return number


def next_version(latest, current, bump, explicit):
    require(not (bump and explicit), "use BUMP or VERSION, not both")
    require(bump in ("", "patch", "minor", "major"), "invalid BUMP")
    if explicit:
        result = version(explicit)
    elif latest is None and not bump:
        result = current or (0, 1, 0)
    else:
        major, minor, patch = latest or current or (0, 0, 0)
        if bump == "major":
            result = (major + 1, 0, 0)
        elif bump == "minor":
            result = (major, minor + 1, 0)
        else:
            result = (major, minor, patch + 1)
    require(latest is None or result > latest, "version already released or older")
    require(current is None or result >= current, "version below manifest")
    return result


def release(sdk):
    dry = os.getenv("DRY_RUN", "")
    require(dry in ("", "0", "1"), "DRY_RUN must be 0 or 1")
    require(git("branch", "--show-current") == "main", "switch to main")
    require(not git("status", "--porcelain"), "worktree must be clean")
    head = git("rev-parse", "HEAD")
    prefix = PREFIX[sdk]
    refs = git(
        "ls-remote", "--refs", "origin", "refs/heads/main", f"refs/tags/{prefix}*"
    )
    remote = {ref: sha for sha, ref in (line.split() for line in refs.splitlines())}
    require(remote.get("refs/heads/main") == head, "main differs from origin/main")
    tags = [ref.removeprefix("refs/tags/") for ref in remote]
    released = [
        version(tag[len(prefix) :])
        for tag in tags
        if re.fullmatch(prefix + SEMVER, tag)
    ]
    current = manifest(sdk)
    number = next_version(
        max(released, default=None),
        current,
        os.getenv("BUMP", ""),
        os.getenv("VERSION", ""),
    )
    label = ".".join(map(str, number))
    tag = prefix + label
    require(not git("tag", "--list", tag), f"local tag {tag} exists")
    if sdk == "go":
        check_tag(sdk, tag)
    print(f"{sdk}: {tag} from {head}", flush=True)
    if dry == "1":
        return

    paths = FILES[sdk] if current and current != number else []
    originals = {path: path.read_bytes() for path in paths}
    try:
        if paths:
            update(sdk, ".".join(map(str, current)), label)
        check_tag(sdk, tag)
        subprocess.run(["make", f"test-{sdk}"], check=True)
        require(git("rev-parse", "HEAD") == head, "HEAD moved during verification")
        if paths:
            subprocess.run(
                ["git", "commit", "-m", f"🔖 Release {tag}", "--", *paths], check=True
            )
    except BaseException:
        if git("rev-parse", "HEAD") == head:
            for path, contents in originals.items():
                path.write_bytes(contents)
        raise
    require(not git("status", "--porcelain"), "unexpected changes after verification")
    require(
        git("ls-remote", "--refs", "origin", "refs/heads/main").split()[0] == head,
        "origin/main moved during verification",
    )
    subprocess.run(["git", "tag", "-a", tag, "-m", tag], check=True)
    subprocess.run(
        ["git", "push", "--atomic", "origin", "refs/heads/main", f"refs/tags/{tag}"],
        check=True,
    )


def notes(sdk, tag):
    number = check_tag(sdk, tag)
    prefix = PREFIX[sdk]
    tags = git("tag", "--merged", tag, "--list", prefix + "*").splitlines()
    previous = max(
        (
            version(t[len(prefix) :])
            for t in tags
            if re.fullmatch(prefix + SEMVER, t) and version(t[len(prefix) :]) < number
        ),
        default=None,
    )
    start = prefix + ".".join(map(str, previous)) if previous else None
    paths = (
        ["*.go", "go.mod", "go.sum", "GO.md"]
        if sdk == "go"
        else [sdk, f"examples/{sdk}"]
    )
    if sdk == "blood":
        paths.extend(["package.lock", "workspace.blood"])
    history = git(
        "log",
        "--no-merges",
        "--format=- %s (%h)",
        f"{start}..{tag}" if start else tag,
        "--",
        *paths,
        "spec",
    )
    print(f"Changes since {start}." if start else f"First {sdk} release.")
    print("\n" + (history or "No SDK or specification changes."))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sdk", choices=PREFIX)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check-tag")
    mode.add_argument("--notes")
    args = parser.parse_args()
    if args.notes is not None:
        notes(args.sdk, args.notes)
    elif args.check_tag is not None:
        check_tag(args.sdk, args.check_tag)
    else:
        release(args.sdk)


if __name__ == "__main__":
    main()
