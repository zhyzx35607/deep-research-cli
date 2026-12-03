# Review a research timeline

Sole owner: W14.

This self-authored example describes a fictional Westhaven Library renewal. Its saved source text includes dated events, an explicitly bounded date range, an undated service detail, and publication dates that differ from the events.

From the repository root, create a review file from the saved run:

```sh
deep-research timeline examples/event_timeline/saved-run.json \
  --review westhaven-timeline-review.json
```

Open the JSON review file and correct event descriptions or dates where needed. Event dates are stored in event_date_start and event_date_end, with the source's original date wording in event_date_text. Source publication dates stay under sources[].publication_date. Re-run the command with an output path to export the reviewed timeline. No sources are fetched or refreshed.

```sh
deep-research timeline --review westhaven-timeline-review.json \
  --output westhaven-timeline.html \
  --format html
```

Use `--format markdown` and a `.md` output path for Markdown. The saved source pack is at [saved-run.json](saved-run.json).

The end-to-end smoke script runs the installed command, asks the configured live model to extract events, edits one proposed event, and verifies the exported order, quotation, and source link:

```sh
python scripts/smoke_event_timeline.py --installed-cli --live-model
```

Configure `OPENAI_API_KEY` and, when needed, `OPENAI_BASE_URL` and `OPENAI_MODEL` as for `deep-research research`.
