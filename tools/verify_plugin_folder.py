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

Run this gate from a clone of main of jposluns/plugins, passing the pull
request's .claude-plugin/marketplace.json with --marketplace. Never run
tools/ from the pull request's branch: a pull request can change the gate
itself.

The gate then checks, in order:

  1. The SHA-256 of the zip file equals --zip-sha256, before anything else is
     read or run.
  2. The marketplace list (--marketplace, default the
     .claude-plugin/marketplace.json of the clone the gate runs from) passes
     every rule of tools/check_marketplace.py, and holds exactly one entry
     --entry.
  3. The zip is read, and only a plain, simple zip is accepted; anything
     else is refused with a named error. Every byte belongs to one member, in
     order from offset 0 with no gap or overlap, then the central directory
     in the same order, then an end record with no comment (no data before
     the first member, between members or after the end record). Each
     member's local header equals its central record: version, flags,
     method, time, sizes, CRC and name bytes. Its "version needed to extract"
     is one a plain member carries (10 or 20 for stored, 20 for deflated; the
     upper byte zero). Its data area is consumed exactly: a stored member's
     compressed size equals its size; a deflated member's data area is one
     raw deflate stream that ends at its last byte, with no unused or
     trailing byte, and inflates to exactly its size; the bytes match the
     CRC; the next local header or the central directory follows directly.
     The members' sizes add up to at most 512 MiB. No member is encrypted, has a
     data descriptor, uses zip64 (a zip under the size limit never needs
     it), has a comment, a method other than stored or deflated, a flag
     other than the UTF-8 and deflate option bits, or an extra field other
     than the Info-ZIP timestamp (0x5455) and Unix UID/GID (0x7875) fields;
     the Unicode Path field (0x7075) and every unknown id are refused. An
     allowed field appears at most once in a header, and its payload has
     exactly the shape its id defines. A member's local and central headers
     carry the same ids in the same order, as Info-ZIP zip writes them: 0x7875
     byte-identical in both; the central 0x5455 exactly the local flags byte,
     then the local modification time when flag bit 0 is set, and nothing
     else. A name that is not ASCII carries the UTF-8 flag. Every
     member, folder members included: no absolute path, "\\", empty, "." or
     ".." part; not repeated; a Unix mode. A folder member is an empty stored
     folder, readable and searchable by its owner, with no setuid, setgid,
     sticky or world-write bit, and an ancestor of a file (a commit holds no
     empty folder). A file member is a regular file readable by its owner,
     with no setuid, setgid, sticky or world-write bit; a mode with no
     file-type bits (such as 644) counts as a regular file, and every other
     type (link, folder, device, FIFO, socket) is refused, as is a file
     member with the MS-DOS folder attribute (0x10). Names are
     portable: no control character or < > : " | ? * \\, no part ending in a
     dot or a space, no reserved Windows device name (CON, PRN, AUX, NUL,
     COM1-9, LPT1-9, with or without an extension); no two names, ancestors
     included, are equal after NFC normalization, case folding and NFC
     again, and no file is also a folder. Its layout is "top-folder" when
     every member is the folder named like the last part of the entry's
     path (auditthis/ for plugin/auditthis) or under it, and "root"
     otherwise; --zip-layout sets it instead.
  4. The checkout is a git work tree whose HEAD is exactly the entry's sha,
     and it is clean: no change, no untracked and no ignored file (git
     status --ignored, run with no hook, file system monitor or filter
     command; submodules are not examined, so no git command runs inside
     one). The commit's folder holds no submodule, no symbolic
     link and no names that are not portable or collide as in step 3. Each
     part of the entry's source.path follows the same portable-name rules.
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
import signal
import stat
import struct
import subprocess
import sys
import tempfile
import unicodedata
import zipfile
import zlib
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
    """The environment for every git call: no caller GIT_* variable, no system or global config,
    no fetch of a missing object and no replace ref."""
    env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
    env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull, GIT_TERMINAL_PROMPT="0",
               GIT_OPTIONAL_LOCKS="0", GIT_ALLOW_PROTOCOL="file", GIT_NO_LAZY_FETCH="1",
               GIT_NO_REPLACE_OBJECTS="1")
    return env


# Settings a default client has, given on every call so that neither the
# caller's config nor the checkout's own .git/config changes what is compared
# or runs a command: no hook (core.hooksPath) and no file system monitor
# (core.fsmonitor, which git status runs). The other config keys that name a
# command do not apply to the commands run here or are disabled where they
# are used: filter drivers in git status (_filter_overrides); diff drivers,
# pagers and editors are not used (no diff, output to a pipe); ssh,
# credential and proxy commands are not used (GIT_ALLOW_PROTOCOL=file); and
# uploadpack.packObjectsHook is read only from the system, global and
# command-line config, none of which sets it here.
CLEAN_CONFIG = ("-c", "core.autocrlf=false", "-c", "core.eol=lf", "-c", "core.fileMode=true",
                "-c", "core.symlinks=true", "-c", "core.attributesFile=" + os.devnull,
                "-c", "core.hooksPath=" + os.devnull, "-c", "core.fsmonitor=false")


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


def _filter_overrides(checkout):
    """Return -c options that empty the clean, smudge and process commands of
    every filter driver the checkout's config defines, so that git status, which
    may run a clean filter on a file whose stat data changed, runs none. A
    driver marked required then makes git status fail, and the gate with it."""
    listing = _git(checkout, "config", "-z", "--list")
    names = set()
    for item in listing.split(b"\0"):
        key = _text(item.split(b"\n", 1)[0], "a config key")
        section, _, rest = key.partition(".")
        if section.lower() != "filter" or "." not in rest:
            continue
        name = rest.rsplit(".", 1)[0]
        if "=" in name:
            raise GateError("the checkout's config names a filter driver {!r} that cannot be "
                            "overridden".format(name))
        names.add(name)
    options = []
    for name in sorted(names):
        for command in ("clean", "smudge", "process"):
            options += ["-c", "filter.{}.{}=".format(name, command)]
    return options


def _text(data, what):
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        raise GateError("{} is not UTF-8: {!r}".format(what, data[:80])) from None


WINDOWS_INVALID = frozenset('<>:"|?*\\')
WINDOWS_RESERVED = frozenset(
    ["CON", "PRN", "AUX", "NUL", "CONIN$", "CONOUT$"]
    + ["{}{}".format(device, digit) for device in ("COM", "LPT")
       for digit in "123456789¹²³"])


def _check_part(part, name, where):
    """Refuse a path part that is not portable to Windows, macOS and Linux."""
    if any(char in WINDOWS_INVALID or ord(char) < 0x20 or ord(char) == 0x7F for char in part):
        raise GateError("{}: {!r} holds a control character or one of the characters "
                        "< > : \" | ? * \\ that Windows refuses".format(where, name))
    if part.endswith((".", " ")):
        raise GateError("{}: {!r} has a part that ends in a dot or a space, which Windows "
                        "drops".format(where, name))
    if part.split(".")[0].rstrip(" ").upper() in WINDOWS_RESERVED:
        raise GateError("{}: {!r} has a part that is a reserved Windows device name".format(
            where, name))


