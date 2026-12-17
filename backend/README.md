# Shortcuts backend

## Catalog

`src/shortcut_studio/data/actions.json` contains a broad inventory of 436 built-in and observed action identifiers. It is a reverse-engineered snapshot, not Apple's official live catalog. App Intents are dynamic and require target-device discovery. `identifier_only` entries are searchable but not compile-ready; unverified schemas are rejected.

## MCP tools

- `search_shortcuts_actions(query, platform, category, limit, offset)` — paginated action search.
- `inspect_shortcuts_action(identifier)` — inspect action metadata and schema confidence.
- `generate_apple_shortcut(name, actions_json, minimum_os)` — emits an **unsigned `.shortcut` workflow payload**. It does not call a remote signer.

## User-side signing

The generator writes the unsigned binary-plist workflow to a `.shortcut` file and returns a download URL when `PUBLIC_BASE_URL` is configured. The user downloads the file and signs it on their own iPhone using their chosen local signing workflow. The backend does not upload shortcut contents to Shortcuty or another signing provider.

Important: the generated file is an unsigned workflow payload, not an AEA1-signed shortcut. A signing/import step on the user's iPhone is still required. Validate the exact unsigned format expected by the user's signing tool before production use.

## Limitations

- Full variable-token serialization and structured If/Repeat/Menu control flow are not implemented.
- Every action parameter schema must be verified against a real exported shortcut or trusted device-derived metadata.
- Generated files must be signed/imported and tested on a physical iOS/iPadOS device.
- This source is not deployed by installing the plugin; hosting and MCP connection are still required.
- Personal automation triggers are configured separately in Apple's Shortcuts app.

Run tests with `python -m unittest discover -s tests -v`.
