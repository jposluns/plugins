#!/usr/bin/env python3
"""Check .claude-plugin/marketplace.json for the jposluns plugin marketplace.

Python 3 standard library only. Uses no network. Run it from the repository root:

    python3 -I -B tools/check_marketplace.py               check the live file, with the
                                                           repository's README.md and SHA256SUMS
    python3 -I -B tools/check_marketplace.py FILE          check a copy of the file
    python3 -I -B tools/check_marketplace.py --self-test   test the checker

Options for a check: --readme FILE, --readme-base FILE and --sums-file FILE
check the checksums of rule 8 in those files. --print-checksums prints the
checksums of a file that passes, to paste into README.md and SHA256SUMS; the
checker never writes a file. --base FILE names the base branch's
marketplace.json and turns on rule 12; the pull request job passes it.
Each difference from the base files is printed on a line of its own that
starts with "difference: "; the pull request job copies those lines to its
job summary.

Owner ruling, 2026-12-16: the marketplace lists only GitHub folders pinned to
full release commits, so that both Claude Code and the OpenAI workspace import
can install every entry. The release zips stay as the other install route;
they are not listed here. One entry of any other source type makes the whole
workspace sync fail, so every other source type is refused.

What it checks:

  1. The file is valid JSON: UTF-8, no byte order mark, no duplicate keys,
     and no lone UTF-16 surrogate escape (\\ud800 to \\udfff) in a key or a
     value, which strict JSON parsers refuse. Its objects and arrays are nested
     at most 20 levels deep.
  2. The required fields are present: name, owner.name and plugins at the top
     level; name and source in every entry. The marketplace name is "jposluns"
     and owner.name is "Jeff Posluns", both exactly.
  3. Names use lowercase letters, digits and single hyphens, and each entry
     name is used once.
  4. A source is an object whose "source" is "git-subdir", with only the
     fields source, url, path, sha and ref. Every other source type (a
     relative path, github, url, npm, archive, command or any other) is
     refused.
  5. "url" is exactly https://github.com/jposluns/<repository>.git: https,
     the host github.com, the owner jposluns, and ".git" at the end. No other
     spelling (no "jposluns/<repository>" shorthand, no URL without ".git").
  6. "path" is a relative path with forward slashes: no leading "/", no "\\",
     no empty part, no part made only of dots, and no ".git" part in any
     letter case. Each part holds letters, digits, ".", "_" and "-" only,
     does not end in a dot or a space, and is not a reserved Windows device
     name (CON, PRN, AUX, NUL, COM1-9, LPT1-9, with or without an extension),
     the same portable-name rules tools/verify_plugin_folder.py applies.
  7. "sha" is required and is exactly 40 lowercase hex characters: a full
     commit id, not the all-zero id. A branch name, a tag name or a short id
     is refused.
     "ref" is not needed (Claude Code checks out sha when both are set) and
     the list holds none. If an entry holds one, it must be a release tag
     name: an optional "v" and at least two numbers with "." between them
     (v1.1.3, 2.25.0). A branch-like moving name (main, master, HEAD,
     refs/heads/..., a major-version tag such as v1, or any other name) is
     refused. That the ref names the same commit as sha cannot
     be checked here: that needs the repository, and this checker uses no
     network. The folder gate (tools/verify_plugin_folder.py) is run by the
     release owner on a checkout of sha, not of ref, from a clone of main of
     jposluns/plugins with the pull request's marketplace.json passed by
     --marketplace, never from the pull request's branch, because a pull
     request can change the gate itself.
  8. The checksums. README.md holds one checksums block, from the line
     <!-- checksums:begin --> to the line <!-- checksums:end -->, equal to the
     block made from the file: the sha256 of the file itself, then the
     repository, folder and commit of each entry. With --readme-base, the
     base README must also hold one checksums block; when the README outside
     the block differs from the base README outside its block, that is not a
     problem: the checker prints the line "difference: README.md: the text
     outside the checksums block differs from the base README", then one
     line "difference: README.md: removed line <text>" or "difference:
     README.md: added line <text>" for each line outside the block that was
     removed or added, the text shown as JSON as in rule 12. The text before
     the block and the text after it are compared separately, so a line that
     moves across the block is listed as removed and added.
     SHA256SUMS is the one line "<sha256>  .claude-plugin/marketplace.json".
     The checksums block and SHA256SUMS must match the file exactly.
  9. An entry holds only the fields name, description and source. Any other
     field is refused, so that an entry cannot carry plugin parts of its own
     (for example hooks or servers) that the pinned folder does not hold.
 10. The top level holds only the fields name, owner, description, metadata
     and plugins. owner holds only name, email and url. metadata is an object
     that holds only description and version, both text.
 11. An entry is tied to its project: the repository in "url" is the
     project's repository, https://github.com/jposluns/<project>.git. The
     project of an entry is its name, unless ENTRY_PROJECTS gives it another
     one. ENTRY_PROJECTS holds exactly three mappings: the entry opf belongs
     to the project opfiles and takes the repository jposluns/opfiles, and
     the entries aiqt and aiqt-hooks both belong to the project guardrails
     and take the repository jposluns/guardrails. An entry named after a
     project is refused when another entry of the same list belongs to that
     project through ENTRY_PROJECTS: an entry opfiles beside opf, and an
     entry guardrails beside aiqt or aiqt-hooks. So two entries take the
     same repository only when ENTRY_PROJECTS gives both the same project,
     as it does for aiqt and aiqt-hooks; rule 13 keeps their folders apart.
 12. With --base FILE, the file is compared with the base branch's file,
     and every difference is printed, one line each, as
       difference: entry "<name>", field <field>, old <value>, new <value>
     or, for a field outside plugins,
       difference: outside plugins, field <field>, old <value>, new <value>
     A value is shown as JSON, "(none)" when the field is absent on that
     side; the characters ` < > and & in a value are shown as \\u escapes,
     so a line is safe inside a Markdown code block. An entry is matched by
     its name: a new entry lists each of its fields with old (none), a
     removed entry each of its fields with new (none), and a renamed entry is
     a removed entry and a new entry. Fields of a source, of owner and of
     metadata are listed one by one (source.sha, owner.email); an object
     with no field, {}, that was added or removed is listed as one line. A new,
     removed, renamed or changed entry and a changed field outside plugins
     are not problems: each entry of the file must still pass every other
     rule. The list is printed for whoever reviews the change, because this
     checker cannot tell that a commit is a release whose folder passed the
     gate.
     The base file must be a list whose entries each have a name of their
     own; any other base file is a problem. Values are compared as JSON
     text, so 1, 1.0 and true are three different values. The order of the
     entries is not compared.
 13. Two entries never take the same folder of one repository, and the
     folder of one entry is never inside the folder of another entry of the
     same repository. Repository names and path parts are compared part by
     part without regard to letter case (plugin/aiqt and plugin/AIQT are the
     same folder; plugin/aiqt and plugin/aiqt-hooks are two folders side by
     side), because a client on a case-insensitive file system cannot tell
     them apart. This applies with or without --base.

What it does not check: it does not clone a repository, so it does not know
that the commit exists, that it is in the public repository, that it is a
release commit, that it is newer than the base branch's commit, that the
folder holds a plugin, or that the folder equals the release zip. The last is
the release gate of tools/verify_plugin_folder.py, which the release owner
runs before opening the pull request, from a clone of main of
jposluns/plugins, passing the pull request's .claude-plugin/marketplace.json
with --marketplace; never from the pull request's branch, because a pull
request can change the gate itself. It does not run "claude plugin
validate". It compares fields as JSON values.

Any failure to read a file counts as a problem. Every printed line is one
line: a line break or other control character in a path, a problem, a note,
a difference or a checksums line is shown as a \\u escape, so a value from the file cannot start a line of its
own (for example a false "difference: " line).
Exit status: 0 when clean, 1 when there are problems, 2 for a usage error.
"""

import argparse
import contextlib
import difflib
import hashlib
import io
import json
import re
import sys
import tempfile
from pathlib import Path

MARKETPLACE_NAME = "jposluns"
OWNER_NAME = "Jeff Posluns"
REPO_OWNER = "jposluns"

MAX_MARKETPLACE_BYTES = 1024 * 1024
MAX_TEXT_BYTES = 1024 * 1024
# Rule 1. A list has 4 levels: the file, plugins, an entry, its source.
MAX_NESTING = 20
TOO_DEEP = "objects and arrays are nested more than {} levels deep".format(MAX_NESTING)

