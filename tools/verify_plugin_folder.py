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

  1. The SHA-256 of the zip file equals --zip-sha256, before anything else is
     read or run.
  2. The marketplace list (--marketplace, default the repository's own
     .claude-plugin/marketplace.json) passes every rule of
     tools/check_marketplace.py, and holds exactly one entry --entry.
  3. The zip is read. Every byte belongs to one member, in order from offset
     0, then the central directory and an end record with no comment (no
     prepended, concatenated or trailing data). Every member, folder members
     included: no absolute path, "\\", empty, "." or ".." part, ":" or
     control character; not repeated; not encrypted; a Unix mode. A folder
     member is an empty folder; a file member is a regular file readable by
     its owner, with no setuid, setgid, sticky or world-write bit. No two
     names are equal after NFC normalization and case folding, and no file is
     also a folder. Its layout is "top-folder" when every member is the
     folder named like the last part of the entry's path (auditthis/ for
     plugin/auditthis) or under it, and "root" otherwise; --zip-layout sets
     it instead.
  4. The checkout is a git work tree whose HEAD is exactly the entry's sha,
     and it is clean: no change, no untracked and no ignored file (git
     status --ignored). The commit's folder holds no submodule, no symbolic
     link and no names that collide as in step 3.
  5. A client's checkout is made here from the caller's checkout: a fresh
     clone at the sha, with no system or global git config, no caller GIT_*
     variable, and core.autocrlf=false, core.eol=lf, core.fileMode=true. Its
     folder must hold no file with a "filter" or "working-tree-encoding"
     attribute (the bytes would depend on what the client has installed),
     and its files and executable bits must equal the commit's tree (a file
     system that does not keep the executable bit fails here).
  6. The file list, the executable bit of each file and the bytes of each
     file are the same in that client folder and in the zip.

What a client still decides: a "text" file with no fixed "eol" attribute
gets LF here (core.eol=lf); a client whose git is set to core.autocrlf=true
(the Git for Windows default) gets CRLF. Set eol in .gitattributes for any
file whose line endings matter.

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
import struct
import subprocess
import sys
import tempfile
import unicodedata
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
DEFAULT_MARKETPLACE = HERE.parent / ".claude-plugin" / "marketplace.json"
SHA256_RE = re.compile(r"[0-9a-f]{64}")
GIT_TIMEOUT = 120
LAYOUTS = ("auto", "top-folder", "root")
MAX_ZIP_BYTES = 512 * 1024 * 1024


class GateError(Exception):
    """A condition of the gate does not hold or cannot be established."""


def _load_checker():
    spec = importlib.util.spec_from_file_location("check_marketplace",
                                                  HERE / "check_marketplace.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _clean_env():
    """The environment for every git call: no caller GIT_* variable, no system or global config."""
    env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
    env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull, GIT_TERMINAL_PROMPT="0",
               GIT_OPTIONAL_LOCKS="0", GIT_ALLOW_PROTOCOL="file")
    return env


# Settings a default client has, given on every call so that neither the
# caller's config nor the checkout's own .git/config changes what is compared.
CLEAN_CONFIG = ("-c", "core.autocrlf=false", "-c", "core.eol=lf", "-c", "core.fileMode=true",
                "-c", "core.symlinks=true", "-c", "core.attributesFile=" + os.devnull,
                "-c", "core.hooksPath=" + os.devnull)


def _git(checkout, *arguments, stdin=None):
    """Run one git command in the checkout, with a clean config, and return its stdout bytes."""
    try:
        done = subprocess.run(["git", "-C", str(checkout)] + list(CLEAN_CONFIG) + list(arguments),
                              input=stdin, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                              env=_clean_env(), timeout=GIT_TIMEOUT, check=False)
    except (OSError, subprocess.SubprocessError) as error:
        raise GateError("could not run git {}: {}".format(arguments[0], error)) from None
    if done.returncode != 0:
        raise GateError("git {} failed: {}".format(
            " ".join(arguments), done.stderr.decode("utf-8", "replace").strip()))
    return done.stdout


