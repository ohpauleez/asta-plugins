# Headless installation, OpenCode isolation, and local providers

`universal-evolve` uses [Headless](https://github.com/RobertTLange/headless-cli) for unattended
proposer runs (`universal-evolve run`), the OpenEvolve bridge, the Shinka shim, and model-backed
evaluators (`prompt`, `judge`).

## Supported pin and installation

The Python SDK and the Node.js CLI are installed separately at the same immutable upstream `main`
commit (`48168794274a237c040750bd1849cf4d57f23052`, which still reports version `0.8.0`; released
`0.8.0` lacks required OpenCode v2 fixes):

1. **Python SDK (optional extra; CLI fallback is used when absent):**
   ```sh
   uv tool install '/absolute/path/to/asta-plugins/universal-evolve[headless]'
   # or inside an editable checkout venv:
   pip install -e './universal-evolve[dev,headless,examples]'
   ```
2. **CLI executable (Node.js 22+ and npm required):**
   ```sh
   python3 universal-evolve/scripts/install-headless.py
   ```
   The installer clones the pinned upstream commit into a fresh destination, applies the recorded
   security/scoped-check patch (`headless-patch.json` + `headless-lock.json`), builds `dist/cli.js`,
   and runs `npm audit` across all severities. Expose the printed executable on `PATH` as `headless`
   or pass it explicitly with `--headless`.

Verify without making model calls:

```sh
universal-evolve doctor --json
HEADLESS_CHECK_AGENTS=opencode headless --check
```

## OpenCode v2 no-tools wrapper

Because OpenCode v2 does not support `--allow none`, benchmark runs, judges, and classifiers route
OpenCode through `templates/opencode_no_tools.py` via `OPENCODE_CLI_BIN`. It starts a private,
password-authenticated `opencode serve --stdio` with an empty `XDG_CONFIG_HOME`, project and Claude
Code configuration disabled, and trailing deny policies for `tool.use`, `mcp.use`, `plugin.use`,
`skill.use`, and `websearch.use`. Any pre-dispatch check failure exits `86` before a prompt is sent.

## Custom local providers (Lemonade, Ollama, vLLM)

Because the no-tools wrapper isolates `XDG_CONFIG_HOME`, user-defined providers from
`~/.config/opencode/opencode.json` are not loaded automatically. To run a local custom provider
through the wrapper without exposing global MCP servers, plugins, or instructions:

1. Write a provider-only JSON file containing **only** a top-level `"providers"` map (any other
   top-level key is refused with exit `86`):
   ```json
   {
     "providers": {
       "lemonade": {
         "package": "aisdk:@ai-sdk/openai-compatible",
         "settings": { "baseURL": "http://localhost:13305/v1" },
         "models": {
           "user.allenai_DR-Tulu2-4B-GGUF-Q8_0": { "capabilities": { "tools": true } }
         }
       }
     }
   }
   ```
2. Pass `--opencode-providers providers.json` to `universal-evolve run` (or `"opencode_providers"`
   in a benchmark manifest, or `UNIVERSAL_EVOLVE_OPENCODE_PROVIDERS_FILE` in the environment).
3. **Reasoning effort (`#variant`):** When a custom provider model declares no `variants`,
   `universal-evolve run` automatically omits `--reasoning-effort` (`effort = ""`) unless explicitly
   set. Passing an unsupported `#variant` is refused before dispatch with exit `86`.
4. **Recommended settings for small local models:** use `--concurrency 1`, `--response-format fenced`
   (the `auto` default for OpenCode), `--validation-retries 1` alongside a public
   `evaluate.self_check`, and keep `search.repair.immediate = 0`.

## Containment notes

- `message × cooperative` on OpenCode uses `--allow read-only` unless wrapped by
  `opencode_no_tools.py`; inline policies are not host confidentiality.
- `files × contained` requires Docker (or a compatible Podman service) and a digest-pinned
  `proposer.docker_image`. Contained workers receive a filtered environment and never copy host
  settings directories or OpenCode v2's SQLite database; arrange supported API keys or portable
  container authentication before live runs.
