# Changelog

## 0.9.1

При восстановлении чатов ←, Backspace и Esc возвращают на предыдущий экран и сохраняют выбор. Для Codex предлагается отдельная рабочая папка. Свой проект можно выбрать в Проводнике. Перед подтверждением видны рабочая папка и хранилище сессий.

Use Left, Backspace or Esc to go back one screen during chat restore and keep your selections. Codex restore offers a dedicated working folder or lets you browse to an existing project. Review both the working folder and session storage before restoring.

## 0.9.0

Откройте **brain → Чаты Codex между ПК**. Выберите «Сохранить чаты на диски» для отправки с этого ПК или «Восстановить чаты с диска» для получения. «Создать копию чата в Codex» открывает отдельную ветку из местного архива. «Обменять выбранные чаты» и «Обменять весь архив Codex» работают в обе стороны. «Обновить местный архив» в главном меню обновляет данные только на этом ПК.

Open **brain → Codex chats across PCs**. Save chats to drives is upload-only. Restore chats from disk reads one copy. Create a copy in Codex makes a separate branch. Two-way exchange and local indexing have separate controls.

## 0.8.0 — Restore Codex chats in batches

Open **brain → Codex chats across PCs → Restore on this PC**. Pick individual chats with Space or restore all. Keep them in Agent Recall or create [Relay] branches when the Codex CLI is available. Review project matches under the current user profile and choose a fallback for missing directories before confirming. Text only. Divergent chats are skipped.

## 0.7.1

Open the [DAKIR website](https://dakir.tech/) and [Telegram](https://t.me/dakirtech) from About DAKIR. GitHub and Habr profiles are available on the website.

## 0.7.0

Choose Codex conversations to transfer and continue a copy on another PC. Check for updates on demand with internet access and confirm before uninstalling.

Open **brain → Codex chats across PCs** to select conversations and continue a copy on another PC. Disconnect folders under **Drives and folders**. Run **brainctl uninstall** to remove the program, scheduler and MCP integrations. The database, native Codex sessions and shared copies remain. Files are stored without encryption. Use trusted folders only. Older encrypted archives remain separate.

## 0.6.0 — Encrypted Codex history across devices

Sync selected or all indexed Codex text conversations across devices. Continue a transcript in a new local Codex branch with a selected project directory. Tool results, credentials, attachments and running processes are excluded.

## 0.5.1

Updated the terminal interface with a light theme and clearer selection highlights. The About screen links to GitHub and Habr.

## 0.4.0 — 2026-11-02

- **macOS and Linux installer**: `./install.sh` (or double-click `install.command` on macOS) and
  `brainctl.sh` with the same commands as on Windows — a private environment, `brain` / `brainctl` in
  `~/.local/bin` with a PATH line in your shell profile, background sync via launchd (macOS), a systemd
  user timer or cron (Linux), MCP registration, `status`, `task`, `mcp`, `log`, `update`, `uninstall`.
- `brainctl update` also does `git pull` on Windows.
- SECURITY.md, CONTRIBUTING.md, issue and PR templates; CI installs and uninstalls on Ubuntu and macOS
  and runs shellcheck.
- `brain init` with no vault found leaves `vaults = []` instead of a placeholder path.

## 0.3.0 — 2026-11-02

- **Full-screen terminal UI**: run `brain` with no arguments (or `brain ui`). Sessions grouped by day with
  a details panel (how it started, last reply, folder, project) and one-key handoff to the clipboard;
  search, recent items, project timelines and handoffs, sync, chat-export import, MCP agent connections,
  status and paths, language switch. The UI engine is shared with skillpantry.
- README rewritten with a screenshot, features and FAQ.

## 0.2.0 — 2026-11-02

- **English interface.** The CLI, `brainctl`, logs, handoff briefings and the config template are now in English and Russian. The language follows the OS; override with `language` in config.toml or `AGENT_RECALL_LANG`.
- Tool calls are stored with language-neutral markers (`[tool …]`, `[result]`); databases created by 0.1.0 keep working.
- `brain` exits quietly when its output is piped into `head` / `Select-Object -First`.

## 0.1.0 — 2026-11-02

First public release.

- Collectors: Claude Code, Codex CLI, Obsidian (notes, screenshots, PDFs), GitHub.
- Import of Claude app and ChatGPT data exports.
- SQLite FTS5 search with prefix matching; project rules (cwd, repo, note path, tags, Jira keys, keywords).
- `brain handoff`: briefing to continue a session or project in another AI; clipboard copy.
- MCP server: search, get_item, get_thread, timeline, recent, list_projects, handoff.
- Export: consistent `.db` copies, daily snapshots, JSONL.
- Secret masking before anything is written.
- Windows: one-click installer and manager (`brainctl`): Python via winget, isolated venv, Task Scheduler, MCP registration in Claude Code / Codex / Cline. Migrates installs made under the earlier name *brainsync*.
