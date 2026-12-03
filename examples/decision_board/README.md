# Library energy-upgrade decision

The saved run and three alternatives are self-authored illustrative material. The example criteria include weights, assumptions, and unresolved questions.

From the repository root, build the editable local board with:

```sh
uv run deep-research decision examples/decision_board/saved-run.json \
  --criteria examples/decision_board/criteria.json \
  --out decision-board.html
```

`smoke.py` runs the command and exercises the board in Chromium through Playwright.
