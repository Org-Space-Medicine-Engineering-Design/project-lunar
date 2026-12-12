# Contributing to LUNAR

## Start with the right copy

`main` is the team's working branch. The [Data Challenge tag](https://github.com/Org-Space-Medicine-Engineering-Design/project-lunar/tree/hrp-data-challenge-v1.0.0) points to the original submission record. Label later analyses as post-submission work and keep the tagged results available for comparison.

## Propose a change on GitHub

1. **Fork or sync.** Click **Fork** to make a copy in your account. If you already have a fork, open its `main` branch, then use **Sync fork → Update branch** to bring in the latest shared changes.
2. **Create one branch for one task.** Start it from your updated `main`. Name it for the work, such as `docs/data-source-map` or `fix/bedrest-calcium`.
3. **Edit and commit.** A commit saves your edits with a short message. Check that your branch contains only the intended changes and that everything you added can be shared publicly.
4. **Open a pull request (PR).** If your work took a while, check for upstream updates. If you need to catch up, bring your fork's updated `main` into your task branch. On the PR page, set the **base** to the organization’s `project-lunar` repository and `main` branch. Set the **head** to your fork and your task branch. Check **Files changed** before submitting.
5. **Fill in the PR template.** Open a draft if you want early feedback or the change depends on an open decision. When the work is ready for formal review, select **Ready for review** if it was a draft. Request review from LUNAR lead Hayley Brawley (`@hbrawley19`) in the **Reviewers** panel. If you can't use the panel, mention her in the PR description. Hayley can review the change herself when eligible or request review from another eligible contributor. If Hayley opened the PR, she requests review from someone else.
6. **Respond and revise.** Save requested edits on the same task branch. GitHub adds them to the open PR. Reply to feedback in the PR so the reviewer can see what changed.

Maintainers with write access can create a task branch in the organization repository and open a PR from that branch. The same review requirements apply.

## Show how you checked the change

- Say what changed, why, which files or data it affects, and what you expect to happen. Link any decision or other PR that needs to come first.
- For a data or methods change, run the agreed baseline and your branch on the same inputs when possible. If the change adds or removes inputs, explain the difference. Record commands, inputs, software versions, and results in [docs/validation/](docs/validation/README.md).
- Record agreed data or analysis-handling decisions in the [data decisions log](docs/data-decisions.md). Update [CHANGELOG.md](CHANGELOG.md) when methods, inputs, outputs, or interpretation change.
- Keep baseline results available and label new outputs as post-submission. For changes that affect results, explain which outputs were rebuilt or link the follow-up that will rebuild them. For a documentation-only edit, a source check may be enough.

## Protect the data and the interpretation

- Use only material approved for public sharing. Keep credentials, personal identifiers, and restricted or unpublished protected data out of forks, commits, and PRs.
- Preserve source provenance and access restrictions. Keep raw inputs intact, retain participant-by-phase records, and report missing measurements and how you handled them.
- Describe z-scores and Mahalanobis distances as descriptive comparisons to a reference population. They do not establish a diagnosis, a causal effect, or an operational risk score.

## Review and merge

The author proposes the change. An eligible reviewer checks the edits and validation evidence and records approval in GitHub. The OSMED repository maintainer merges after at least one required approval and resolution of review conversations. When new edits invalidate approval, the updated PR needs a fresh approval. GitHub also requires approval from someone other than the person who made the most recent reviewable push.

For PRs into `main`, authorized maintainers may bypass approval only to clarify existing instructions or document what was included in the original HRP Data Challenge submission.

Small documentation edits can be reviewed asynchronously. Subgroup-specific work can be discussed in its subgroup. Bring changes that affect shared methods, data, outputs, or interpretation to the monthly LUNAR meeting and record the decision and formal approval in the PR.
