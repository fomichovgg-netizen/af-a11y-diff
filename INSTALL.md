# Run locally

Requires Python 3.10+ and no extra packages. Clone the repository, or download the complete ZIP and verify its SHA-256 against SHA256SUMS before extracting it into a new directory. No installation, network access or account is required to compare two reports.

From the directory that contains a11y_diff.py:

~~~sh
python3 -B -m unittest discover -s tests -v
python3 -B a11y_diff.py examples/before.json examples/after.json
~~~

The example prints one new and one fixed issue. Exit code 1 is expected for this example. See [README.md](README.md) for all exit codes and limitations.
