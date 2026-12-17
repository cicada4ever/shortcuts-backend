# Shortcuts backend

Cloudflare Python Worker hosting a FastAPI application and a stateless MCP server.

## MCP tools

- `search_shortcuts_actions(query, platform, category, limit, offset)` — paginated action search.
- `inspect_shortcuts_action(identifier)` — inspect action metadata and schema confidence.
- `generate_apple_shortcut(name, actions_json, minimum_os)` — emits an **unsigned `.shortcut` workflow payload**. It does not call a remote signer.

## Cloudflare deployment

The Cloudflare Worker project root is this `backend/` directory.

1. Create a Workers KV namespace named `SHORTCUTS_FILES`.
2. Copy its namespace ID.
3. Replace `REPLACE_WITH_KV_NAMESPACE_ID` in `wrangler.jsonc` with that ID.
4. In Cloudflare Workers Builds, select this repository and set the root directory to `backend`.
5. Use build command `uv sync --group dev`.
6. Use deploy command `uv run pywrangler deploy`.
7. Add a Worker variable named `PUBLIC_BASE_URL` with the deployed HTTPS origin, for example `https://your-worker-name.your-subdomain.workers.dev`.

The Wrangler config binds the KV namespace as `SHORTCUTS_FILES`. The Worker uses that binding for both generated-file writes and downloads. It does not depend on the Worker local filesystem, which is ephemeral.

For local development, install the dev group and run `uv run pywrangler dev`. Set up a local KV namespace binding in Wrangler before testing file generation.

## Endpoints

- `GET /` — service information.
- `GET /health` — health check.
- `POST /mcp` — MCP Streamable HTTP endpoint.
- `GET /downloads/{filename}` — retrieves the generated shortcut.

## User-side signing

The generator stores an unsigned binary-plist workflow. It does not create an AEA1-signed import file and does not contact Shortcuty or another remote signing provider. The user must sign/import the file locally on their iPhone using their chosen signing workflow.

## Limitations

- Full variable-token serialization and structured If/Repeat/Menu control flow are not implemented.
- Every action parameter schema must be verified against a real exported shortcut or trusted device-derived metadata.
- Generated files must be signed/imported and tested on a physical iOS/iPadOS device.
- The action catalog is a reverse-engineered snapshot of 436 identifiers, not Apple's official live catalog. App Intents are dynamic and require target-device discovery.
- This project has not yet been validated on a live Cloudflare deployment.

Run unit tests with `python -m unittest discover -s tests -v` in this directory.
