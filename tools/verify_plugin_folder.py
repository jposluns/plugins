#!/usr/bin/env python3
"""Release gate: prove that a marketplace entry's pinned folder equals its release zip.

Python 3 standard library and the git command only. Uses no network: the
caller supplies the checkout and the zip.

    python3 -I -B tools/verify_plugin_folder.py --entry NAME --checkout DIR \\
        --zip FILE --zip-sha256 HEX [--marketplace FILE] [--zip-layout auto|top-folder|root]
    python3 -I -B tools/verify_plugin_folder.py --self-test

Owner ruling, 2026-12-16: the marketplace lists only GitHub folders pinned to
full release commits; the zips stay as the other install route, and each
release must pass this folder-equals-zip gate. The gate fails closed: any
condition it cannot establish is a failure.

The caller makes the checkout the way a client gets it:

    git clone https://github.com/jposluns/<project>.git DIR
    git -C DIR checkout --detach <sha>

The gate then checks, in order:

  1. The entry (--entry, from --marketplace, default the repository's own
     .claude-plugin/marketplace.json) passes tools/check_marketplace.py's
     source rules: git-subdir, https://github.com/jposluns/<repo>.git, a
     relative path and a full 40-hex sha.
  2. The checkout is a git work tree whose HEAD is exactly the entry's sha,
     and it is clean: no change, no untracked and no ignored file (git
     status --ignored), so the folder holds what the commit gives and nothing
     else. The folder holds no submodule (a client's clone would leave it
     empty) and no symbolic link (a zip does not carry one the same way).
  3. The working tree of the folder, as checked out (after .gitattributes
     line-ending and filter rules), holds the same files as the commit's
     tree for that folder, with the same executable bit. So the folder is
     compared as a client receives it and as the tree object holds it.
  4. The SHA-256 of the zip file equals --zip-sha256.
  5. The zip is read: no member with an absolute path, "\\", an empty, "." or
     ".." part, no repeated member, no symbolic link, and every file member
     carries a Unix mode (else the executable bit cannot be compared). Its
     layout is "top-folder" when every member is under one folder named like
     the last part of the entry's path (auditthis/ for plugin/auditthis), and
     "root" otherwise; --zip-layout sets it instead.
  6. The file list, the executable bit of each file and the bytes of each
     file are the same in the folder and in the zip. Directory members of the
     zip are not compared (git keeps no directory).

Exit status: 0 when the folder equals the zip, 1 on any difference or
failure, 2 for a usage error.

What it does not check: that the checkout came from the public GitHub
repository (the commit id fixes the content of the tree, but the caller makes
the clone), that the commit is on a release tag, or that the zip is the one
published at the project's download page and in posluns.dev hashes.txt (the
caller supplies the expected sha256 from the project's SHA256SUMS or
hashes.txt row).
"""

import argparse
import contextlib
import hashlib
import importlib.util
import io
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
DEFAULT_MARKETPLACE = HERE.parent / ".claude-plugin" / "marketplace.json"
SHA256_RE = re.compile(r"[0-9a-f]{64}")
GIT_TIMEOUT = 120
LAYOUTS = ("auto", "top-folder", "root")


class GateError(Exception):
    """A condition of the gate does not hold or cannot be established."""


