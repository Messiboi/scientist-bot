# Untrusted Repository Security

All external scientific repositories are treated as **untrusted input**.

## Threat Controls Implemented (Milestone 3)

| Threat | Control |
| --- | --- |
| Shell injection via URL or ref | `subprocess.run(..., shell=False)` with explicit argument arrays, `--` separators, strict URL/ref regexes, leading `-` rejected |
| Arbitrary Git host / `file://` SSRF | Allowlist `https://github.com/<owner>/<repo>[.git]` only; rejects embedded credentials, ports, query, fragment |
| Malicious Git hooks / filters / LFS | `-c core.hooksPath=/dev/null`, `-c core.symlinks=false`, `-c protocol.file.allow=never`, `-c filter.lfs.smudge=`, `GIT_LFS_SKIP_SMUDGE=1`, `GIT_CONFIG_NOSYSTEM=1`, `GIT_TERMINAL_PROMPT=0` |
| Symlink traversal & submodule escapes | `git ls-tree` skips mode `120000` (symlinks) and `160000` (submodules); local scanner skips symlinks without following |
| Repository bombs / disk exhaustion | Pre-materialization limits: `max_files=500`, `max_file_bytes=2 MiB`, `max_total_bytes=25 MiB`, `timeout_seconds=120` |
| Malicious `setup.py` / `.sh` / `.ipynb` | Never imported, executed, evaluated, or installed; Python uses `ast.parse` + `ast.literal_eval` only; notebooks parsed as inert JSON |
| Unsafe YAML deserialization | Uses `yaml.safe_load` only; unsafe tags raise `ConfigParseError` |
| INI interpolation tricks | Uses `configparser.ConfigParser(interpolation=None)` |
| Overwriting prior snapshots | Refuses to overwrite existing destination directories or run IDs |

## Proof by Automated Testing

- `tests/test_config_parsers.py` writes a sentinel-creating payload inside
  Python code and a Jupyter notebook cell and asserts the sentinel file never
  appears; also tests unsafe YAML tag rejection (`!!python/object/apply`).
- `tests/test_reconciliation.py` plants malicious `setup.py` and `install.sh`
  scripts, a symlink to `/etc/hosts`, a Git LFS pointer, and an oversized file,
  verifying zero execution, skipped symlink/oversized file, and flagged LFS pointer.
