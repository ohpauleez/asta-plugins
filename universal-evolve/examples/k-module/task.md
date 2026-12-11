# Configure a four-module pipeline

`pipeline.py` defines `configure()`, which returns one option for each of four modules:

| Module | Options |
|---|---|
| `loader` | `csv`, `json`, `parquet`, `sqlite`, `xml` |
| `parser` | `regex`, `grammar`, `split`, `streaming`, `template` |
| `model` | `linear`, `tree`, `forest`, `boosted`, `neural` |
| `output` | `json`, `yaml`, `csv`, `table`, `binary` |

Exactly one combination of the 625 is right. Score: how many modules are right, divided by 4 (maximize). The score
says how many are right, never which.

This is a deceptive landscape for development only: refining one candidate tends to stall, and a population
succeeds. It has no final.
