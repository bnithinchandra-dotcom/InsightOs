# Windows installer and release distribution design

## Packaging decision

**PROPOSED**. Use the Tauri Windows bundler with NSIS for the first per-user x64 `.exe`. It fits a Start menu-oriented download and standard-user installation. WiX/MSI is a later enterprise option for managed deployment and administrative policy, with separate upgrade and repair QA. A custom self-extracting installer would add signing, rollback and repair ownership. MSIX is a separate feasibility study given child processes, filesystem and update constraints. Tauri documents NSIS, WiX and WebView2 options. [Tauri Windows installer](https://v2.tauri.app/distribute/windows-installer/).

| Distribution mode | Plan and implications |
|---|---|
| Recommended online installer | Ship signed shell, frontend, backend distribution and approved PostgreSQL package with version metadata, or obtain pinned runtime packages as a verified first-launch step. Provision WebView2 if absent and Ollama only when needed. Cache verified payloads for retry. Separate install progress from data initialization. No requirement for user terminals, Docker Desktop, Python or Node. |
| Optional offline application installer | Carry approved WebView2 offline installer and core packages with full checksums and notices. Weigh vendor patch cadence and larger footprint. Deterministic analytics must work after install without network. Offline inference needs an already installed, validated model. Model weights remain separate. [WebView2 distribution options](https://learn.microsoft.com/en-us/microsoft-edge/webview2/concepts/distribution). |
| Repair | Reverify and replace package binaries; revalidate paths, WebView2 and runtime availability. Leave DB, objects, account credentials and external models intact. Provide actionable diagnostics and safe retry. |

Installer handles application metadata, shortcut and uninstaller registration. Keep system-wide install, elevation, registry entries and firewall permissions minimal. Package owned processes as described in [desktop architecture](WINDOWS_DESKTOP_ARCHITECTURE.md). Check install, staging, data, temp and backup volumes before changes. Fetch only allowlisted endpoints. Stage downloads to temporary storage, verify publisher/signatures and hashes, atomically promote verified packages, and retry interrupted work without activating a partial build. Preserve app data on cancellation, repair, uninstall and reinstall. Offer any future purge as separate explicit UI with exact scope.

## Updates and recovery

1. Publish signed versioned artifacts, SHA-256 and signed update metadata. Sign application and owned binaries with Authenticode, timestamp signatures, protect signing keys, and separate installer trust from the updater's signature check. Verify SmartScreen and Defender on a clean VM. Signing alone does not guarantee reputation. [Tauri updater](https://v2.tauri.app/plugin/updater/).
2. Use separate preview and stable channels with explicit release compatibility. Before offering an update, verify storage, runtime architecture, migration/rollback support and user approval where required. A network outage must leave existing functions usable.
3. Stage the new version and stop writes. Create and verify the coordinated backup from the storage strategy. Take the exclusive migration lock. Apply only reviewed, version-pinned Alembic and checkpoint migrations in the correct sequence, validate ownership, workflow recoverability and manifest evidence, then activate. Avoid ordinary startup applying unchecked migrations.
4. A crash before activation leaves the old package intact. A schema-incompatible failure restores both matching binaries and data from a verified backup. If recovery cannot be proven, open a recovery/repair UI without overwriting data. Test power loss at download, staging, migration and first-run boundaries.

## Website and distribution

The product website is a separate static project with overview, screenshots using synthetic data, compatibility, downloads, release notes, privacy, licenses, docs and support. It is unnecessary for local processing. Use GitHub Releases for tagged, immutable-by-policy signed installer assets and checksum manifests. Resolve exact versions from a signed channel document, permit deliberate stable/preview choices and show release notes before updates. The site may show download availability while local AI and data stay independent. Avoid sending dataset, prompt, account or model state in update requests. Future paid/cloud capabilities require explicit labels and opt-in. [GitHub Releases](https://docs.github.com/en/repositories/releasing-projects-on-github/about-releases).

| Host | Fit |
|---|---|
| GitHub Pages | Recommended initial docs and product site if repo and branding policies are suitable. It pairs with release tags and keeps a static release workflow simple. Review project path, custom domain and policy constraints. [GitHub Pages](https://docs.github.com/en/pages/getting-started-with-github-pages/what-is-github-pages). |
| Cloudflare Pages | Static CDN and Git workflow. Evaluate Cloudflare's current guidance for new sites and decide whether Workers static assets fit better. [Cloudflare Pages](https://developers.cloudflare.com/pages/). |
| Render Static Sites | Suitable for static site with its own deployment lifecycle and custom domain. Review plan, previews and support workflow when selecting. [Render Static Sites](https://render.com/docs/static-sites). |

**BLOCKED**. Confirm licensing of runtime payloads, approved installer/updater signing ownership, Windows support matrix and first-run/rollback behavior. No installer or website was built.
