# Reproduction commands

Run all commands from the repository root using Python 3.12.3 and NumPy 2.5.5. The training command reads only DEV and writes every experiment's configuration before the validation command reads VALID.

```bash
export PYTHONDONTWRITEBYTECODE=1
.venv/bin/python research/candidates/check.py
.venv/bin/python research/candidates/study.py train
sha256sum research/experiments/EXP-000{4,5,6}/config.json > research/experiments/EXP-0004/frozen-configs.sha256
.venv/bin/python research/candidates/study.py validate
sha256sum --check research/experiments/EXP-0004/frozen-configs.sha256
.venv/bin/python research/candidates/summarize.py
```

[Directed test log](../EXP-0004/check.log) · [DEV log](../EXP-0004/train.log) · [VALID log and config verification](../EXP-0004/valid.log) · [Artifact cross-check log](../EXP-0004/artifact-check.log)