DEFAULT_PATH = Path(__file__).resolve().parent.parent / ".claude-plugin" / "marketplace.json"
DEFAULT_README = DEFAULT_PATH.parent.parent / "README.md"
DEFAULT_SUMS = DEFAULT_PATH.parent.parent / "SHA256SUMS"

# Rule 4: the one accepted source type and its fields.
PINNED_SOURCE = "git-subdir"
SOURCE_FIELDS = frozenset({"source", "url", "path", "sha", "ref"})
SOURCE_PROBLEM = ("every entry must be a git-subdir source: a folder of a jposluns GitHub "
                  "repository pinned to a full commit (owner ruling, 2026-12-16)")
# Rule 9.
ENTRY_FIELDS = frozenset({"name", "description", "source"})
ENTRY_FIELDS_PROBLEM = "an entry holds only name, description and source"
# Rule 10.
TOP_FIELDS = frozenset({"name", "owner", "description", "metadata", "plugins"})
TOP_FIELDS_PROBLEM = "the top level holds only name, owner, description, metadata and plugins"
METADATA_FIELDS = frozenset({"description", "version"})
METADATA_FIELDS_PROBLEM = '"metadata" holds only description and version'
OWNER_FIELDS = frozenset({"name", "email", "url"})
OWNER_FIELDS_PROBLEM = '"owner" holds only name, email and url'
# Rule 11: the project of each entry whose name is not the project's name, by
# entry name. The repository of an entry is jposluns/<project>. Being part of
# this file, it changes only in a reviewed change to the checker. Rule 11 of
# the docstring and docs/checks.md state these mappings one by one, and the
# self-test fails when the table holds any other.
ENTRY_PROJECTS = {"opf": "opfiles", "aiqt": "guardrails", "aiqt-hooks": "guardrails"}
OWNERS_PROBLEM = ("{} of this list {} to the project {} (ENTRY_PROJECTS), so an entry named {} "
                  "is not accepted beside {}")
# Rule 13.
FOLDER_PROBLEM = ("two entries never take the same folder of a repository, nor a folder "
                  "inside another entry's folder of it")
# Rule 12.
BASE_PROBLEM = ("base: the base branch's marketplace file is not a list whose entries each "
                "have a name of their own, so the file could not be compared with it")
DIFFERENCE_PREFIX = "difference: "
README_DIFFERENCE = ("README.md: the text outside the checksums block differs from the base "
                     "README")
FIELD_PART_RE = re.compile(r"[A-Za-z0-9_-]+")
NULL_COMMIT = "0" * 40

CATALOGUE_NAME = ".claude-plugin/marketplace.json"
CHECKSUMS_BEGIN = "<!-- checksums:begin -->"
CHECKSUMS_END = "<!-- checksums:end -->"

NAME_RE = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
COMMIT_RE = re.compile(r"[0-9a-f]{40}")
REPO_URL_RE = re.compile(r"https://github\.com/jposluns/([A-Za-z0-9_-][A-Za-z0-9._-]*)\.git")
PATH_PART_RE = re.compile(r"[A-Za-z0-9._-]+")
RELEASE_TAG_RE = re.compile(r"v?[0-9]+(?:\.[0-9]+)+")
# Windows device names, refused as a path part with or without an extension;
# tools/verify_plugin_folder.py applies the same list.
WINDOWS_RESERVED = frozenset(
    ["CON", "PRN", "AUX", "NUL", "CONIN$", "CONOUT$"]
    + ["{}{}".format(device, digit) for device in ("COM", "LPT")
       for digit in "123456789¹²³"])


# --------------------------------------------------------------------------
# marketplace.json
# --------------------------------------------------------------------------