def _load_checker():
    spec = importlib.util.spec_from_file_location("check_marketplace",
                                                  HERE / "check_marketplace.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _git(checkout, *arguments):
    """Run one read-only git command in the checkout and return its stdout bytes."""
    env = dict(os.environ, GIT_TERMINAL_PROMPT="0", GIT_OPTIONAL_LOCKS="0")
    try:
        done = subprocess.run(["git", "-C", str(checkout)] + list(arguments),
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env,
                              timeout=GIT_TIMEOUT, check=False)
    except (OSError, subprocess.SubprocessError) as error:
        raise GateError("could not run git {}: {}".format(arguments[0], error)) from None
    if done.returncode != 0:
        raise GateError("git {} failed: {}".format(
            " ".join(arguments), done.stderr.decode("utf-8", "replace").strip()))
    return done.stdout


def load_entry(marketplace, name):
    """Return the source of the entry NAME, after the checker's source rules (step 1)."""
    try:
        raw = Path(marketplace).read_bytes()
    except OSError as error:
        raise GateError("could not read {}: {}".format(marketplace, error)) from None
    checker = _load_checker()
    document, problem = checker._parse_json(raw)
    if problem:
        raise GateError("{}: {}".format(marketplace, problem))
    plugins = document.get("plugins") if isinstance(document, dict) else None
    found = [entry for entry in plugins or [] if isinstance(entry, dict)
             and entry.get("name") == name]
    if len(found) != 1:
        raise GateError("{} holds {} entries named {!r}; exactly one is required".format(
            marketplace, len(found), name))
    problems = []
    checker._check_source(found[0].get("source"), name, problems, name)
    if problems:
        raise GateError("the entry does not pass the marketplace rules: " + "; ".join(problems))
    return found[0]["source"]


def folder_files(checkout, sha, path):
    """Return {relative path: (executable, sha256)} for the folder (steps 2 and 3)."""
    checkout = Path(checkout)
    head = _git(checkout, "rev-parse", "--verify", "HEAD^{commit}").decode().strip()
    if head != sha:
        raise GateError("the checkout is at {}, not at the entry's sha {}".format(head, sha))
    top = Path(_git(checkout, "rev-parse", "--show-toplevel").decode().strip())
    if top.resolve() != checkout.resolve():
        raise GateError("{} is not the top of a git work tree".format(checkout))
    status = _git(checkout, "status", "--porcelain", "--ignored", "--untracked-files=all", "-z")
    if status:
        names = [item.decode("utf-8", "replace") for item in status.split(b"\0") if item]
        raise GateError("the checkout is not clean (changed, untracked or ignored files): "
                        + ", ".join(names[:10]))
    tree = {}
    listing = _git(checkout, "ls-tree", "-r", "-z", "--full-tree", sha, "--", path + "/")
    for item in listing.split(b"\0"):
        if not item:
            continue
        meta, _, name = item.partition(b"\t")
        mode = meta.split(b" ")[0].decode()
        name = name.decode("utf-8")
        relative = name[len(path) + 1:]
        if mode == "160000":
            raise GateError("{}: a submodule; a client's clone does not fill it".format(name))
        if mode == "120000":
            raise GateError("{}: a symbolic link; the gate refuses links".format(name))
        if mode not in ("100644", "100755"):
            raise GateError("{}: unexpected git mode {}".format(name, mode))
        tree[relative] = mode == "100755"
    if not tree:
        raise GateError("the commit {} holds no file under {}/".format(sha, path))
    folder = checkout / path
    if folder.is_symlink() or not folder.is_dir():
        raise GateError("{} is not a folder in the checkout".format(path))
    files = {}
    for root, dirs, names in os.walk(folder):
        for name in sorted(dirs + names):
            full = Path(root) / name
            if full.is_symlink():
                raise GateError("{}: a symbolic link in the checkout".format(full))
        for name in names:
            full = Path(root) / name
            info = full.lstat()
            if not stat.S_ISREG(info.st_mode):
                raise GateError("{}: not a regular file".format(full))
            relative = full.relative_to(folder).as_posix()
            files[relative] = (bool(info.st_mode & 0o111), hashlib.sha256(
                full.read_bytes()).hexdigest())
    if set(files) != set(tree):
        raise GateError("the checkout folder and the commit's tree differ: only in the "
                        "checkout: {}; only in the tree: {}".format(
                            sorted(set(files) - set(tree)) or "none",
                            sorted(set(tree) - set(files)) or "none"))
    wrong = sorted(name for name in tree if files[name][0] != tree[name])
    if wrong:
        raise GateError("the executable bit in the checkout differs from the commit's tree "
                        "for: {}".format(", ".join(wrong)))
    return files


def zip_files(zip_path, expected_sha256, path, layout="auto"):
    """Return {relative path: (executable, sha256)} for the zip (steps 4 and 5)."""
    if not isinstance(expected_sha256, str) or not SHA256_RE.fullmatch(expected_sha256):
        raise GateError("the expected zip sha256 must be 64 lowercase hex characters")
    try:
        body = Path(zip_path).read_bytes()
    except OSError as error:
        raise GateError("could not read {}: {}".format(zip_path, error)) from None
    digest = hashlib.sha256(body).hexdigest()
    if digest != expected_sha256:
        raise GateError("the zip's sha256 is {}, not the expected {}".format(
            digest, expected_sha256))
    try:
        archive = zipfile.ZipFile(io.BytesIO(body))
        infos = archive.infolist()
    except (zipfile.BadZipFile, OSError, ValueError) as error:
        raise GateError("{} is not a readable zip: {}".format(zip_path, error)) from None
    members, seen = [], set()
    for info in infos:
        name = info.filename
        if name in seen:
            raise GateError("zip member {!r} is repeated".format(name))
        seen.add(name)
        if name.startswith("/") or "\\" in name:
            raise GateError("zip member {!r} is not a plain relative path".format(name))
        parts = name.rstrip("/").split("/") if info.is_dir() else name.split("/")
        if any(part in ("", ".", "..") for part in parts):
            raise GateError("zip member {!r} holds an empty, '.' or '..' part".format(name))
        if info.is_dir():
            continue
        mode = info.external_attr >> 16
        if info.create_system != 3 or not mode:
            raise GateError("zip member {!r} carries no Unix mode, so its executable bit "
                            "cannot be compared".format(name))
        if stat.S_ISLNK(mode) or (stat.S_IFMT(mode) and not stat.S_ISREG(mode)):
            raise GateError("zip member {!r} is not a regular file".format(name))
        members.append((name, info, bool(mode & 0o111)))
    if not members:
        raise GateError("the zip holds no file")
    top = path.split("/")[-1] + "/"
    if layout == "auto":
        layout = ("top-folder" if all(name.startswith(top) for name, _, _ in members)
                  else "root")
    files = {}
    for name, info, executable in members:
        if layout == "top-folder":
            if not name.startswith(top):
                raise GateError("zip member {!r} is not under the top folder {}".format(
                    name, top))
            name = name[len(top):]
        try:
            data = archive.read(info)
        except (zipfile.BadZipFile, OSError, ValueError) as error:
            raise GateError("zip member {!r} cannot be read: {}".format(
                info.filename, error)) from None
        files[name] = (executable, hashlib.sha256(data).hexdigest())
    return files, layout


def compare(folder, archive):
    """Return the differences between two {path: (executable, sha256)} maps (step 6)."""
    differences = []
    for name in sorted(set(folder) - set(archive)):
        differences.append("only in the folder: {}".format(name))
    for name in sorted(set(archive) - set(folder)):
        differences.append("only in the zip: {}".format(name))
    for name in sorted(set(folder) & set(archive)):
        if folder[name][0] != archive[name][0]:
            differences.append("executable bit differs: {} (folder {}, zip {})".format(
                name, folder[name][0], archive[name][0]))
        if folder[name][1] != archive[name][1]:
            differences.append("bytes differ: {}".format(name))
    return differences


def verify(marketplace, name, checkout, zip_path, zip_sha256, layout="auto", out=None):
    out = out or sys.stdout
    print("verify_plugin_folder: entry {}".format(name), file=out)
    try:
        source = load_entry(marketplace, name)
        print("source: {} path {} at {}".format(source["url"], source["path"], source["sha"]),
              file=out)
        folder = folder_files(checkout, source["sha"], source["path"])
        archive, used = zip_files(zip_path, zip_sha256, source["path"], layout)
    except GateError as error:
        print("problem: {}".format(error), file=out)
        print("verify_plugin_folder: FAIL", file=out)
        return 1
    differences = compare(folder, archive)
    for text in differences:
        print("problem: {}".format(text), file=out)
    if differences:
        print("verify_plugin_folder: FAIL, {} difference(s) between the folder and the zip "
              "(zip layout {})".format(len(differences), used), file=out)
        return 1
    print("verify_plugin_folder: OK, the folder equals the zip: {} file(s), zip layout {}, "
          "zip sha256 {}".format(len(folder), used, zip_sha256), file=out)
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Prove that a marketplace entry's pinned folder equals its release zip.",
        allow_abbrev=False)
    parser.add_argument("--marketplace", metavar="FILE", default=str(DEFAULT_MARKETPLACE))
    parser.add_argument("--entry", metavar="NAME")
    parser.add_argument("--checkout", metavar="DIR",
                        help="a clone of the entry's url, checked out at the entry's sha")
    parser.add_argument("--zip", metavar="FILE", help="the published release zip")
    parser.add_argument("--zip-sha256", metavar="HEX", help="the zip's published sha256")
    parser.add_argument("--zip-layout", choices=LAYOUTS, default="auto")
    parser.add_argument("--self-test", action="store_true", help="test the gate itself")
    args = parser.parse_args(argv)
    given = (args.entry, args.checkout, args.zip, args.zip_sha256)
    if args.self_test:
        if any(given):
            parser.error("--self-test takes no other argument")
        return self_test()
    if not all(given):
        parser.error("--entry, --checkout, --zip and --zip-sha256 are required")
    return verify(args.marketplace, args.entry, args.checkout, args.zip, args.zip_sha256,
                  args.zip_layout)


