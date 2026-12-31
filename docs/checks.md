# Checks and maintenance

This page is for whoever maintains the list. In the sections below, "this
README" means the [README](../README.md) of this repository, which holds the
checksums table.

## Plugins

The checksums table under "Checksums" in the README names every plugin in the
list. The `marketplace-check` job keeps that table equal to the list. The table
of projects in the README is a guide to the projects; no check compares it with
the list. The name of a plugin in the checksums table is the name in the
install lines of the README. OpenAI's workspace import reads
`.claude-plugin/marketplace.json`.

Every entry is a `git-subdir` source: a folder of
`https://github.com/jposluns/<project>.git` pinned to a full 40-character
commit (owner ruling, 2026-12-16). The `<project>` of an entry is its name,
unless the checker's `ENTRY_PROJECTS` table gives it another project (see
"What is checked"): for example, the `aiqt` plugin is installed as
`aiqt@jposluns`, and its folder is in
`https://github.com/jposluns/guardrails.git`.
The owner's ruling is that each pinned
commit is a release commit and that each release passes the folder-equals-zip
gate, `tools/verify_plugin_folder.py`. That gate is the release owner's tool,
run before the pull request that changes an entry's commit; it is not a check
in this repository, and the checker uses no network and does not run it. The
owner runs the gate from a clone of `main`, passing the pull request's
`.claude-plugin/marketplace.json` with `--marketplace`, and never runs
`tools/` from the pull request's branch (see the pull request template). The
`marketplace-check` job compares the list with the list on `main` and writes
each difference to its job summary: a new entry, a removed or renamed entry,
and any change to an entry (its `source`, `url`, `path`, `sha`, `ref` or
`description`). Such a change passes the job when it passes every other rule
and changes no file other than `.claude-plugin/marketplace.json`, `README.md`
and `SHA256SUMS`. Anyone with write access can then merge it; see "Residual
risk" below.

## What is checked

Every pull request runs the `marketplace-check` job. The job takes its workflow
and `tools/check_marketplace.py` from `main`, never from the pull request. It
reads the pull request's `.claude-plugin/marketplace.json`, `README.md` and
`SHA256SUMS` as data and runs no file from the pull request. The checker checks
that:

- the list is valid, its objects and arrays are nested at most 20 levels deep,
  the marketplace name is `jposluns`, the owner name is
  `Jeff Posluns`, and each plugin name is used once;
- the top level of the list holds only `name`, `owner`, `description`,
  `metadata` and `plugins`, `owner` holds only `name`, `email` and `url`, and
  `metadata` holds only `description` and `version`, so that a pull request
  cannot add a field that no check judges;
- an entry holds only `name`, `description` and `source`, so that it cannot
  carry plugin parts of its own, which the pinned folder does not hold;
- every entry is a `git-subdir` source, with only the fields `source`, `url`,
  `path`, `sha` and `ref`; any other source type is refused (owner ruling,
  2026-12-16). A zip (`archive`) source makes the ChatGPT/Codex workspace
  import fail;
- the `url` is exactly `https://github.com/jposluns/<project>.git`; the `path`
  is a relative folder with forward slashes, with no leading `/`, no empty
  part, no part made only of dots, no `.git` part in any letter case, only
  letters, digits, `.`, `_` and `-` in each part, no part that ends in a dot,
  and no reserved Windows device name (`CON`, `PRN`, `AUX`, `NUL`,
  `COM1`-`COM9`, `LPT1`-`LPT9`, with or without an extension); and `sha` is a
  full 40-character lowercase commit id other than the all-zero id. The list
  holds no `ref`; a `ref`, if present, must have the form of a release tag
  name (an optional `v` and at least two numbers with `.` between them, so not
  a major-version tag such as `v1`), and the checker cannot
  confirm offline that the tag exists or that it names the same commit as
  `sha`. The repository ties an entry to its project: the `auditthis` entry
  cannot point at the repository of another project. The project of an entry
  is its name, unless the checker's `ENTRY_PROJECTS` table gives it another
  one. The table holds exactly three mappings: the `opf` entry belongs to the
  `opfiles` project and takes the repository `jposluns/opfiles`, and the
  `aiqt` and `aiqt-hooks` entries both belong to the `guardrails` project and
  take the repository `jposluns/guardrails`. An entry named after a project
  is refused when the list also holds an entry that the table gives that
  project: an `opfiles` entry is refused beside the `opf` entry, and a
  `guardrails` entry is refused beside the `aiqt` entry or the `aiqt-hooks`
  entry; each passes in a list without those entries. So two entries take the same
  repository only when the table gives both the same project, as it does for
  `aiqt` and `aiqt-hooks`;
