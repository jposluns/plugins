# jposluns plugins

This repository is the plugin marketplace for the jposluns projects. It holds one
list, `.claude-plugin/marketplace.json`. Each entry is a folder of the project's
public GitHub repository, pinned to a full release commit. The release zips stay
available as another way to install (see "Other ways to install" below).

## Install

In Claude Code, add the marketplace once:

    /plugin marketplace add jposluns/plugins

Then install a plugin by name:

    /plugin install <name>@jposluns

In ChatGPT or Codex, a workspace adds the marketplace by importing the GitHub
repository `jposluns/plugins`. OpenAI's workspace import reads
`.claude-plugin/marketplace.json`.

## Plugins

The checksums table under "Checksums" below names every plugin in the list.
The `marketplace-check` job keeps that table equal to the list, so this README
holds no other table of plugins. The name of a plugin in that table is the
`<name>` of the install line above.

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
`tools/` from the pull request's branch (see the pull request template). What
the repository's check enforces is that every entry change fails the job as
needing the owner's review; the review itself is required only with the
branch-protection settings below. The `marketplace-check` job fails closed:
compared with the list on `main`, only an unchanged entry passes. A new entry,
a removed or renamed entry, and any change to an entry (its `source`, `url`,
`path`, `sha`, `ref` or `description`) fails the job as needing the owner's
review, and the owner is the code owner of every file.

## What is checked

Every pull request runs the `marketplace-check` job. The job takes its workflow
and `tools/check_marketplace.py` from the base branch, never from the pull
request. It reads the pull request's `.claude-plugin/marketplace.json`,
`README.md` and `SHA256SUMS` as data and runs no file from the pull request.
The checker checks that:

- the list is valid, the marketplace name is `jposluns`, the owner name is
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
- compared with the list on `main`, every entry is unchanged: no entry is
  added, removed or renamed, and each entry equals the entry of the same name
  on `main`, field for field (`description`, and `source` with its `url`,
  `path`, `sha` and `ref`). Any difference needs the owner's review, since the
  checker cannot tell whether a commit is a release, or which folder of it
  passed the gate;
- compared with the list on `main`, every field outside `plugins` is the same:
  the marketplace `name` and `description`, each field of `owner` and each
  field of `metadata`. None is added, removed or changed;
- the checksums table in this README and the `SHA256SUMS` file match the list.

The job passes only when the pull request changes
`.claude-plugin/marketplace.json`, the checksums table in this README and
`SHA256SUMS`, and nothing else, and leaves every entry as it is on `main`. Any
other change needs the owner's review: the job fails for it.
`.github/CODEOWNERS` names the owner as the code owner of every file (`*`),
and by name of
`.github/`, `tools/`, `.claude-plugin/marketplace.json`, `README.md` and
`SHA256SUMS`, and so of the `CODEOWNERS` file itself. That file
alone does not make the owner's review a condition of a merge: the "Require
review from Code Owners" setting of `main` does (see the administrator's
settings below).

Adding, removing or renaming an entry, any change to an entry (another
repository, folder, commit, `ref` or description) and changing a field outside
`plugins` need the owner's review too: the job fails for each of them. The
`main-check` job has no earlier list to compare with, so it does not apply
these rules.

So every release, and every pull request that adds an entry, fails the
required `marketplace-check` job by design, and no approval turns it green.
The owner reviews such a pull request and merges it past the failed check
(an administrator bypass of the branch protection of `main`). That bypass
also skips the checks the job makes for the same merge (the form of the list,
the checksums table, `SHA256SUMS` and the README outside the table) and the
"Require branches to be up to date before merging" setting, so the owner
reads the job's output first: apart from the "needs the owner's review"
lines for the entries the pull request changes, it must show no problem. The
entry-only step runs even when the checker fails, so the output also shows
whether the pull request changes any other file. The `main-check` job runs the
checker again on `main` after the merge.

The job judges a pull request against `main` as it was when the job started,
and nothing starts it again when `main` changes. Updating the branch starts a
new run. Before a bypass merge, the owner checks that the pull request's
branch holds the last commit of `main` and that the output read is from the
run for the last commit of that branch; the bypass does not check this. The
job is green only for a pull request that leaves every entry and every field
outside `plugins` as on `main`: for example one that only reorders the entries
or reformats the list, with the checksums table and `SHA256SUMS` that match
it. The checker does not compare the order of the entries or the formatting
of the file, so such a pull request changes the digest of the list with a
green job; only the owner's review ("Require review from Code Owners", below)
stops its merge. For a green pull request, branch protection enforces that
its branch is up to date when `main` requires the `marketplace-check` job
together with "Require branches to be up to date before merging". The
`main-check` job runs the same checker on `main` after each push to it, and
fails when `main` holds a list, a checksums table or a `SHA256SUMS` that the
checker refuses.

