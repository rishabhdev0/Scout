import { cp, mkdir } from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";

const scriptDir = path.dirname(fileURLToPath(import.meta.url));
const cliDir = path.resolve(scriptDir, "..");
const sourceCore = path.resolve(cliDir, "../core");
const targetCore = path.resolve(cliDir, "dist/core");

const included = [
  "config.py",
  "explorer.py",
  "history.py",
  "indexer.py",
  "requirements.txt",
  "search.py",
  "server.py",
  "storage.py",
  "user_config.py",
];

await mkdir(targetCore, { recursive: true });

for (const file of included) {
  await cp(path.join(sourceCore, file), path.join(targetCore, file), { force: true });
}

console.log(`Copied Python core to ${targetCore}`);