- no two entries take the same folder of one repository, and no entry's
  folder lies inside another entry's folder of the same repository (for
  example, `aiqt` in `plugin/aiqt` and `aiqt-hooks` in `plugin/aiqt-hooks`
  pass together, but not both in `plugin/aiqt`, and not one in `plugin` and
  the other in `plugin/aiqt-hooks`). Repository names and folders are
  compared without regard to letter case;
- compared with the list on `main`, every difference is listed, one line
  each, with the entry name, the field, the old value and the new value: a
  new entry, a removed or renamed entry (a renamed entry is listed as removed
  and added), any change to an entry field for field (`description`, and
  `source` with its `url`, `path`, `sha` and `ref`), and any change to a field
  outside `plugins` (the marketplace `description`, each field of `owner` and
  each field of `metadata`; an empty object `{}` added or removed is one
  line). A difference is not a problem: each entry must
  still pass every rule above, and the marketplace `name` and the owner name
  stay fixed. The checker cannot tell whether a commit is a release, or which
  folder of it passed the gate, so the job lists each difference in its job
  summary for whoever reviews the pull request;
- the checksums table in this README and the `SHA256SUMS` file match the list
  exactly. The text of this README outside the checksums table may differ
  from the README on `main`; the checker then prints that the README text
  changed, and then each removed and each added line outside the table. The
  text before the table and the text after it are compared separately, so a
  line that moves across the table, or a table that moves, is listed as a
  removed line and an added line. The README on `main` must hold one
  checksums table to compare with.

