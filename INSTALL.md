# Run locally / Локальный запуск

Python 3.10+; no extra packages. The repository and complete source archive contain the same CLI, examples and tests. Internet access is only needed to obtain the files, not to compare reports.

## Option A: clone

~~~sh
git clone https://github.com/fomichovgg-netizen/af-a11y-diff.git
cd af-a11y-diff
~~~

## Option B: download and verify

Download the complete [ZIP](https://github.com/fomichovgg-netizen/af-a11y-diff/blob/main/af-a11y-diff.zip) and its [SHA256SUMS](https://github.com/fomichovgg-netizen/af-a11y-diff/blob/main/SHA256SUMS) from the **same snapshot** (or the same release). Open a terminal in the directory containing both files.

Linux: `sha256sum -c SHA256SUMS`. macOS: `shasum -a 256 -c SHA256SUMS`. Windows PowerShell: `Get-FileHash af-a11y-diff.zip -Algorithm SHA256` and compare the hash with the first value in SHA256SUMS. Extract only after the values match, then open the extracted `af-a11y-diff` directory.

## Verify and try the synthetic reports

Run in the directory containing `a11y_diff.py`, `examples/` and `tests/`:

~~~sh
python3 -B -m unittest discover -s tests -v
python3 -B a11y_diff.py examples/before.json examples/after.json
~~~

On Windows, replace `python3` with `py -3` if needed. The test suite must pass. The example deliberately returns exit code 1: one new issue and one disappeared issue, despite equal totals. Compare identical fixtures to see exit 0:

~~~sh
python3 -B a11y_diff.py examples/before.json examples/before.json
~~~

Use your two local Pa11y CI JSON reports with the same scan configuration and all thresholds set to zero. See [README.md](README.md) or [README.ru.md](README.ru.md) for all exit codes and limitations. No scan or upload happens automatically.
