# Asta plugins

Installable plugins, discoverable via `.claude-plugin/marketplace.json`:

- **`asta-tools/`** — research skills (paper search, literature reports, experiments, etc.) and shared permission hooks. Install this one to use Asta.
- **`asta-flows/`** — multi-step research workflow built on top of Asta (`asta-flows`). **Requires `asta-tools`.**
- **`asta-assistant/`** — autonomous research planning built on top of Asta (`asta-assistant`). **Requires `asta-tools`, `asta-flows`, and `asta-evolve`.**
- **`asta-dev/`** — skills for working on Asta itself (`improve-skills`, `research-challenge`). **Requires `asta-tools`.**
- **`asta-evolve/`** — validated tasks, evolutionary search, result inspection, and cross-tool research workflows (`evolve-setup`, `evolve`, `evolve-inspect`). **Requires `asta-tools` and `asta-flows`.** Uses the unreleased local `universal-evolve` engine through `asta evolve`; no hosted engine install is promised yet.

## Installing

```bash
# Claude Code + Codex (whole plugin, native plugin system, auto-updates)
npx plugins add allenai/asta-plugins                # pick the plugins you want

# Any agent (skills only)
npx skills add allenai/asta-plugins

# OpenCode v2.4.4+ (skills only)
npx skills add allenai/asta-plugins -g -a opencode
```
