# 1. Scrape reviews via Apify despite Platform terms of service

Date: 2026-11-28

## Status

Accepted

## Context

The site needs every Interaction (a Review with an Owner Reply) for every Business in the Kongsberg
area, so that a human can curate the entertaining ones. Finding the rare gems requires the full
review history of each Listing, not a sample.

Options considered:

- **Google Places API (official).** Returns at most 5 reviews per place and its terms forbid
  storing review content long-term. Useless for finding rare gems.
- **Hand-curation / public submissions.** Terms-safe, but cannot find "all" Interactions.
- **Self-built browser scraper (Playwright).** Free, but fragile, gets IP-blocked, and needs
  constant maintenance.
- **Paid scrape providers.** Compared Apify, Outscraper, SerpAPI and DataForSEO on owner-reply
  fields, review caps, incremental fetching, area-polygon discovery and cost (~200k reviews,
  ~3k places): Apify ~$65–125, Outscraper ~$405, SerpAPI ~$75–275 (no "since" filter),
  DataForSEO ~$15 (caps at 4,490 reviews per place, no "since" filter).

All scraping of Google Maps or TripAdvisor breaches those Platforms' terms of service. This was
accepted knowingly for a personal project.

## Decision

Use Apify: `compass/crawler-google-places` for Business discovery per Area and
`compass/google-maps-reviews-scraper` for reviews, later `maxcopell/tripadvisor-reviews` for
TripAdvisor. Run with `personalData` enabled (Reviewer name and review link) and `language=no`,
and store the original `text`, never `textTranslated`.

Apify sits behind a `ReviewSource` adapter so another provider can replace it without touching
ingest, curation or browse code.

## Consequences

- Platform terms are breached; Listings or accounts could in principle be blocked by the Platform,
  and Apify places the legal responsibility for collecting personal data on us.
- Incremental re-runs (newest-first with a start date) keep refresh costs low.
- Deleted reviews are only detected by a full re-fetch of a Listing, not by incremental runs.
- An Owner Reply added later to a Review older than the incremental cut-off is also only picked
  up by a full re-fetch, so run `reviews --full` periodically.
- A full re-fetch only retires Interactions for Listings that returned at least one Review, so a
  truncated or failed run cannot wipe a Listing.
- Actor pricing can change; the CLI estimates cost and asks for confirmation before each run.
- A run that hits its charge limit still ends `SUCCEEDED`. Apify also silently lowers the limit to
  the account's remaining credit (observed on the free plan). The adapter flags such runs as
  truncated by comparing spend with the limit, and ingest then only marks Listings proven complete
  as fetched, so the rest are retried in full.