def _check_names(files, where, folders=()):
    """Refuse names that are not portable or that collide on a case-insensitive file system.

    FILES is an iterable of relative file paths and FOLDERS of folder paths
    named on their own (zip folder members). No part may hold a control
    character or a character Windows refuses, end in a dot or a space, or be
    a reserved Windows device name. A file must not also be a folder, and no
    two paths (files, folder members and the ancestors of both) may be equal
    after NFC normalization, case folding and NFC normalization again (case
    folding can undo NFC: "\\u0390" folds to a decomposed form).
    """
    files = list(files)
    dirs = set()
    for name in list(files) + list(folders):
        parts = name.split("/")
        for part in parts:
            _check_part(part, name, where)
        for index in range(1, len(parts)):
            dirs.add("/".join(parts[:index]))
    dirs.update(folders)
    clash = sorted(set(files) & dirs)
    if clash:
        raise GateError("{}: {!r} is both a file and a folder".format(where, clash[0]))
    keys = {}
    for name in sorted(set(files) | dirs):
        key = unicodedata.normalize("NFC", unicodedata.normalize("NFC", name).casefold())
        if key in keys:
            raise GateError("{}: {!r} and {!r} are the same name on a case-insensitive or "
                            "normalizing file system".format(where, keys[key], name))
        keys[key] = name


def load_entry(marketplace, name):
    """Return the source of the entry NAME, after every marketplace rule (step 2)."""
    checker = _load_checker()
    raw, problem = checker._read_small(marketplace, "the marketplace list")
    if problem:
        raise GateError(problem)
    document, problem = checker._parse_json(raw)
    if problem:
        raise GateError("{}: {}".format(marketplace, problem))
    plugins = document.get("plugins") if isinstance(document, dict) else None
    found = [entry for entry in plugins if isinstance(entry, dict)
             and entry.get("name") == name] if isinstance(plugins, list) else []
    if len(found) != 1:
        raise GateError("{} holds {} entries named {!r}; exactly one is required".format(
            marketplace, len(found), name))
    problems = checker.check_marketplace(raw)[0]
    if problems:
        raise GateError("the list does not pass the marketplace rules: " + "; ".join(problems))
    return found[0]["source"]


def _tree(checkout, sha, path):
    """Return {relative path: executable} from the commit's tree for the folder."""
    tree = {}
    for part in path.split("/"):
        _check_part(part, path, "the entry's source.path")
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
    status = _git(checkout, *_filter_overrides(checkout), "status", "--porcelain", "--ignored",
                  "--untracked-files=all", "--ignore-submodules=all", "-z")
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


# Extra fields a plain file may carry: the Info-ZIP extended timestamp (0x5455)
# and Unix UID/GID (0x7875) fields that zip tools write for plain files. Python's
# zipfile writes none. Every other id is refused, among them the Info-ZIP
# Unicode Path (0x7075) and Unicode Comment (0x6375) fields, which give a name
# that some extractors use and others ignore, and zip64 (0x0001), which a zip
# under MAX_ZIP_BYTES never needs.
ALLOWED_EXTRA_IDS = frozenset({0x5455, 0x7875})
# Flag bits a plain member may carry: the deflate option bits (1 and 2) and
# the UTF-8 name bit (11). Encryption (0), a data descriptor (3), patched data
# (5), strong encryption (6) and every reserved bit are refused.
ALLOWED_FLAGS = 0x0002 | 0x0004 | 0x0800
# "Version needed to extract" of a plain member, by method: zipfile writes 20
# (zipfile.DEFAULT_VERSION) for all; Info-ZIP zip writes 10 for stored members.
PLAIN_VERSIONS = {zipfile.ZIP_STORED: (10, zipfile.DEFAULT_VERSION),
                  zipfile.ZIP_DEFLATED: (zipfile.DEFAULT_VERSION,)}
# The sizes of all members together, inflated; a plugin is far smaller.
MAX_UNPACKED_BYTES = 512 * 1024 * 1024
LOCAL_HEADER = struct.Struct("<4sHHHHHIIIHH")
CENTRAL_HEADER = struct.Struct("<4sHHHHHHIIIHHHHHII")
END_RECORD = struct.Struct("<4sHHHHIIH")


def _extra_fields(extra, where):
    """Return the (id, payload) pairs of an extra block, refusing a malformed one."""
    fields, offset = [], 0
    while offset < len(extra):
        if offset + 4 > len(extra):
            raise GateError("{}: a malformed extra field".format(where))
        ident, size = struct.unpack("<HH", extra[offset:offset + 4])
        payload = extra[offset + 4:offset + 4 + size]
        offset += 4 + size
        if offset > len(extra):
            raise GateError("{}: a malformed extra field".format(where))
        fields.append((ident, payload))
    return fields


def _check_timestamp(payload, where):
    """An Info-ZIP extended timestamp (0x5455): one flags byte, then 4 bytes per flag set.

    Only the modification, access and creation bits (0 to 2) may be set, and
    the payload holds exactly the times its flags announce, nothing more.
    """
    if (not payload or payload[0] & ~0x07
            or len(payload) != 1 + 4 * bin(payload[0]).count("1")):
        raise GateError("{}: its extra field 0x5455 is not a plain timestamp (one flags byte "
                        "with bits 0 to 2 only, then 4 bytes per bit set)".format(where))


def _check_unix_ids(payload, where):
    """An Info-ZIP Unix UID/GID field (0x7875): version 1, then a size byte and a value
    of 1 to 8 bytes for the user and for the group, and nothing more."""
    offset = 1
    if payload[:1] == b"\x01":
        for _ in range(2):
            size = payload[offset] if offset < len(payload) else 0
            if not 1 <= size <= 8:
                break
            offset += 1 + size
        else:
            if offset == len(payload):
                return
    raise GateError("{}: its extra field 0x7875 is not a plain Unix UID/GID field (version 1, "
                    "then a size of 1 to 8 bytes and a value for the user and for the "
                    "group)".format(where))


def _check_extra(block, where, which):
    """Refuse an extra field other than ALLOWED_EXTRA_IDS, a repeated one, or one
    whose payload is not exactly the shape its id defines, and return the
    (id, payload) pairs. A central 0x5455 field is checked against the local
    one instead (_check_extra_pair)."""
    seen = set()
    fields = _extra_fields(block, "{} ({} header)".format(where, which))
    for ident, payload in fields:
        if ident == 0x0001:
            raise GateError("{} uses zip64 (extra field 0x0001 in its {} header), which a zip "
                            "under {} bytes never needs".format(where, which, MAX_ZIP_BYTES))
        if ident not in ALLOWED_EXTRA_IDS:
            raise GateError("{} carries the extra field {:#06x} in its {} header; only {} are "
                            "accepted".format(where, ident, which, ", ".join(
                                "{:#06x}".format(i) for i in sorted(ALLOWED_EXTRA_IDS))))
        if ident in seen:
            raise GateError("{} carries the extra field {:#06x} twice in its {} "
                            "header".format(where, ident, which))
        seen.add(ident)
        if ident == 0x7875:
            _check_unix_ids(payload, "{} ({} header)".format(where, which))
        elif which == "local":
            _check_timestamp(payload, "{} ({} header)".format(where, which))
    return fields


