#!/usr/bin/env node
import { spawn, spawnSync } from "node:child_process";
import { existsSync } from "node:fs";
import os from "node:os";
import path from "node:path";
import process from "node:process";
import readline from "node:readline/promises";
import chalk from "chalk";
import { Command } from "commander";
import ora from "ora";
import { apiGet, apiPost, coreDirectory, PORT, preferredPython } from "./server.js";

type StatusResponse = {
  files: number;
  bytes: number;
  last_indexed_at: number | null;
  db_path: string;
  config: ConfigResponse;
};

type IndexResponse = {
  root: string;
  scanned: number;
  indexed: number;
  skipped: number;
  failed: number;
  removed: number;
  total: number;
  skipped_private: number;
  skipped_large: number;
  skipped_ignored: number;
  max_file_bytes: number;
  include_private: boolean;
};

type SearchResult = {
  path: string;
  name: string;
  extension: string;
  size: number;
  modified_at: number;
  score: number;
  score_details: {
    filename: number;
    path: number;
    content: number;
    freshness: number;
    size_signal: number;
  };
  matched_terms: string[];
  reason: string;
  snippet: string;
  exists: boolean;
};

type SearchResponse = {
  query: string;
  count: number;
  results: SearchResult[];
  filters: { extensions?: string[]; time?: string; sort?: string; kind?: string; min_size?: number };
};

type DoctorResponse = {
  python: string;
  platform: string;
  database: string;
  config_path: string;
  database_parent_exists: boolean;
  cwd: string;
};

type RecentResponse = {
  count: number;
  results: Array<Omit<SearchResult, "score" | "matched_terms" | "reason">>;
};

type StatsResponse = {
  summary: {
    files: number;
    bytes: number;
    last_indexed_at: number | null;
    folders: number;
  };
  extensions: Array<{ extension: string; count: number; bytes: number }>;
  largest: Array<{ path: string; name: string; extension: string; size: number; modified_at: number }>;
  folders: Array<{ parent: string; count: number }>;
};

type PreviewResponse = {
  path: string;
  name: string;
  size: number;
  modified_at: number;
  line_start: number;
  line_end: number;
  truncated: boolean;
  lines: Array<{ number: number; text: string }>;
};

type CleanResponse = {
  removed: number;
  total: number;
};

type SuggestResponse = {
  suggestions: string[];
  generated_at: number;
};

type HistoryResponse = {
  count: number;
  results: Array<{ query: string; result_count: number; created_at: number }>;
};

type SecurityResponse = {
  private_candidates_found: number;
  private_candidates_sample: string[];
  indexed_private_count: number;
  indexed_private_sample: string[];
  safe: boolean;
};

type ConfigResponse = {
  version: number;
  folders: string[];
  watch_interval_seconds: number;
  created_at: number | null;
  updated_at: number | null;
};

type IndexConfiguredResponse = {
  folders: string[];
  scanned: number;
  indexed: number;
  skipped: number;
  failed: number;
  removed: number;
  total_folders: number;
};

const program = new Command();

function startSpinner(text: string): ReturnType<typeof ora> | undefined {
  if (!process.stdout.isTTY) {
    return undefined;
  }
  return ora(text).start();
}

function formatBytes(bytes: number): string {
  const units = ["B", "KB", "MB", "GB", "TB"];
  let value = bytes;
  let unit = 0;
  while (value >= 1024 && unit < units.length - 1) {
    value /= 1024;
    unit += 1;
  }
  return `${value.toFixed(unit === 0 ? 0 : 1)} ${units[unit]}`;
}

function formatDate(timestamp: number | null): string {
  if (!timestamp) return "never";
  return new Date(timestamp * 1000).toLocaleString();
}

