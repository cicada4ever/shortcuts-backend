# Shortcuts backend

Cloudflare Python Worker hosting a FastAPI application and a stateless MCP server.

## MCP tools

- `search_shortcuts_actions(query, platform, category, limit, offset)` — paginated action search.
- `inspect_shortcuts_action(identifier)` — inspect action metadata and schema confidence.
- `generate_apple_shortcut(name, actions_json, minimum_os)` — compiles an Apple workflow, sends the unsigned plist to Shortcuty's signing API, stores the resulting AEA1-signed `.shortcut` in Cloudflare KV, and returns a download URL.

## Cloudflare deployment

The Cloudflare Worker project root is this `backend/` directory.

1. Create a Workers KV namespace named `SHORTCUTS_FILES`.
2. Set its namespace ID in `wrangler.jsonc`.
3. Connect this repository to the existing Worker with root directory `/backend`.
4. Build command: `uv sync --group dev`.
5. Deploy command: `uv run pywrangler deploy`.
6. Set `PUBLIC_BASE_URL` to the deployed HTTPS origin.

The Worker is configured to store generated files in KV under the `SHORTCUTS_FILES` binding. Download links expire after seven days.

## Endpoints

- `GET /` — service information.
- `GET /health` — health check.
- `POST /mcp` — MCP Streamable HTTP endpoint.
- `GET /downloads/{filename}` — retrieves the generated signed shortcut.

## Signing and privacy

Signing happens in the cloud. The Worker sends the unsigned workflow file to Shortcuty's public signing API and validates that the returned file starts with the AEA1 signed-container marker before storing it. No Apple Developer account or Mac is required for this signing flow.

The signing service's `anyone` mode is not a personal Apple Developer identity signature. Shortcut contents are sent to the third-party signing provider; do not include passwords, API keys, private tokens, or sensitive personal information. Signing does not prove that every action is supported by the user's iOS version; generated shortcuts still need testing on the target device.

## Limitations

- Full variable-token serialization and structured If/Repeat/Menu control flow are not implemented.
- Every action parameter schema must be verified against a real exported shortcut or trusted device-derived metadata.
- The action catalog is a reverse-engineered snapshot of 436 identifiers, not Apple's official live catalog. App Intents are dynamic and require target-device discovery.
- Cloud signing and file retrieval must be verified against a live deployment.

Run unit tests with `python -m unittest discover -s tests -v` in this directory.
