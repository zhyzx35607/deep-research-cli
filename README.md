# deep-research-cli

Fetch public web sources from the terminal and turn them into a Markdown research briefing with numbered citations. When no language model is configured, the CLI writes a source digest containing real excerpts from the fetched pages, so every citation points to evidence you can inspect.

## Quick start

Install [uv](https://docs.astral.sh/uv/), then run a research question with one or more starting URLs:

```sh
uv run deep-research research "SQLite WAL tradeoffs" \
  --source https://www.sqlite.org/wal.html \
  --out briefing.md
```

The CLI fetches each source, prints its title, link, and an excerpt in the terminal, then saves `briefing.md` and the accompanying `briefing.md.sources.json` source bundle. Citations such as `[1]` map to the numbered source list and to the fetched text and quote in that JSON bundle.

You can provide more than one `--source` option. If you omit all source URLs, the CLI searches public Wikipedia articles for the topic and fetches matching extracts:

```sh
uv run deep-research research "SQLite write-ahead logging" --out sqlite-wal.md
```

Markdown is the default. Use an `.html` output path to produce HTML, or select a format explicitly:

```sh
uv run deep-research research "SQLite WAL tradeoffs" \
  --source https://www.sqlite.org/wal.html \
  --out briefing.html
```

Use `--bundle path.json` to choose a different source-bundle path.

## Model synthesis (optional)

Without an API key, the CLI uses **source-digest mode**: it reports the fetched source excerpts and links, without presenting model-generated conclusions. To request a synthesized briefing, configure an OpenAI-compatible chat-completions endpoint with these environment variables:

```sh
export OPENAI_API_KEY="your-api-key"
export OPENAI_BASE_URL="https://api.openai.com/v1"  # optional; this is the default
export OPENAI_MODEL="gpt-4o-mini"                   # optional; this is the default
uv run deep-research research "SQLite WAL tradeoffs" \
  --source https://www.sqlite.org/wal.html \
  --out briefing.md
```

The synthesis request includes fetched source text and asks the model to cite factual claims using the matching numbered source references. Use a compatible endpoint and model that support the OpenAI chat-completions API.

## Development

```sh
uv run --with pytest pytest -q
```

The focused tests cover source extraction and citation output. Network access is only needed when running a real research command; the test suite uses local fixtures.

## Compare source claims

Compare the quote-level excerpts in a saved research bundle and export a
Markdown or standalone HTML matrix. Each source cell shows support,
contradiction, uncertainty, mixed evidence, or unanswered coverage. In HTML,
expand a cell to inspect its excerpt.

```sh
deep-research compare examples/renewables-run.json --format html --out /tmp/claims.html
```

Use `--format markdown` (or `md`) for Markdown, and omit `--out` to write the
report to stdout. Compare accepts the `{topic, sources}` JSON bundle produced
by `deep-research research`; source excerpts are read from each source's
`text`, `quote`, or `snippet` field.

Claim grouping uses normalized wording and shared topic terms. The comparison
runs locally and preserves each source sentence as the evidence behind its
matrix cell.

## Export research sources

Preview metadata available in a saved research run, then export the sources as
BibTeX, RIS, or Markdown. Each export writes a companion `<out>.sources.md`
mapping citation keys to the original source IDs, titles, URLs, and identifiers.

```sh
deep-research bibliography preview examples/saved-run.json
deep-research bibliography export examples/saved-run.json --format bibtex --out paper-sources.bib
deep-research bibliography export examples/saved-run.json --format ris --out paper-sources.ris
deep-research bibliography export examples/saved-run.json --format markdown --out paper-sources.md
```

Run files are JSON objects with a `sources` array. Each source may provide an
`id`, `title`, `authors`, `publication_date`, `url`, `identifiers`, and
optional `type` (for example `webpage` to select an electronic RIS record).
Missing authors and dates stay absent. Repeated DOI, URL, or source identities
are exported once under one stable citation key.

Supply a small JSON override keyed by source ID with `--overrides FILE` on
`preview` or `export` to correct metadata without rerunning the research job.
Overrides may contain `title`, `authors`, `publication_date`, `url`, and
`identifiers` fields.

## Build a decision board

Combine a saved research run with alternatives and weighted criteria from a
small JSON file to create an editable local scorecard. The included example
provides a three-option decision, assumptions, and unresolved questions.

```sh
deep-research decision examples/decision_board/saved-run.json \
  --criteria examples/decision_board/criteria.json \
  --out decision-board.html
```

Edit weights, 1–5 ratings, notes, and linked source passages in the board.
Unrated criteria stay out of each weighted score. The browser can download
edits for reopening with `--edits FILE` and export the decision and its
evidence, assumptions, and unresolved questions to Markdown. The example and
browser smoke test are in `examples/decision_board/`.

## Build an event timeline

Extract dated events and supporting quotations from saved source text. Review
the self-contained JSON file, correct event descriptions or dates, then export
without reopening the saved run.

```sh
deep-research timeline examples/event_timeline/saved-run.json \
  --review westhaven-timeline-review.json
deep-research timeline --review westhaven-timeline-review.json \
  --output westhaven-timeline.html
```

Use --format markdown for a Markdown export, or --offline to extract dated
source sentences without a model call. The quickstart and authored source pack
are in examples/event_timeline/.

## Ask about a saved research run

Ask a new question using only the source text already stored in a saved run. The answer links each claim to source passages and says when the saved material does not contain an answer. The interactive mode accepts more questions, reopens cited passages with `open N`, and exports a Markdown transcript.

Install the CLI into a temporary virtual environment, then ask about the included local example:

```sh
export TMPDIR="${TMPDIR:-/tmp}"
uv venv "$TMPDIR/venv"
uv pip install --python "$TMPDIR/venv/bin/python" -e .
export PATH="$TMPDIR/venv/bin:$PATH"

deep-research ask examples/followup/saved-run \
  --question "Which limitations did the sources identify?" \
  --export .smoke/followup.md
```

Omit `--question` to enter interactive mode. Ask a question, use `open 1` (or another cited source number) to inspect its exact passage, and use `export PATH` to save the transcript. Resume an exported transcript with `deep-research ask examples/followup/saved-run --resume .smoke/followup.md`. The example and its answerable and unanswerable questions are documented in [examples/followup/](examples/followup/README.md).

Configure `OPENAI_API_KEY` and, when needed, `OPENAI_BASE_URL` and `OPENAI_MODEL` to use an OpenAI-compatible chat-completions provider. Follow-up mode reads the saved run and makes no source refresh requests.
