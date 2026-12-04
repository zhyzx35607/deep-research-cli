# Search saved source text offline

This example uses two original saved-run JSON files with a small set of short source documents. The `example.org` and `example.net` URLs are illustrative references. The command reads the files on disk and makes no web or model requests.

Install the CLI from the repository, then search one saved run by its file path:

```sh
python -m pip install -e .
deep-research search "the tide leaves a silver line" --run examples/source_search/marsh-notes-2025.json
```

`--run` also accepts a run ID. The filename or JSON `run_id` can identify a run in `--runs-dir`, which defaults to `runs`:

```sh
deep-research search "the tide leaves a silver line" \
  --run estuary-notes-2025 --runs-dir examples/source_search
```

Use `--all-runs` to search the JSON files in a saved-run directory. Filters can be repeated, and domain filters accept a host or its parent domain:

```sh
deep-research search "the tide leaves a silver line" \
  --all-runs --runs-dir examples/source_search --source estuary-log --domain example.net
```

Hits include the saved run ID, source ID, title, URL, matching excerpt, and a stable reference. Use that reference with `--open` to read the full saved source with the match highlighted:

```sh
deep-research search --run estuary-notes-2025 --runs-dir examples/source_search \
  --open 'estuary-notes-2025/estuary-log@0-29'
```

References use zero-based, end-exclusive character offsets. Each hit also prints a ready-to-run command with the saved-run file path.

Select a bounded set of hits and export them as Markdown or JSON:

```sh
deep-research search "the tide leaves a silver line" \
  --all-runs --runs-dir examples/source_search --limit 2 \
  --format markdown --out /tmp/phrase-hits.md

deep-research search "the tide leaves a silver line" \
  --all-runs --runs-dir examples/source_search --limit 2 \
  --format json --out /tmp/phrase-hits.json
```

For phrase search, enclose the words in quotes as shown. Unicode in source text is searched directly. The estuary log repeats the phrase, so separate occurrences can appear as separate ranked hits. The marsh map index has a title and URL but no saved text, and is reported as a source without searchable text. A query such as `"glacier measurement"` has no matches in the saved text and is reported as an empty result.
