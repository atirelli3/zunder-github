# GitHub

signed-in status, open counts, log in or out

Part of the [zunder](https://github.com/atirelli3/zunder) launcher plugin set used by [archx](https://github.com/atirelli3/archx) — see it listed in [zunder-plugins](https://github.com/atirelli3/zunder-plugins). Vendored into archx by commit + sha256 pin in `tools/vendor/zunder-plugins.txt`.

## Commands

- `github` — signed-in status, open counts, log in or out
- `github setup` — opens the token page, type `github setup ` then paste your token and press Enter
- `github logout` — forget the saved token
- `github pr|issue [text]` — your open ones, filtered by text as you type
- `github pr|issue search <text>⏎` — searches GitHub (owner/repo#N opens that item directly)
- `github pr|issue new <owner/repo> ...` — the create wizard (the empty-query row shows the fields)
- `github pr|issue sort` — change the list order
- `github repo [text]` — your repos (My Latest), filtered by text, `repo starred`, `repo search <text>⏎`, `repo sort`
- `github notifications [text]` — unread notifications, `notifications all` includes read ones
- `github workflow <owner/repo> [text]` — recent workflow runs, filtered by title/branch/commit
- `github workflow <owner/repo> dispatch` — dispatch wizard: <file-or-id> ref:<branch> [input:value ...]
- `github discussion [text]` — your discussions, filtered by text, `discussion search <text>⏎` / `sort`
- `github project [text]` — your open projects, `project all|closed [text]`, `project details <id>`
- `github package [text]` — your packages (all 6 types), `package versions <type>:<name>`
- `github stats` — your follower/star/PR/issue/commit counts, one summary row

## Demo

![GitHub screenshot](screenshot.png)

## Requirements

Needs the [zunder](https://github.com/atirelli3/zunder) launcher itself. See the plugin's own source for any further runtime dependency.
