# Local document import

This folder is a small mixed-format packet about the Willow Creek neighborhood cooling pilot. It contains Markdown, plain text, HTML, and a text-based PDF. The PDF has selectable text on page 1 and does not require OCR.

Install the project, then import the packet and search its saved sources from the folder where the project is checked out:

```sh
python -m pip install -e .
deep-research import examples/local_import --name willow-creek
deep-research search "willow creek cooling network" --run willow-creek.json
```

The phrase appears in `cooling-pilot.pdf` on page 1. Search returns a local file link, a matching excerpt, and a stable reference. Use the printed `--open` command to inspect the full saved source and its PDF page link. Import and search run locally and do not require an API key.

Import previews supported files, lists the readable and skipped documents, and saves `willow-creek.json` in the current directory. Add `--recursive` to include supported files in subfolders. Search saved collections with `--run` and the JSON file path.

The documents are fictional examples written for this walkthrough.
