# jposluns plugins

The projects of [Jeff Posluns](https://posluns.ca/), and the Claude Code plugin
marketplace that serves plugins for three of them.

Jeff Posluns is an enterprise technology and cybersecurity executive with more
than 30 years across CIO, CISO, and consulting mandates in high-trust, regulated
environments (CGEIT, CISM, CISA, CISSP, ISSAP, ISSMP). The projects are free
resources for AI-assisted work: a governance corpus you can cite or adopt for
your organization, and rules, skills, guides, and methods AI assistants can
follow, with checks that show whether the work is accurate, secure, and
accountable. https://posluns.ca/ lists them all.

In Claude Code, install this marketplace's plugins with the commands below. It
holds one list, `.claude-plugin/marketplace.json`. Each plugin in it is its
project's release zip, pinned by SHA-256.

## Projects

| Project | What it gives you | Site | Repository | Plugin in this marketplace |
|---|---|---|---|---|
| GRC Library | Governance, risk, and compliance documents to cite and adopt, with framework mappings | https://grclibrary.ai/ | [jposluns/grc_library](https://github.com/jposluns/grc_library) | none; install with a prompt |
| AIQT Guardrails | Rules and controls that hold AI assistants to Accuracy, Integrity, Quality, and Trust | https://aiqt.ai/ | [jposluns/guardrails](https://github.com/jposluns/guardrails) | none; install with a prompt |
| Clean Language | Writing rules that strip robotic tone, filler, and jargon from AI output and keep the facts intact | https://cleanlanguage.ai/ | [jposluns/cleanlanguage](https://github.com/jposluns/cleanlanguage) | `cleanlanguage` |
| AuditThis | An audit method and prompts for evidence-based, AI-assisted assessments | https://auditthis.ai/ | [jposluns/auditthis](https://github.com/jposluns/auditthis) | `auditthis` |
| OPFiles | An open standard for keeping a project's operational records as files in its repository, with a drift check | https://opfiles.ai/ | [jposluns/opfiles](https://github.com/jposluns/opfiles) | none; install with a prompt |
| SecureConfig | Hardening guides an AI assistant follows, verifies, and reports on | https://secureconfig.ai/ | [jposluns/secureconfig](https://github.com/jposluns/secureconfig) | `secureconfig` |

The order that [posluns.ca](https://posluns.ca/howto/) gives for setting them
up in a repository is AIQT Guardrails, OPFiles, Clean Language, SecureConfig,
GRC Library, then AuditThis, so that each project builds on the one before it.

## Install from this marketplace

In Claude Code v2.1.275 or later (in a session), or v2.1.292 or later (from your
shell), one command adds this marketplace and installs a plugin. In a session it
may instead open the plugin's details for you to finish the install:

    /plugin install <plugin> --marketplace jposluns/plugins
    claude plugin install <plugin> --marketplace jposluns/plugins

The first line is for a session, the second for your shell. The command reuses
the marketplace if you already added it. In a session before v2.1.339, you
confirm a marketplace you haven't added yet, then choose an install scope in the
plugin's details.

On an older version, add the marketplace once:

    /plugin marketplace add jposluns/plugins

Then install a plugin by name:

    /plugin install <plugin>@jposluns

From your shell, the same commands start with `claude plugin` instead of
`/plugin`. This marketplace serves three plugins: `secureconfig`, `auditthis`
and `cleanlanguage`. The other projects install with a prompt, as their
sections below say.

## GRC Library

https://grclibrary.ai/ · https://github.com/jposluns/grc_library

An open library of governance, risk, and compliance documents you can cite and
adopt for any organization, with the tools to manage it: more than 360
cross-referenced documents across 12 domains, among them security, privacy, and
AI. It is documentation engineered like software, free and open to adopt and
adapt, with tooling for your AI to align and update the documents.

- **What you get:** policies, standards and registers to adopt for governance,
  risk, compliance, security, privacy and AI, with mappings to the common
  frameworks.
- **When to use it:** when you need governance documents or a gap assessment.
- **How to install:** no plugin. Paste the
  [GRC Library prompt](https://posluns.ca/howto/#grclibrary) into your
  development assistant, approve the set of documents it proposes, then give it
  your roles and names to fill in. Do not put real names or contact details in
  a public repository. It keeps the licence notice the documents require. See
  also the
  [adopter guide](https://github.com/jposluns/grc_library/blob/main/.claude/skills/corpus-management/docs/adopter-guide.md);
  the repository's README names `governance/portal.md` as the front door to
  the library.

## AIQT Guardrails

https://aiqt.ai/ · https://github.com/jposluns/guardrails

Rules and controls that hold AI assistants to Accuracy, Integrity, Quality, and
Trust: the assistant says when it checked a claim, when it guessed, and when
work is actually done. Rules for your chat assistant, enforcement controls for
your codebase, summed up on its card as (Accuracy = Integrity = Quality =
Trust) > Progress > Speed > Cost. It installs in development environments,
projects, and popular AI tools.

- **What you get:** the standard the assistant works to, and opt-in hooks that
  block or warn on specific actions. Its tools and hooks need a recent Python 3,
  at the version the site states.
- **When to use it:** once, at the start of a project.
- **How to install:** AIQT Guardrails is not in this marketplace. Paste the
  adoption prompt published at https://aiqt.ai/install/ into your development
  assistant; it installs AIQT without a plugin. Read the plan it proposes, then
  approve or correct it. The skill for chat assistants is on the same page.

## Clean Language

https://cleanlanguage.ai/ · https://github.com/jposluns/cleanlanguage · latest
skill zip at https://github.com/jposluns/cleanlanguage/releases/latest/download/cleanlanguage.zip

Free writing rules that strip robotic tone, filler, and jargon from AI output
while keeping the facts intact: precise, direct, natural AI writing. It installs
once, as a skill or instruction file, in popular AI tools, projects, and
development environments.

- **What you get:** writing rules for documentation, release notes and reports;
  your facts, code and quotations stay as given.
- **When to use it:** once, if the assistant writes prose people rely on.
- **How to install from this marketplace:**

      /plugin install cleanlanguage --marketplace jposluns/plugins

  For chat assistants, see https://cleanlanguage.ai/install/.

## AuditThis

https://auditthis.ai/ · https://github.com/jposluns/auditthis

Know where your project stands: plan, assess, report, remediate. AuditThis is an
audit method and prompts an AI assistant can plan with, execute, and report on
with evidence, against openly published governance, security, privacy, and
quality references, reporting every finding with its evidence. It helps you
prepare for any type of compliance need.

- **What you get:** a planned, evidence-based assessment of your project, in 2
  steps: plan it, then run it. It changes nothing you have not approved.
- **When to use it:** before a release, a handover, or an assurance request.
- **How to install from this marketplace:**

      /plugin install auditthis --marketplace jposluns/plugins

  Then ask "Plan an assessment of this project with auditthis", answer its
  intake questions, review the plan, and run the audit with the audit prompt
  at https://auditthis.ai/prompts/audit/, approving each fix by name. The
  skill is at https://auditthis.ai/install/.

## OPFiles

https://opfiles.ai/ · https://github.com/jposluns/opfiles

Operational records, governed like code. OPFiles is an open standard that keeps
a project's operational records (its backlog, decisions, findings, and work
logs) as files in the repository: the AI writes the machine-readable source in
TOML, a readable page is generated from it, and a required check fails the
build the moment the two disagree.

- **What you get:** operational records with a drift check that runs as a
  commit or CI check. It needs a recent Python 3, at the version the site
  states.
- **When to use it:** once, with AIQT Guardrails or on its own. The AIQT
  adoption prompt includes OPFiles unless you opt out.
- **How to install:** no plugin. Paste the published prompt from
  https://opfiles.ai/adopt/ into your development assistant and approve its
  plan; the assistant checks the download against
  https://posluns.dev/hashes.txt before applying it. Then ask it to make the
  drift check a required commit or CI check.
- **Status:** under active development; check https://opfiles.ai/ for what
  works today.

## SecureConfig

https://secureconfig.ai/ · https://github.com/jposluns/secureconfig

The secure option at every decision. SecureConfig is a guide per service for how
it is exposed (TLS, authentication, MFA, secrets, network access), with a
checklist to verify the result. Your AI assistant follows, verifies, and reports
on the guides, including what it could not test, keeping systems and data more
secure one deployment at a time.

- **What you get:** a guide per service, rules for every service and a
  verification checklist that makes the assistant report what it could not
  verify.
- **When to use it:** at each deployment or change of a service.
- **How to install from this marketplace:**

      /plugin install secureconfig --marketplace jposluns/plugins

  Then submit the audit prompt from https://secureconfig.ai/use/: it audits
  first, lists the gaps, and waits for your approval before it changes
  anything. At each later deployment or change, ask it to apply the matching
  guide from https://secureconfig.ai/llms.txt and run the checklist again.

## Tools built with the projects

- **VendorReplies.ai** (https://vendorreplies.ai/) includes CONAN, an assistant
  persona that drafts replies to cold vendor outreach, so each message gets a
  proportionate answer without costing you attention. Use it as a skill, or as
  an automated agent.
- **NodeKeeper.ai** (coming soon) is open tooling that manages the AI hardware
  you own, keeping models, drivers, and the links between machines consistent.

## More from Jeff Posluns

- Install prompts on posluns.ca for
  [OPFiles](https://posluns.ca/howto/#opfiles) and
  [GRC Library](https://posluns.ca/howto/#grclibrary).
- [Where each project fits in a solution lifecycle](https://posluns.ca/lifecycle/).
- [Prompts](https://posluns.ca/prompts/): prompts for AI assistants, each
  version at its own fixed address with its SHA-256. Among them: token optimization analysis, instruction
  file optimization (now maintained by AIQT Guardrails), design template setup,
  and deployment connectivity diagnostics.
- Books: *Inside the SPAM Cartel*, *Snort Intrusion Detection and Prevention
  Toolkit*, *Hack Proofing Your Wireless Networks* and *SSCP Study Guide*.
- [GitHub](https://github.com/jposluns),
  [LinkedIn](https://www.linkedin.com/in/jposluns) and
  [ORCID](https://orcid.org/0009-0000-7775-2233).

## What these projects do not claim

These projects help you assess, verify, find, remediate and demonstrate. None of
them makes a solution or an organization compliant, secure or complete, and none
replaces a certification, an attestation or legal advice. Each project's site
states its current version, status, scope and limits, and those statements take
precedence over this README.

## Plugins

The checksums table under "Checksums" below names every plugin in the list.
The `marketplace-check` job keeps that table equal to the list. The table of
projects above is a guide to the projects; no check compares it with the list.
The name of a plugin in the checksums table is the `<plugin>` of the install
lines above.

Every entry must be a release zip whose SHA-256 has a row at
https://posluns.dev/hashes.txt. Every entry is one today, and no entry is held.

## What is checked

The `marketplace-check` job runs when a pull request is opened, reopened or
edited, and when commits are pushed to it. The job takes its workflow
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
  carry plugin parts of its own, which no SHA-256 here would cover;
- every entry is a zip source; a repository source is refused, pinned or not.
  The one exception is an entry that the checker's `HELD_ENTRIES` table names
  field for field; the checksums table below lists every held entry as not
  pinned. In a pull request an entry is held only when the base branch holds
  the same entry, field for field: a held entry is not added, and an entry
  that the base branch holds as a zip does not become held again;
- a zip source is an https URL on a known host, its file name is
  `<project>-plugin-<version>.zip`, and its SHA-256 matches the one
  `release` row for that artifact and version at
  https://posluns.dev/hashes.txt. The file name ties an entry to its project:
  the `auditthis` entry cannot point at the zip of another project. Zips are
  named after the project. The project of an entry is its name, unless the
  checker's `ENTRY_PROJECTS` table gives it another one: the `opf` entry
  belongs to the `opfiles` project and takes `opfiles-plugin-<version>.zip`.
  An entry named after a project is refused when the list also holds an entry
  that the table gives that project, so two entries never take the same
  project's zip: an `opfiles` entry is refused beside the `opf` entry, and
  passes in a list without it;
- compared with the list on the base branch, no entry is removed or renamed,
  the zip of an entry stays on the host that it has on the base branch, and its
  version is not lower than the version on the base branch. A new entry may use
  any known host;
- compared with the list on the base branch, every field outside `plugins` is
  the same: the marketplace `name` and `description`, each field of `owner`
  and each field of `metadata`. None is added, removed or changed;
- the checksums table in this README and the `SHA256SUMS` file match the list,
  and the text of this README outside the checksums table is the same as on
  the base branch.

The job passes only when the pull request changes
`.claude-plugin/marketplace.json`, the checksums table in this README and
`SHA256SUMS`, and nothing else. Any other change needs the owner's review: the
job fails for it. `.github/CODEOWNERS` names the owner as the code owner of
`.github/` and `tools/`, and so of the `CODEOWNERS` file itself. That file
alone does not make the owner's review a condition of a merge: the "Require
review from Code Owners" setting of `main` does (see the administrator's
settings below).

Removing or renaming an entry, moving an entry to another host, going back to
an earlier version, making an entry held and changing a field outside
`plugins` need the owner's review too: the job fails for each of them. The
`main-check` job has no earlier list to compare with, so it does not apply
these rules.

The job judges a pull request against its base branch as it was when the job
started, and nothing starts it again when the base branch changes. So a pull
request is merged only when its branch holds the last commit of its base
branch and the job is green for the last commit of that branch. Updating the
branch starts a new run. Branch protection enforces this when `main` requires
the `marketplace-check` job together with "Require branches to be up to date
before merging"; without that setting it is a step for whoever merges. The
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
owner of that file has approved it. Here the files with a code owner are the
ones under `.github/` and `tools/`. The setting adds nothing for the list, this
README and `SHA256SUMS`, which have no code owner; the `marketplace-check` job
judges those. Without the setting, `CODEOWNERS` only makes GitHub ask the owner
for a review, and a pull request can be merged without that review. The
setting has not been tested on this repository, and this repository does not
record which settings `main` has.

The workflow also runs when a pull request is edited. That is meant to check a
pull request again, by the check of `main`, when its base branch is changed to
`main`. The next three statements are inferences about GitHub's behaviour.
They have not been tested on this repository:

- GitHub records a job result for the last commit of a pull request, so a
  result from a run against another branch could count for `main`;
- changing the base branch of a pull request starts the `edited` run;
- the result of that run replaces the earlier result for the same commit.

The workflow names the two actions that it uses, `actions/checkout` and
`actions/setup-python`, by commit SHA, with the version tag (v4 and v5) in a
comment beside each. The job's token can read the repository's contents and
nothing more, and the job uses no secret.

Each row of the hashes list gives one digest. No check enforces that a release
has a row, so a missing row does not show that no release was made. What the
digest covers depends on the project. For some projects it is the SHA-256 of
the release zip. For some it is the SHA-256 of the release's `SHA256SUMS` file.
The head of the list says what each project's digest covers. To check a
download yourself, compare as the project's install page says.

## Checksums

The table gives the SHA-256 of the marketplace file and of each plugin zip, as
they are at this commit. A held entry has no zip, and the table lists it as not
pinned.

<!-- checksums:begin -->
| File | What it is | SHA-256 |
|---|---|---|
| `.claude-plugin/marketplace.json` | the marketplace file | `9a1da437c43c2d838705ad38668470f2f90c6ccbbfc0c8964247589d3a995b45` |
| `secureconfig-plugin-1.1.2.zip` | the `secureconfig` plugin | `1ddd6b1bb61302205fa169613b5df2a439493be3036ca4efc3a9c211d1407083` |
| `auditthis-plugin-2.25.0.zip` | the `auditthis` plugin | `12f861fb9bdc9600d8c445fe4bc0bbb6f3978fbd0ceef5da5135f87ecf1afb0f` |
| `cleanlanguage-plugin-1.0.18.zip` | the `cleanlanguage` plugin | `c652be9a37e7632819d231593782d95ad048c0410247f9cfe1e0e62451bf881a` |
<!-- checksums:end -->

The table and `SHA256SUMS` are in this repository, beside the list. They show
that a copy of the list is whole. They are not a second channel: one change to
this repository can change the list, the table and `SHA256SUMS` together.

The separate channel is https://posluns.dev/hashes.txt, which is published
apart from this repository:

- A plugin zip has a `release` row there under its artifact name and version.
  The `marketplace-check` job fails for an entry whose zip has no such row.
- The marketplace file has rows there under `jposluns-plugins`, each with the
  commit of this repository that it is for. The owner adds a row by hand after
  a change is merged here, and no check enforces it, so the newest marketplace
  file can be without a row.
- A change that brings back an earlier marketplace file, byte for byte, gets no
  row of its own, because a digest is listed on one row only. The earlier row
  stands, and a comment line below the `jposluns-plugins` rows gives the date
  and the commit of the return.

A marketplace file whose SHA-256 is on a `jposluns-plugins` row is the file
that the owner recorded for the commit shown. A file whose SHA-256 is on no row
is not confirmed by that list. A match does not cover any plugin you get
through that file; each plugin zip is pinned by its own SHA-256 in the list.

To check the marketplace file in a checkout, run `sha256sum --check SHA256SUMS`
from the repository root. Then look for a `jposluns-plugins` row with the same
digest.

Whoever changes the list updates the table and `SHA256SUMS` in the same pull
request. `python3 -I -B tools/check_marketplace.py --print-checksums` prints
both, and the `marketplace-check` job fails when either does not match the list.

## Problems

Open an issue in this repository.

To report a security vulnerability in any of the projects or sites, email
jeff@posluns.ca, encrypted if you wish with the OpenPGP key at
https://posluns.ca/security/pgp-key.txt. The policy, with what to expect, is at
https://posluns.ca/security/.