def _text(data, what):
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        raise GateError("{} is not UTF-8: {!r}".format(what, data[:80])) from None


def _check_names(files, where, folders=()):
    """Refuse names that collide on a case-insensitive or normalizing file system.

    FILES is an iterable of relative file paths and FOLDERS of folder paths
    named on their own (zip folder members). A file must not also be a
    folder, no two paths may be equal after NFC normalization and case
    folding, and no part may hold ":" or a control character.
    """
    files = list(files)
    dirs = set(folders)
    for name in folders:
        if ":" in name or any(ord(char) < 0x20 or ord(char) == 0x7F for char in name):
            raise GateError("{}: {!r} holds ':' or a control character".format(where, name))
    for name in files:
        parts = name.split("/")
        for part in parts:
            if ":" in part or any(ord(char) < 0x20 or ord(char) == 0x7F for char in part):
                raise GateError("{}: {!r} holds ':' or a control character".format(where, name))
        for index in range(1, len(parts)):
            dirs.add("/".join(parts[:index]))
    clash = sorted(set(files) & dirs)
    if clash:
        raise GateError("{}: {!r} is both a file and a folder".format(where, clash[0]))
    keys = {}
    for name in sorted(set(files) | dirs):
        key = unicodedata.normalize("NFC", name).casefold()
        if key in keys:
            raise GateError("{}: {!r} and {!r} are the same name on a case-insensitive or "
                            "normalizing file system".format(where, keys[key], name))
        keys[key] = name


def load_entry(marketplace, name):
    """Return the source of the entry NAME, after every marketplace rule (step 2)."""
    try:
        raw = Path(marketplace).read_bytes()
    except OSError as error:
        raise GateError("could not read {}: {}".format(marketplace, error)) from None
    checker = _load_checker()
    document, problem = checker._parse_json(raw)
    if problem:
        raise GateError("{}: {}".format(marketplace, problem))
    plugins = document.get("plugins") if isinstance(document, dict) else None
    found = [entry for entry in plugins if isinstance(entry, dict)
             and entry.get("name") == name] if isinstance(plugins, list) else []
    if len(found) != 1:
        raise GateError("{} holds {} entries named {!r}; exactly one is required".format(
            marketplace, len(found), name))
    problems, _, _ = checker.check_marketplace(raw)
    if problems:
        raise GateError("the list does not pass the marketplace rules: " + "; ".join(problems))
    return found[0]["source"]


def _tree(checkout, sha, path):
    """Return {relative path: executable} from the commit's tree for the folder."""
    tree = {}
    listing = _git(checkout, "ls-tree", "-r", "-z", "--full-tree", sha, "--", path + "/")
    for item in listing.split(b"\0"):
        if not item:
            continue
        meta, _, raw_name = item.partition(b"\t")
        mode = _text(meta.split(b" ")[0], "a git mode")
        name = _text(raw_name, "a file name in the commit")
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
    _check_names(tree, "the commit's folder")
    return tree


def _refuse_filters(client, path, tree):
    """Refuse attributes whose output depends on what the client has installed."""
    names = "".join(path + "/" + name + "\0" for name in sorted(tree)).encode("utf-8")
    out = _git(client, "check-attr", "-z", "--stdin", "filter", "working-tree-encoding",
               stdin=names)
    fields = out.split(b"\0")
    for index in range(0, len(fields) - 2, 3):
        name, attribute, value = (_text(field, "git check-attr output")
                                  for field in fields[index:index + 3])
        if value not in ("unspecified", "unset"):
            raise GateError("{}: the attribute {}={} makes the bytes depend on the client's "
                            "installed filters or encodings; the gate refuses it".format(
                                name, attribute, value))


def _walk(folder, tree):
    files = {}
    if folder.is_symlink() or not folder.is_dir():
        raise GateError("{} is not a folder in the checkout".format(folder))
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
                        "for: {} (a file system that does not keep the executable bit, or "
                        "core.fileMode=false, cannot show what a client gets; run the gate "
                        "on one that keeps it)".format(", ".join(wrong)))
    return files


