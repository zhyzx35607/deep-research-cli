# Compare energy-upgrade options

This example uses a self-authored synthetic source text about the fictional Westhaven Library. It compares rooftop solar and a community solar subscription against annual bill savings and grid-outage operation. The source text does not establish whether either option operates during an outage, so those cells should be marked Not Found.

Run the installed command with a configured provider:

```sh
deep-research decision-matrix create examples/decision_matrix/saved-run.json \
  --criteria examples/decision_matrix/criteria.json \
  --option "Rooftop solar" \
  --option "Community solar subscription" \
  --matrix westhaven-matrix.json \
  --markdown westhaven-matrix.md \
  --html westhaven-matrix.html
```

Edit the generated JSON to add weights and scores or adjust the findings, then render the reviewed matrix:

```sh
deep-research decision-matrix render westhaven-matrix.json \
  --markdown westhaven-reviewed.md \
  --html westhaven-reviewed.html
```

The smoke check runs this workflow through the installed command, verifies source links against their saved excerpts, edits the matrix, and renders HTML. Its compact two-option/two-criterion example uses four provider requests.

```sh
python scripts/smoke-decision-matrix.py --provider-config "$RESEARCH_PROVIDER_CONFIG"
```

The CLI reads provider settings from `OPENAI_API_KEY` and optional `OPENAI_BASE_URL` and `OPENAI_MODEL`. The smoke script can load the same values from the JSON path supplied with `--provider-config`.
