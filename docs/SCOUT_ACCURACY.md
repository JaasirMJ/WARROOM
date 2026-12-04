# Scout accuracy

No measured results yet. Run on the held-out split with **positioned** ground truth:

```bash
cd backend
python scripts/scout_spike.py <images_dir> <ground_truth.json> --split test --dump predictions.json
```

The script overwrites this file with a count-accuracy table (labeled "does not measure localization")
and, for positioned ground truth, a separate localization table (center distance <= 0.05).
Results generated in mock mode are labeled SIMULATED and are not accuracy numbers.