def folder_files(checkout, sha, path):
    """Return {relative path: (executable, sha256)} for the folder (steps 4 and 5)."""
    checkout = Path(checkout)
    head = _text(_git(checkout, "rev-parse", "--verify", "HEAD^{commit}"), "HEAD").strip()
    if head != sha:
        raise GateError("the checkout is at {}, not at the entry's sha {}".format(head, sha))
    top = Path(_text(_git(checkout, "rev-parse", "--show-toplevel"), "the top").strip())
    if top.resolve() != checkout.resolve():
        raise GateError("{} is not the top of a git work tree".format(checkout))
    status = _git(checkout, "status", "--porcelain", "--ignored", "--untracked-files=all", "-z")
    if status:
        names = [item.decode("utf-8", "replace") for item in status.split(b"\0") if item]
        raise GateError("the checkout is not clean (changed, untracked or ignored files): "
                        + ", ".join(names[:10]))
    tree = _tree(checkout, sha, path)
    # The caller's own work tree, compared with the tree object.
    _walk(checkout / path, tree)
    # A client's checkout, made here with a clean config, so that neither the
    # caller's settings, its .git/config, its index flags (assume-unchanged)
    # nor its installed filters decide the bytes that are compared.
    with tempfile.TemporaryDirectory() as scratch:
        client = Path(scratch) / "client"
        _git(Path(scratch), "clone", "--quiet", "--no-local", "--no-checkout",
             str(checkout.resolve()), str(client))
        _git(client, "checkout", "--quiet", "--detach", sha)
        _refuse_filters(client, path, tree)
        return _walk(client / path, tree)


def read_zip(zip_path, expected_sha256):
    """Return the bytes of the zip after its sha256 is checked (step 1)."""
    if not isinstance(expected_sha256, str) or not SHA256_RE.fullmatch(expected_sha256):
        raise GateError("the expected zip sha256 must be 64 lowercase hex characters")
    try:
        with open(zip_path, "rb") as handle:
            body = handle.read(MAX_ZIP_BYTES + 1)
    except OSError as error:
        raise GateError("could not read {}: {}".format(zip_path, error)) from None
    if len(body) > MAX_ZIP_BYTES:
        raise GateError("the zip is larger than {} bytes".format(MAX_ZIP_BYTES))
    digest = hashlib.sha256(body).hexdigest()
    if digest != expected_sha256:
        raise GateError("the zip's sha256 is {}, not the expected {}".format(
            digest, expected_sha256))
    return body


def _check_zip_bytes(body, infos):
    """Refuse prepended, interleaved, concatenated or trailing data and a zip comment.

    Every byte must belong to one local record, in order from offset 0, then
    the central directory, then one end record with no comment. A streaming
    extractor then sees the same members as the central directory lists.
    """
    if not body.startswith(b"PK\x03\x04"):
        raise GateError("the zip does not start with a local file header (prepended data)")
    if len(body) < 22 or body[-22:-18] != b"PK\x05\x06":
        raise GateError("the zip does not end with an end record and no comment (trailing "
                        "data, a comment or zip64)")
    disk, cd_disk, count_here, count, cd_size, cd_offset = struct.unpack(
        "<HHHHII", body[-18:-2])
    if disk or cd_disk or count_here != count or count != len(infos):
        raise GateError("the zip's end record is not a single-part archive of its members")
    if cd_offset + cd_size != len(body) - 22:
        raise GateError("the zip holds data between its central directory and its end record")
    expected = 0
    for info in sorted(infos, key=lambda item: item.header_offset):
        if info.header_offset != expected:
            raise GateError("the zip holds data before or between its members (at {}, member "
                            "{!r} at {})".format(expected, info.filename, info.header_offset))
        local = body[expected:expected + 30]
        if len(local) < 30 or local[:4] != b"PK\x03\x04":
            raise GateError("zip member {!r} has no local header".format(info.filename))
        name_length, extra_length = struct.unpack("<HH", local[26:30])
        end = expected + 30 + name_length + extra_length + info.compress_size
        if info.flag_bits & 0x08:
            end += 16 if body[end:end + 4] == b"PK\x07\x08" else 12
        expected = end
    if expected != cd_offset:
        raise GateError("the zip holds data between its last member and its central "
                        "directory")


