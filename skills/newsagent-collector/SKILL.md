---
name: newsagent-collector
description: Collect and verify recent AI news within a requested date window across four areas: model releases, research papers and benchmarks, open-source models and tools, and industry product, infrastructure, and policy updates. Use for source-backed reporting with dates, status, and direct links.
---

# AI News Collector

## Rules for every item

- Include only items published or announced inside the requested date window.
  Record the exact date (and time, when the source gives one).
- Use the original source as the source of record and link directly to it.
  Search results, aggregators, and news stories help you discover items but are
  not evidence on their own. If only secondary reporting exists, label the item
  secondary.
- Label status precisely, and only when the source supports it: proposal,
  announced, research preview, API preview, generally available, open-weight,
  shipped, or retired. Do not treat rumors or announced plans as available.
- Attribute capability, benchmark, and performance claims to whoever made them
  unless an independent source confirms them.
- Never infer capability, license, availability, or pricing from a headline or
  search snippet. State uncertainty when a detail is unclear.

For each item report: organization, date, status, what changed, why it matters
to AI practitioners, caveats, and the direct source link.

Use the section below that matches your area.

## Model releases

**Sources:** the provider's announcement, release notes, API documentation, or
model card.

- Confirm the exact model name and publishing organization.
- Record the announcement date separately from preview or general-availability
  dates when they differ.
- Include access conditions and pricing only when explicitly documented.

## Research papers and benchmarks

**Sources:** the paper itself, its publisher or conference page, the lab's
publication page, or the benchmark's official leaderboard.

- Give the title, authors or lab when available, and a direct link.
- Distinguish publication date, preprint upload date, and announcement date.
- Summarize the contribution and its limitations without overstating results.
- Do not present a preprint as peer-reviewed.

## Open-source models, datasets, and tools

**Sources:** the project's official repository, tagged release, model card,
dataset card, or maintainer announcement. Link to the exact release.

- Describe the actual change, not just repository activity.
- Distinguish an official release from a community fork or third-party mirror.
- Check the stated license and usage restrictions before calling anything open
  or commercially usable. Public availability alone does not mean open source.
- Note hardware, inference, or access requirements only when documented.
- Skip routine maintenance updates unless they materially affect AI users.

## Industry: products, infrastructure, and policy

**Sources:** official product announcements and documentation, cloud or
hardware release notes, standards bodies, and government publications.
Reputable reporting may be used when primary evidence is unavailable, labelled
secondary.

- Focus on changes that affect AI practitioners: access to capabilities,
  deployment options, costs, reliability, safety requirements, or legal
  obligations.
- Skip routine corporate news without a clear AI impact.
