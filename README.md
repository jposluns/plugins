# jposluns plugins

The projects of [Jeff Posluns](https://posluns.ca/), and the Claude Code plugin
marketplace that serves plugins for four of them.

The projects are resources for AI-assisted work: a governance corpus you can
cite or adopt for your organization, and rules, skills, guides, and methods AI
assistants can follow, with checks that show whether the work is accurate,
secure, and accountable.

## Projects

| Project | What it gives you | Plugin here |
|---|---|---|
| [AIQT](https://aiqt.ai/) | Rules and controls that hold AI assistants to Accuracy, Integrity, Quality, and Trust | `aiqt` |
| [OPFiles](https://opfiles.ai/) | An open standard for keeping a project's operational records as files in its repository, with a drift check | none; OPFiles is [being prepared for release](https://opfiles.ai/install/). Please do not start a store with the copy on GitHub before then |
| [CleanLanguage](https://cleanlanguage.ai/) | Writing rules that strip robotic tone, filler, and jargon from AI output and keep the facts intact | `cleanlanguage` |
| [SecureConfig](https://secureconfig.ai/) | Hardening guides an AI assistant follows, verifies, and reports on | `secureconfig` |
| [GRCLibrary](https://grclibrary.ai/) | Governance, risk, and compliance documents to cite and adopt, with framework mappings | none; [install with a prompt](https://posluns.ca/howto/#grclibrary) |
| [AuditThis](https://auditthis.ai/) | An audit method and prompts for evidence-based, AI-assisted assessments | `auditthis` |
| [VendorReplies](https://vendorreplies.ai/) | An assistant persona that drafts replies to cold vendor outreach | none; see its site |

The first six are in the order that [posluns.ca](https://posluns.ca/howto/)
gives for setting them up in a repository, so that each project builds on the
one before it.

## Install a plugin

Type these commands in a Claude Code session, one at a time.

1. Add this marketplace once:

       /plugin marketplace add jposluns/plugins

2. Type the line of the plugin you want:

       /plugin install aiqt@jposluns
       /plugin install cleanlanguage@jposluns
       /plugin install secureconfig@jposluns
       /plugin install auditthis@jposluns

3. If the plugin's details open, finish the install there. Then start a new
   session.

From your shell, the same commands start with `claude plugin` instead of
`/plugin`.

To turn auto-update for a plugin on or off, type `/plugin`, open Marketplaces,
then jposluns. If you see no switch there, auto-update may be off or managed on
this computer. The switch counts for all plugins from jposluns, and a new
version can run new things on your computer.

In ChatGPT or Codex, a workspace adds the marketplace by importing the GitHub
repository `jposluns/plugins`.

## Use it

| Plugin | When to use it | First step |
|---|---|---|
| `aiqt` | Once, at the start of a project | Start a session: the plugin loads the core rules by itself. It needs Python 3.14 or newer; see its [install page](https://aiqt.ai/install/) |
| `cleanlanguage` | When the assistant writes prose people rely on | Ask your assistant to draft, rewrite, proofread, adapt, or audit a text |
| `secureconfig` | At each deployment or change of a service | Submit the [audit prompt](https://secureconfig.ai/use/): it audits first, lists the gaps, and waits for your approval before it changes anything |
| `auditthis` | Before a release, a handover, or an assurance request | Ask "Plan an assessment of this project with auditthis", answer its questions, review the plan, then run the [audit prompt](https://auditthis.ai/prompts/audit/) |

## Check a download

Each plugin in the list is a folder of its project's public GitHub repository,
pinned to a full commit. To check the list in this repository:

1. Get the repository and compare the file with its checksum:

       git clone -c core.autocrlf=false https://github.com/jposluns/plugins.git
       cd plugins
       sha256sum --check SHA256SUMS

   The answer is `.claude-plugin/marketplace.json: OK`. If `sha256sum` is not
   found, as on some Macs, write `shasum -a 256 -c SHA256SUMS` in its place.

2. Look for the same digest in a `jposluns-plugins` row at
   https://posluns.dev/hashes.txt, which is published apart from this
   repository. A row can follow a little later than a change of the list.

SecureConfig, AuditThis and CleanLanguage also publish their plugin as a
release zip. To check a zip, look for its `release` row in the same hashes
list. The head of that list says what each project's digest covers.

A missing row is not a mismatch. If a checksum does not match, do not install
from that copy. Check first what the digest covers, then get a fresh copy and
compare again. If it still does not match, do not use it, and report it
privately, by email or with the private form; see [Help](#help).

## Checksums

The table gives the SHA-256 of the marketplace file and the repository, folder
and commit of each plugin, as they are at this commit.

<!-- checksums:begin -->
| Source | What it is | Pin |
|---|---|---|
| `.claude-plugin/marketplace.json` | the marketplace file | SHA-256 `df7732fdf717ef9805e182b67f2cca61aa3172adc9cbdec1fe0cb8aecea3eaaf` |
| `jposluns/secureconfig`, folder `plugin` | the `secureconfig` plugin | commit `7323cb13542550280a056d0b66425ba59855a93b` |
| `jposluns/auditthis`, folder `plugin/auditthis` | the `auditthis` plugin | commit `bd64a3e7d0909beaf94a346ddc5a4c9ac8fb93f3` |
| `jposluns/cleanlanguage`, folder `cleanlanguage` | the `cleanlanguage` plugin | commit `82d4838b58b3e868aeb3ff303c2e8f91d1918500` |
| `jposluns/guardrails`, folder `plugin/aiqt` | the `aiqt` plugin | commit `01c8e712d349bd44b06aae3bb81d04f705bec1fb` |
<!-- checksums:end -->

For maintainers: [what is checked, the residual risk, and how a change
lands](docs/checks.md).

## Help

[Open an issue](https://github.com/jposluns/plugins/issues) in this repository.
Issues are public, so leave out anything private.

Changes from others are welcome as pull requests, except to the three files of
the list, `.claude-plugin/marketplace.json`, `README.md` and `SHA256SUMS`: for
those, open an issue with your idea. The check `marketplace-check` fails by
design on a pull request that changes any other file; the lead maintainer
decides. An accepted pull request is merged here on GitHub, so your name stays
on it.

To report a security vulnerability in any of the projects or sites, email
jeff@posluns.ca, encrypted if you wish with the OpenPGP key at
https://posluns.ca/security/pgp-key.txt. For this repository you can also use
GitHub's [private report form](https://github.com/jposluns/plugins/security/advisories/new).
The policy, with what to expect, is at https://posluns.ca/security/.

## What these projects do not claim

These projects help you assess, verify, find, remediate and demonstrate. None of
them makes a solution or an organization compliant, secure or complete, and none
replaces a certification, an attestation or legal advice.

## More from Jeff Posluns

Jeff Posluns is an enterprise technology and cybersecurity executive with more
than 30 years across CIO, CISO, and consulting mandates in high-trust, regulated
environments.

- [Where each project fits in a solution lifecycle](https://posluns.ca/lifecycle/)
- [Prompts](https://posluns.ca/prompts/) for AI assistants, each version at its
  own fixed address with its SHA-256
- [GitHub](https://github.com/jposluns),
  [LinkedIn](https://www.linkedin.com/in/jposluns) and
  [ORCID](https://orcid.org/0009-0000-7775-2233)

## Licence

Apache License 2.0. See `LICENSE`.