function printResults(response: SearchResponse): void {
  if (response.results.length === 0) {
    console.log(chalk.yellow("No matches found. Try indexing a broader folder or using fewer words."));
    return;
  }

  for (const [index, result] of response.results.entries()) {
    const score = Math.round(result.score * 100);
    const marker =
      score >= 75 ? chalk.green(`${score}%`) : score >= 45 ? chalk.yellow(`${score}%`) : chalk.gray(`${score}%`);
    console.log(`\n${chalk.bold(`${index + 1}. ${result.name}`)} ${marker}`);
    console.log(chalk.cyan(result.path));
    console.log(chalk.gray(`${formatBytes(result.size)}  modified ${formatDate(result.modified_at)}  matched ${result.reason}`));
    if (result.matched_terms.length > 0) {
      console.log(chalk.gray(`terms: ${result.matched_terms.join(", ")}`));
    }
    if (result.snippet) {
      console.log(chalk.gray(result.snippet.slice(0, 180)));
    }
  }
}

function printFileRows(results: RecentResponse["results"]): void {
  if (results.length === 0) {
    console.log(chalk.yellow("No files in the index yet."));
    return;
  }
  for (const [index, result] of results.entries()) {
    console.log(`\n${chalk.bold(`${index + 1}. ${result.name}`)}`);
    console.log(chalk.cyan(result.path));
    console.log(chalk.gray(`${formatBytes(result.size)}  modified ${formatDate(result.modified_at)}`));
    if (result.snippet) {
      console.log(chalk.gray(result.snippet.slice(0, 160)));
    }
  }
}

function openPath(target: string): void {
  if (process.platform === "win32") {
    spawn("cmd", ["/c", "start", "", target], { detached: true, stdio: "ignore", windowsHide: true }).unref();
    return;
  }
  if (process.platform === "darwin") {
    spawn("open", [target], { detached: true, stdio: "ignore" }).unref();
    return;
  }
  spawn("xdg-open", [target], { detached: true, stdio: "ignore" }).unref();
}

function openInCode(target: string): boolean {
  const check = spawnSync("code", ["--version"], { stdio: "ignore", windowsHide: true });
  if (check.status !== 0) {
    return false;
  }
  const child = spawn("code", ["--reuse-window", target], {
    detached: true,
    stdio: "ignore",
    windowsHide: true,
  });
  child.unref();
  return true;
}

function printPreview(preview: PreviewResponse): void {
  console.log(chalk.bold(preview.name));
  console.log(chalk.cyan(preview.path));
  console.log(chalk.gray(`${formatBytes(preview.size)}  modified ${formatDate(preview.modified_at)}  lines ${preview.line_start}-${preview.line_end}`));
  for (const line of preview.lines) {
    const number = String(line.number).padStart(4, " ");
    console.log(`${chalk.gray(number)}  ${line.text}`);
  }
  if (preview.truncated) {
    console.log(chalk.gray("Preview truncated."));
  }
}

function defaultFolders(): string[] {
  const home = os.homedir();
  return [
    process.cwd(),
    path.join(home, "Documents"),
    path.join(home, "Desktop"),
  ].filter((folder, index, folders) => existsSync(folder) && folders.indexOf(folder) === index);
}

function parseFolderInput(input: string): string[] {
  return input
    .split(",")
    .map((folder) => folder.trim())
    .filter(Boolean);
}

async function promptForFolders(): Promise<string[]> {
  const suggestions = defaultFolders();
  console.log(chalk.bold("Choose folders Scout should keep searchable."));
  suggestions.forEach((folder, index) => {
    console.log(`${chalk.gray(`${index + 1}.`)} ${folder}`);
  });
  console.log(chalk.gray("Press Enter to use these, or paste comma-separated folders."));

  const rl = readline.createInterface({ input: process.stdin, output: process.stdout });
  try {
    const answer = await rl.question("Folders: ");
    const custom = parseFolderInput(answer);
    return custom.length > 0 ? custom : suggestions;
  } finally {
    rl.close();
  }
}

function printConfiguredFolders(config: ConfigResponse): void {
  console.log(chalk.bold("Configured folders"));
  if (config.folders.length === 0) {
    console.log(chalk.yellow("No folders configured yet. Run `scout init`."));
    return;
  }
  config.folders.forEach((folder, index) => {
    console.log(`${chalk.gray(`${index + 1}.`)} ${folder}`);
  });
  console.log(chalk.gray(`Watch interval: ${config.watch_interval_seconds}s`));
}

