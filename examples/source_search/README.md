# Search saved source text offline

This folder contains two original saved research runs with four short source records. The documents are original field notes, and their `example.org` and `example.net` URLs are illustrative references. One record has metadata but no saved text. Run the commands from the repository root.

Install the CLI once:

```sh
python3 -m pip install -e .
```

Every `deep-research search` command below reads the JSON files on disk. Search needs no API key, model call, or network request.

Search a saved run by its file path:

```sh
deep-research search "the tide leaves a silver line" \
  --run examples/source_search/marsh-notes-2025.json
```

You can also select a run by its `run_id`. Use `--runs-dir` to locate IDs, and use `--all-runs` to search the JSON runs in that directory:

```sh
deep-research search "the tide leaves a silver line" \
  --run estuary-notes-2025 --runs-dir examples/source_search

deep-research search "the tide leaves a silver line" \
  --all-runs --runs-dir examples/source_search
```

Filter the collection by source ID and domain. Both filters can be repeated:

```sh
deep-research search "the tide leaves a silver line" \
  --all-runs --runs-dir examples/source_search \
  --source estuary-log --domain example.net
```

Results show ranked excerpts with the saved run ID, source ID, title, URL, highlighted match, and stable source reference. Each hit includes a ready-to-run `--open` command. This reference opens the full saved source with the matched characters highlighted:

```sh
deep-research search --run estuary-notes-2025 \
  --runs-dir examples/source_search \
  --open 'estuary-notes-2025/estuary-log@0-29'
```

References use zero-based, end-exclusive character offsets. Search the full estuary note to see both occurrences of the phrase as separate hits. Search and export a bounded selection as Markdown or JSON:

```sh
deep-research search "the tide leaves a silver line" \
  --all-runs --runs-dir examples/source_search --limit 2 \
  --format markdown --out /tmp/phrase-hits.md

deep-research search "the tide leaves a silver line" \
  --all-runs --runs-dir examples/source_search --limit 2 \
  --format json --out /tmp/phrase-hits.json
```

The marsh map index is reported under “Sources without saved text.” A phrase absent from saved text reports zero matches while still showing how many text-bearing sources were searched:

```sh
deep-research search "glacier measurement" \
  --run examples/source_search/marsh-notes-2025.json
```
