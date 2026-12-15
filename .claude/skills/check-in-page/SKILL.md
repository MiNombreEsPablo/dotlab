---
name: check-in-page
description: Launch Dotlab's web UI locally and check a change in a real browser, printing to the test printer (no sticker used). Use to run, start or screenshot the app, or to confirm a UI change works in the page and not only in the tests.
---

# Check a change in the page

The recipe is in AGENTS.md, section "Checking a change in the page"; read it first. In short:

1. Run the tests that cover the change: `.venv/bin/pytest -q` (wraps the Node tests too).
2. Start the dev server in the background on a free port: `.venv/bin/python src/dotlab/web/dev_server.py 8765`.
3. In the browser, open `http://localhost:8765/?printer=test`, wait ~10 s for Pyodide, then use the feature the change is about.
4. Check three things: a screenshot, the status line (`document.getElementById("status")`: its text, and class `error`), and the console (no errors).
5. To try printing, press Print: the test printer shows the job in a dialog. For trouble, reload with `?printer=test:paper` (or `head`, `jam`, `error`, `silent`, `offline`, `slow`). The label is kept across reloads.
6. Stop the server you started (by its task id), and close the tabs you opened.

Never print to a real printer unless the user asks in this conversation: each real print uses a sticker.