async function indexConfiguredFolders(): Promise<IndexConfiguredResponse> {
  return apiPost<IndexConfiguredResponse>("/index-configured", {});
}

async function runWatchLoop(options: { interval?: string; once?: boolean; label: string }): Promise<void> {
  const config = await apiGet<ConfigResponse>("/config");
  if (config.folders.length === 0) {
    console.log(chalk.yellow("No folders configured. Run `scout init` first."));
    return;
  }
  const interval = Math.max(5, Number(options.interval) || config.watch_interval_seconds || 20);
  printConfiguredFolders(config);

  const runPass = async () => {
    const started = Date.now();
    const result = await indexConfiguredFolders();
    const seconds = ((Date.now() - started) / 1000).toFixed(1);
    console.log(
      `${new Date().toLocaleTimeString()}  ${chalk.green(`indexed ${result.indexed}`)}  scanned ${result.scanned}  skipped ${result.skipped}  removed ${result.removed}  ${chalk.gray(`${seconds}s`)}`,
    );
  };

  await runPass();
  if (options.once) {
    return;
  }

  console.log(chalk.gray(`${options.label} every ${interval}s. Press Ctrl+C to stop.`));
  const timer = setInterval(() => {
    runPass().catch((error) => {
      console.error(chalk.red(error instanceof Error ? error.message : String(error)));
    });
  }, interval * 1000);
  process.on("SIGINT", () => {
    clearInterval(timer);
    console.log(chalk.gray(`\nStopped Scout ${options.label.toLowerCase()}.`));
    process.exit(0);
  });
}

program.name("scout").description("Local-first file search from your terminal.").version("0.1.0");

program
  .command("init")
  .argument("[folders...]", "folders to keep indexed")
  .option("-i, --interval <seconds>", "watch interval in seconds", "20")
  .option("--no-index", "save folders without indexing now")
  .description("First-run setup for Scout")
  .action(async (folders: string[], options: { interval: string; index?: boolean }) => {
    try {
      const selected = folders.length > 0 ? folders : await promptForFolders();
      if (selected.length === 0) {
        console.log(chalk.yellow("No folders selected."));
        return;
      }
      const config = await apiPost<ConfigResponse>("/config", {
        folders: selected,
        watch_interval_seconds: Number(options.interval) || 20,
        append: false,
      });
      console.log(chalk.green("Scout is configured."));
      printConfiguredFolders(config);

      if (options.index !== false) {
        const spinner = startSpinner("Indexing configured folders");
        const result = await indexConfiguredFolders();
        spinner?.stop();
        console.log(
          chalk.green(
            `Indexed ${result.indexed} changed files across ${result.total_folders} folder${result.total_folders === 1 ? "" : "s"}.`,
          ),
        );
        console.log(chalk.gray(`Scanned ${result.scanned}, skipped ${result.skipped}, removed ${result.removed}, failed ${result.failed}`));
      }
      console.log(chalk.gray("Next: run `scout watch` to keep these folders fresh."));
    } catch (error) {
      console.error(chalk.red(error instanceof Error ? error.message : String(error)));
      process.exitCode = 1;
    }
  });

program
  .command("folders")
  .description("Show folders Scout is configured to index")
  .action(async () => {
    try {
      const config = await apiGet<ConfigResponse>("/config");
      printConfiguredFolders(config);
    } catch (error) {
      console.error(chalk.red(error instanceof Error ? error.message : String(error)));
      process.exitCode = 1;
    }
  });

program
  .command("watch")
  .option("-i, --interval <seconds>", "override watch interval")
  .option("--once", "run one configured indexing pass and exit")
  .description("Automatically keep configured folders indexed")
  .action(async (options: { interval?: string; once?: boolean }) => {
    try {
      await runWatchLoop({ ...options, label: "Watching" });
    } catch (error) {
      console.error(chalk.red(error instanceof Error ? error.message : String(error)));
      process.exitCode = 1;
    }
  });

program
  .command("daemon")
  .option("-i, --interval <seconds>", "override daemon interval")
  .description("Run Scout continuously in the foreground")
  .action(async (options: { interval?: string }) => {
    try {
      await runWatchLoop({ ...options, label: "Daemon running" });
    } catch (error) {
      console.error(chalk.red(error instanceof Error ? error.message : String(error)));
      process.exitCode = 1;
    }
  });

