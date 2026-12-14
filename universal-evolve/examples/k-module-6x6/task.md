# Configure a six-module pipeline

`pipeline.py` defines `configure()`, which returns one option for each of six modules:

| Module | Options |
|---|---|
| `loader` | `csv`, `json`, `parquet`, `sqlite`, `xml`, `avro` |
| `parser` | `regex`, `grammar`, `split`, `streaming`, `template`, `tokenizer` |
| `model` | `linear`, `tree`, `forest`, `boosted`, `neural`, `kernel` |
| `output` | `json`, `yaml`, `csv`, `table`, `binary`, `html` |
| `cache` | `none`, `memory`, `disk`, `redis`, `lru`, `ttl` |
| `scheduler` | `serial`, `threads`, `processes`, `async`, `batch`, `cron` |

Exactly one combination of the 46,656 is right. Score: how many modules are right, divided by 6 (maximize). The
score says how many are right, never which.

This is a deceptive landscape for development only: refining one candidate tends to stall, and a population
succeeds. It has no final.
