## What this pull request does

- [ ] Adds an entry
- [ ] Updates an entry (new release commit)
- [ ] Something else (fails the `marketplace-check` job; needs the owner's
      override)

A change to `tools/`, `.github/` or any file other than
`.claude-plugin/marketplace.json`, `README.md` and `SHA256SUMS` fails the
required `marketplace-check` job and lands only with the owner's override.
The change that brought in this check (pull request 31, with the commit that
lists entry changes instead of refusing them) lands as one pull request of
that kind, which the owner merges once with the override; it is not split.

Plugin name:
Repository (`https://github.com/jposluns/<project>.git`):
Folder (`path`):
Commit (`sha`, 40 lowercase hex):
Release tag of that commit (for information; the list carries no tag):
Release zip and its published sha256:

## Entry-only checklist

The `marketplace-check` job checks the form of each line below. It cannot
check that the commit is a release or that its folder equals the release zip.
Compared with `main`, a new entry, a removed or renamed entry, any change to
an entry (its `source`, `url`, `path`, `sha`, `ref` or `description`), a
changed field outside `plugins` and a change to the text of `README.md`
outside the checksums table are not refused: the job passes when every other
rule passes, and writes each difference to its job summary: for the list,
one line per field with the entry name, field, old value and new value; for
`README.md`, one line saying that its text changed, then one line for each
removed or added line outside the checksums table. The
checksums table and `SHA256SUMS` must still match the list exactly. When the
list of differences is too long for the job summary, the summary says how
many lines were left out and the job fails. Under the owner's ruling
("option 2"), anyone with write access can merge a pull request that passes,
including one that changes only the text of `README.md` and no entry; see
"Residual risk" in `docs/checks.md`.

- [ ] Only one or more of `.claude-plugin/marketplace.json`, `README.md` and
      `SHA256SUMS` changed, and no other file. The checksums table in `README.md` and the `SHA256SUMS` line
      are the output of
      `python3 -I -B tools/check_marketplace.py --print-checksums`. Any change
      to `README.md` outside the checksums table is described here.
- [ ] Each difference in the job summary is one this pull request means to
      make. A change outside `plugins` (the marketplace `description`, a
      field of `owner` or of `metadata`) and a removed or renamed entry are
      described here.
- [ ] The entry holds only `name`, `description` and `source`, and the source
      is a `git-subdir` source (owner ruling, 2026-12-16) with only `source`,
      `url`, `path` and `sha`.
- [ ] `url` is exactly `https://github.com/jposluns/<project>.git`. The
      project is the entry name, unless `ENTRY_PROJECTS` in
      `tools/check_marketplace.py` gives the entry another one. For an entry
      that `main` already holds, the repository is the one on `main`.
- [ ] `path` is the plugin folder, relative, with no `..`, `.git` or leading
      `/`.
- [ ] `sha` is the full 40-character lowercase commit id of a release of the
      public repository, never a branch, a tag or a short id.
- [ ] `path` has no part that ends in a dot or a space and no reserved
      Windows device name (`CON`, `PRN`, `AUX`, `NUL`, `COM1`-`COM9`,
      `LPT1`-`LPT9`, with or without an extension).
- [ ] The folder at that commit equals the release zip. Run the gate from a
      clone of `main`, passing this pull request's
      `.claude-plugin/marketplace.json` with `--marketplace` (without it, the
      gate reads the list of the clone it runs from, which on `main` holds
      no entry, or the old `sha`, for it). Never run `tools/` from the pull
      request's branch: a pull request can change the gate itself. Paste the
      output of:

      git clone --branch main https://github.com/jposluns/plugins.git plugins
      git clone https://github.com/jposluns/<project>.git checkout
      git -C checkout checkout --detach <sha>
      python3 -I -B plugins/tools/verify_plugin_folder.py --entry <name> \
          --marketplace <this pull request's .claude-plugin/marketplace.json> \
          --checkout checkout --zip <project>-plugin-<version>.zip \
          --zip-sha256 <published sha256>

If a box cannot be ticked, this is not an entry-only pull request. Say why and
wait for the owner.

After the merge, the owner adds the `jposluns-plugins` row for the merged
marketplace file to https://posluns.dev/hashes.txt by hand (see "Checksums" in
`docs/checks.md`). That row is not part of this pull request, and no check enforces
it.
