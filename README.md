# Scout

**Find the file you half-remember.**

Scout is a local-first file finder for developers. It searches across your dev folders from the terminal, understands practical phrases like `React components`, `env files`, `large files`, and `recent screenshots`, and keeps your index on your machine.

No cloud. No account. No API key. No heavyweight ML install.

```powershell
scout "stripe config"
scout "React components"
scout "env files"
scout "large files"
scout "recent screenshots"
scout "database config" --preview
scout "auth component" --open
```

![Scout demo](assets/demo.gif)

## The Problem

Developer files are scattered everywhere:

- old projects on Desktop
- config examples in archived repos
- screenshots in downloads
- notes in Documents
- scripts copied between folders
- invoices, `.env.example` files, and random setup docs

VS Code search is great inside one project. Scout is for the moment you do **not** remember which folder or project contains the thing.

## Why Use Scout

Scout is useful when you think:

```text
I wrote that database config somewhere.
Which repo had the React auth component?
Where is the env example for that old app?
Show me recent screenshots.
What are the largest files in my dev folders?
```

Instead of opening folders one by one, you index the places you care about once:

```powershell
scout init C:\Users\ASUS\Documents C:\Users\ASUS\Desktop C:\Users\ASUS\OneDrive\Desktop
scout watch
```

Then search from anywhere:

```powershell
scout "database config" --preview
```

## Features

- **Cross-folder search**: search all configured dev folders from any terminal.
- **Natural-language shortcuts**: understands `last month`, `large files`, `React components`, `env files`, `recent screenshots`, `python files`, and `markdown notes`.
- **Preview before opening**: use `--preview` to inspect a result in the terminal.
- **Open in VS Code**: use `--open` to open the best result in VS Code when the `code` CLI is available.
- **Watch mode**: `scout watch` keeps configured folders indexed.
- **Daemon mode**: `scout daemon` keeps indexing in the foreground for long-running sessions.
- **First-run setup**: `scout init` saves the folders you care about.
- **Search history**: `scout history` shows recent searches and result counts.
- **Project ignore files**: `.scoutignore` lets each folder opt out files or directories.
- **Private by default**: skips `.env`, private keys, certs, token/secret/credential files, `.git`, `node_modules`, and huge files unless you opt in.
- **Security audit**: `scout security` proves private-looking files are not currently indexed.
- **Local storage**: stores a SQLite index under your user profile.
- **Windows friendly**: no Torch, ChromaDB, FAISS, or C++ build tools.

## Quick Start

Requirements:

- Python 3.10+
- Node.js 18+
- npm 9+

Install dependencies:

```powershell
cd scout\core
python -m pip install -r requirements.txt

cd ..\cli
npm.cmd install
```

Link the CLI globally for local development:

```powershell
npm.cmd run global:link
```

Now use `scout` from anywhere:

```powershell
scout doctor
scout init C:\Users\ASUS\Documents C:\Users\ASUS\Desktop
scout watch --once
scout "config files"
```

On Windows, if `python` points to the wrong interpreter:

```powershell
$env:SCOUT_PYTHON="C:\Users\you\AppData\Local\Programs\Python\Python313\python.exe"
scout doctor
```

## Commands

```powershell
scout init                 # first-run setup; asks which folders to index
scout init <folders...>    # configure folders without prompts
scout folders              # show configured folders
scout watch                # keep configured folders indexed
scout watch --once         # index configured folders once
scout daemon               # long-running foreground index daemon
scout index <folder>       # index a folder manually
scout <query>              # search
scout <query> --preview    # preview the best match
scout <query> --open       # open the best match in VS Code when available
scout recent               # recently modified indexed files
scout history              # recent search history
scout history --clear      # clear search history
scout stats                # extension, folder, and size analytics
scout suggest              # suggested searches from the current index
scout privacy              # show private-file protections
scout security             # audit indexed secrets
scout clean                # remove deleted files from index
scout reset --yes          # delete the local index
scout status               # show index status
scout doctor               # verify backend setup
```

## Example Searches

```powershell
scout "database config" --preview
scout "React components"
scout "env files"
scout "recent screenshots"
scout "large files"
scout "python files edited this week"
scout "invoice from last month"
scout "markdown notes"
```

## Privacy Defaults

Scout is designed to be safe for local developer machines.

By default, Scout skips:

- `.env`, `.env.local`, `.env.production`, and similar private env files
- private keys and certs: `.pem`, `.key`, `.p12`, `.pfx`
- filenames containing `secret`, `token`, `credential`, or `private`
- `.git`, `node_modules`, `dist`, `build`, virtualenvs, and cache folders
- files larger than 10 MB

Override only when you mean it:

```powershell
scout index C:\Users\ASUS\Documents --include-private
scout index C:\Users\ASUS\Documents --max-size 50
```

## .scoutignore

Add a `.scoutignore` file to any indexed folder to skip project-specific paths:

```gitignore
# .scoutignore
coverage
*.sqlite
private-notes
exports/*.csv
```

Scout applies these patterns during indexing, alongside built-in skips like `.git`, `node_modules`, private keys, and large files.

## Search History

Scout records local query history in SQLite so you can review what you searched for:

```powershell
scout history
scout history -k 50
scout history --clear
```

History never leaves your machine.

## Architecture

```text
scout/
  cli/                 TypeScript CLI
    src/index.ts       commands and terminal UX
    src/server.ts      backend process management
  core/                Python backend
    indexer.py         incremental file indexing
    search.py          query intent parsing and ranking
    storage.py         SQLite + FTS5 persistence
    history.py         local search history
    user_config.py     saved folders and watch settings
    server.py          FastAPI API
```

Scout intentionally uses SQLite FTS5 instead of a heavy vector database. The tradeoff is deliberate: practical local search, fast setup, and no native build-tool trap.

## Demo

A good demo matters more than more features. Record this flow after indexing real folders:

```powershell
scout doctor
scout init C:\Users\ASUS\Documents C:\Users\ASUS\Desktop C:\Users\ASUS\OneDrive\Desktop\scout
scout watch --once
scout stats
scout recent -k 5
scout "database config" --preview
scout "React components"
scout "env files"
scout "large files"
scout privacy
```

See [docs/demo-script.md](docs/demo-script.md) for a concise recording flow.

## Development

Run without global linking:

```powershell
cd scout\cli
npm.cmd run dev -- doctor
npm.cmd run dev -- "database config" --preview
```

Build:

```powershell
cd scout\cli
npm.cmd run build
node dist/index.js doctor
```

Test:

```powershell
cd scout\core
python -m unittest discover -s tests

cd ..\cli
npm.cmd run typecheck
```

## License

MIT
