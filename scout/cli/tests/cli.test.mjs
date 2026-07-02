import { execFileSync } from "node:child_process";
import assert from "node:assert/strict";
import test from "node:test";

test("CLI exposes core commands", () => {
  const output = execFileSync("node", ["dist/index.js", "--help"], {
    encoding: "utf-8",
  });

  for (const command of ["init", "watch", "daemon", "history", "security", "privacy", "stats"]) {
    assert.match(output, new RegExp(command));
  }
});