The job writes the list of differences, and the lines for a README text
change, to its job summary, in a code block. A value or README line is shown
as JSON, with `` ` ``, `<`, `>` and `&` as `\u` escapes, so it cannot change
how the summary is shown, and every line the checker prints is one line (a
line break or other control character is shown as a `\u` escape). The summary
shows at most 524,288 bytes of difference lines, whole lines in order. When
the list is longer, the summary says how many lines were left out, the full
list stays in the job log, and the job fails, so a list that cannot be shown
in full never passes.

The summary limit and the entry-only step are shell code in the workflow. The
self-tests (`--self-test`) cover only the two Python tools, not that shell
code; it runs only when the workflow runs on GitHub, so those runs are its
only test.

The job's entry-only step passes only when the pull request changes one or
more of `.claude-plugin/marketplace.json`, `README.md` and `SHA256SUMS` and no
other file. The job passes only when that step passes and the checker finds no
problem. A change to any other file, or a pull request that changes no file,
fails the job and needs the owner's override (owner ruling, "option 2").
`.github/CODEOWNERS` names the owner as the code owner of every file, so
GitHub asks the owner for a review of every pull request. The `main-check`
job has no earlier list to compare with, so it lists no difference.

So a release, and a pull request that adds an entry, passes the required
`marketplace-check` job when every rule other than the comparison passes. The
list of differences in the job summary shows what it changes: each line must
be a change the pull request means to make. The entry-only step runs even when
the checker fails, so the output also shows whether the pull request changes
any other file. The `main-check` job runs the checker again on `main` after
the merge.

### Residual risk (owner ruling, "option 2")

The owner ruled: "if the check is messed up, we should fix the check. for now
option 2, and we'll revisit once the right checks are fixed." Option 2, as put
to the owner: valid entry changes pass the required check; changes to the
tools still need the owner's override.

The risk the owner accepted with that ruling: anyone with write access to this
repository can merge a pull request that changes one or more of the list, this
README and `SHA256SUMS`, and no other file, and passes every rule, without the
owner's review. That includes a pull request that changes only the text of
this README and no entry: the entry-only step accepts any of the three files
alone, so such a pull request passes the required check too. The check
cannot tell whether a pinned commit is a release, or whether its folder passed
the release gate. Code-owner review does not stop such a merge: the settings of
`main` ask for no approval, except in the Copilot case under "Settings of
`main`".
The job lists each difference in its job summary for whoever reviews the pull
request; nothing in this repository makes anyone read it. The ruling is to be
revisited once the right checks are fixed.

### How a change lands

This check landed with pull request 31 on 16 December 2026. That pull request
changed `tools/` and `.github/`, so it failed the entry-only step, and the owner
merged it with the override. Every later change to a file other than the three
lands in the same way.

Three rules of the owner, from 31 December 2026:

- a pull request that adds a plugin or moves it to a new version holds the full
  output of the folder check;
- when the required check is passed over, one written line in the pull request
  says who looked, at what, and why;
- the history of this repository is changed only for legal or privacy reasons.

The job judges a pull request against `main` as it was when the job started,
and nothing starts it again when `main` changes. Updating the branch starts a
new run. The settings of `main` require the `marketplace-check` job on a branch
that is up to date. Each run writes its own job summary, which lists the
differences of the commit that run checked. The checker does not compare the
order of the entries or the formatting of the file, so a pull request that only reorders the
entries or reformats the list, with the checksums table and `SHA256SUMS` that
match it, changes the digest of the list with a green job and an empty list
of differences; under the residual risk above, anyone with write access can
merge it. The `main-check` job runs the same checker on `main`
after each push to it, and fails when `main` holds a list, a checksums table
or a `SHA256SUMS` that the checker refuses.

Since 8 December 2025, GitHub takes the workflow file and the checkout of a
`pull_request_target` run always from the default branch, here `main`, whatever
the base branch of the pull request is
([GitHub changelog, 7 November 2025](https://github.blog/changelog/2025-11-07-actions-pull_request_target-and-environment-branch-protections-changes/)).
So an older check on another branch no longer judges a pull request. This is
GitHub's statement; it has not been tested on this repository.

### Settings of `main`

No file in this repository turns on a setting of GitHub. As read on 31 December
2026, the rule set of `main`:

- requires a pull request, with 0 approvals and no review from a code owner; a
  pull request that Copilot opens and that is not attributed to a person needs
  one approval;
- requires that every review thread is resolved;
- requires the `marketplace-check` job, as run by GitHub Actions, on a branch
  that is up to date with `main`;
- allows only squash merges, and refuses force pushes and the deletion of
  `main`;
- lets a repository administrator pass these rules. This is the owner's
  override.

Under the owner's ruling ("option 2", above), a valid entry change passes the
required check, and no other approval is needed for it, except in the Copilot
case above; a change to any other file fails the check and is merged only with
the owner's override. `CODEOWNERS` makes GitHub ask the owner for a review, but
that review is not a condition of the merge.

The settings name the required check only by its job name and GitHub Actions. So
a job of the same name in another workflow could count too. A pull request can
bring such a workflow, also one from a fork, though GitHub can hold its run
until a maintainer approves it. This has not been tested. So before a merge,
look at the list of changed files. A pull request that changes anything under
`.github/` must fail the real check and needs the owner's override, whatever
another result of the same name says. Keep no branch other than `main` longer
than its pull request.

The workflow also runs when a pull request is edited, so that a pull request
whose base branch is changed to `main` is checked again. Two statements about
this are inferences and have not been tested on this repository:

- changing the base branch of a pull request starts the `edited` run;
- the result of that run replaces the earlier result for the same commit.

The workflow pins the two actions that it uses, `actions/checkout` and
`actions/setup-python`, to full commit SHAs; the comments beside them name the
version tags (v4 and v5). The job's token can read the repository's contents
and nothing more, and the job uses no secret.

## Checksums

The table and `SHA256SUMS` are in this repository, beside the list. They show
that a copy of the list is whole. They are not a second channel: one change to
this repository can change the list, the table and `SHA256SUMS` together.

The separate channel is https://posluns.dev/hashes.txt, which is published
apart from this repository:

- Plugin zips are listed there as `release` rows under their artifact name and
  version. This list names no zip, so the `marketplace-check` job does not look
  those rows up, and this repository does not show that a row exists for each
  release. The release owner's gate, `tools/verify_plugin_folder.py`, compares
  a release zip with the pinned folder.
- The marketplace file has rows there under `jposluns-plugins`, each with the
  commit of this repository that it is for. The owner adds a row by hand after
  a change is merged here, and no check enforces it, so the newest marketplace
  file can be without a row.
- A change that brings back an earlier marketplace file, byte for byte, gets no
  row of its own, because the tool that makes the rows refuses a digest that
  is already on another row. The earlier row stays, and a dated comment line
  below the row it follows, which is the highest version at that time, records
  the return. A later row goes directly after the previous row, so it is above
  that comment line.

A marketplace file whose SHA-256 is on a `jposluns-plugins` row is the file
that the owner recorded for the commit shown. A file whose SHA-256 is on no row
is not confirmed by that list.

To check the marketplace file, clone the repository and compare the file with
its checksum:

    git clone -c core.autocrlf=false https://github.com/jposluns/plugins.git
    cd plugins
    sha256sum --check SHA256SUMS

Where `sha256sum` is not found, `shasum -a 256 -c SHA256SUMS` does the same.
The setting keeps the line endings of the file as they are in the repository;
with `core.autocrlf=true` (the Git for Windows default) the check fails. Then
look for a `jposluns-plugins` row with the same digest.

Whoever changes the list updates the table and `SHA256SUMS` in the same pull
request, and the job summary lists the change. `python3 -I -B tools/check_marketplace.py --print-checksums` prints
both, and the `marketplace-check` job fails when either does not match the list.
When a plugin is added, removed or renamed, also update the count, the projects
table, the install lines and the "Use it" table in the README; no check
compares them.

## Other ways to install

SecureConfig, AuditThis and CleanLanguage also publish their plugin as a
release zip, each on its own site, under `/downloads/`, outside this list. The
`aiqt` plugin has no release zip. This repository does not check those zips or
where they stand.

The hashes list holds digests under `release` rows; this repository does not
show that a row exists for each release (see "Checksums"). What a digest covers
depends on the project. For some projects it is the SHA-256 of the release zip.
For some it is the SHA-256 of the release's `SHA256SUMS` file, which lists the
hash of every release file. The head of the list says what each project's
digest covers.

These three projects reported that the folder at their pinned commit equals that
release's zip. `tools/verify_plugin_folder.py` makes that comparison (file
list, executable bits and bytes); this repository holds no record of a run of
it on these releases. The gate accepts only a zip of the plain form its
docstring lists, and refuses anything else with a named error: among other
rules, each member's data area must be consumed exactly (a stored member's
compressed size equals its size; a deflated member's stream ends at the last
byte of its data area and inflates to exactly its size), the next member or
the central directory follows directly, and each member's "version needed to
extract" is 10 or 20 (20 for a deflated member). It compares the folder as a
client with `core.autocrlf=false` checks it out: a client whose git sets
`core.autocrlf=true` (the Git for Windows default) gets CRLF line endings in a
text file that has no fixed `eol` (or `-text`) attribute in `.gitattributes`.
