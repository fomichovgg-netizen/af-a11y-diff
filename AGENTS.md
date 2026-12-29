# Repository instructions

- Keep the implementation standalone Python with only the standard library.
- Read only the two user-authorized input reports. Do not scan websites, install packages, download tools, or send reports automatically.
- Treat malformed or missing coverage as incomplete. Never equate a failed scan to an empty issue list.
- Preserve exact selector spelling and conservative URL identity. Keep fingerprints deterministic. Count duplicate occurrences.
- Possible moves are hypotheses, not repairs; keep exit code 1 for them.
- Use only synthetic example fixtures. Never include copied production snapshots, credentials or user-specific project data.
- Run python3 -m unittest discover -s tests -v after changes. Keep CLI fixtures and JSON version compatible.
- Cite the upstream Pa11y CI issue; do not imply affiliation. Preserve the project MIT license and all applicable third-party notices.
