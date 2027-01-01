# Start here

For Codex, Claude Code, or any assistant with a local terminal and Python.

1. Read README.md and AGENTS.md. Inspect source and tests before running anything.
2. Confirm that the user wants a local accessibility report comparison. No installation, account, API key or network connection is required by this tool.
3. Use a cloned repository or extracted complete source archive containing `a11y_diff.py`, `examples/` and `tests/`. If any are missing, stop and obtain the complete snapshot instead of inventing or downloading user report data. From that directory, run:
   ~~~sh
   python3 -B -m unittest discover -s tests -v
   python3 -B a11y_diff.py examples/before.json examples/after.json
   ~~~
   The fixture deliberately returns 1: a genuine new visible issue cancels out a disappeared one in the aggregate count.
4. Ask for the two report files if not supplied. Verify that Pa11y CI captured full results (threshold 0, no per-page override), and equivalent conditions. Do not fetch or scan any site without explicit scope.
5. Run the comparison with --format json and explain new, disappeared, unchanged, possible moves, duplicates and uncomparable pages. Do not claim fixes or WCAG compliance from this alone.
6. Ask before changing user files or publishing a report. URL and selector text may contain private data. No data should be uploaded automatically.

If you only have a chat interface, you can explain the procedure and review supplied report text. A repository link does not itself install or execute code.
