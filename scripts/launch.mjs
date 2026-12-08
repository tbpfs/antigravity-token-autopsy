#!/usr/bin/env node
/**
 * Cross-platform zero-dependency launcher for Token Autopsy MCP server.
 * Probes Python >= 3.10 using only Node.js built-in modules and runs server.py with -B.
 */

import { spawn, spawnSync } from "node:child_process";
import { existsSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const HERE = path.dirname(fileURLToPath(import.meta.url));
const SERVER_SCRIPT = path.resolve(HERE, "..", "server", "server.py");
const VERSION_PROBE = "import sys; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)";

function probePython(cmd, prefixArgs) {
  if (cmd.includes("/") || cmd.includes("\\")) {
    if (!existsSync(cmd)) {
      return false;
    }
  }
  const res = spawnSync(cmd, [...prefixArgs, "-c", VERSION_PROBE], {
    stdio: "ignore",
    timeout: 3000,
    windowsHide: true,
    shell: false,
  });
  return !res.error && res.status === 0;
}

function findPython() {
  const candidates = [];
  const envPython = (process.env.TOKEN_AUTOPSY_PYTHON || "").trim();
  if (envPython) {
    candidates.push({ cmd: envPython, prefixArgs: [] });
  }

  if (process.platform === "win32") {
    candidates.push(
      { cmd: "python", prefixArgs: [] },
      { cmd: "py", prefixArgs: ["-3"] },
      { cmd: "python3", prefixArgs: [] }
    );
  } else {
    candidates.push(
      { cmd: "python3", prefixArgs: [] },
      { cmd: "python", prefixArgs: [] },
      { cmd: "/opt/homebrew/bin/python3", prefixArgs: [] },
      { cmd: "/usr/local/bin/python3", prefixArgs: [] },
      { cmd: "/usr/bin/python3", prefixArgs: [] }
    );
  }

  for (const candidate of candidates) {
    if (probePython(candidate.cmd, candidate.prefixArgs)) {
      return candidate;
    }
  }
  return null;
}

if (!existsSync(SERVER_SCRIPT)) {
  process.stderr.write(`Token Autopsy error: server script not found at ${SERVER_SCRIPT}\n`);
  process.exit(1);
}

const chosen = findPython();
if (!chosen) {
  process.stderr.write(
    "Token Autopsy error: Python 3.10+ was not found.\n" +
      "Install Python 3.10+ from python.org or set TOKEN_AUTOPSY_PYTHON to your Python 3.10+ executable path.\n"
  );
  process.exit(1);
}

const child = spawn(
  chosen.cmd,
  [...chosen.prefixArgs, "-B", SERVER_SCRIPT, ...process.argv.slice(2)],
  {
    stdio: "inherit",
    windowsHide: true,
    shell: false,
  }
);

let finished = false;

for (const sig of ["SIGINT", "SIGTERM"]) {
  process.on(sig, () => {
    if (!finished) {
      try {
        child.kill(sig);
      } catch {
        // Ignore errors if child already exited.
      }
    }
  });
}

child.on("error", (err) => {
  finished = true;
  process.stderr.write(`Token Autopsy error: failed to launch Python server: ${err.message}\n`);
  process.exit(1);
});

child.on("exit", (code, signal) => {
  finished = true;
  if (code !== null) {
    process.exit(code);
  }
  if (signal === "SIGINT") {
    process.exit(130);
  }
  if (signal === "SIGTERM") {
    process.exit(143);
  }
  process.exit(1);
});