# --------------------------------------------------------------------------
# self-test: a temporary git repository and zips, no network
# --------------------------------------------------------------------------

_FILES = {
    ".claude-plugin/plugin.json": b'{"name": "alpha"}\n',
    "skills/one/SKILL.md": b"# One\n",
    "bin/run.sh": b"#!/bin/sh\necho run\n",
    "notes.txt": b"line one\nline two\n",
    ".gitattributes": b"*.txt text eol=crlf\n",
}
_EXECUTABLE = {"bin/run.sh"}
# What a client's checkout holds for notes.txt under the .gitattributes rule.
_CHECKED_OUT = dict(_FILES, **{"notes.txt": b"line one\r\nline two\r\n"})


def _make_zip(path, files, top="", executable=_EXECUTABLE, unix=True, extra=()):
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
        if top:
            info = zipfile.ZipInfo(top)
            info.external_attr = (0o40755 << 16) | 0x10
            info.create_system = 3
            archive.writestr(info, b"")
        for name, data in sorted(files.items()):
            info = zipfile.ZipInfo(top + name)
            mode = 0o100755 if name in executable else 0o100644
            info.external_attr = (mode << 16) if unix else 0
            info.create_system = 3 if unix else 0
            archive.writestr(info, data)
        for name, data in extra:
            archive.writestr(name, data)
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def self_test():
    results = []

    def record(name, passed, detail=""):
        results.append((name, bool(passed), detail))

    if shutil.which("git") is None:
        print("self-test: git is not installed; the gate cannot be tested")
        return 1
    env = dict(os.environ, GIT_AUTHOR_NAME="test", GIT_AUTHOR_EMAIL="",
               GIT_COMMITTER_NAME="test", GIT_COMMITTER_EMAIL="",
               GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull)

    def git(repo, *arguments):
        return subprocess.run(["git", "-C", str(repo), "-c", "core.autocrlf=false",
                               "-c", "init.defaultBranch=main"] + list(arguments),
                              check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                              env=env, timeout=60).stdout.decode().strip()

    saved = {key: os.environ.get(key) for key in ("GIT_CONFIG_NOSYSTEM", "GIT_CONFIG_GLOBAL")}
    os.environ.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull)
    try:
        with tempfile.TemporaryDirectory() as scratch:
            scratch = Path(scratch)
            origin = scratch / "origin"
            origin.mkdir()
            git(origin, "init", "-q")
            for name, data in _FILES.items():
                target = origin / "plugin" / name
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(data)
                target.chmod(0o755 if name in _EXECUTABLE else 0o644)
            (origin / "README.md").write_bytes(b"outside the folder\n")
            git(origin, "add", "-A")
            git(origin, "commit", "-q", "-m", "release 1.0.0")
            sha = git(origin, "rev-parse", "HEAD")
            (origin / "plugin" / "skills" / "one" / "SKILL.md").write_bytes(b"# Later\n")
            git(origin, "commit", "-q", "-am", "later")
            later = git(origin, "rev-parse", "HEAD")

            # The checkout, made the way a client gets it.
            checkout = scratch / "checkout"
            git(scratch, "clone", "-q", "--no-local", str(origin), str(checkout))
            git(checkout, "checkout", "-q", "--detach", sha)

            market = scratch / "marketplace.json"

            def write_market(entry_sha=sha, path="plugin", url=None):
                market.write_text(json.dumps({
                    "name": "jposluns", "owner": {"name": "Jeff Posluns"}, "plugins": [{
                        "name": "alpha", "source": {
                            "source": "git-subdir",
                            "url": url or "https://github.com/jposluns/alpha.git",
                            "path": path, "sha": entry_sha}}]}), encoding="utf-8")

            write_market()

            def run(zip_path, digest, layout="auto", repo=checkout, entry="alpha"):
                out = io.StringIO()
                got = verify(market, entry, repo, zip_path, digest, layout, out)
                return got, out.getvalue()

            def passes(name, *arguments, fragment=""):
                got, text = run(*arguments)
                record("passes " + name, got == 0 and fragment in text, text)

            def fails(name, fragment, *arguments, **keywords):
                got, text = run(*arguments, **keywords)
                record("fails " + name, got == 1 and fragment in text
                       and "FAIL" in text, text)

            top_zip = scratch / "top.zip"
            top_sha = _make_zip(top_zip, _CHECKED_OUT, top="plugin/")
            root_zip = scratch / "root.zip"
            root_sha = _make_zip(root_zip, _CHECKED_OUT)
            passes("a zip with one top folder", top_zip, top_sha,
                   fragment="zip layout top-folder")
            passes("a zip with files at the root", root_zip, root_sha,
                   fragment="zip layout root")
            passes("a root zip with --zip-layout root", root_zip, root_sha, "root")
            fails("a top-folder zip read as root", "only in the zip: plugin/notes.txt",
                  top_zip, top_sha, "root")
            fails("a wrong zip sha256", "not the expected", top_zip, "0" * 64)
            fails("an expected sha256 that is not 64 hex", "64 lowercase hex", top_zip, "abc")
            fails("a zip that cannot be read", "could not read", scratch / "none.zip", "0" * 64)

            # .gitattributes: the zip must hold the bytes a client's checkout holds.
            tree_zip = scratch / "tree.zip"
            fails("a zip made from the tree object, not the checkout", "bytes differ: notes.txt",
                  tree_zip, _make_zip(tree_zip, _FILES))
            changes = (
                ("a file missing from the zip", "only in the folder: notes.txt",
                 {k: v for k, v in _CHECKED_OUT.items() if k != "notes.txt"}, _EXECUTABLE),
                ("an extra file in the zip", "only in the zip: extra.md",
                 dict(_CHECKED_OUT, **{"extra.md": b"x"}), _EXECUTABLE),
                ("different bytes", "bytes differ: skills/one/SKILL.md",
                 dict(_CHECKED_OUT, **{"skills/one/SKILL.md": b"# Two\n"}), _EXECUTABLE),
                ("a missing executable bit", "executable bit differs: bin/run.sh",
                 _CHECKED_OUT, set()),
                ("an extra executable bit", "executable bit differs: notes.txt",
                 _CHECKED_OUT, _EXECUTABLE | {"notes.txt"}),
            )
            for number, (name, fragment, files, executable) in enumerate(changes):
                path = scratch / "change-{}.zip".format(number)
                fails(name, fragment, path,
                      _make_zip(path, files, top="plugin/", executable=executable))
            path = scratch / "nomode.zip"
            fails("a zip with no Unix modes", "carries no Unix mode", path,
                  _make_zip(path, _CHECKED_OUT, unix=False))
            for number, bad in enumerate(("../evil", "/abs", "a\\b", "a//b")):
                path = scratch / "bad-{}.zip".format(number)
                fails("a zip member {!r}".format(bad), "zip member", path,
                      _make_zip(path, _CHECKED_OUT, extra=((bad, b"x"),)))
            path = scratch / "link.zip"
            with zipfile.ZipFile(path, "w") as archive:
                info = zipfile.ZipInfo("plugin/link")
                info.create_system = 3
                info.external_attr = 0o120777 << 16
                archive.writestr(info, b"target")
            fails("a zip with a symbolic link", "not a regular file", path,
                  hashlib.sha256(path.read_bytes()).hexdigest())

            # The checkout.
            write_market(entry_sha=later)
            fails("a checkout at another commit than the sha", "not at the entry's sha",
                  top_zip, top_sha)
            write_market()
            (checkout / "plugin" / "stray.txt").write_bytes(b"x")
            fails("an untracked file in the folder", "not clean", top_zip, top_sha)
            (checkout / "plugin" / "stray.txt").unlink()
            (checkout / "plugin" / "notes.txt").write_bytes(b"changed\r\n")
            fails("a changed file in the checkout", "not clean", top_zip, top_sha)
            git(checkout, "checkout", "-q", "--", "plugin/notes.txt")
            (checkout / "plugin" / "bin" / "run.sh").chmod(0o644)
            fails("a lost executable bit in the checkout", "not clean", top_zip, top_sha)
            (checkout / "plugin" / "bin" / "run.sh").chmod(0o755)
            passes("the checkout once restored", top_zip, top_sha)
            fails("a folder that is not a git checkout", "git rev-parse",
                  top_zip, top_sha, repo=scratch)
            write_market(path="missing")
            fails("a path that the commit does not hold", "holds no file under missing/",
                  top_zip, top_sha)

            # The entry.
            write_market(entry_sha=sha[:12])
            fails("an entry with a short sha", '"sha" is required', top_zip, top_sha)
            write_market(url="https://example.com/alpha.git")
            fails("an entry on another host", '"url" is required', top_zip, top_sha)
            write_market()
            fails("an entry that is not in the list", "exactly one is required",
                  top_zip, top_sha, entry="beta")

            # The command line.
            out = io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
                try:
                    main(["--entry", "alpha"])
                    got = "no exit"
                except SystemExit as stop:
                    got = stop.code
            record("command line refuses missing arguments", got == 2, out.getvalue())
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                got = main(["--marketplace", str(market), "--entry", "alpha", "--checkout",
                            str(checkout), "--zip", str(top_zip), "--zip-sha256", top_sha])
            record("command line passes an equal folder and zip", got == 0, out.getvalue())
    except subprocess.CalledProcessError as error:
        record("the git fixture could be made", False,
               (error.stderr or b"").decode("utf-8", "replace"))
    finally:
        for key, value in saved.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value

    failed = [item for item in results if not item[1]]
    for name, passed, detail in results:
        print("{}  {}{}".format("ok  " if passed else "FAIL", name,
                                "" if passed else ": " + detail))
    print("self-test: {} passed, {} failed".format(len(results) - len(failed), len(failed)))
    return 1 if failed or not results else 0


if __name__ == "__main__":
    sys.exit(main())
