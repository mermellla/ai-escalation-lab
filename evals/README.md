# Evaluation corpus

The corpus contains 30 synthetic, versioned support investigations across ten operational failure categories. Each fixture distinguishes allowed evidence, distractors, required investigation steps, and conclusions the system must not make.

Run the deterministic baseline:

```powershell
python run_evals.py --all
```

The command writes machine-readable results to standard output with `--format json` and a compact regression report by default.