The job takes its workflow and checker from the base branch of the pull
request. A branch other than `main` can hold an older check, so a pull request
against such a branch can pass a check that `main` would fail. Nothing in this
repository can stop that, and no file in this repository turns on a branch
protection setting. The repository administrator must:

- keep `main` the only branch whose `marketplace-check` result is accepted.
  The simple way is to delete every other branch and to allow no new one;
- require the `marketplace-check` job on `main`;
- turn on "Require a pull request before merging" for `main`, and under it
  "Require review from Code Owners".

GitHub's documentation says this of "Require review from Code Owners": a pull
request that changes a file with a code owner is merged only after a code
owner of that file has approved it. Here every file an entry-only pull request
changes has a code owner: the list, this README and `SHA256SUMS`, beside the
files under `.github/` and `tools/`. So with the setting, no pull request that
pins a commit is merged without the owner's approval; the `marketplace-check`
job judges the form, and fails for every new or changed entry. Without the
setting, `CODEOWNERS` only makes GitHub ask the owner for a review, and a
pull request can be merged without that review. The setting has not been
tested on this repository, and this repository does not record which settings
`main` has.

The workflow also runs when a pull request is edited, so that a pull request
whose base branch is changed to `main` is checked again, by the check of
`main`. The next three statements are inferences about GitHub's behaviour.
They have not been tested on this repository:

- GitHub records a job result for the last commit of a pull request, so a
  result from a run against another branch could count for `main`;
- changing the base branch of a pull request starts the `edited` run;
- the result of that run replaces the earlier result for the same commit.

The workflow pins the two actions that it uses, `actions/checkout` and
`actions/setup-python`, to full commit SHAs; the comments beside them name the
version tags (v4 and v5). The job's token can read the repository's contents
and nothing more, and the job uses no secret.

## Checksums

The table gives the SHA-256 of the marketplace file and the repository, folder
and commit of each plugin, as they are at this commit.

<!-- checksums:begin -->
| Source | What it is | Pin |
|---|---|---|
| `.claude-plugin/marketplace.json` | the marketplace file | SHA-256 `4205a467f6f15844466b5388ebecf5bddf1e87bb7152e256ac244bd5f6f13b33` |
| `jposluns/secureconfig`, folder `plugin` | the `secureconfig` plugin | commit `1dbaa49ecca11cf4103a564b11a7833b29912b3b` |
| `jposluns/auditthis`, folder `plugin/auditthis` | the `auditthis` plugin | commit `bb50c084062e27c7050d69ea6e7f387d1a24a16d` |
| `jposluns/cleanlanguage`, folder `cleanlanguage` | the `cleanlanguage` plugin | commit `82d4838b58b3e868aeb3ff303c2e8f91d1918500` |
| `jposluns/guardrails`, folder `plugin/aiqt` | the `aiqt` plugin | commit `d05eff1538e2fb4035f4a6cf9e6ae58c5aa9c899` |
<!-- checksums:end -->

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

To check the marketplace file in a checkout, run `sha256sum --check SHA256SUMS`
from the repository root. Then look for a `jposluns-plugins` row with the same
digest.

Whoever changes the list updates the table and `SHA256SUMS` in the same pull
request. `python3 -I -B tools/check_marketplace.py --print-checksums` prints
both, and the `marketplace-check` job fails when either does not match the list.

## Other ways to install

Each project also publishes its plugin as a release zip, outside this list.
This repository does not check where each project publishes the zip of the
release pinned above. Before the move to
pinned folders, this list named these zips, which show where the three
projects then in the list published their zips at that time (two of them are
of a release older than the one now pinned). The list then held no entry of
the `guardrails` project, so no zip of it is named here:

- SecureConfig 1.1.2: https://secureconfig.ai/downloads/secureconfig-plugin-1.1.2.zip
- AuditThis 2.25.0: https://auditthis.ai/downloads/auditthis-plugin-2.25.0.zip
- CleanLanguage 1.0.18: https://cleanlanguage.ai/downloads/cleanlanguage-plugin-1.0.18.zip

The hashes list holds digests under `release` rows; this repository does not
show that a row exists for each release (see "Checksums"). What a digest covers
depends on the project. For some projects it is the SHA-256 of the release zip.
For some it is the SHA-256 of the release's `SHA256SUMS` file, which lists the
hash of every release file. The head of the list says what each project's
digest covers.

The projects reported that the folder at each pinned commit equals that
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

## Problems

Open an issue in this repository.

## Licence

Apache License 2.0. See `LICENSE`.
