## What this pull request does

- [ ] Adds an entry
- [ ] Updates an entry (new release commit)
- [ ] Something else (needs owner review)

Plugin name:
Repository (`https://github.com/jposluns/<project>.git`):
Folder (`path`):
Commit (`sha`, 40 lowercase hex):
Release tag of that commit (for information; the list carries no tag):
Release zip and its published sha256:

## Entry-only checklist

The `marketplace-check` job checks the form of each line below. It cannot
check that the commit is a release or that its folder equals the release zip,
so it fails closed: compared with `main`, only an unchanged entry passes. A new
entry, a removed or renamed entry, and any change to an entry (its `source`,
`url`, `path`, `sha`, `ref` or `description`) fails the job as needing the
owner's review. The owner's approval does not turn the job green: the owner
reviews the change and merges it past the failed check (see "What is checked"
in the README).

- [ ] Only `.claude-plugin/marketplace.json`, the checksums table in
      `README.md` and `SHA256SUMS` changed. The table and the `SHA256SUMS` line
      are the output of
      `python3 -I -B tools/check_marketplace.py --print-checksums`.
- [ ] The change is inside `plugins`. Every field outside it is the same as on
      `main`: the marketplace `name` and `description`, each field of `owner`
      and each field of `metadata`. No entry is removed or renamed.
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
wait for owner review.

After the merge, the owner adds the `jposluns-plugins` row for the merged
marketplace file to https://posluns.dev/hashes.txt by hand (see "Checksums" in
the README). That row is not part of this pull request, and no check enforces
it.
