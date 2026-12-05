# Export a saved run's sources

This saved run contains a scholarly article with authors, date, DOI, and arXiv ID, plus a documentation page whose author and date are unknown. The preview reports available metadata; exports leave those unknown page fields absent.

After installing the package with `python -m pip install -e .`, run:

```sh
deep-research bibliography preview examples/bibliography/run.json
deep-research bibliography export examples/bibliography/run.json --format bibtex --out sources.bib
deep-research bibliography export examples/bibliography/run.json --format ris --out sources.ris
deep-research bibliography export examples/bibliography/run.json --format markdown --out sources.md
```

Each export also writes a companion `sources.<extension>.sources.md` file mapping citation keys to source IDs, titles, and URLs or identifiers. For example, `sources.ris.sources.md` accompanies `sources.ris`.

To add metadata without rerunning research, create an overrides JSON file with verified values, then pass it to either command with `--overrides path/to/overrides.json`. Override entries are keyed by saved source ID and may supply a title, authors, publication date, URL, or identifiers; unknown author and date values remain absent unless you provide them.