def _no_duplicate_keys(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate key {!r}".format(key))
        result[key] = value
    return result


def _no_constants(token):
    raise ValueError("{} is not valid JSON".format(token))


def _parse_json(raw):
    """Return (document, None) or (None, problem)."""
    if len(raw) > MAX_MARKETPLACE_BYTES:
        return None, "file is larger than {} bytes".format(MAX_MARKETPLACE_BYTES)
    if raw.startswith(b"\xef\xbb\xbf"):
        return None, "file starts with a byte order mark"
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        return None, "file is not UTF-8"
    try:
        document = json.loads(text, object_pairs_hook=_no_duplicate_keys,
                              parse_constant=_no_constants)
    except RecursionError:
        return None, TOO_DEEP
    except ValueError as error:
        return None, "invalid JSON: {}".format(error)
    if _nested_deeper_than(document, MAX_NESTING):
        return None, TOO_DEEP
    if _has_surrogate(document):
        return None, "invalid JSON: a lone UTF-16 surrogate escape (\\ud800 to \\udfff)"
    return document, None


def _nested_deeper_than(value, limit):
    """True when objects and arrays are nested more than limit levels deep."""
    level = [value]
    for _ in range(limit):
        level = [child for item in level if isinstance(item, (dict, list))
                 for child in (item.values() if isinstance(item, dict) else item)]
    return any(isinstance(item, (dict, list)) for item in level)


def _has_surrogate(value):
    """True when a string key or value holds a code point from U+D800 to U+DFFF."""
    stack = [value]
    while stack:
        item = stack.pop()
        if isinstance(item, str):
            if any(0xD800 <= ord(char) <= 0xDFFF for char in item):
                return True
        elif isinstance(item, dict):
            stack.extend(item.keys())
            stack.extend(item.values())
        elif isinstance(item, list):
            stack.extend(item)
    return False


def _is_text(value):
    return isinstance(value, str) and value.strip() != ""


def repo_of_url(value):
    """Return the repository name of https://github.com/jposluns/<repo>.git, or None (rule 5)."""
    if not isinstance(value, str):
        return None
    match = REPO_URL_RE.fullmatch(value)
    if not match or match.group(1).endswith(".git") or match.group(1) in (".", ".."):
        return None
    return match.group(1)


def check_subdir_path(value):
    """Return a problem text, or None when the path is a plain relative path (rule 6)."""
    if not _is_text(value):
        return '"path" is required and must be text'
    if "\\" in value or value.startswith("/"):
        return '"path" must be a relative path with forward slashes, not starting with "/"'
    parts = value.split("/")
    if any(part == "" or set(part) == {"."} for part in parts):
        return '"path" must not hold empty parts or parts made only of dots'
    if any(part.casefold() == ".git" for part in parts):
        return '"path" must not hold a ".git" part'
    if any(part.endswith((".", " ")) for part in parts):
        return '"path" must not hold a part that ends in a dot or a space (Windows drops it)'
    if any(part.split(".")[0].rstrip(" ").upper() in WINDOWS_RESERVED for part in parts):
        return ('"path" must not hold a reserved Windows device name (CON, PRN, AUX, NUL, '
                'COM1-9, LPT1-9, with or without an extension)')
    if not all(PATH_PART_RE.fullmatch(part) for part in parts):
        return '"path" parts hold letters, digits, ".", "_" and "-" only'
    return None


def check_ref(value):
    """Return a problem text, or None for a ref that is a release tag name (rule 7)."""
    if not isinstance(value, str) or not RELEASE_TAG_RE.fullmatch(value):
        return ('"ref" {!r} is not accepted: a ref, when present, must be a release tag name '
                '(an optional "v" and at least two numbers with "." between them), never a '
                'branch, a major-version tag such as "v1" or other '
                'moving name; the list needs no ref, since "sha" pins the commit'.format(value))
    return None


def entry_project(name):
    """Return the project of an entry name (rule 11)."""
    return ENTRY_PROJECTS.get(name, name)


def project_owners(name, names):
    """Return the other entry names of the list whose project is the entry name (rule 11)."""
    return sorted(key for key in names if key != name and ENTRY_PROJECTS.get(key) == name)


def owners_problem(name, owners):
    """Return the rule 11 problem text for an entry named after the project of owners."""
    listed = " and ".join(owners)
    if len(owners) == 1:
        return OWNERS_PROBLEM.format("the entry " + listed, "belongs", name, name, "it")
    return OWNERS_PROBLEM.format("the entries " + listed, "belong", name, name, "them")


def folder_key(source):
    """Return (repository, path parts), case-folded, of a git-subdir source, or None (rule 13).

    None when the url or the path is not valid; rules 4 to 6 report a problem
    for every such source.
    """
    if not isinstance(source, dict) or source.get("source") != PINNED_SOURCE:
        return None
    repo, path = repo_of_url(source.get("url")), source.get("path")
    if repo is None or check_subdir_path(path):
        return None
    return repo.casefold(), tuple(part.casefold() for part in path.split("/"))


def _folder_problems(folders):
    """Return the rule 13 problems for a list of (label, folder_key, url, path)."""
    problems = []
    for later, (label, (repo, parts), url, path) in enumerate(folders):
        for other, (other_repo, other_parts), other_url, other_path in folders[:later]:
            if repo != other_repo:
                continue
            if parts == other_parts:
                how = "is the same folder as"
            elif parts[:len(other_parts)] == other_parts:
                how = "lies inside"
            elif other_parts[:len(parts)] == parts:
                how = "holds"
            else:
                continue
            problems.append('{}: the folder "{}" of {} {} the folder "{}" of {} taken by {}: '
                            '{}'.format(label, path, url, how, other_path, other_url, other,
                                        FOLDER_PROBLEM))
    return problems


def _check_source(source, label, problems, name=None, base=None):
    if isinstance(source, str):
        problems.append("{}: a relative path source is not accepted: {}".format(
            label, SOURCE_PROBLEM))
        return
    if not isinstance(source, dict):
        problems.append('{}: "source" must be an object: {}'.format(label, SOURCE_PROBLEM))
        return
    kind = source.get("source")
    if kind != PINNED_SOURCE:
        problems.append("{}: source type {!r} is not accepted: {}".format(
            label, kind, SOURCE_PROBLEM))
        return
    extra = sorted(str(key) for key in set(source) - SOURCE_FIELDS)
    if extra:
        problems.append("{}: git-subdir source has unknown field(s): {}".format(
            label, ", ".join(extra)))
    repo = repo_of_url(source.get("url"))
    if repo is None:
        problems.append('{}: "url" is required and must be exactly '
                        'https://github.com/{}/<repository>.git'.format(label, REPO_OWNER))
    elif name is not None and repo != entry_project(name):
        problems.append('{0}: "url" must be https://github.com/{1}/{2}.git: the repository is '
                        'the project of the entry ({2})'.format(label, REPO_OWNER,
                                                                entry_project(name)))
    path_problem = check_subdir_path(source.get("path"))
    if path_problem:
        problems.append("{}: {}".format(label, path_problem))
    sha = source.get("sha")
    if not isinstance(sha, str) or not COMMIT_RE.fullmatch(sha) or sha == NULL_COMMIT:
        problems.append('{}: "sha" is required and must be the full 40-character lowercase hex '
                        'commit id (never a branch, a tag, a short id or the all-zero '
                        'id)'.format(label))
    if "ref" in source:
        ref_problem = check_ref(source["ref"])
        if ref_problem:
            problems.append("{}: {}".format(label, ref_problem))


def _base_entries(base_raw):
    """Return (document, {entry name: entry}, None) or (None, None, problem)."""
    document, problem = _parse_json(base_raw)
    plugins = None if problem or not isinstance(document, dict) else document.get("plugins")
    if not isinstance(plugins, list):
        return None, None, BASE_PROBLEM
    entries = {}
    for entry in plugins:
        name = entry.get("name") if isinstance(entry, dict) else None
        if not isinstance(name, str) or name in entries:
            return None, None, BASE_PROBLEM
        entries[name] = entry
    return document, entries, None


_ABSENT = object()


def _json_text(value):
    """Return a value as one line of JSON, with ` < > and & as \\u escapes (rule 12)."""
    if value is _ABSENT:
        return "(none)"
    text = json.dumps(value, ensure_ascii=True, sort_keys=True)
    for char in "`<>&":
        text = text.replace(char, "\\u{:04x}".format(ord(char)))
    return text


def _same(value, base_value):
    """True when two values are the same JSON text (so 1, 1.0 and true differ)."""
    if value is _ABSENT or base_value is _ABSENT:
        return value is base_value
    return _json_text(value) == _json_text(base_value)


def _field_name(parts):
    return ".".join(part if FIELD_PART_RE.fullmatch(part) else _json_text(part)
                    for part in parts)


def _leaf_differences(parts, value, base_value):
    """Return (field, old, new) for each field that differs; objects field by field."""
    if _same(value, base_value):
        return []
    value_object, base_object = isinstance(value, dict), isinstance(base_value, dict)
    if (value_object or value is _ABSENT) and (base_object or base_value is _ABSENT):
        keys = set(value if value_object else ()) | set(base_value if base_object else ())
        found = []
        for key in sorted(keys, key=str):
            found.extend(_leaf_differences(
                parts + [str(key)],
                value.get(key, _ABSENT) if value_object else _ABSENT,
                base_value.get(key, _ABSENT) if base_object else _ABSENT))
        if found:
            return found
        # The values differ but no field inside them does: an empty object {}
        # was added or removed. List it as one difference.
    return [(_field_name(parts), _json_text(base_value), _json_text(value))]


def _difference_lines(where, differences):
    return ["{}, field {}, old {}, new {}".format(where, field, old, new)
            for field, old, new in differences]


def entry_differences(name, entry, base_entry):
    """Return the rule 12 difference lines of one entry against its base entry."""
    return _difference_lines("entry " + _json_text(name),
                             _leaf_differences([], entry, base_entry))


def field_differences(document, base_document):
    """Return the rule 12 difference lines of the fields outside "plugins"."""
    lines = []
    for key in sorted(set(document) | set(base_document), key=str):
        if key != "plugins":
            lines.extend(_difference_lines("outside plugins", _leaf_differences(
                [str(key)], document.get(key, _ABSENT), base_document.get(key, _ABSENT))))
    return lines


def check_marketplace(raw, base_raw=None):
    """Check the bytes of a marketplace.json.

    Returns (problems, notes, plugin count, differences); differences are the
    rule 12 lines, without the "difference: " prefix, and are not problems.
    """
    problems, notes, differences = [], [], []
    document, problem = _parse_json(raw)
    if problem:
        return [problem], notes, 0, differences
    if not isinstance(document, dict):
        return ["the top level must be a JSON object"], notes, 0, differences

    if "name" not in document:
        problems.append('missing required field "name"')
    elif not isinstance(document["name"], str) or not NAME_RE.fullmatch(document["name"]):
        problems.append('"name" must use lowercase letters, digits and single hyphens')
    elif document["name"] != MARKETPLACE_NAME:
        problems.append('"name" must be "{}"'.format(MARKETPLACE_NAME))

    if "owner" not in document:
        problems.append('missing required field "owner"')
    elif not isinstance(document["owner"], dict) or not _is_text(document["owner"].get("name")):
        problems.append('"owner" must be an object with a non-empty "name"')
    else:
        if document["owner"]["name"] != OWNER_NAME:
            problems.append('"owner.name" must be exactly "{}"'.format(OWNER_NAME))
        for key in ("email", "url"):
            if key in document["owner"] and not isinstance(document["owner"][key], str):
                problems.append('"owner.{}" must be text'.format(key))
        extra = sorted(str(key) for key in set(document["owner"]) - OWNER_FIELDS)
        if extra:
            problems.append("{}; field(s) not accepted: {}".format(
                OWNER_FIELDS_PROBLEM, ", ".join(extra)))

    if "description" in document and not isinstance(document["description"], str):
        problems.append('"description" must be text')

    extra = sorted(str(key) for key in set(document) - TOP_FIELDS)
    if extra:
        problems.append("{}; field(s) not accepted: {}".format(
            TOP_FIELDS_PROBLEM, ", ".join(extra)))
    if "metadata" in document:
        metadata = document["metadata"]
        if not isinstance(metadata, dict):
            problems.append('"metadata" must be an object')
        else:
            extra = sorted(str(key) for key in set(metadata) - METADATA_FIELDS)
            if extra:
                problems.append("{}; field(s) not accepted: {}".format(
                    METADATA_FIELDS_PROBLEM, ", ".join(extra)))
            for key in sorted(METADATA_FIELDS):
                if key in metadata and not isinstance(metadata[key], str):
                    problems.append('"metadata.{}" must be text'.format(key))

    if "plugins" not in document:
        problems.append('missing required field "plugins"')
        return problems, notes, 0, differences
    plugins = document["plugins"]
    if not isinstance(plugins, list):
        problems.append('"plugins" must be an array')
        return problems, notes, 0, differences
    if not plugins:
        notes.append('"plugins" is empty')

    base_entries, base_failed = {}, False
    if base_raw is not None:
        base_document, base_entries, problem = _base_entries(base_raw)
        if problem:
            base_entries, base_failed = {}, True
            problems.append(problem)
        else:
            differences.extend(field_differences(document, base_document))

    seen, folders, listed = set(), [], set()
    names = {entry["name"] for entry in plugins
             if isinstance(entry, dict) and isinstance(entry.get("name"), str)}
    for index, entry in enumerate(plugins):
        label = "plugins[{}]".format(index)
        if not isinstance(entry, dict):
            problems.append("{}: an entry must be an object".format(label))
            continue
        name = entry.get("name")
        tied = None
        if "name" not in entry:
            problems.append('{}: missing required field "name"'.format(label))
        elif not isinstance(name, str) or not NAME_RE.fullmatch(name):
            problems.append('{}: "name" must use lowercase letters, digits and single '
                            'hyphens'.format(label))
        else:
            label = "{} ({})".format(label, name)
            if name in seen:
                problems.append('{}: the name "{}" is already used by another entry'.format(
                    label, name))
            seen.add(name)
            tied = name
            owners = project_owners(name, names)
            if owners:
                problems.append("{}: {}".format(label, owners_problem(name, owners)))
        extra = sorted(str(key) for key in set(entry) - ENTRY_FIELDS)
        if extra:
            problems.append("{}: {}; field(s) not accepted: {}".format(
                label, ENTRY_FIELDS_PROBLEM, ", ".join(extra)))
        if "description" in entry and not isinstance(entry["description"], str):
            problems.append('{}: "description" must be text'.format(label))
        if "source" not in entry:
            problems.append('{}: missing required field "source"'.format(label))
        else:
            _check_source(entry["source"], label, problems, tied)
            key = folder_key(entry["source"])
            if key is not None:
                folders.append((label, key, entry["source"]["url"], entry["source"]["path"]))
        # Rule 12: list every difference from the base branch's entry of the
        # same name. A difference is not a problem; the rules above still
        # apply to the entry. A repeated name is listed once, for its first
        # entry; rule 3 refuses the list.
        if (base_raw is not None and not base_failed and tied is not None
                and tied not in listed):
            listed.add(tied)
            differences.extend(entry_differences(tied, entry,
                                                 base_entries.get(tied, _ABSENT)))
    # Rule 13: with or without a base, no two entries share a folder.
    problems.extend(_folder_problems(folders))
    # Rule 12: a removed or renamed entry is listed, field by field.
    for name, base_entry in base_entries.items():
        if name not in seen:
            differences.extend(entry_differences(name, _ABSENT, base_entry))
    return problems, notes, len(plugins), differences


# --------------------------------------------------------------------------
# checksums
# --------------------------------------------------------------------------

def checksum_block(raw):
    """Return the README checksums block for the bytes of a marketplace.json, or None.

    The block holds the sha256 of the file itself and then, for each entry in
    the file's order, its repository, folder and commit. None when the file is
    not valid enough to make the block; check_marketplace reports a problem
    for every such file.
    """
    document, problem = _parse_json(raw)
    if problem or not isinstance(document, dict):
        return None
    plugins = document.get("plugins")
    if not isinstance(plugins, list):
        return None
    rows = []
    for entry in plugins:
        source = entry.get("source") if isinstance(entry, dict) else None
        if not isinstance(source, dict) or source.get("source") != PINNED_SOURCE:
            return None
        name, sha = entry.get("name"), source.get("sha")
        repo = repo_of_url(source.get("url"))
        if (repo is None or check_subdir_path(source.get("path"))
                or not isinstance(name, str) or not NAME_RE.fullmatch(name)
                or not isinstance(sha, str) or not COMMIT_RE.fullmatch(sha)):
            return None
        rows.append("| `{}/{}`, folder `{}` | the `{}` plugin | commit `{}` |".format(
            REPO_OWNER, repo, source["path"], name, sha))
    first = "| `{}` | the marketplace file | SHA-256 `{}` |".format(
        CATALOGUE_NAME, hashlib.sha256(raw).hexdigest())
    return ([CHECKSUMS_BEGIN, "| Source | What it is | Pin |", "|---|---|---|", first]
            + rows + [CHECKSUMS_END])


def sums_line(raw):
    """Return the one line of SHA256SUMS for the bytes of a marketplace.json."""
    return "{}  {}\n".format(hashlib.sha256(raw).hexdigest(), CATALOGUE_NAME)


def _split_readme(text):
    lines = text.split("\n")
    if lines.count(CHECKSUMS_BEGIN) != 1 or lines.count(CHECKSUMS_END) != 1:
        return None
    begin, end = lines.index(CHECKSUMS_BEGIN), lines.index(CHECKSUMS_END)
    if begin > end:
        return None
    return lines[:begin], lines[begin:end + 1], lines[end + 1:]


def check_readme(text, block, base_text=None):
    """Return (problems, differences) of a README text against a checksums block.

    A README whose text outside the block differs from the base README's is
    not a problem; it gives the difference README_DIFFERENCE and then one
    difference for each removed and each added line outside the block (rule 8).
    """
    parts = _split_readme(text)
    if parts is None:
        return ['README: must hold one checksums block: the line "{}" once and, after it, '
                'the line "{}" once'.format(CHECKSUMS_BEGIN, CHECKSUMS_END)], []
    problems, differences = [], []
    if parts[1] != block:
        problems.append("README: the checksums block does not match the marketplace file; "
                        "replace it with the block that --print-checksums prints")
    if base_text is not None:
        base = _split_readme(base_text)
        if base is None:
            problems.append("README: the base README holds no single checksums block to "
                            "compare with")
        elif (parts[0], parts[2]) != (base[0], base[2]):
            # The text before the block and the text after it are compared
            # separately, so a line that moves across the block, or a block
            # that moves, is listed as a removed line and an added line.
            differences.append(README_DIFFERENCE)
            differences.extend(_readme_line_differences(base[0], parts[0]))
            differences.extend(_readme_line_differences(base[2], parts[2]))
    return problems, differences


def _readme_line_differences(base_lines, lines):
    """Return one line for each README line removed or added outside the checksums block."""
    found = []
    matcher = difflib.SequenceMatcher(None, base_lines, lines, autojunk=False)
    for tag, base_start, base_end, start, end in matcher.get_opcodes():
        if tag == "equal":
            continue
        found.extend("README.md: removed line {}".format(_json_text(line))
                     for line in base_lines[base_start:base_end])
        found.extend("README.md: added line {}".format(_json_text(line))
                     for line in lines[start:end])
    return found


def check_sums(body, raw):
    if body != sums_line(raw).encode("ascii"):
        return ['SHA256SUMS: must be the one line "<sha256>  {}" for the marketplace file; '
                "replace it with the line that --print-checksums prints".format(CATALOGUE_NAME)]
    return []


def _read_small(path, what):
    try:
        with open(path, "rb") as handle:
            body = handle.read(MAX_TEXT_BYTES + 1)
    except OSError as error:
        return None, "{}: could not read {}: {}".format(what, path, error)
    if len(body) > MAX_TEXT_BYTES:
        return None, "{}: {} is larger than {} bytes".format(what, path, MAX_TEXT_BYTES)
    return body, None


def _read_text(path, what):
    body, problem = _read_small(path, what)
    if problem:
        return None, problem
    try:
        return body.decode("utf-8"), None
    except UnicodeDecodeError:
        return None, "{}: {} is not UTF-8".format(what, path)


def check_checksums(raw, readme=None, readme_base=None, sums_file=None):
    """Return (problems, differences) of the README and SHA256SUMS files (rule 8)."""
    problems, differences = [], []
    if readme is not None:
        block = checksum_block(raw)
        text, problem = _read_text(readme, "README")
        base_text, base_problem = None, None
        if readme_base is not None:
            base_text, base_problem = _read_text(readme_base, "base README")
        if block is None:
            problems.append("README: the checksums block was not checked, because the "
                            "marketplace file has problems")
        elif problem or base_problem:
            problems.extend(text for text in (problem, base_problem) if text)
        else:
            readme_problems, differences = check_readme(text, block, base_text)
            problems.extend(readme_problems)
    if sums_file is not None:
        body, problem = _read_small(sums_file, "SHA256SUMS")
        problems.extend([problem] if problem else check_sums(body, raw))
    return problems, differences


_CONTROL_RE = re.compile(r"[\x00-\x1f\x7f-\x9f\u2028\u2029]")


def _one_line(text):
    """Show each control character of a text as a \\u escape, so it prints as one line."""
    return _CONTROL_RE.sub(lambda match: "\\u{:04x}".format(ord(match.group())), str(text))


# --------------------------------------------------------------------------
# command line
# --------------------------------------------------------------------------

def run_check(path, out=None, readme=None, readme_base=None, sums_file=None,
              print_checksums=False, base=None):
    out = out or sys.stdout
    print("check_marketplace: {}".format(_one_line(path)), file=out)
    compared, differences = (), []
    try:
        with open(path, "rb") as handle:
            raw = handle.read(MAX_MARKETPLACE_BYTES + 1)
    except OSError as error:
        problems, notes, count = ["could not read the file: {}".format(error)], [], 0
    else:
        base_raw, base_problem = (None, None) if base is None else _read_small(base, "base")
        problems, notes, count, differences = check_marketplace(raw, base_raw)
        problems.extend([base_problem] if base_problem else [])
        sums_problems, readme_differences = check_checksums(raw, readme, readme_base, sums_file)
        problems.extend(sums_problems)
        differences.extend(readme_differences)
        compared = (("base list", base), ("readme", readme), ("base readme", readme_base),
                    ("sums file", sums_file))
        if print_checksums and not problems and checksum_block(raw) is None:
            problems.append("the checksums could not be made from the file")
    for what, checked in compared:
        if checked is not None:
            print("{}: {}".format(what, _one_line(checked)), file=out)
    for difference in differences:
        print("{}{}".format(DIFFERENCE_PREFIX, _one_line(difference)), file=out)
    if base is not None or readme_base is not None:
        print("check_marketplace: {} difference(s) from the base".format(len(differences)),
              file=out)
    for note in notes:
        print("note: {}".format(_one_line(note)), file=out)
    for problem in problems:
        print("problem: {}".format(_one_line(problem)), file=out)
    if problems:
        print("check_marketplace: FAIL, {} problem(s)".format(len(problems)), file=out)
        return 1
    print("check_marketplace: OK, {} plugin(s) checked".format(count), file=out)
    if print_checksums:
        print("checksums block for README.md:", file=out)
        for line in checksum_block(raw):
            print(_one_line(line), file=out)
        print("line for SHA256SUMS:", file=out)
        print(_one_line(sums_line(raw)[:-1]), file=out)
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Check the jposluns plugin marketplace file.", allow_abbrev=False)
    parser.add_argument("path", nargs="?",
                        help="marketplace.json to check (default: the one in this repository)")
    parser.add_argument("--base", metavar="FILE",
                        help="the base branch's marketplace.json: print each difference "
                             "from it (entry name, field, old value, new value) on a line "
                             "that starts with 'difference: '; a new, removed, renamed or "
                             "changed entry and a changed field outside plugins are not "
                             "problems, and every other rule still applies (rule 12)")
    parser.add_argument("--readme", metavar="FILE",
                        help="check the checksums block of this README against the file")
    parser.add_argument("--readme-base", metavar="FILE",
                        help="with --readme: this base README must hold one checksums block; "
                             "when the README differs from it outside the checksums block, "
                             "which is not a problem, print a 'difference: ' line saying so, "
                             "then one for each removed or added line")
    parser.add_argument("--sums-file", metavar="FILE",
                        help="check this SHA256SUMS against the file")
    parser.add_argument("--print-checksums", action="store_true",
                        help="print the README checksums block and the SHA256SUMS line of a "
                             "file that passes; README.md and SHA256SUMS are not checked")
    parser.add_argument("--self-test", action="store_true",
                        help="test the checker itself")
    args = parser.parse_args(argv)
    checked = args.readme or args.readme_base or args.sums_file
    if args.self_test:
        if args.path or checked or args.print_checksums or args.base:
            parser.error("--self-test takes no other argument")
        return self_test()
    if args.readme_base and not args.readme:
        parser.error("--readme-base needs --readme")
    if args.print_checksums and checked:
        parser.error("--print-checksums takes no --readme, --readme-base or --sums-file")
    readme, sums_file = args.readme, args.sums_file
    if args.path is None and not args.print_checksums:
        readme, sums_file = readme or DEFAULT_README, sums_file or DEFAULT_SUMS
    return run_check(args.path or DEFAULT_PATH, readme=readme, readme_base=args.readme_base,
                     sums_file=sums_file, print_checksums=args.print_checksums, base=args.base)


# --------------------------------------------------------------------------
# self-test
# --------------------------------------------------------------------------

_COMMIT = "0123456789abcdef0123456789abcdef01234567"
_COMMIT_B = "fedcba9876543210fedcba9876543210fedcba98"


def _entry(name="alpha", url=None, path="plugin", sha=_COMMIT, **extra):
    source = {"source": "git-subdir",
              "url": url if url is not None else "https://github.com/jposluns/{}.git".format(name),
              "path": path, "sha": sha}
    source.update(extra)
    return {"name": name, "description": "The {} plugin.".format(name), "source": source}


def _doc(*entries):
    return {"name": MARKETPLACE_NAME, "owner": {"name": OWNER_NAME},
            "description": "Test list.", "plugins": list(entries) or [_entry()]}


def _raw(document):
    return json.dumps(document, indent=2).encode("utf-8") + b"\n"


def self_test():
    results = []

    def record(name, passed, detail=""):
        results.append((name, bool(passed), detail))

    def clean(name, document, base=None):
        problems, _, _, _ = check_marketplace(_raw(document),
                                              None if base is None else _raw(base))
        record("accepts " + name, not problems, repr(problems))

    def refused(name, document, fragment, base=None):
        problems, _, _, _ = check_marketplace(
            document if isinstance(document, bytes) else _raw(document),
            None if base is None else _raw(base))
        record("refuses " + name, any(fragment in text for text in problems), repr(problems))

    def listed(name, document, base, expected):
        """A valid change against the base passes, and the list is exactly expected."""
        problems, _, _, differences = check_marketplace(_raw(document), _raw(base))
        record("accepts and lists " + name, not problems and differences == expected,
               repr((problems, differences)))

    clean("a git-subdir entry pinned to a full commit", _doc(_entry()))
    clean("three entries", _doc(_entry("alpha"), _entry("beta", path="plugin/beta"),
                                _entry("gamma", path="gamma")))
    clean("a release tag ref beside sha", _doc(_entry(ref="v1.1.3")))
    clean("a numeric release tag ref", _doc(_entry(ref="2.25.0")))
    clean("the entry opf on the repository opfiles",
          _doc(_entry("opf", url="https://github.com/jposluns/opfiles.git")))

    # Rule 1.
    refused("a byte order mark", b"\xef\xbb\xbf{}", "byte order mark")
    refused("duplicate keys", b'{"name": "a", "name": "b"}', "duplicate key")
    refused("NaN", b'{"name": NaN}', "not valid JSON")
    refused("text that is not UTF-8", b'\xff', "not UTF-8")
    refused("a lone surrogate in a value",
            _raw(_doc()).replace(b'"Test list."', b'"bad \\ud800 text"'), "lone UTF-16 surrogate")
    refused("a lone surrogate in a key",
            _raw(_doc()).replace(b'"description": "Test list."', b'"\\udfff": 1'),
            "lone UTF-16 surrogate")
    clean("a paired surrogate escape (an emoji)",
          json.loads(_raw(_doc()).replace(b'"Test list."', b'"ok \\ud83d\\ude00"')))
    # The top level is level 1, so 19 objects in a field reach level 20.
    def nested(levels, start=b'{"a":', end=b"}"):
        return _raw(_doc()).replace(b'"Test list."', start * levels + b"1" + end * levels)

    refused("a description of 19 nested objects, because it is not text", nested(19),
            '"description" must be text')
    refused("a description of 20 nested objects", nested(20), "nested more than 20 levels deep")
    refused("a description of 20 nested arrays", nested(20, b"[", b"]"),
            "nested more than 20 levels deep")
    refused("a description of 150,000 nested objects", nested(150000),
            "nested more than 20 levels deep")
    refused("a description of 500,000 nested arrays", nested(500000, b"[", b"]"),
            "nested more than 20 levels deep")
    refused("a description of 2,000 nested objects, with a base", nested(2000),
            "nested more than 20 levels deep", _doc())
    record("refuses a base file of 2,000 nested objects",
           check_marketplace(_raw(_doc()), nested(2000))[0] == [BASE_PROBLEM])
    # Rules 2, 3, 10.
    document = _doc()
    document["name"] = "other"
    refused("another marketplace name", document, '"name" must be "jposluns"')
    document = _doc()
    document["owner"] = {"name": "Someone"}
    refused("another owner name", document, "owner.name")
    document = _doc()
    document["owner"]["phone"] = "1"
    refused("an unknown owner field", document, OWNER_FIELDS_PROBLEM)
    document = _doc()
    document["$schema"] = "x"
    refused("an unknown top-level field", document, TOP_FIELDS_PROBLEM)
    document = _doc()
    document["metadata"] = {"version": 1}
    refused("a metadata version that is not text", document, '"metadata.version" must be text')
    refused("a repeated entry name", _doc(_entry(), _entry()), "already used")
    refused("an entry name with capitals", _doc(_entry("Alpha", url=
            "https://github.com/jposluns/alpha.git")), '"name" must use lowercase')
    document = _doc()
    del document["plugins"]
    refused("a list without plugins", document, 'missing required field "plugins"')
    # Rule 4: every other source type is refused.
    for kind, source in (
            ("archive", {"source": "archive", "url": "https://posluns.dev/alpha-plugin-1.0.0.zip",
                         "sha256": "0" * 64}),
            ("github", {"source": "github", "repo": "jposluns/alpha", "sha": _COMMIT}),
            ("url", {"source": "url", "url": "https://github.com/jposluns/alpha.git",
                     "sha": _COMMIT}),
            ("npm", {"source": "npm", "package": "alpha"}),
            ("command", {"source": "command", "command": "true"}),
            ("missing", {"url": "https://github.com/jposluns/alpha.git"})):
        entry = _entry()
        entry["source"] = source
        refused("a {} source".format(kind), _doc(entry), "is not accepted")
    entry = _entry()
    entry["source"] = "./plugins/alpha"
    refused("a relative path source", _doc(entry), "relative path source is not accepted")
    entry = _entry()
    entry["source"] = ["git-subdir"]
    refused("a source that is not an object", _doc(entry), '"source" must be an object')
    refused("one archive entry among good entries",
            _doc(_entry("alpha"), dict(_entry("beta"), source={
                "source": "archive", "url": "https://posluns.dev/beta-plugin-1.0.0.zip",
                "sha256": "0" * 64})), "plugins[1] (beta): source type 'archive'")
    refused("an unknown source field", _doc(_entry(sha256="0" * 64)), "unknown field(s): sha256")
    # Rule 5: one spelling of the url.
    for url in ("jposluns/alpha", "https://github.com/jposluns/alpha",
                "http://github.com/jposluns/alpha.git", "https://gitlab.com/jposluns/alpha.git",
                "https://github.com/other/alpha.git", "https://github.com/jposluns/alpha.git/",
                "https://github.com/jposluns/alpha.git.git", "ssh://github.com/jposluns/alpha.git",
                "https://github.com/jposluns/../alpha.git", "https://github.com/jposluns/.git",
                "https://github.com/jposluns/alpha.git?x=1", 7):
        refused("the url {!r}".format(url), _doc(_entry(url=url)), '"url" is required')
    # Rule 6.
    for path in ("", "/plugin", "../plugin", "plugin/../x", "./plugin", "plugin/", "a//b",
                 "a\\b", "plug in", None, ".git", "plugin/.git", "a/.GIT/b", "...", "a/.../b"):
        refused("the path {!r}".format(path), _doc(_entry(path=path)), '"path"')
    # Rule 6: portable names, as tools/verify_plugin_folder.py applies to zip members.
    for path in ("plugin.", "a/plugin./b", "con", "CON", "plugin/nul", "aux.txt",
                 "a/Com1/b", "lpt9.md", "prn.tar.gz"):
        refused("the non-portable path {!r}".format(path), _doc(_entry(path=path)),
                "ends in a dot" if any(part.endswith(".") for part in path.split("/"))
                else "reserved Windows device name")
    for path in ("plugin", "plugin/auditthis", "console", "nul-x", "com10", "lpt0"):
        clean("the portable path {!r}".format(path), _doc(_entry(path=path)))
    # Rule 7.
    for sha in (None, "main", "v1.1.3", _COMMIT[:12], _COMMIT.upper(), _COMMIT + "0",
                "0" * 64, "0" * 40, 40):
        refused("the sha {!r}".format(sha), _doc(_entry(sha=sha)), '"sha" is required')
    entry = _entry()
    del entry["source"]["sha"]
    refused("an entry with no sha", _doc(entry), '"sha" is required')
    entry = _entry(ref="v1.0.0")
    del entry["source"]["sha"]
    refused("a ref with no sha", _doc(entry), '"sha" is required')
    for ref in ("main", "master", "HEAD", "refs/heads/main", "release", "v1.x", "latest",
                "refs/tags/v1.0.0", "", 1, "v1", "1", "2026", "v1."):
        refused("the ref {!r}".format(ref), _doc(_entry(ref=ref)), '"ref"')
    # Rule 9.
    entry = _entry()
    entry["hooks"] = {}
    refused("an entry with plugin parts of its own", _doc(entry), ENTRY_FIELDS_PROBLEM)
    entry = _entry()
    del entry["source"]
    refused("an entry with no source", _doc(entry), 'missing required field "source"')
    # Rule 11.
    refused("an entry on another project's repository",
            _doc(_entry("alpha", url="https://github.com/jposluns/beta.git")),
            "the repository is the project of the entry (alpha)")
    refused("the entry opf on the repository opf",
            _doc(_entry("opf", url="https://github.com/jposluns/opf.git")),
            "jposluns/opfiles.git")
    refused("an entry opfiles beside the entry opf",
            _doc(_entry("opf", url="https://github.com/jposluns/opfiles.git"),
                 _entry("opfiles")),
            "the entry opf of this list belongs to the project opfiles (ENTRY_PROJECTS), so "
            "an entry named opfiles is not accepted beside it")
    clean("an entry opfiles in a list without the entry opf", _doc(_entry("opfiles")))
    record("ENTRY_PROJECTS holds exactly the mappings that rule 11 and README.md state",
           ENTRY_PROJECTS == {"opf": "opfiles", "aiqt": "guardrails",
                              "aiqt-hooks": "guardrails"}, repr(ENTRY_PROJECTS))
    guardrails_url = "https://github.com/jposluns/guardrails.git"
    aiqt = _entry("aiqt", url=guardrails_url, path="plugin/aiqt")
    hooks = _entry("aiqt-hooks", url=guardrails_url, path="plugin/aiqt-hooks")
    clean("the entry aiqt on the repository guardrails", _doc(aiqt))
    clean("the entry aiqt-hooks on the repository guardrails", _doc(hooks))
    clean("the entries aiqt and aiqt-hooks together on the repository guardrails",
          _doc(aiqt, hooks))
    clean("the entries aiqt-hooks and aiqt together, in the other order", _doc(hooks, aiqt))
    refused("the entry aiqt on the repository aiqt",
            _doc(_entry("aiqt", path="plugin/aiqt")), "jposluns/guardrails.git")
    refused("the entry aiqt-hooks on the repository aiqt-hooks",
            _doc(_entry("aiqt-hooks", path="plugin/aiqt-hooks")), "jposluns/guardrails.git")
    refused("the entry aiqt-hooks on the repository aiqt",
            _doc(_entry("aiqt-hooks", url="https://github.com/jposluns/aiqt.git",
                        path="plugin/aiqt-hooks")), "jposluns/guardrails.git")
    clean("an entry guardrails on the repository guardrails in a list without aiqt or "
          "aiqt-hooks", _doc(_entry("guardrails", path="plugin/guardrails")))
    refused("an entry guardrails on another repository",
            _doc(_entry("guardrails", url="https://github.com/jposluns/aiqt.git")),
            "the repository is the project of the entry (guardrails)")
    would_be = _entry("guardrails", url=guardrails_url, path="plugin/guardrails")
    refused("an entry guardrails beside the entry aiqt", _doc(aiqt, would_be),
            "plugins[1] (guardrails): the entry aiqt of this list belongs to the project "
            "guardrails (ENTRY_PROJECTS), so an entry named guardrails is not accepted "
            "beside it")
    refused("an entry guardrails beside the entry aiqt-hooks", _doc(would_be, hooks),
            "plugins[0] (guardrails): the entry aiqt-hooks of this list belongs to the "
            "project guardrails (ENTRY_PROJECTS)")
    refused("an entry guardrails beside the entries aiqt and aiqt-hooks",
            _doc(aiqt, would_be, hooks),
            "plugins[1] (guardrails): the entries aiqt and aiqt-hooks of this list belong to "
            "the project guardrails (ENTRY_PROJECTS), so an entry named guardrails is not "
            "accepted beside them")
    # Rule 13: no two entries share a folder, and no folder holds another's.
    refused("two entries with the same url and path",
            _doc(aiqt, _entry("aiqt-hooks", url=guardrails_url, path="plugin/aiqt")),
            'plugins[1] (aiqt-hooks): the folder "plugin/aiqt" of '
            'https://github.com/jposluns/guardrails.git is the same folder as the folder '
            '"plugin/aiqt" of https://github.com/jposluns/guardrails.git taken by '
            'plugins[0] (aiqt)')
    refused("two entries with the same url and the path in another letter case",
            _doc(aiqt, _entry("aiqt-hooks", url=guardrails_url, path="Plugin/AIQT")),
            "is the same folder as")
    refused("an entry whose folder lies inside another entry's folder",
            _doc(_entry("aiqt", url=guardrails_url, path="plugin"), hooks),
            '"plugin/aiqt-hooks" of https://github.com/jposluns/guardrails.git lies inside')
    refused("an entry whose folder holds another entry's folder",
            _doc(hooks, _entry("aiqt", url=guardrails_url, path="plugin")),
            "plugins[1] (aiqt): the folder \"plugin\" of "
            "https://github.com/jposluns/guardrails.git holds")
    refused("two entries with the same url and path, without a base and with one",
            _doc(aiqt, dict(hooks, source=dict(hooks["source"], path="plugin/aiqt"))),
            FOLDER_PROBLEM, _doc(aiqt, dict(hooks, source=dict(hooks["source"],
                                                                 path="plugin/aiqt"))))
    clean("two entries on the same path of two repositories",
          _doc(_entry("alpha"), _entry("beta")))
    # Rule 12: a valid change passes and is listed; every other rule still applies.
    base = _doc(_entry("alpha"), _entry("beta"))
    listed("the same commits as the base (no difference)",
           _doc(_entry("alpha"), _entry("beta")), base, [])
    listed("the same entries in another order (no difference)",
           _doc(_entry("beta"), _entry("alpha")), base, [])
    listed("a new commit against the base",
           _doc(_entry("alpha", sha=_COMMIT_B), _entry("beta")), base,
           ['entry "alpha", field source.sha, old "{}", new "{}"'.format(_COMMIT, _COMMIT_B)])
    gamma = _entry("gamma")
    listed("a new entry against the base",
           _doc(_entry("alpha"), _entry("beta"), gamma), base,
           ['entry "gamma", field description, old (none), new "The gamma plugin."',
            'entry "gamma", field name, old (none), new "gamma"',
            'entry "gamma", field source.path, old (none), new "plugin"',
            'entry "gamma", field source.sha, old (none), new "{}"'.format(_COMMIT),
            'entry "gamma", field source.source, old (none), new "git-subdir"',
            'entry "gamma", field source.url, old (none), '
            'new "https://github.com/jposluns/gamma.git"'])
    listed("a changed path against the base",
           _doc(_entry("alpha", path="plugin/other"), _entry("beta")), base,
           ['entry "alpha", field source.path, old "plugin", new "plugin/other"'])
    with_ref = _entry("alpha")
    with_ref["source"]["ref"] = "v1.0.0"
    listed("an added ref against the base", _doc(with_ref, _entry("beta")), base,
           ['entry "alpha", field source.ref, old (none), new "v1.0.0"'])
    listed("a removed ref against the base", _doc(_entry("alpha"), _entry("beta")),
           _doc(with_ref, _entry("beta")),
           ['entry "alpha", field source.ref, old "v1.0.0", new (none)'])
    other_ref = _entry("alpha")
    other_ref["source"]["ref"] = "v1.0.1"
    listed("a changed ref against the base", _doc(other_ref, _entry("beta")),
           _doc(with_ref, _entry("beta")),
           ['entry "alpha", field source.ref, old "v1.0.0", new "v1.0.1"'])
    described = _entry("alpha")
    described["description"] = "Other <b>`x`</b> & more."
    listed("a changed entry description against the base, with ` < > & escaped",
           _doc(described, _entry("beta")), base,
           ['entry "alpha", field description, old "The alpha plugin.", '
            'new "Other \\u003cb\\u003e\\u0060x\\u0060\\u003c/b\\u003e \\u0026 more."'])
    archive_base = _doc(dict(_entry("alpha"), source={
        "source": "archive", "url": "https://posluns.dev/alpha-plugin-1.0.0.zip",
        "sha256": "0" * 64}))
    listed("the move from an archive base entry to git-subdir",
           _doc(_entry("alpha")), archive_base,
           ['entry "alpha", field source.path, old (none), new "plugin"',
            'entry "alpha", field source.sha, old (none), new "{}"'.format(_COMMIT),
            'entry "alpha", field source.sha256, old "{}", new (none)'.format("0" * 64),
            'entry "alpha", field source.source, old "archive", new "git-subdir"',
            'entry "alpha", field source.url, old '
            '"https://posluns.dev/alpha-plugin-1.0.0.zip", '
            'new "https://github.com/jposluns/alpha.git"'])
    listed("a removed entry", _doc(_entry("alpha")), base,
           ['entry "beta", field description, old "The beta plugin.", new (none)',
            'entry "beta", field name, old "beta", new (none)',
            'entry "beta", field source.path, old "plugin", new (none)',
            'entry "beta", field source.sha, old "{}", new (none)'.format(_COMMIT),
            'entry "beta", field source.source, old "git-subdir", new (none)',
            'entry "beta", field source.url, old "https://github.com/jposluns/beta.git", '
            'new (none)'])
    problems, _, _, differences = check_marketplace(
        _raw(_doc(_entry("alpha"), _entry("delta"))), _raw(base))
    record("accepts and lists a renamed entry as one removed and one added entry",
           not problems
           and 'entry "delta", field name, old (none), new "delta"' in differences
           and 'entry "beta", field name, old "beta", new (none)' in differences,
           repr((problems, differences)))
    document = _doc(_entry("alpha"), _entry("beta"))
    document["description"] = "Other."
    document["owner"]["email"] = "jeff@posluns.ca"
    document["metadata"] = {"version": "2"}
    listed("changed fields outside plugins", document, base,
           ['outside plugins, field description, old "Test list.", new "Other."',
            'outside plugins, field metadata.version, old (none), new "2"',
            'outside plugins, field owner.email, old (none), new "jeff@posluns.ca"'])
    no_metadata = _doc(_entry("alpha"), _entry("beta"))
    no_metadata.pop("metadata", None)
    empty_metadata = _doc(_entry("alpha"), _entry("beta"))
    empty_metadata["metadata"] = {}
    listed("an added empty metadata object", empty_metadata, no_metadata,
           ["outside plugins, field metadata, old (none), new {}"])
    listed("a removed empty metadata object", no_metadata, empty_metadata,
           ["outside plugins, field metadata, old {}, new (none)"])
    nested = _doc(_entry("alpha"), _entry("beta"))
    nested["metadata"] = {"version": "1"}
    listed("an empty metadata object that replaced one with fields", empty_metadata, nested,
           ["outside plugins, field metadata.version, old \"1\", new (none)"])
    document = _doc(_entry("alpha"), _entry("beta"))
    document["metadata"] = {"version": "1"}
    numeric = _doc(_entry("alpha"), _entry("beta"))
    numeric["metadata"] = {"version": 1}
    problems, _, _, differences = check_marketplace(_raw(numeric), _raw(document))
    record("refuses and lists a metadata version that became a number",
           any('"metadata.version" must be text' in text for text in problems)
           and differences == ['outside plugins, field metadata.version, old "1", new 1'],
           repr((problems, differences)))
    # Rule 12: the refusals that remain with a base.
    moved = _entry("alpha")
    moved["source"]["url"] = "https://github.com/jposluns/alpha2.git"
    refused("another repository for an entry, with a base", _doc(moved, _entry("beta")),
            "the repository is the project of the entry (alpha)", base)
    refused("a changed sha that is a short id, with a base",
            _doc(_entry("alpha", sha=_COMMIT_B[:12]), _entry("beta")), '"sha" is required',
            base)
    refused("a new entry of another source type, with a base",
            _doc(_entry("alpha"), _entry("beta"), dict(_entry("gamma"), source={
                "source": "github", "repo": "jposluns/gamma", "sha": _COMMIT})),
            "source type 'github' is not accepted", base)
    refused("a new entry with a moving ref, with a base",
            _doc(_entry("alpha"), _entry("beta"), _entry("gamma", ref="main")), '"ref"', base)
    refused("a new entry with plugin parts of its own, with a base",
            _doc(_entry("alpha"), _entry("beta"), dict(_entry("gamma"), hooks={})),
            ENTRY_FIELDS_PROBLEM, base)
    refused("a changed path into the folder of another entry, with a base",
            _doc(aiqt, dict(hooks, source=dict(hooks["source"], path="plugin/aiqt"))),
            FOLDER_PROBLEM, _doc(aiqt, hooks))
    refused("a new entry that repeats a name, with a base",
            _doc(_entry("alpha"), _entry("beta"), _entry("beta", path="other")),
            "already used", base)
    document = _doc(_entry("alpha"), _entry("beta"))
    document["owner"] = {"name": "Someone"}
    refused("a changed owner name, with a base", document, "owner.name", base)
    document = _doc(_entry("alpha"), _entry("beta"))
    document["name"] = "other"
    refused("a changed marketplace name, with a base", document,
            '"name" must be "jposluns"', base)
    document = _doc(_entry("alpha"), _entry("beta"))
    document["$schema"] = "x"
    refused("an added unknown top-level field, with a base", document, TOP_FIELDS_PROBLEM,
            base)
    refused("a base file that cannot be compared", _doc(), "base: the base branch",
            {"plugins": "x"})
    refused("a base file with a repeated entry name", _doc(), "base: the base branch",
            _doc(_entry(), _entry()))

    # Checksums and the command line.
    raw = _raw(_doc(_entry("alpha"), _entry("beta", path="plugin/beta")))
    block = checksum_block(raw)
    record("the checksums block lists the file and each entry",
           block is not None and len(block) == 5 + len(json.loads(raw)["plugins"]) and _COMMIT in block[5]
           and "`jposluns/beta`, folder `plugin/beta`" in block[5], repr(block))
    record("no checksums block for an archive entry",
           checksum_block(_raw(archive_base)) is None)
    with tempfile.TemporaryDirectory() as folder:
        folder = Path(folder)
        market, readme, sums = folder / "m.json", folder / "README.md", folder / "SHA256SUMS"
        market.write_bytes(raw)
        readme.write_text("# T\n\n" + "\n".join(block) + "\n\nEnd.\n", encoding="utf-8")
        sums.write_text(sums_line(raw), encoding="ascii")

        def call(arguments):
            out = io.StringIO()
            try:
                with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
                    got = main(arguments)
            except SystemExit as stop:
                got = "usage error {}".format(stop.code)
            return got, out.getvalue()

        files = [str(market), "--readme", str(readme), "--sums-file", str(sums)]
        got, text = call(files)
        record("command line passes a matching README and SHA256SUMS", got == 0, text)
        got, text = call(files + ["--readme-base", str(readme)])
        record("command line passes a README equal to its base outside the block", got == 0, text)
        base_readme = folder / "base.md"
        base_readme.write_text("# Other\n\n" + "\n".join(block) + "\n", encoding="utf-8")
        got, text = call(files + ["--readme-base", str(base_readme)])
        record("command line passes a README that differs from its base outside the block, "
               "and prints that the README text changed",
               got == 0 and (DIFFERENCE_PREFIX + README_DIFFERENCE + "\n") in text
               and '\ndifference: README.md: removed line "# Other"\n' in text
               and '\ndifference: README.md: added line "# T"\n' in text
               and '\ndifference: README.md: added line "End."\n' in text
               and "5 difference(s) from the base" in text, text)
        base_readme.write_text("# T\n\n" + "\n".join(block) + "\n\nEnd.\n<b>`x`</b> & y\n",
                               encoding="utf-8")
        got, text = call(files + ["--readme-base", str(base_readme)])
        record("command line lists a removed README line with ` < > & escaped",
               got == 0 and '\ndifference: README.md: removed line '
               '"\\u003cb\\u003e\\u0060x\\u0060\\u003c/b\\u003e \\u0026 y"\n' in text
               and "2 difference(s) from the base" in text, text)
        base_readme.write_text("# T\n\nEnd.\n" + "\n".join(block) + "\n", encoding="utf-8")
        moved = folder / "moved.md"
        moved.write_text("# T\n\n" + "\n".join(block) + "\nEnd.\n", encoding="utf-8")
        got, text = call([str(market), "--readme", str(moved), "--sums-file", str(sums),
                          "--readme-base", str(base_readme)])
        record("command line lists each line that moves across the checksums block",
               got == 0 and (DIFFERENCE_PREFIX + README_DIFFERENCE + "\n") in text
               and '\ndifference: README.md: removed line "End."\n' in text
               and '\ndifference: README.md: added line "End."\n' in text
               and "3 difference(s) from the base" in text, text)
        no_block = folder / "no-block.md"
        no_block.write_text("# Other\n", encoding="utf-8")
        got, text = call(files + ["--readme-base", str(no_block)])
        record("command line fails a base README with no checksums block",
               got == 1 and "base README holds no single checksums block" in text, text)
        stale = folder / "stale.md"
        stale.write_text("# Other\n\n" + "\n".join(block).replace(_COMMIT, _COMMIT_B, 1)
                         + "\n", encoding="utf-8")
        got, text = call([str(market), "--readme", str(stale), "--sums-file", str(sums),
                          "--readme-base", str(readme)])
        record("command line fails a checksums block that does not match, with a README base",
               got == 1 and "checksums block does not match" in text
               and DIFFERENCE_PREFIX + README_DIFFERENCE in text, text)
        base_market = folder / "base.json"
        base_market.write_bytes(_raw(_doc(_entry("alpha", sha=_COMMIT_B),
                                          _entry("beta", path="plugin/beta"))))
        got, text = call(files + ["--base", str(base_market), "--readme-base", str(readme)])
        record("command line passes a changed entry with --base and lists it",
               got == 0 and text.count("\n" + DIFFERENCE_PREFIX) == 1
               and ('\ndifference: entry "alpha", field source.sha, old "{}", new "{}"\n'
                    .format(_COMMIT_B, _COMMIT)) in text
               and "1 difference(s) from the base" in text, text)
        odd = _doc(_entry("alpha"), _entry("beta", path="plugin/beta"))
        odd["plugins"][0]["x\ndifference: forged"] = 1
        odd_market = folder / "odd.json"
        odd_market.write_bytes(_raw(odd))
        got, text = call([str(odd_market), "--base", str(market)])
        record("command line prints a field name with a line break on one line",
               got == 1 and "\ndifference: forged" not in text
               and "x\\u000adifference: forged" in text, text)
        got, text = call([str(market), "--print-checksums"])
        record("command line prints the checksums",
               got == 0 and text.endswith(sums_line(raw)) and block[3] in text, text)
        sums.write_text("0" * 64 + "  " + CATALOGUE_NAME + "\n", encoding="ascii")
        got, text = call(files)
        record("command line fails a SHA256SUMS that does not match",
               got == 1 and "SHA256SUMS: must be" in text, text)
        sums.write_text(sums_line(raw), encoding="ascii")
        readme.write_text("# T\n", encoding="utf-8")
        got, text = call(files)
        record("command line fails a README with no block",
               got == 1 and "must hold one checksums block" in text, text)
        old = _raw(archive_base)
        market.write_bytes(old)
        readme.write_text("\n".join([CHECKSUMS_BEGIN, CHECKSUMS_END]) + "\n", encoding="utf-8")
        got, text = call(files)
        record("command line fails an archive list and its README",
               got == 1 and "source type 'archive'" in text
               and "checksums block was not checked" in text, text)
        got, text = call([str(folder / "missing.json")])
        record("command line fails a file that cannot be read",
               got == 1 and "could not read the file" in text, text)
        for arguments in (["--self-test", str(market)], ["--readme-base", str(readme)],
                          ["--print-checksums", "--sums-file", str(sums)],
                          ["--hashes-file", str(sums)]):
            got, text = call(arguments)
            record("command line refuses " + " ".join(arguments[:1]),
                   got == "usage error 2", repr((got, text)))

    failed = [item for item in results if not item[1]]
    for name, passed, detail in results:
        print("{}  {}{}".format("ok  " if passed else "FAIL", name,
                                "" if passed else ": " + detail))
    print("self-test: {} passed, {} failed".format(len(results) - len(failed), len(failed)))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
