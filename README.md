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
