# Repository Intelligence

Milestone 3 adds a **static-only, read-only repository intelligence layer**
implemented across:

- `src/scientist_bot/adapters/repo_acquisition.py` — safe public GitHub HTTPS acquisition.
- `src/scientist_bot/adapters/config_parsers.py` — Python AST, JSON, TOML, YAML, INI/CFG, and inert notebook parsers.
- `src/scientist_bot/analysis/repo_intelligence.py` — directory scanner and structured report builder.
- `src/scientist_bot/schemas/repository.py` — typed Pydantic v2 contracts.

## Acquisition Strategy

1. Validate `https://github.com/<owner>/<repo>[.git]` strictly (no credentials,
   ports, query strings, fragments, non-GitHub hosts, or option flags).
2. Validate `--ref` or 40-char `--commit` SHA.
3. Run `git init --bare` + `git fetch --depth=1 --filter=blob:none --no-tags --no-recurse-submodules`.
4. Resolve and freeze the 40-character commit SHA via `git rev-parse --verify FETCH_HEAD^{commit}`.
5. Inspect `git ls-tree -r -z --long <commit>` **before** extracting files to
   enforce `max_files`, `max_file_bytes`, and `max_total_bytes`, and skip
   symlinks (`120000`) and submodules (`160000`).
6. Materialize allowed blobs via `git show <commit>:<path>` (never checks out
   or runs hooks/filters), flagging Git LFS pointer files without fetching objects.

## Static Inventory

Extracts:
- Entrypoint candidates (`pyproject.toml` `[project.scripts]`, `setup.cfg`
  `console_scripts`, `if __name__ == "__main__":` guards, `main()` functions).
- Experiment scripts and config files.
- `argparse` declarations, defaults, choices, and module-level constants.
- Value kinds: `literal`, `computed_expression`, `env_var`, `inherited`, `unresolved`.
- Evidence states: `declared`, `referenced`, `confirmed_consumed` (static AST
  never falsely upgrades `referenced` to `confirmed_consumed`).
- Dependency declarations, dataset/preprocessing/model/training/inference/metric/checkpoint symbols.

## Supported & Unsupported Cases

- **Supported:** Public GitHub HTTPS repos, Python AST, JSON, TOML (`tomllib` /
  optional `tomli`), YAML (optional `PyYAML`, `safe_load` only), INI/CFG
  (`interpolation=None`), inert `.ipynb` code cells.
- **Unsupported / Honest Limitations:** Dynamic imports, runtime monkey-patching,
  computed defaults, environment-variable values, private repos, non-GitHub
  hosts, Git LFS binary payloads, and build-time generated metadata.