program
  .command("index")
  .argument("<path>", "folder to index")
  .option("--include-private", "include private-looking files such as .env and key files")
  .option("--max-size <mb>", "skip files larger than this many MB", "10")
  .description("Index a folder")
  .action(async (target: string, options: { includePrivate?: boolean; maxSize: string }) => {
    const spinner = startSpinner(`Indexing ${target}`);
    try {
      const result = await apiPost<IndexResponse>("/index", {
        path: target,
        include_private: Boolean(options.includePrivate),
        max_file_bytes: Math.max(1, Number(options.maxSize) || 10) * 1024 * 1024,
      });
      spinner?.stop();
      console.log(chalk.green(`Indexed ${result.indexed} changed files from ${result.root}`));
      console.log(
        chalk.gray(
          `Scanned ${result.scanned}, skipped ${result.skipped}, private ${result.skipped_private}, ignored ${result.skipped_ignored}, large ${result.skipped_large}, removed ${result.removed}, failed ${result.failed}, total ${result.total}`,
        ),
      );
    } catch (error) {
      spinner?.fail("Indexing failed");
      console.error(chalk.red(error instanceof Error ? error.message : String(error)));
      process.exitCode = 1;
    }
  });

program
  .command("status")
  .description("Show index status")
  .action(async () => {
    try {
      const status = await apiGet<StatusResponse>("/status");
      console.log(chalk.bold("Scout index"));
      console.log(`Files: ${chalk.cyan(status.files.toLocaleString())}`);
      console.log(`Size: ${chalk.cyan(formatBytes(status.bytes))}`);
      console.log(`Last indexed: ${chalk.cyan(formatDate(status.last_indexed_at))}`);
      console.log(`Database: ${chalk.gray(status.db_path)}`);
      console.log(`Configured folders: ${chalk.cyan(status.config.folders.length.toLocaleString())}`);
    } catch (error) {
      console.error(chalk.red(error instanceof Error ? error.message : String(error)));
      process.exitCode = 1;
    }
  });

program
  .command("stats")
  .description("Show index analytics")
  .option("--json", "print raw JSON")
  .action(async (options: { json?: boolean }) => {
    try {
      const stats = await apiGet<StatsResponse>("/stats");
      if (options.json) {
        console.log(JSON.stringify(stats, null, 2));
        return;
      }
      console.log(chalk.bold("Scout analytics"));
      console.log(`Files: ${chalk.cyan(stats.summary.files.toLocaleString())}`);
      console.log(`Folders: ${chalk.cyan(stats.summary.folders.toLocaleString())}`);
      console.log(`Size: ${chalk.cyan(formatBytes(stats.summary.bytes))}`);
      console.log(`Last indexed: ${chalk.cyan(formatDate(stats.summary.last_indexed_at))}`);
      console.log(chalk.bold("\nTop extensions"));
      for (const item of stats.extensions) {
        console.log(`${chalk.cyan(item.extension)}  ${item.count.toLocaleString()} files  ${formatBytes(item.bytes)}`);
      }
      console.log(chalk.bold("\nLargest files"));
      for (const item of stats.largest) {
        console.log(`${chalk.cyan(item.name)}  ${formatBytes(item.size)}  ${chalk.gray(item.path)}`);
      }
    } catch (error) {
      console.error(chalk.red(error instanceof Error ? error.message : String(error)));
      process.exitCode = 1;
    }
  });

program
  .command("recent")
  .description("Show recently modified indexed files")
  .option("-k, --limit <number>", "number of files", "10")
  .option("-e, --ext <extension>", "filter by extension")
  .option("--json", "print raw JSON")
  .action(async (options: { limit: string; ext?: string; json?: boolean }) => {
    try {
      const params = new URLSearchParams({ limit: String(Number(options.limit) || 10) });
      if (options.ext) params.set("extension", options.ext);
      const recent = await apiGet<RecentResponse>(`/recent?${params.toString()}`);
      if (options.json) {
        console.log(JSON.stringify(recent, null, 2));
        return;
      }
      console.log(chalk.green(`Recent files: ${recent.count}`));
      printFileRows(recent.results);
    } catch (error) {
      console.error(chalk.red(error instanceof Error ? error.message : String(error)));
      process.exitCode = 1;
    }
  });

