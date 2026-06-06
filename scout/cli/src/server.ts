import { spawn, type ChildProcess } from "node:child_process";
import { existsSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

export const HOST = process.env.SCOUT_HOST ?? "127.0.0.1";
export const PORT = Number(process.env.SCOUT_PORT ?? "7823");
export const BASE_URL = `http://${HOST}:${PORT}`;

let processHandle: ChildProcess | undefined;

const sleep = (ms: number) => new Promise((resolve) => setTimeout(resolve, ms));

export function coreDirectory(): string {
  const here = path.dirname(fileURLToPath(import.meta.url));
  const candidates = [
    path.resolve(here, "core"),
    path.resolve(here, "../core"),
    path.resolve(here, "../../core"),
    path.resolve(here, "../../../core"),
    path.resolve(process.cwd(), "../core"),
    path.resolve(process.cwd(), "core"),
  ];

  const found = candidates.find((candidate) => existsSync(path.join(candidate, "server.py")));
  if (!found) {
    throw new Error("Could not locate Scout Python core. Run from scout/cli or set up the repo structure from README.");
  }
  return found;
}

async function isHealthy(): Promise<boolean> {
  try {
    const response = await fetch(`${BASE_URL}/health`);
    if (!response.ok) {
      return false;
    }
    const health = (await response.json()) as { capabilities?: string[] };
    return Array.isArray(health.capabilities) && health.capabilities.includes("config");
  } catch {
    return false;
  }
}

export function pythonCandidates(): string[] {
  const configured = process.env.SCOUT_PYTHON;
  const localAppData = process.env.LOCALAPPDATA;
  const windowsInstalls = localAppData
    ? ["Python313", "Python312", "Python311", "Python310"].map((version) =>
        path.join(localAppData, "Programs", "Python", version, "python.exe"),
      )
    : [];
  const base = process.platform === "win32" ? ["py", ...windowsInstalls, "python"] : ["python3", "python"];
  return configured ? [configured, ...base] : base;
}

function pythonArgs(python: string, script: string): string[] {
  return python === "py" ? ["-3", script] : [script];
}

export function preferredPython(): string {
  return pythonCandidates()[0];
}

function isUsableCandidate(candidate: string): boolean {
  if (!path.isAbsolute(candidate)) {
    return true;
  }
  return existsSync(candidate);
}

function spawnCandidate(python: string): ChildProcess {
  const cwd = coreDirectory();
  const child = spawn(python, pythonArgs(python, "server.py"), {
    cwd,
    env: { ...process.env, PYTHONUNBUFFERED: "1" },
    detached: true,
    stdio: "ignore",
    windowsHide: true,
  });
  child.on("error", () => undefined);
  child.unref();
  return child;
}

export async function ensureServer(): Promise<void> {
  if (await isHealthy()) {
    return;
  }

  const attempted: string[] = [];
  for (const python of pythonCandidates().filter(isUsableCandidate)) {
    attempted.push(python);
    processHandle = spawnCandidate(python);
    for (let attempt = 0; attempt < 20; attempt += 1) {
      if (await isHealthy()) {
        return;
      }
      await sleep(250);
    }
    processHandle.kill();
  }

  throw new Error(
    `Scout backend did not become ready. Tried: ${attempted.join(", ")}. If an older Scout server is still running, set a fresh port like $env:SCOUT_PORT="7824" and retry.`,
  );
}

export function stopServer(): void {
  processHandle?.kill();
}

export async function apiGet<T>(route: string): Promise<T> {
  await ensureServer();
  const response = await fetch(`${BASE_URL}${route}`);
  if (!response.ok) {
    throw new Error(await response.text());
  }
  return (await response.json()) as T;
}

export async function apiPost<T>(route: string, body: unknown): Promise<T> {
  await ensureServer();
  const response = await fetch(`${BASE_URL}${route}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  if (!response.ok) {
    throw new Error(await response.text());
  }
  return (await response.json()) as T;
}
