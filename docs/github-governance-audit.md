# GitHub Governance Audit

## Purpose

`scripts/audit-github-governance.sh` checks the expected GitHub governance for
`khoshaba-oran-lab/tcd-oran-tb2-ext` and organization Project 1, **Tb2-ext
Software Development**. It covers repository settings, developer access through
the `tb2-ext_develop` team, the `protect-main` ruleset, Project fields, Status
options and the six planned 14-day iterations.

The audit is read-only. It uses only GitHub REST `GET` requests, GraphQL queries
and read-only `gh project` commands. It does not modify repository, organization,
team, ruleset or Project configuration.

## Prerequisites

- Bash on Ubuntu, Zorin OS or a comparable Linux distribution;
- [GitHub CLI (`gh`)](https://cli.github.com/) with active authentication;
- [`jq`](https://jqlang.github.io/jq/);
- permission to read the repository, organization team, repository rulesets and
  organization Project.

Check authentication with:

```bash
gh auth status
```

The authenticated token must have sufficient organization and Project read
access. For a classic personal access token this commonly includes `read:org`
and `read:project`; fine-grained token permissions should grant the equivalent
read access. Follow the organization's token and SSO policies.

## Run the audit

From the repository root:

```bash
bash scripts/audit-github-governance.sh
```

The script recreates `.audit/github-governance/` on every run, prints a concise
report, and exits with status `0` when it finds no required-check failures. It
exits non-zero if a required check fails or a prerequisite/API/JSON-processing
error prevents a reliable audit.

## Result meanings

- `PASS` means the observed value meets the governance baseline.
- `WARN` identifies an intentional gap or a setting that is reported but not
  enforced by this audit. Warnings do not make the command fail.
- `FAIL` means a required setting differs from the baseline or could not be
  verified. One or more failures produce a non-zero exit status.

The final line reports the total number of passed, warned and failed checks.

## Intentionally unenforced settings

Required CI status checks are not currently configured in `protect-main`. The
script reports that as a warning rather than a failure. If status checks are
added later, the script warns that their names, integration IDs and strictness
are outside the current baseline; these details should be added deliberately
once stable CI jobs exist.

The audit also accepts a Project with zero items. It verifies the Project's
governance structure rather than requiring work items. It does not enforce
settings that are not listed in the script's baseline, such as repository web
hooks, Actions permissions, environments, secrets, labels or Project views and
workflows.

## Raw audit JSON

Successful GitHub responses are saved under:

```text
.audit/github-governance/
```

For example, `repository.json`, `ruleset-protect-main.json` and
`project-graphql.json` show the source data used by the checks. Inspect a file
with `jq`, for example:

```bash
jq . .audit/github-governance/project-graphql.json
```

The `.audit/` directory is ignored by Git because it is transient evidence and
may contain organization membership and permission metadata. Authentication
credentials supplied to `gh` are never printed by the script.
