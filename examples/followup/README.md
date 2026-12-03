# Ask questions about a saved run

This self-authored example contains three short source records about a fictional solar microgrid pilot. It includes documented study limitations and questions the saved material cannot answer. The command reads only this saved text.

Install the CLI in a virtual environment and ask a question with a configured OpenAI-compatible provider:

```sh
deep-research ask examples/followup/saved-run \
  --question "Which limitations did the sources identify?" \
  --export .smoke/followup.md

deep-research ask examples/followup/saved-run \
  --question "How many tonnes of carbon dioxide did the pilot avoid?" \
  --export .smoke/unanswered.md
```

For an interactive session, omit `--question`. Type a follow-up question, then enter `open 1` (or another cited source number) to reopen its relevant passage. Enter `export PATH` to save the Markdown transcript and `quit` to finish. Resume that transcript against the same saved run with `deep-research ask examples/followup/saved-run --resume .smoke/followup.md`.

The included source text supports questions about the pilot's sample size, duration, missing meter data, and cost scope. The records do not state how many tonnes of carbon dioxide the pilot avoided.

Configure `OPENAI_API_KEY` and, when needed, `OPENAI_BASE_URL` and `OPENAI_MODEL` for a compatible `/chat/completions` endpoint.