program
  .command("preview")
  .argument("<path>", "file path to preview")
  .option("-q, --query <query>", "focus preview around a query")
  .option("-n, --lines <number>", "number of lines", "16")
  .option("--json", "print raw JSON")
  .description("Preview an indexed or local text file")
  .action(async (target: string, options: { query?: string; lines: string; json?: boolean }) => {
    try {
      const preview = await apiPost<PreviewResponse>("/preview", {
        path: target,
        query: options.query,
        lines: Number(options.lines) || 16,
      });
      if (options.json) {
        console.log(JSON.stringify(preview, null, 2));
        return;
      }
      printPreview(preview);
    } catch (error) {
      console.error(chalk.red(error instanceof Error ? error.message : String(error)));
      process.exitCode = 1;
    }
  });

program
  .command("suggest")
  .description("Suggest useful searches from the current index")
  .action(async () => {
    try {
      const response = await apiGet<SuggestResponse>("/suggest");
      console.log(chalk.bold("Try these searches"));
      for (const suggestion of response.suggestions) {
        console.log(`${chalk.gray(">")} scout "${suggestion}"`);
      }
    } catch (error) {
      console.error(chalk.red(error instanceof Error ? error.message : String(error)));
      process.exitCode = 1;
    }
  });

program
  .command("clean")
  .description("Remove deleted files from the index")
  .action(async () => {
    try {
      const response = await apiPost<CleanResponse>("/clean", {});
      console.log(chalk.green(`Removed ${response.removed} missing files. Total indexed: ${response.total}`));
    } catch (error) {
      console.error(chalk.red(error instanceof Error ? error.message : String(error)));
      process.exitCode = 1;
    }
  });

program
  .command("privacy")
  .description("Show Scout's default private-file protections")
  .action(() => {
    console.log(chalk.bold("Scout privacy defaults"));
    console.log(`${chalk.green("Skipped folders:")} .git, node_modules, dist, build, .venv, cache folders`);
    console.log(`${chalk.green("Skipped private files:")} .env, .env.local, private keys, certificates, token/secret/credential files`);
    console.log(`${chalk.green("Skipped huge files:")} over 10 MB by default`);
    console.log(chalk.gray("Override for one index run: scout index <folder> --include-private --max-size 50"));
  });

program
  .command("security")
  .argument("[path]", "folder to audit; defaults to configured folders")
  .description("Prove private-looking files are not indexed")
  .action(async (target?: string) => {
    try {
      const result = await apiPost<SecurityResponse>("/security", { path: target });
      console.log(chalk.bold("Scout security audit"));
      console.log(`Indexed private files: ${result.safe ? chalk.green("0") : chalk.red(String(result.indexed_private_count))}`);
      console.log(`Private-looking files found on disk: ${chalk.cyan(result.private_candidates_found.toLocaleString())}`);
      if (result.private_candidates_sample.length > 0) {
        console.log(chalk.gray("Sample private-looking files Scout should skip:"));
        for (const item of result.private_candidates_sample) {
          console.log(chalk.gray(`- ${item}`));
        }
      }
      if (!result.safe) {
        console.log(chalk.red("Private-looking files are currently indexed:"));
        for (const item of result.indexed_private_sample) {
          console.log(chalk.red(`- ${item}`));
        }
        process.exitCode = 1;
      }
    } catch (error) {
      console.error(chalk.red(error instanceof Error ? error.message : String(error)));
      process.exitCode = 1;
    }
  });

