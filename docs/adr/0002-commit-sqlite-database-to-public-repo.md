# 2. Commit the SQLite database to the public repository

Date: 2026-11-28

## Status

Accepted

## Context

All scraped data and Curation outcomes live in one SQLite file. The repository is public on GitHub.
The data includes Reviewer names (as published on the Platform), review text and Owner Replies.

Options considered:

- **Keep data out of git.** No exposure, but no history or backup of Curation work.
- **Commit a sorted JSONL text snapshot, private repo.** Clean diffs, no public exposure.
- **Commit the SQLite file, public repo.** Simplest; the repo is the whole project.

## Decision

Commit `data/kongsberg.db` directly to the public repository. It is marked `binary` in
`.gitattributes`.

## Consequences

- Pushing publishes Reviewer names and scraped text. This ends the "personal, localhost-only"
  footing for GDPR purposes; it was accepted knowingly. Git history retains every version, so
  removing data later needs a history rewrite.
- The repository grows with every scrape and diffs show nothing useful. GitHub warns on files over
  50 MB and rejects files over 100 MB; past that, the database must move to Git LFS or out of git.
- The database uses SQLite's default rollback journal (not WAL), so the committed file is always
  self-contained.
