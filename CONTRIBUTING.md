# Contributing

Thanks for improving Scout.

## Local Setup

```powershell
cd scout\core
python -m pip install -r requirements.txt
python -m unittest

cd ..\cli
npm install
npm run typecheck
```

## Quality Bar

- Keep Scout local-first.
- Do not add heavyweight native dependencies without a strong reason.
- Preserve Windows support.
- Add tests for ranking, parsing, indexing, or CLI behavior when changing those areas.
- Keep user-facing errors actionable.

## Commit Style

Use concise conventional commits:

```text
feat: add file watching
fix: handle empty index searches
docs: improve Windows setup
```
