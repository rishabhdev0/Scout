# Scout Demo Script

Use this script to record `assets/demo.gif`. The goal is to show the real pain: you remember the file, but not the folder.

## Setup

Use folders with real content. Do not demo against an empty `Documents` folder.

Good folders:

```powershell
C:\Users\ASUS\OneDrive\Desktop\scout
C:\Users\ASUS\Desktop
C:\Users\ASUS\Documents
```

## Recording Flow

Start with a clean terminal in a normal folder, not inside the repo.

```powershell
scout doctor
```

Show that Scout is local and healthy.

```powershell
scout init C:\Users\ASUS\OneDrive\Desktop\scout C:\Users\ASUS\Desktop
```

Show first-run setup.

```powershell
scout watch --once
```

Show automatic indexing.

```powershell
scout stats
```

Show the index has real content.

```powershell
scout recent -k 5
```

Show Scout understands your filesystem history.

```powershell
scout "database config" --preview
```

This is the hero moment: a half-remembered query finds a file and previews it.

```powershell
scout "React components"
scout "env files"
scout "large files"
scout history
scout privacy
scout security
```

Close by showing useful intent shortcuts and trust defaults.

## Demo Narration

Use this copy in the README, tweet, LinkedIn post, or GitHub description:

> Scout finds the file you half-remember across your dev folders. It is local-first, works from the terminal, skips secrets by default, and opens matches in VS Code.

## Recording Notes

- Use folders with enough files to make the output meaningful.
- Start with a concrete search like `database config`, not a generic word like `test`.
- Show the preview and privacy audit before implementation details.
- Keep the flow focused on the user problem: finding files across folders.

## Suggested GIF Length

Keep it under 45 seconds:

1. `scout init ...`
2. `scout watch --once`
3. `scout "database config" --preview`
4. `scout "React components"`
5. `scout security`