def _check_extra_pair(local, central, where):
    """Hold a member's central extra fields to its local ones, as Info-ZIP zip
    writes them: the same ids in the same order; 0x7875 byte-identical; the
    central 0x5455 exactly the local flags byte, then the local modification
    time when flag bit 0 is set, and nothing else."""
    if [ident for ident, _ in local] != [ident for ident, _ in central]:
        raise GateError("{}: its local header and central record carry different extra "
                        "fields, or the same ones in another order".format(where))
    for (ident, local_payload), (_, central_payload) in zip(local, central):
        if ident == 0x5455:
            expected = local_payload[:1] + (local_payload[1:5] if local_payload[0] & 1
                                            else b"")
            if central_payload != expected:
                raise GateError("{}: its central 0x5455 field is not the local flags byte "
                                "followed by the local modification time when flag bit 0 "
                                "is set".format(where))
        elif central_payload != local_payload:
            raise GateError("{}: its 0x7875 field is not byte-identical in the local "
                            "header and the central record".format(where))


def _check_version(version, method, where):
    """Refuse a "version needed to extract" that a plain member never carries.

    Python's zipfile writes 20 (2.0) for every plain member; Info-ZIP zip writes
    10 (1.0) for a stored member and 20 for a deflated one. The upper byte must
    be zero. Anything else (for example 45 for zip64 or 63 for LZMA) is refused:
    some extractors skip such a member.
    """
    allowed = PLAIN_VERSIONS.get(method, ())
    if version >> 8 or version not in allowed:
        raise GateError("{} needs the zip version {:#06x} to extract; a plain {} member "
                        "needs {}".format(where, version, "deflated" if method else "stored",
                                          " or ".join(str(value) for value in allowed)))


def _check_data(data, method, crc, file_size, where):
    """Require that the member's data area is consumed exactly, with nothing hidden in it.

    A stored member's compressed size equals its size. A deflated member's
    data area is one raw deflate stream that ends exactly at the last byte of
    the area, with no unused or trailing byte, and inflates to exactly its
    size. Either way the bytes match the CRC.
    """
    if method == zipfile.ZIP_STORED:
        if len(data) != file_size:
            raise GateError("{} is stored, but its compressed size {} is not its size {} "
                            "(bytes hidden in its data area)".format(where, len(data),
                                                                    file_size))
        out = data
    else:
        inflater = zlib.decompressobj(-15)
        try:
            out = inflater.decompress(data, file_size + 1)
        except zlib.error as error:
            raise GateError("{}: its deflate stream is not valid: {}".format(
                where, error)) from None
        if len(out) > file_size:
            raise GateError("{}: its deflate stream inflates to more than its size {} "
                            "(bytes hidden past its size)".format(where, file_size))
        if not inflater.eof:
            raise GateError("{}: its deflate stream does not reach its end within its "
                            "compressed size {}".format(where, len(data)))
        if inflater.unused_data or inflater.unconsumed_tail:
            raise GateError("{}: its data area holds {} trailing bytes after the end of its "
                            "deflate stream".format(where, len(inflater.unused_data)
                                                    + len(inflater.unconsumed_tail)))
        if len(out) != file_size:
            raise GateError("{}: its deflate stream inflates to {} bytes, not its size "
                            "{}".format(where, len(out), file_size))
    if zlib.crc32(out) & 0xFFFFFFFF != crc:
        raise GateError("{}: its bytes do not match its CRC".format(where))


