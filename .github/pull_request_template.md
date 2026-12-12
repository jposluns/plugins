## What this pull request does

- [ ] Adds an entry
- [ ] Updates an entry (new version)
- [ ] Something else (needs owner review)

Plugin name:
Source (zip URL):
Release link:

## Entry-only checklist

The `marketplace-check` job checks every line of this list, and fails when one
does not hold.

- [ ] Only `.claude-plugin/marketplace.json`, the checksums table in
      `README.md` and `SHA256SUMS` changed. The table and the `SHA256SUMS` line
      are the output of
      `python3 -I -B tools/check_marketplace.py --print-checksums`.
- [ ] The change is inside `plugins`. Every field outside it is the same as on
      `main`: the marketplace `name` and `description`, each field of `owner`
      and each field of `metadata`. No entry is removed or renamed.
- [ ] The entry holds only `name`, `description` and `source`, and the source
      is an archive source (owner ruling D-164).
- [ ] The archive source is an https URL on an allow-listed host. Its file name
      is `<project>-plugin-<version>.zip`, and its `sha256` equals the one
      `release` row for that artifact and version in
      https://posluns.dev/hashes.txt.
      The project is the entry name, unless `ENTRY_PROJECTS` in
      `tools/check_marketplace.py` gives the entry another one (owner ruling,
      2026-12-12: zips are named after the project). An entry named after a
      project is refused when the list also holds an entry that
      `ENTRY_PROJECTS` gives that project: an `opfiles` entry is refused beside
      the `opf` entry, and passes in a list without it.
- [ ] For an entry that `main` already holds as a zip: the host of the URL is
      the one on `main`, and the version is not lower than the one on `main`.

If a box cannot be ticked, this is not an entry-only pull request. Say why and
wait for owner review.

After the merge, the owner adds the `jposluns-plugins` row for the merged
marketplace file to https://posluns.dev/hashes.txt by hand (see "Checksums" in
the README). That row is not part of this pull request, and no check enforces
it.
