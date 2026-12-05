# deep-research-cli

Compare a claim with the sources already stored in a research run. Claim comparison reads saved source text and does not refresh the research.

## Install

```sh
python -m pip install -e .
```

The provider uses an OpenAI-compatible chat-completions endpoint. Set `OPENAI_API_KEY` and, when needed, `OPENAI_BASE_URL`. `OPENAI_MODEL` is optional and defaults to `gpt-6-luna`.

## Compare a claim

Saved runs are JSON objects with a `sources` array. Claim comparison expects string fields for `id`, `title`, `url`, and `text`. Search also accepts sources with metadata but no saved text and reports them separately. See [the example saved run](examples/claim_comparison/run.json).

```sh
deep-research claims path/to/run.json --claim "Do minimum-wage increases reduce employment?"
```

The command prints each source assessment and its exact excerpts with line references. It saves the comparison as `run.claims.json` beside the saved run by default. Source assessments use four labels:

- `supports` when quoted material supports the claim.
- `disputes` when quoted material conflicts with the claim.
- `mixed` when cited passages support and dispute the claim.
- `not-addressed` when the source does not address the claim. Absence of evidence does not count as disagreement.

## Review and export

Reopen the comparison using the same saved run so each character reference can be checked against its source text. Review works offline and does not call the provider.

```sh
deep-research claims path/to/run.json --open path/to/run.claims.json \
  --label source-id=disputes --note 'source-id=Scope caveat reviewed' \
  --comparison path/to/reviewed.json --export path/to/reviewed.md
```

Repeat `--label` or `--note` to review multiple sources. The JSON comparison preserves exact quotes and character/line references. Character offsets are zero-based, with the end offset excluded. The Markdown export includes source titles, links, labels, notes, passages, and references.

## Example sources

The openly available Card–Krueger and Neumark–Wascher abstracts report opposing findings on minimum-wage employment effects. The example README records citations and the differences in study populations and design. Run the comparison with the claim shown in the example README.

## Search saved source text

Search prior research material offline with phrase matching, source/domain filters, and Markdown or JSON export. See the [complete offline search example](examples/source_search/README.md) for two original saved runs, including a source without saved text.

## Export a cited brief

Turn a saved research run into a shareable Markdown or standalone HTML brief without fetching sources again:

```sh
deep-research brief-export examples/brief_export/run.json --format html --output research-brief.html
```

Use `--title` to set the heading, repeat `--section` with `question`, `findings`, `caveats`, or `sources` to select sections, and repeat `--source SOURCE_ID` to limit the cited excerpts. The source appendix is always included so inline citations resolve in the exported file.

## Export citations

Preview saved source metadata, then export BibTeX, RIS for Zotero, or Markdown without rerunning research:

```sh
deep-research bibliography preview examples/bibliography/run.json
deep-research bibliography export examples/bibliography/run.json --format bibtex --out sources.bib
deep-research bibliography export examples/bibliography/run.json --format ris --out sources.ris
deep-research bibliography export examples/bibliography/run.json --format markdown --out sources.md
```

Each export includes a companion Markdown mapping from citation keys to source IDs. Use `--overrides metadata.json` on `preview` or `export` to fill in known metadata. See the [bibliography example](examples/bibliography/README.md).

## Review an event timeline

Turn a saved research run into dated events with supporting quotations. The review file keeps event dates separate from source publication dates and can be corrected before export, without fetching sources again. See the [timeline example](examples/event_timeline/README.md).

```sh
deep-research timeline examples/event_timeline/saved-run.json --review timeline-review.json
```

Edit the review JSON, then export the corrected timeline as Markdown or standalone HTML:

```sh
deep-research timeline --review timeline-review.json --out timeline.html --format html
```

## Development checks

```sh
ruff check .
python -m pytest -q
```