def _check_zip_bytes(body, infos):
    """Accept only a plain, simple zip; refuse everything else with a named error.

    Every byte belongs to one local record, in order from offset 0 with no gap
    or overlap, then the central directory, its records in the same order,
    then one end record with no comment: no prepended, interleaved,
    concatenated or trailing data. Each member's local header equals its
    central record (version, flags, method, time, sizes, CRC and name bytes),
    so a streaming extractor sees the same members as the central directory
    lists, and each member's data area is consumed exactly (_check_data), so
    no extractor can find bytes in it that zipfile does not read. Each
    member's version needed to extract is a plain one (_check_version). No
    member is encrypted, has a data descriptor, uses zip64, has a
    comment, a method other than stored or deflated, or an extra field other
    than ALLOWED_EXTRA_IDS. A name that is not ASCII carries the UTF-8 flag.
    """
    if not body.startswith(b"PK\x03\x04"):
        raise GateError("the zip does not start with a local file header (data before the "
                        "first member)")
    if len(body) < END_RECORD.size:
        raise GateError("the zip has no end record")
    (signature, disk, cd_disk, count_here, count, cd_size, cd_offset,
     comment_length) = END_RECORD.unpack(body[-END_RECORD.size:])
    if signature != b"PK\x05\x06" or comment_length:
        raise GateError("the zip does not end with an end record and no comment (trailing "
                        "data after the end record, or a zip comment)")
    if (disk or cd_disk or count_here != count or count != len(infos)
            or 0xFFFF in (count_here, count) or 0xFFFFFFFF in (cd_size, cd_offset)):
        raise GateError("the zip's end record is not a single-part archive of its members "
                        "(or it is zip64)")
    if cd_offset + cd_size != len(body) - END_RECORD.size:
        raise GateError("the zip holds data between its central directory and its end record "
                        "(or a zip64 end record)")
    # The central directory, read here rather than through zipfile.
    centrals, offset = [], cd_offset
    for _ in range(count):
        record = body[offset:offset + CENTRAL_HEADER.size]
        if len(record) < CENTRAL_HEADER.size or record[:4] != b"PK\x01\x02":
            raise GateError("the zip's central directory is not a list of its members")
        fields = CENTRAL_HEADER.unpack(record)
        name_length, extra_length, comment_length = fields[10:13]
        start = offset + CENTRAL_HEADER.size
        centrals.append((fields, body[start:start + name_length],
                         body[start + name_length:start + name_length + extra_length]))
        if comment_length:
            raise GateError("zip member {!r} has a comment".format(
                body[start:start + name_length]))
        offset = start + name_length + extra_length
    if offset != cd_offset + cd_size:
        raise GateError("the zip's central directory holds data that belongs to no member")
    expected, unpacked = 0, 0
    # zipfile lists the members in central directory order.
    for (fields, raw_name, central_extra), info in zip(centrals, infos):
        (_, _, version, flags, method, mtime, mdate, crc, compress_size, file_size,
         _, _, _, member_disk, _, _, header_offset) = fields
        where = "zip member {!r}".format(raw_name.decode("utf-8", "replace"))
        if header_offset != expected:
            raise GateError("{}: the zip holds data before, between or overlapping its members "
                            "(member at {}, expected {})".format(where, header_offset, expected))
        if member_disk or info.header_offset != header_offset:
            raise GateError("{}: not one of the members zipfile reads".format(where))
        if flags & 0x0001:
            raise GateError("{} is encrypted".format(where))
        if flags & 0x0008:
            raise GateError("{} has a data descriptor".format(where))
        if flags & ~ALLOWED_FLAGS:
            raise GateError("{} has the flags {:#06x}; a plain member has none but the UTF-8 "
                            "and deflate option bits".format(where, flags))
        if method not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED):
            raise GateError("{} uses the compression method {}; only stored and deflated "
                            "are accepted".format(where, method))
        if 0xFFFFFFFF in (compress_size, file_size, header_offset):
            raise GateError("{} uses zip64, which a zip under {} bytes never needs".format(
                where, MAX_ZIP_BYTES))
        central_fields = _check_extra(central_extra, where, "central")
        try:
            name = raw_name.decode("utf-8" if flags & 0x0800 else "ascii")
        except UnicodeDecodeError:
            raise GateError("{}: the name is not ASCII and not flagged UTF-8, or not valid "
                            "UTF-8".format(where)) from None
        if name != info.filename or info.orig_filename != info.filename:
            raise GateError("{}: the name zipfile reads, {!r}, is not the name in the header "
                            "(a Unicode Path extra field or a name it rewrites)".format(
                                where, info.filename))
        local = body[expected:expected + LOCAL_HEADER.size]
        if len(local) < LOCAL_HEADER.size or local[:4] != b"PK\x03\x04":
            raise GateError("{} has no local header".format(where))
        local_fields = LOCAL_HEADER.unpack(local)
        local_name_length, local_extra_length = local_fields[9:11]
        start = expected + LOCAL_HEADER.size
        local_name = body[start:start + local_name_length]
        local_extra = body[start + local_name_length:
                           start + local_name_length + local_extra_length]
        _check_extra_pair(_check_extra(local_extra, where, "local"), central_fields, where)
        if 0xFFFFFFFF in local_fields[7:9]:
            raise GateError("{} uses zip64 in its local header, which a zip under {} bytes "
                            "never needs".format(where, MAX_ZIP_BYTES))
        if (local_fields[1:9] != (version, flags, method, mtime, mdate, crc, compress_size,
                                  file_size) or local_name != raw_name):
            raise GateError("{}: the local header (name, flags, method, time, sizes or CRC) "
                            "is not the central directory's record".format(where))
        _check_version(version, method, where)
        data_start = start + local_name_length + local_extra_length
        expected = data_start + compress_size
        if expected > cd_offset:
            raise GateError("{}: its data overlaps the central directory".format(where))
        unpacked += file_size
        if unpacked > MAX_UNPACKED_BYTES:
            raise GateError("the zip's members hold more than {} bytes in all".format(
                MAX_UNPACKED_BYTES))
        _check_data(body[data_start:expected], method, crc, file_size, where)
        if expected != cd_offset and body[expected:expected + 4] != b"PK\x03\x04":
            raise GateError("{}: its data is not followed directly by the next local header "
                            "or the central directory".format(where))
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
            if (not stat.S_ISDIR(mode) or info.file_size or info.compress_size or info.CRC
                    or info.compress_type != zipfile.ZIP_STORED):
                raise GateError("zip member {!r} is named as a folder but is not an empty "
                                "folder".format(name))
            if (mode & 0o500) != 0o500 or mode & 0o7002:
                raise GateError("zip member {!r} has the folder mode {:o}: a folder must be "
                                "readable and searchable by its owner, with no setuid, setgid, "
                                "sticky or world-write bit".format(name, mode))
            entries.append((name[:-1], info, None))
            continue
        # A mode with no file-type bits (for example 644, as some zip writers
        # store it) is a regular file to extractors; any type bits other than
        # a regular file's (link, folder, device, FIFO, socket) are refused, as
        # is a file member, typed or typeless, that carries the MS-DOS folder
        # attribute (0x10), which an extractor that reads the low word takes
        # for a folder.
        file_type = stat.S_IFMT(mode)
        if (file_type and not stat.S_ISREG(mode)) or info.external_attr & 0x10:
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
            if name in stripped_dirs:
                raise GateError("zip member {!r} is repeated".format(info.filename))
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
    # Git holds no empty folder, so a folder member must be an ancestor of a file.
    ancestors = {"/".join(name.split("/")[:index]) for name in files
                 for index in range(1, name.count("/") + 1)}
    lonely = sorted(set(stripped_dirs) - ancestors)
    if lonely:
        raise GateError("zip folder member {!r} holds no file; a commit cannot hold an empty "
                        "folder".format(lonely[0]))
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
    # When the caller ignores SIGCHLD, subprocess reports 0 for a git call that
    # failed. Windows has no SIGCHLD.
    if hasattr(signal, "SIGCHLD"):
        signal.signal(signal.SIGCHLD, signal.SIG_DFL)
    parser = argparse.ArgumentParser(
        description="Prove that a marketplace entry's pinned folder equals its release zip. "
                    "Run it from a clone of main of jposluns/plugins, passing the pull "
                    "request's .claude-plugin/marketplace.json with --marketplace; never "
                    "from the pull request's branch, because a pull request can change "
                    "the gate itself.",
        allow_abbrev=False)
    parser.add_argument("--marketplace", metavar="FILE")
    parser.add_argument("--entry", metavar="NAME")
    parser.add_argument("--checkout", metavar="DIR",
                        help="a clone of the entry's url, checked out at the entry's sha")
    parser.add_argument("--zip", metavar="FILE", help="the published release zip")
    parser.add_argument("--zip-sha256", metavar="HEX", help="the zip's published sha256")
    parser.add_argument("--zip-layout", choices=LAYOUTS)
    parser.add_argument("--self-test", action="store_true", help="test the gate itself")
    args = parser.parse_args(argv)
    given = (args.entry, args.checkout, args.zip, args.zip_sha256)
    if args.self_test:
        if any(given) or args.marketplace is not None or args.zip_layout is not None:
            parser.error("--self-test takes no other argument")
        return self_test()
    if not all(given):
        parser.error("--entry, --checkout, --zip and --zip-sha256 are required")
    return verify(args.marketplace or str(DEFAULT_MARKETPLACE), args.entry, args.checkout,
                  args.zip, args.zip_sha256, args.zip_layout or "auto")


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


def _records(body):
    """Return [(local offset, central offset, name)] of a zip, in central order."""
    cd_offset = struct.unpack("<I", body[-6:-2])[0]
    count = struct.unpack("<H", body[-12:-10])[0]
    found, offset = [], cd_offset
    for _ in range(count):
        fields = CENTRAL_HEADER.unpack(body[offset:offset + CENTRAL_HEADER.size])
        start = offset + CENTRAL_HEADER.size
        found.append((fields[16], offset, body[start:start + fields[10]]))
        offset = start + sum(fields[10:13])
    return found


def _patch(body, name, local=(), central=()):
    """Patch the member NAME: LOCAL and CENTRAL hold (offset in the header, bytes) pairs."""
    body = bytearray(body)
    for local_offset, central_offset, raw in _records(bytes(body)):
        if raw == name.encode("utf-8"):
            for at, data in local:
                body[local_offset + at:local_offset + at + len(data)] = data
            for at, data in central:
                body[central_offset + at:central_offset + at + len(data)] = data
    return bytes(body)


def _insert(body, at, junk):
    """Insert JUNK at offset AT, moving every later member's offset and the central directory."""
    body = bytearray(body[:at] + junk + body[at:])
    for local_offset, central_offset, _ in _records(bytes(body[:at]) + bytes(body[at + len(
            junk):])):
        central_offset += len(junk) if central_offset >= at else 0
        if local_offset >= at:
            struct.pack_into("<I", body, central_offset + 42, local_offset + len(junk))
    struct.pack_into("<I", body, len(body) - 6,
                     struct.unpack("<I", body[-6:-2])[0] + len(junk))
    return bytes(body)


