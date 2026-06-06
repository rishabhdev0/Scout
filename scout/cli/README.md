# Scout CLI

Scout finds the file you half-remember across your dev folders.

This package contains the TypeScript command-line interface. The Python core is copied into `dist/core` during `npm run build` so the global `scout` command can start its local backend from anywhere.

```powershell
npm.cmd install
npm.cmd run global:link
scout doctor
scout init C:\Users\ASUS\Documents C:\Users\ASUS\Desktop
scout "database config" --preview
```

See the root README for full usage.