def zip_files(zip_path, expected_sha256, path, layout="auto", body=None):
    """Return ({relative path: (executable, sha256)}, layout) for the zip (steps 1 and 3)."""
    if body is None:
        body = read_zip(zip_path, expected_sha256)
    try:
        archive = zipfile.ZipFile(io.BytesIO(body))
        infos = archive.infolist()
    except (zipfile.BadZipFile, OSError, ValueError, NotImplementedError) as error:
        raise GateError("{} is not a readable zip: {}".format(zip_path, error)) from None
    _check_zip_bytes(body, infos)
    entries, seen = [], set()
    for info in infos:
        name = info.filename
        if name in seen:
            raise GateError("zip member {!r} is repeated".format(name))
        seen.add(name)
        if name.startswith("/") or "\\" in name:
            raise GateError("zip member {!r} is not a plain relative path".format(name))
        is_dir = name.endswith("/")
        parts = (name[:-1] if is_dir else name).split("/")
        if any(part in ("", ".", "..") for part in parts):
            raise GateError("zip member {!r} holds an empty, '.' or '..' part".format(name))
        if info.flag_bits & 0x1:
            raise GateError("zip member {!r} is encrypted".format(name))
        mode = info.external_attr >> 16
        if info.create_system != 3 or not mode:
            raise GateError("zip member {!r} carries no Unix mode, so its executable bit "
                            "cannot be compared".format(name))
        if is_dir:
            if not stat.S_ISDIR(mode) or info.file_size or info.compress_size > 2:
                raise GateError("zip member {!r} is named as a folder but is not an empty "
                                "folder".format(name))
            entries.append((name[:-1], info, None))
            continue
        if not stat.S_ISREG(mode):
            raise GateError("zip member {!r} is not a regular file".format(name))
        if not mode & 0o400 or mode & 0o7002:
            raise GateError("zip member {!r} has the mode {:o}: a file must be readable by its "
                            "owner, with no setuid, setgid, sticky or world-write bit".format(
                                name, mode))
        if mode & 0o011 and not mode & 0o100:
            raise GateError("zip member {!r} has the mode {:o}: executable for others but not "
                            "for its owner".format(name, mode))
        entries.append((name, info, bool(mode & 0o100)))
    if not any(executable is not None for _, _, executable in entries):
        raise GateError("the zip holds no file")
    top = path.split("/")[-1]
    if layout == "auto":
        layout = ("top-folder" if all(name == top or name.startswith(top + "/")
                                      for name, _, _ in entries) else "root")
    files, stripped_dirs = {}, []
    for name, info, executable in entries:
        if layout == "top-folder":
            if name == top and executable is None:
                continue
            if not name.startswith(top + "/"):
                raise GateError("zip member {!r} is not under the top folder {}/".format(
                    info.filename, top))
            name = name[len(top) + 1:]
        if executable is None:
            stripped_dirs.append(name)
            continue
        if name in files:
            raise GateError("zip member {!r} is repeated".format(info.filename))
        try:
            data = archive.read(info)
        except Exception as error:  # any read failure is a failure of the gate
            raise GateError("zip member {!r} cannot be read: {}: {}".format(
                info.filename, type(error).__name__, error)) from None
        files[name] = (executable, hashlib.sha256(data).hexdigest())
    _check_names(files, "the zip", stripped_dirs)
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
        body = read_zip(zip_path, zip_sha256)
        source = load_entry(marketplace, name)
        print("source: {} path {} at {}".format(source["url"], source["path"], source["sha"]),
              file=out)
        archive, used = zip_files(zip_path, zip_sha256, source["path"], layout, body=body)
        folder = folder_files(checkout, source["sha"], source["path"])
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