def self_test():
    results = []

    def record(name, passed, detail=""):
        results.append((name, bool(passed), detail))

    if shutil.which("git") is None:
        print("self-test: git is not installed; the gate cannot be tested")
        return 1
    def git_helper():
        """A git runner for the fixtures that takes no GIT_* variable from the caller, so
        that an inherited GIT_DIR or the like cannot turn it on the caller's repository."""
        env = _clean_env()
        env.update(GIT_AUTHOR_NAME="test", GIT_AUTHOR_EMAIL="",
                   GIT_COMMITTER_NAME="test", GIT_COMMITTER_EMAIL="")

        def run_git(repo, *arguments):
            return subprocess.run(["git", "-C", str(repo), "-c", "core.autocrlf=false",
                                   "-c", "init.defaultBranch=main"] + list(arguments),
                                  check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                  env=env, timeout=60).stdout.decode().strip()

        return run_git

    git = git_helper()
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
            # The checkout's own config names a file system monitor and a
            # filter driver; git status runs neither (round-5 review A LOW-2).
            hooked = scratch / "hooked"
            git(scratch, "clone", "-q", "--no-local", str(origin), str(hooked))
            git(hooked, "checkout", "-q", "--detach", sha)
            ran = scratch / "ran"
            ran.mkdir()
            git(hooked, "config", "core.fsmonitor",
                "touch '{}'; exit 1".format(ran / "fsmonitor"))
            git(hooked, "config", "filter.evil.clean", "touch '{}'; cat".format(ran / "clean"))
            (hooked / ".git" / "info").mkdir(exist_ok=True)
            (hooked / ".git" / "info" / "attributes").write_bytes(b"* filter=evil\n")
            os.utime(hooked / "README.md", (2000000000, 2000000000))
            got, text = run(top_zip, top_sha, repo=hooked)
            record("git status runs no fsmonitor or filter command from the checkout's config",
                   got == 0 and not any(ran.iterdir()), text)
            git(hooked, "config", "filter.evil.required", "true")
            got, text = run(top_zip, top_sha, repo=hooked)
            record("a required filter driver, emptied, fails the gate closed",
                   got == 1 and "FAIL" in text and not any(ran.iterdir()), text)
            # The same failing git status, in a gate whose caller ignores
            # SIGCHLD (an ignored signal stays ignored across exec).
            if hasattr(signal, "SIGCHLD"):
                ignoring = ("import os, signal, sys; "
                            "signal.signal(signal.SIGCHLD, signal.SIG_IGN); "
                            "os.execv(sys.executable, [sys.executable] + sys.argv[1:])")
                done = subprocess.run(
                    [sys.executable, "-I", "-B", "-c", ignoring, "-I", "-B",
                     str(Path(__file__).resolve()), "--marketplace", str(market), "--entry",
                     "alpha", "--checkout", str(hooked), "--zip", str(top_zip),
                     "--zip-sha256", top_sha],
                    stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=GIT_TIMEOUT,
                    check=False)
                text = done.stdout.decode("utf-8", "replace")
                record("a failed git call fails the gate when the caller ignores SIGCHLD",
                       done.returncode == 1 and "status" in text and " failed: " in text, text)
            # A replace ref in the checkout makes another commit's files, in the
            # work tree and the index, look like the pinned commit's.
            replaced = scratch / "replaced"
            git(scratch, "clone", "-q", "--no-local", str(origin), str(replaced))
            git(replaced, "checkout", "-q", "--detach", sha)
            git(replaced, "read-tree", "-u", "--reset", later)
            git(replaced, "replace", sha, later)
            fails("a checkout of another commit's files behind a replace ref", "not clean",
                  top_zip, top_sha, repo=replaced)
            # A partial clone without the commit's trees: a lazy fetch would run
            # the upload-pack command that the checkout's config names.
            git(origin, "config", "uploadpack.allowFilter", "true")
            lazy = scratch / "lazy"
            git(scratch, "clone", "-q", "--no-local", "--no-checkout", "--filter=tree:0",
                str(origin), str(lazy))
            git(lazy, "update-ref", "--no-deref", "HEAD", sha)
            git(lazy, "config", "remote.origin.uploadpack",
                "touch '{}'; git-upload-pack".format(ran / "uploadpack"))
            got, text = run(top_zip, top_sha, repo=lazy)
            record("a missing object is not fetched and fails the gate", got == 1
                   and "status" in text and " failed: " in text and not any(ran.iterdir()),
                   "ran {}: {}".format(sorted(item.name for item in ran.iterdir()), text))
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
                    ("a folder member with ':'", "that Windows refuses",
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
                    ("a member with ':'", "that Windows refuses",
                     [("plugin/C:x", b"x", 0o100644)]),
                    ("a member with '?'", "that Windows refuses",
                     [("plugin/a?b.md", b"x", 0o100644)]),
                    ("a member with a control character", "a control character",
                     [("plugin/a\x01b.md", b"x", 0o100644)]),
                    ("a reserved Windows name", "reserved Windows device name",
                     [("plugin/CON.txt", b"x", 0o100644)]),
                    ("a reserved Windows name in a folder", "reserved Windows device name",
                     [("plugin/lpt1/x.md", b"x", 0o100644)]),
                    ("a name ending in a dot", "ends in a dot or a space",
                     [("plugin/x.", b"x", 0o100644)]),
                    ("a name ending in a space", "ends in a dot or a space",
                     [("plugin/x /y.md", b"x", 0o100644)]),
                    ("a file whose folder collides with an ancestor by case", "same name",
                     [("plugin/SKILLS/two.md", b"x", 0o100644)]),
                    ("a folder member under a file", "both a file and a folder",
                     [("plugin/notes.txt/sub/", b"", 0o40755)]),
                    ("a folder member colliding by case with an ancestor", "same name",
                     [("plugin/BIN/sub/", b"", 0o40755)]),
                    ("a folder member that holds no file", "holds no file",
                     [("plugin/emptydir/", b"", 0o40755)]),
                    ("a folder member with the mode 40000", "folder mode",
                     [("plugin/bin/", b"", 0o40000)]),
                    ("a folder member with a world-write bit", "folder mode",
                     [("plugin/bin/", b"", 0o40777)]))):
                path = scratch / "name-{}.zip".format(number)
                fails("a zip with " + name, fragment, path,
                      _zip_with(path, members, _CHECKED_OUT))
            # Zip modes.
            for number, (mode, fragment) in enumerate((
                    (0o100000, "readable by its owner"), (0o104755, "setuid"),
                    (0o100666, "world-write"), (0o100001, "mode 100001"),
                    (0o100411, "not for its owner"), (0o60644, "not a regular file"),
                    (0o20644, "not a regular file"), (0o10644, "not a regular file"),
                    (0o140644, "not a regular file"), (0o120644, "not a regular file"),
                    (0o40755, "not a regular file"), (0o4755, "setuid"),
                    (0o666, "world-write"), (0o011, "readable by its owner"))):
                path = scratch / "mode-{}.zip".format(number)
                fails("a zip member with mode {:o}".format(mode), fragment, path,
                      _zip_with(path, [("plugin/extra.md", b"x", mode)], _CHECKED_OUT))
            # A mode with no file-type bits is a regular file (the published
            # AuditThis 2.25.0 zip stores 644 with create_system 3).
            for number, (files, executable) in enumerate((
                    (_CHECKED_OUT, _EXECUTABLE), (_CHECKED_OUT, ()))):
                path = scratch / "typeless-{}.zip".format(number)
                stream = io.BytesIO()
                with zipfile.ZipFile(stream, "w") as archive:
                    for name, content in sorted(files.items()):
                        info = zipfile.ZipInfo("plugin/" + name)
                        info.create_system = 3
                        info.external_attr = (0o755 if name in executable else 0o644) << 16
                        archive.writestr(info, content)
                digest = _digest_of(path, stream.getvalue())
                got, text = run(path, digest)
                if executable:
                    record("a zip whose modes have no file-type bits passes (644, 755)",
                           got == 0, text)
                else:
                    record("a typeless 644 member is compared by its executable bit",
                           got == 1 and "executable" in text and "problem: zip" not in text,
                           text)
            path = scratch / "typeless-dos-folder.zip"
            _zip_with(path, [("plugin/extra.md", b"x", 0o644)], _CHECKED_OUT)
            fails("a typeless member with the MS-DOS folder attribute", "not a regular file",
                  path, _digest_of(path, _patch(path.read_bytes(), "plugin/extra.md",
                                                central=((38, b"\x10"),))))
            # The folder attribute is refused on a typed regular file too
            # (round-5 review A LOW-1).
            path = scratch / "regular-dos-folder.zip"
            _zip_with(path, [("plugin/extra.md", b"x", 0o100644)], _CHECKED_OUT)
            fails("a regular-file member (100644) with the MS-DOS folder attribute",
                  "not a regular file", path, _digest_of(path, _patch(
                      path.read_bytes(), "plugin/extra.md", central=((38, b"\x10"),))))
            path = scratch / "typeless-folder.zip"
            fails("a folder member with a typeless mode", "not an empty folder", path,
                  _zip_with(path, [("plugin/bin/", b"", 0o755)], _CHECKED_OUT))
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
                    ("a zip with prepended data", "data before the first member",
                     b"MZjunk" + clean_body),
                    ("a zip after another zip", "the zip holds data",
                     evil.read_bytes() + clean_body),
                    ("a zip with trailing data", "end record", clean_body + b"\0" * 4),
                    ("a zip with a comment", "end record",
                     clean_body[:-2] + b"\x02\x00hi"))):
                path = scratch / "joined-{}.zip".format(number)
                fails(name, fragment, path, _digest_of(path, body))
            # A plain, simple zip only: one refusal each (dispatcher's fail-closed design).
            plain = scratch / "plain.zip"
            _zip_with(plain, [("plugin/extra/", b"", 0o40755),
                              ("plugin/extra/a.md", b"x", 0o100644)], _CHECKED_OUT)
            plain_body = plain.read_bytes()
            second = _records(plain_body)[1][0]

            def extra_zip(ident):
                info = zipfile.ZipInfo("plugin/extra.md")
                info.create_system = 3
                info.external_attr = 0o100644 << 16
                payload = b"\x01" + struct.pack("<I", zipfile.crc32(b"plugin/extra.md")) \
                    + b"plugin/other.md"
                info.extra = struct.pack("<HH", ident, len(payload)) + payload
                return info

            def zip_of(info, data=b"x", **keywords):
                stream = io.BytesIO()
                with zipfile.ZipFile(stream, "w") as archive:
                    for name, content in sorted(_CHECKED_OUT.items()):
                        member = zipfile.ZipInfo("plugin/" + name)
                        member.create_system = 3
                        member.external_attr = (0o100755 if name in _EXECUTABLE
                                                else 0o100644) << 16
                        archive.writestr(member, content)
                    if keywords.get("zip64"):
                        with archive.open(info, "w", force_zip64=True) as handle:
                            handle.write(data)
                    else:
                        archive.writestr(info, data, **keywords)
                return stream.getvalue()

            commented = zipfile.ZipInfo("plugin/extra.md")
            commented.create_system = 3
            commented.external_attr = 0o100644 << 16
            commented.comment = b"hi"
            accented = zipfile.ZipInfo("plugin/é.md")
            accented.create_system = 3
            accented.external_attr = 0o100644 << 16
            accented_body = zip_of(accented)
            plain64 = zipfile.ZipInfo("plugin/extra.md")
            plain64.create_system = 3
            plain64.external_attr = 0o100644 << 16
            bzipped = zipfile.ZipInfo("plugin/extra.md")
            bzipped.create_system = 3
            bzipped.external_attr = 0o100644 << 16
            bzipped.compress_type = zipfile.ZIP_BZIP2
            cases = [
                ("a plain zip with a folder member", None, plain_body),
                ("a Unicode Path extra field (0x7075)", "extra field 0x7075",
                 zip_of(extra_zip(0x7075))),
                ("an unknown extra field id", "extra field 0xcafe", zip_of(extra_zip(0xCAFE))),
                ("a malformed extra field", "extra field", _patch(
                    zip_of(extra_zip(0xCAFE)), "plugin/extra.md", local=((47, b"\x30\x00"),),
                    central=((63, b"\x30\x00"),))),
                ("a folder member whose local name differs", "local header", _patch(
                    plain_body, "plugin/extra/", local=((30, b"plugin/ev!a/"),))),
                ("a local header with other flags", "local header", _patch(
                    plain_body, "plugin/extra/a.md", local=((6, b"\x00\x08"),))),
                ("a local header with another CRC", "local header", _patch(
                    plain_body, "plugin/extra/a.md", local=((14, b"\0\0\0\0"),))),
                ("a local header with another size", "local header", _patch(
                    plain_body, "plugin/extra/a.md", local=((22, b"\x02\0\0\0"),))),
                ("a data descriptor", "data descriptor", _patch(
                    plain_body, "plugin/extra/a.md", local=((6, b"\x08"),),
                    central=((8, b"\x08"),))),
                ("an unknown flag bit", "has the flags", _patch(
                    plain_body, "plugin/extra/a.md", local=((6, b"\x20"),),
                    central=((8, b"\x20"),))),
                ("a non-ASCII name without the UTF-8 flag", "not flagged UTF-8", _patch(
                    accented_body, "plugin/é.md", local=((7, b"\x00"),),
                    central=((9, b"\x00"),))),
                ("a member comment", "has a comment", zip_of(commented)),
                ("zip64", "zip64", zip_of(plain64, zip64=True)),
                ("a gap between members", "not followed directly by the next local header",
                 _insert(plain_body, second, b"\0" * 8)),
                ("overlapping members", "before, between or overlapping", _patch(
                    plain_body, "plugin/extra/", central=((42, b"\0\0\0\0"),))),
            ]
            cases.append(("a method other than stored or deflated", "compression method",
                          zip_of(bzipped)))

            # The data area of each member is consumed exactly (round-3 reviews).
            def data_area(body, name):
                local = [r for r in _records(body) if r[2] == name.encode("utf-8")][0][0]
                name_length, extra_length = struct.unpack("<HH", body[local + 26:local + 30])
                size = struct.unpack("<I", body[local + 18:local + 22])[0]
                return local + 30 + name_length + extra_length, size

            def resized(body, name, size):
                new = struct.pack("<I", size)
                return _patch(body, name, local=((18, new),), central=((20, new),))

            def stuffed(body, name, junk):
                """Put JUNK at the end of NAME's data area and count it in its compressed size."""
                start, size = data_area(body, name)
                return resized(_insert(body, start + size, junk), name, size + len(junk))

            def declared(body, name, data):
                """Declare the size and CRC of DATA for NAME, whatever its data area holds."""
                crc = struct.pack("<I", zlib.crc32(data) & 0xFFFFFFFF)
                size = struct.pack("<I", len(data))
                return _patch(body, name, local=((14, crc), (22, size)),
                              central=((16, crc), (24, size)))

            def version(body, name, value):
                return _patch(body, name, local=((4, value),), central=((6, value),))

            deflated = zipfile.ZipInfo("plugin/extra.md")
            deflated.create_system = 3
            deflated.external_attr = 0o100644 << 16
            hello = zip_of(deflated, b"hello\n", compress_type=zipfile.ZIP_DEFLATED)
            longer = zip_of(deflated, b"hello\nEXTRA-BYTES-PAST-FILE-SIZE\n",
                            compress_type=zipfile.ZIP_DEFLATED)
            hello_start, hello_size = data_area(hello, "plugin/extra.md")
            smuggled = (b"PK\x03\x04" + struct.pack("<HHHHHIIIHH", 20, 0, 0, 0, 0,
                                                    zlib.crc32(b"echo\n"), 5, 5, 13, 0)
                        + b"plugin/pwn.sh" + b"echo\n")
            cases += [
                ("a stored member with bytes past its size (compress_size > file_size)",
                 "is stored, but its compressed size",
                 stuffed(plain_body, "plugin/extra/a.md", b"SMUGGLED-TAIL")),
                ("a stored member with a local record hidden past its size",
                 "is stored, but its compressed size",
                 stuffed(plain_body, "plugin/extra/a.md", smuggled)),
                ("a stored member whose compressed size is below its size",
                 "is stored, but its compressed size",
                 resized(plain_body, "plugin/extra/a.md", 0)),
                ("a stored member whose bytes do not match its CRC", "do not match its CRC",
                 _patch(plain_body, "plugin/extra/a.md", local=((14, b"\0\0\0\0"),),
                        central=((16, b"\0\0\0\0"),))),
                ("a deflate stream that inflates past its size", "inflates to more than",
                 declared(longer, "plugin/extra.md", b"hello\n")),
                ("bytes after the end of a deflate stream", "trailing bytes",
                 stuffed(hello, "plugin/extra.md", b"JUNK")),
                ("a local record hidden after a deflate stream", "trailing bytes",
                 stuffed(hello, "plugin/extra.md", smuggled)),
                ("a deflate stream that does not end within its compressed size",
                 "does not reach its end", resized(hello, "plugin/extra.md", hello_size - 2)),
                ("a deflate stream shorter than its size", "inflates to 6 bytes, not its size",
                 declared(hello, "plugin/extra.md", b"hello\n!")),
                ("a deflated member whose bytes do not match its CRC", "do not match its CRC",
                 _patch(hello, "plugin/extra.md", local=((14, b"\0\0\0\0"),),
                        central=((16, b"\0\0\0\0"),))),
                ("a data area that is not a deflate stream", "not valid",
                 _patch(hello, "plugin/extra.md",
                        local=((hello_start - _records(hello)[-1][0], b"\xff\xff"),))),
                ("data between a member and the next local header", "not followed directly",
                 _insert(plain_body, second, b"JUNK")),
                ("data between the last member and the central directory",
                 "not followed directly", _insert(plain_body, _records(plain_body)[0][1],
                                                  b"JUNK")),
                ("a version needed to extract of 63 (LZMA)", "zip version",
                 version(plain_body, "plugin/extra/a.md", b"\x3f\x00")),
                ("a version needed to extract of 51", "zip version",
                 version(plain_body, "plugin/extra/a.md", b"\x33\x00")),
                ("a version needed to extract of 45 (zip64)", "zip version",
                 version(plain_body, "plugin/extra/a.md", b"\x2d\x00")),
                ("a version needed to extract with an upper byte", "zip version",
                 version(plain_body, "plugin/extra/a.md", b"\x14\x01")),
                ("a deflated member with the version needed 10", "zip version",
                 version(hello, "plugin/extra.md", b"\x0a\x00")),
                ("a stored member with the version needed 10 (Info-ZIP)", None,
                 version(plain_body, "plugin/extra/a.md", b"\x0a\x00")),
            ]

            # Allowed extra fields: exact payload shapes, and the central
            # fields held to the local ones as Info-ZIP writes them (round-5
            # review A MEDIUM-1).
            def split_extra(local, central):
                info = zipfile.ZipInfo("plugin/extra/a.md")
                info.create_system = 3
                info.external_attr = 0o100644 << 16
                info.extra = local
                stream = io.BytesIO()
                with zipfile.ZipFile(stream, "w") as archive:
                    for name, content in sorted(_CHECKED_OUT.items()):
                        member = zipfile.ZipInfo("plugin/" + name)
                        member.create_system = 3
                        member.external_attr = (0o100755 if name in _EXECUTABLE
                                                else 0o100644) << 16
                        archive.writestr(member, content)
                    archive.writestr(info, b"x")
                    info.extra = central  # the central record is written on close
                return stream.getvalue()

            def field(ident, payload):
                return struct.pack("<HH", ident, len(payload)) + payload

            def both(extra):
                return split_extra(extra, extra)

            # Info-ZIP zip's real shape: local 5455 0900 03 <mtime> <atime>,
            # central 5455 0500 03 <mtime>, and 7875 the same in both.
            mtime, atime = b"\x00\x00\x00\x60", b"\x10\x00\x00\x60"
            stamp = field(0x5455, b"\x03" + mtime + atime)
            central_stamp = field(0x5455, b"\x03" + mtime)
            owner = field(0x7875, b"\x01\x04\xe8\x03\x00\x00\x04\xe8\x03\x00\x00")
            cases += [
                ("Info-ZIP's timestamp and UID/GID fields (a short central timestamp)", None,
                 split_extra(stamp + owner, central_stamp + owner)),
                ("an access-time-only timestamp, its central field the flags byte alone",
                 None, split_extra(field(0x5455, b"\x02" + atime), field(0x5455, b"\x02"))),
                ("a UID/GID field alone, the same in both headers", None, both(owner)),
                ("a timestamp field with arbitrary bytes after its times",
                 "not a plain timestamp", both(field(0x5455, b"\x01" + b"\0" * 4
                                                     + b"PK\x03\x04#!/bin/sh\n"))),
                ("a timestamp field with an unknown flag bit", "not a plain timestamp",
                 both(field(0x5455, b"\x09" + b"\0" * 8))),
                ("an empty timestamp field", "not a plain timestamp", both(field(0x5455, b""))),
                ("a UID/GID field of version 2", "not a plain Unix UID/GID",
                 both(field(0x7875, b"\x02\x01\x00\x01\x00"))),
                ("a UID/GID field with trailing bytes", "not a plain Unix UID/GID",
                 both(field(0x7875, b"\x01\x01\x00\x01\x00junk"))),
                ("a UID/GID field with a 9-byte user", "not a plain Unix UID/GID",
                 both(field(0x7875, b"\x01\x09" + b"\0" * 9 + b"\x01\x00"))),
                ("a UID/GID field cut short", "not a plain Unix UID/GID",
                 both(field(0x7875, b"\x01\x04\x00\x00"))),
                ("an empty UID/GID field", "not a plain Unix UID/GID", both(field(0x7875, b""))),
                ("an extra field repeated in one header", "twice", both(stamp + stamp)),
                ("a timestamp repeated in the central record", "twice",
                 split_extra(stamp, central_stamp + central_stamp)),
                ("an extra field in the local header only", "different extra fields",
                 split_extra(stamp, b"")),
                ("an extra field in the central record only", "different extra fields",
                 split_extra(b"", central_stamp)),
                ("extra fields in another order in each header", "different extra fields",
                 split_extra(stamp + owner, owner + central_stamp)),
                ("a central timestamp with another modification time", "central 0x5455",
                 split_extra(stamp, field(0x5455, b"\x03\x00\x00\x00\x61"))),
                ("a central timestamp with another flags byte", "central 0x5455",
                 split_extra(stamp, field(0x5455, b"\x01" + mtime))),
                ("a central timestamp that repeats the whole local one", "central 0x5455",
                 both(stamp)),
                ("a central timestamp with a byte after the time", "central 0x5455",
                 split_extra(stamp, field(0x5455, b"\x03" + mtime + b"\x00"))),
                ("a central timestamp with no time when bit 0 is set", "central 0x5455",
                 split_extra(stamp, field(0x5455, b"\x03"))),
                ("an empty central timestamp", "central 0x5455",
                 split_extra(stamp, field(0x5455, b""))),
                ("a central time for an access-time-only timestamp", "central 0x5455",
                 split_extra(field(0x5455, b"\x02" + atime), field(0x5455, b"\x02" + atime))),
                ("UID/GID fields that differ between the headers", "0x7875 field is not "
                 "byte-identical", split_extra(stamp + owner, central_stamp + field(
                     0x7875, b"\x01\x04\xe9\x03\x00\x00\x04\xe8\x03\x00\x00"))),
                ("a malformed central UID/GID field", "not a plain Unix UID/GID",
                 split_extra(owner, field(0x7875, b"\x01\x04\x00\x00"))),
                ("an unknown extra field in the central record only", "extra field 0xcafe",
                 split_extra(b"", field(0xCAFE, b""))),
            ]
            for number, (name, fragment, body) in enumerate(cases):
                path = scratch / "plain-{}.zip".format(number)
                digest = _digest_of(path, body)
                if fragment is None:
                    got, text = run(path, digest)
                    record("refuses nothing else: " + name, got == 1
                           and "only in the zip: extra/a.md" in text
                           and "problem: zip" not in text, text)
                else:
                    fails("a zip with " + name, fragment, path, digest)
            # Case folding can undo NFC, so names are compared after NFC, case
            # folding and NFC again (round-4 review B LOW).
            label = "names equal only after NFC, case folding and NFC again collide"
            try:
                _check_names(["skills/ΐ.md", "skills/Ϊ́.md"], "test")
                record(label, False, "accepted")
            except GateError as error:
                record(label, "same name" in str(error), str(error))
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
            # The list is read only up to the checker's size limit.
            market.write_text(good + " " * (1024 * 1024), encoding="utf-8")
            fails("a marketplace list over the size limit", "the marketplace list: ",
                  top_zip, top_sha)
            market.write_text(good, encoding="utf-8")
            # source.path follows the portable-name rules of zip members (round-3 review).
            for bad_path, fragment in (("con", "reserved Windows device name"),
                                       ("plugin.", "ends in a dot")):
                write_market(path=bad_path)
                fails("the source.path {!r}".format(bad_path), fragment, top_zip, top_sha)
                try:
                    _tree(checkout, sha, bad_path)
                    record("the folder step refuses the source.path {!r}".format(bad_path),
                           False, "accepted")
                except GateError as error:
                    record("the folder step refuses the source.path {!r}".format(bad_path),
                           "source.path" in str(error) and fragment in str(error), str(error))
            market.write_text(good, encoding="utf-8")

            # A clean client checkout, whatever the caller's git settings are.
            hostile = scratch / "hostile.gitconfig"
            hostile.write_text("[core]\n\tautocrlf = true\n\tfileMode = false\n", encoding="utf-8")
            caller_git_dir = os.environ.get("GIT_DIR")
            os.environ.update(GIT_CONFIG_GLOBAL=str(hostile),
                              GIT_DIR=str(scratch / "nowhere"))
            try:
                passes("a checkout under a caller config with autocrlf and GIT_DIR", top_zip,
                       top_sha)
            finally:
                os.environ.update(GIT_CONFIG_GLOBAL=os.devnull)
                if caller_git_dir is None:
                    os.environ.pop("GIT_DIR", None)
                else:
                    os.environ["GIT_DIR"] = caller_git_dir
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

            # The fixtures' own git calls ignore the caller's git variables. The
            # victim repository is inside the scratch folder.
            victim, bystander = scratch / "victim", scratch / "bystander"
            for repo in (victim, bystander):
                repo.mkdir()
                git(repo, "init", "-q")
            (victim / "kept.txt").write_bytes(b"kept\n")
            git(victim, "add", "-A")
            git(victim, "commit", "-q", "-m", "kept")
            (victim / "unstaged.txt").write_bytes(b"not added\n")

            def victim_state():
                return (git(victim, "rev-parse", "HEAD"),
                        git(victim, "rev-list", "--count", "HEAD"),
                        (victim / ".git" / "index").read_bytes())

            before = victim_state()
            inherited = {"GIT_DIR": str(victim / ".git"), "GIT_WORK_TREE": str(victim),
                         "GIT_INDEX_FILE": str(victim / ".git" / "index")}
            previous = {key: os.environ.get(key) for key in inherited}
            os.environ.update(inherited)
            try:
                # A helper made now, as one is when the self-test starts inside a hook.
                hooked_git = git_helper()
                (bystander / "new.txt").write_bytes(b"new\n")
                hooked_git(bystander, "add", "-A")
                hooked_git(bystander, "commit", "-q", "--allow-empty", "-m", "new")
            finally:
                for key, value in previous.items():
                    if value is None:
                        os.environ.pop(key, None)
                    else:
                        os.environ[key] = value
            after = victim_state()
            record("the fixtures' git calls ignore an inherited GIT_DIR, GIT_WORK_TREE and "
                   "GIT_INDEX_FILE", after == before
                   and git(bystander, "ls-files") == "new.txt",
                   "victim HEAD {} -> {}, commits {} -> {}, index changed: {}".format(
                       before[0], after[0], before[1], after[1], before[2] != after[2]))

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
            for extra in (["--zip-layout", "root"], ["--marketplace", str(market)]):
                out = io.StringIO()
                with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
                    try:
                        main(["--self-test"] + extra)
                        got = "no exit"
                    except SystemExit as stop:
                        got = stop.code
                record("command line refuses --self-test with " + extra[0], got == 2,
                       out.getvalue())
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