program
  .command("history")
  .option("-k, --limit <number>", "number of searches", "20")
  .option("--clear", "clear search history")
  .description("Show recent Scout searches")
  .action(async (options: { limit: string; clear?: boolean }) => {
    try {
      if (options.clear) {
        const result = await apiPost<{ removed: number }>("/history/clear", {});
        console.log(chalk.green(`Cleared ${result.removed} history entries.`));
        return;
      }
      const history = await apiGet<HistoryResponse>(`/history?limit=${Number(options.limit) || 20}`);
      if (history.results.length === 0) {
        console.log(chalk.yellow("No search history yet."));
        return;
      }
      for (const [index, item] of history.results.entries()) {
        console.log(
          `${chalk.gray(`${index + 1}.`)} ${chalk.cyan(item.query)} ${chalk.gray(`${item.result_count} results  ${formatDate(item.created_at)}`)}`,
        );
      }
    } catch (error) {
      console.error(chalk.red(error instanceof Error ? error.message : String(error)));
      process.exitCode = 1;
    }
  });

program
  .command("reset")
  .description("Delete the local Scout index")
  .option("-y, --yes", "confirm reset")
  .action(async (options: { yes?: boolean }) => {
    if (!options.yes) {
      console.log(chalk.yellow("Refusing to reset without --yes."));
      console.log("Run: scout reset --yes");
      return;
    }
    try {
      const response = await apiPost<CleanResponse>("/reset", {});
      console.log(chalk.green(`Reset complete. Removed ${response.removed} indexed files.`));
    } catch (error) {
      console.error(chalk.red(error instanceof Error ? error.message : String(error)));
      process.exitCode = 1;
    }
  });

program
  .command("doctor")
  .description("Verify local backend setup")
  .action(async () => {
    try {
      const doctor = await apiGet<DoctorResponse>("/doctor");
      console.log(chalk.green("Scout backend is healthy"));
      console.log(`Python: ${doctor.python}`);
      console.log(`Platform: ${doctor.platform}`);
      console.log(`Database: ${doctor.database}`);
      console.log(`Config: ${doctor.config_path}`);
      console.log(`Core cwd: ${doctor.cwd}`);
    } catch (error) {
      console.error(chalk.red(error instanceof Error ? error.message : String(error)));
      process.exitCode = 1;
    }
  });

program
  .command("serve")
  .description("Run the Python backend in the foreground")
  .action(() => {
    const python = preferredPython();
    const args = python === "py" ? ["-3", "server.py"] : ["server.py"];
    const child = spawn(python, args, {
      cwd: coreDirectory(),
      stdio: "inherit",
    });
    console.log(chalk.gray(`Scout backend listening on port ${PORT}`));
    child.on("exit", (code) => {
      process.exitCode = code ?? 0;
    });
  });

program
  .argument("[query...]", "natural language search query")
  .option("-k, --limit <number>", "number of results", "10")
  .option("-e, --ext <extension>", "filter by extension, for example .py")
  .option("--json", "print raw JSON")
  .option("--open", "open the best result in VS Code when available")
  .option("--preview", "show a preview for the best result")
  .action(async (queryParts: string[], options: { limit: string; ext?: string; json?: boolean; open?: boolean; preview?: boolean }) => {
    if (!queryParts.length) {
      program.help();
      return;
    }
    const query = queryParts.join(" ");
    const spinner = startSpinner(`Searching "${query}"`);
    try {
      const response = await apiPost<SearchResponse>("/search", {
        query,
        limit: Number(options.limit),
        extension: options.ext,
      });
      spinner?.stop();
      if (options.json) {
        console.log(JSON.stringify(response, null, 2));
        return;
      }
      console.log(chalk.green(`Found ${response.count} result${response.count === 1 ? "" : "s"}`));
      printResults(response);
      const best = response.results[0];
      if (best && options.preview) {
        console.log("");
        const preview = await apiPost<PreviewResponse>("/preview", { path: best.path, query, lines: 14 });
        printPreview(preview);
      }
      if (best && options.open) {
        if (openInCode(best.path)) {
          console.log(chalk.green(`Opened ${best.name} in VS Code`));
        } else {
          openPath(best.path);
          console.log(chalk.green(`Opened ${best.name}`));
        }
      }
    } catch (error) {
      spinner?.fail("Search failed");
      console.error(chalk.red(error instanceof Error ? error.message : String(error)));
      process.exitCode = 1;
    }
  });

await program.parseAsync(process.argv);