def _zip_with(path, members, base=None):
    """Write a zip of BASE's checked-out files under plugin/ plus MEMBERS.

    MEMBERS holds (name, data, mode) with a Unix mode (or None for no mode).
    """
    files = dict(base or {})
    with zipfile.ZipFile(path, "w") as archive:
        for name, data in sorted(files.items()):
            info = zipfile.ZipInfo("plugin/" + name)
            info.create_system = 3
            info.external_attr = (0o100755 if name in _EXECUTABLE else 0o100644) << 16
            archive.writestr(info, data)
        for name, data, mode in members:
            info = zipfile.ZipInfo(name)
            info.create_system = 3
            info.external_attr = (mode or 0) << 16
            archive.writestr(info, data)
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _digest_of(path, body):
    Path(path).write_bytes(body)
    return hashlib.sha256(body).hexdigest()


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

            # Zip folder members get every check (review: directory entries skipped checks).
            for number, (name, fragment, members, layout) in enumerate((
                    ("a symbolic link named as a folder", "not an empty folder",
                     [("plugin/evil/", b"/etc/passwd", 0o120777)], "auto"),
                    ("a folder member with a file mode", "not an empty folder",
                     [("plugin/d/", b"", 0o100644)], "auto"),
                    ("a folder member with no Unix mode", "zip member 'plugin/d/'",
                     [("plugin/d/", b"", None)], "auto"),
                    ("a folder member on a file name", "both a file and a folder",
                     [("plugin/notes.txt/", b"", 0o40755)], "auto"),
                    ("a folder member outside the top folder", "not under the top folder",
                     [("evil/", b"", 0o40755)], "top-folder"),
                    ("a folder member with extra slashes", "empty, '.' or '..' part",
                     [("plugin///", b"", 0o40755)], "auto"),
                    ("a folder member with ':'", "':' or a control character",
                     [("plugin/C:/", b"", 0o40755)], "auto"),
                    ("two folder members equal but for case", "same name",
                     [("plugin/D/", b"", 0o40755), ("plugin/d/", b"", 0o40755)], "auto"))):
                path = scratch / "dir-{}.zip".format(number)
                fails(name, fragment, path, _zip_with(path, members, _CHECKED_OUT), layout)
            # Zip names that collide on macOS or Windows (review: case-insensitive collisions).
            for number, (name, fragment, members) in enumerate((
                    ("two files equal but for case", "same name",
                     [("plugin/NOTES.txt", b"x", 0o100644)]),
                    ("an NFC and an NFD name", "same name",
                     [("plugin/\u00e9.md", b"x", 0o100644),
                      ("plugin/e\u0301.md", b"x", 0o100644)]),
                    ("a file that is also a folder", "both a file and a folder",
                     [("plugin/notes.txt/inner", b"x", 0o100644)]),
                    ("a member with ':'", "':' or a control character",
                     [("plugin/C:x", b"x", 0o100644)]))):
                path = scratch / "name-{}.zip".format(number)
                fails("a zip with " + name, fragment, path,
                      _zip_with(path, members, _CHECKED_OUT))
            # Zip modes.
            for number, (mode, fragment) in enumerate((
                    (0o100000, "readable by its owner"), (0o104755, "setuid"),
                    (0o100666, "world-write"), (0o100001, "mode 100001"),
                    (0o100411, "not for its owner"),
                    (0o644, "not a regular file"), (0o60644, "not a regular file"))):
                path = scratch / "mode-{}.zip".format(number)
                fails("a zip member with mode {:o}".format(mode), fragment, path,
                      _zip_with(path, [("plugin/extra.md", b"x", mode)], _CHECKED_OUT))
            path = scratch / "encrypted.zip"
            _zip_with(path, [("plugin/extra.md", b"x", 0o100644)], _CHECKED_OUT)
            body = bytearray(path.read_bytes())
            body[body.rfind(b"PK\x01\x02") + 8] |= 0x1  # the central record's flag
            body[body.rfind(b"PK\x03\x04") + 6] |= 0x1  # the local header's flag
            fails("an encrypted zip member", "is encrypted", path, _digest_of(path, bytes(body)))
            # Prepended, concatenated and trailing data (review: concatenated zips).
            clean_body = top_zip.read_bytes()
            evil = scratch / "evil.zip"
            _zip_with(evil, [("../pwn.sh", b"x", 0o100755)])
            for number, (name, fragment, body) in enumerate((
                    ("a zip with prepended data", "prepended data", b"MZjunk" + clean_body),
                    ("a zip after another zip", "the zip holds data",
                     evil.read_bytes() + clean_body),
                    ("a zip with trailing data", "end record", clean_body + b"\0" * 4),
                    ("a zip with a comment", "end record",
                     clean_body[:-2] + b"\x02\x00hi"))):
                path = scratch / "joined-{}.zip".format(number)
                fails(name, fragment, path, _digest_of(path, body))
            # The digest is checked before anything else.
            got, text = run(top_zip, "0" * 64, repo=scratch / "absent", entry="none")
            record("the zip digest is checked first", got == 1 and "not the expected" in text
                   and "exactly one" not in text and "git" not in text, text)
            # Every marketplace rule applies to the entry (review: load_entry).
            good = market.read_text(encoding="utf-8")
            document = json.loads(good)
            document["plugins"][0]["hooks"] = {}
            market.write_text(json.dumps(document), encoding="utf-8")
            fails("an entry with fields of its own", "does not pass the marketplace rules",
                  top_zip, top_sha)
            market.write_text(good, encoding="utf-8")

            # A clean client checkout, whatever the caller's git settings are.
            hostile = scratch / "hostile.gitconfig"
            hostile.write_text("[core]\n\tautocrlf = true\n\tfileMode = false\n", encoding="utf-8")
            os.environ.update(GIT_CONFIG_GLOBAL=str(hostile),
                              GIT_DIR=str(scratch / "nowhere"))
            try:
                passes("a checkout under a caller config with autocrlf and GIT_DIR", top_zip,
                       top_sha)
            finally:
                os.environ.update(GIT_CONFIG_GLOBAL=os.devnull)
                os.environ.pop("GIT_DIR", None)
            git(checkout, "config", "core.fileMode", "false")
            (checkout / "plugin" / "bin" / "run.sh").chmod(0o644)
            fails("a lost executable bit hidden by core.fileMode=false", "not clean",
                  top_zip, top_sha)
            (checkout / "plugin" / "bin" / "run.sh").chmod(0o755)
            git(checkout, "config", "--unset", "core.fileMode")
            notes = checkout / "plugin" / "notes.txt"
            git(checkout, "update-index", "--assume-unchanged", "plugin/notes.txt")
            notes.write_bytes(b"tampered\r\n")
            tampered = scratch / "tampered.zip"
            fails("a zip of bytes hidden by assume-unchanged", "bytes differ: notes.txt",
                  tampered, _make_zip(tampered, dict(_CHECKED_OUT, **{
                      "notes.txt": b"tampered\r\n"}), top="plugin/"))
            git(checkout, "update-index", "--no-assume-unchanged", "plugin/notes.txt")
            git(checkout, "checkout", "-q", "--", "plugin/notes.txt")
            passes("the checkout once restored again", top_zip, top_sha)

            # Filters and colliding names in the commit.
            for number, (name, fragment, files) in enumerate((
                    ("a filter attribute", "filter=lfs",
                     {".gitattributes": b"*.md filter=lfs\n", "a.md": b"x\n"}),
                    ("a working-tree-encoding attribute", "working-tree-encoding",
                     {".gitattributes": b"*.md working-tree-encoding=UTF-16\n",
                      "a.md": b"\xff\xfex\x00\n\x00"}),
                    ("two files equal but for case", "same name",
                     {"A.md": b"x\n", "a.md": b"y\n"}))):
                other = scratch / "other-{}".format(number)
                other.mkdir()
                git(other, "init", "-q")
                for file_name, data in files.items():
                    (other / "plugin").mkdir(exist_ok=True)
                    (other / "plugin" / file_name).write_bytes(data)
                git(other, "add", "-A")
                git(other, "commit", "-q", "-m", "release")
                write_market(entry_sha=git(other, "rev-parse", "HEAD"))
                path = scratch / "other-{}.zip".format(number)
                fails("a commit with " + name, fragment, path,
                      _make_zip(path, files, top="plugin/", executable=set()), repo=other)
            write_market()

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
