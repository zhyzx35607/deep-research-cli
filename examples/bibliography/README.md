# Export a saved run's sources

The example contains a scholarly article, a documentation page with no author or publication date, and an uncatalogued source with no metadata. Missing authors and titles use stable `Unknown author` and `Untitled source` labels. Missing dates are omitted.

Install the CLI from the repository root:

```sh
python3 -m pip install -e .
```

Preview the available metadata, then print either bibliography format to standard output:

```sh
deep-research bibliography preview examples/bibliography/run.json
deep-research bibliography export examples/bibliography/run.json --format markdown
deep-research bibliography export examples/bibliography/run.json --format bibtex
```

Use `--out` to write a format to a chosen path:

```sh
deep-research bibliography export examples/bibliography/run.json --format markdown --out sources.md
deep-research bibliography export examples/bibliography/run.json --format bibtex --out sources.bib
```

File exports also write a Markdown mapping from citation keys to source IDs. Use `--overrides metadata.json` to add verified titles, authors, publication or access dates, URLs, and identifiers without rerunning research. The existing RIS export remains available with `--format ris`.
