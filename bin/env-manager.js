import fs from "node:fs";
import os from "node:os";
import path from "node:path";

import { resolveAdapters, resolveEnvPaths } from "./adapters/index.js";

export const VALID_CHANNELS = new Set(["staging", "preprod", "prod", "local"]);

/**
 * Reads local ShuhariSpec state configuration (`config.json`) from stateDir.
 */
export function readLocalConfig(envPaths = resolveEnvPaths()) {
  const configPath = path.join(envPaths.stateDir, "config.json");
  if (!fs.existsSync(configPath)) return {};
  try {
    return JSON.parse(fs.readFileSync(configPath, "utf8"));
  } catch {
    return {};
  }
}

/**
 * Persists local ShuhariSpec state configuration (`config.json`) in stateDir.
 */
export function writeLocalConfig(config, envPaths = resolveEnvPaths()) {
  fs.mkdirSync(envPaths.stateDir, { recursive: true });
  const configPath = path.join(envPaths.stateDir, "config.json");
  fs.writeFileSync(configPath, `${JSON.stringify(config, null, 2)}\n`, "utf8");
  return configPath;
}

/**
 * Switches the active ShuhariSpec channel override (`staging|preprod|prod|local|auto`).
 * When `local` is selected, immediately installs workspace `kit/` into the target adapters.
 */
export async function runUse(channelArg, options = {}) {
  const {
    kitDir,
    rootDir,
    defaultSkills = [],
    defaultWorkflows = [],
    optionalSkills = [],
    includeOptional = false,
    tool = "antigravity",
    includeAll = false,
    envPaths = resolveEnvPaths(),
    silent = false,
    installRemoteChannel = null,
  } = options;

  const channel = (channelArg || "").toLowerCase();
  if (!channel || (channel !== "auto" && !VALID_CHANNELS.has(channel))) {
    throw new Error(
      `Invalid channel: '${channelArg || ""}'. Use: staging, preprod, prod, local, or auto`,
    );
  }

  const config = readLocalConfig(envPaths);
  if (channel === "auto") {
    delete config.channel;
  } else {
    config.channel = channel;
  }
  config.updatedAt = new Date().toISOString();
  const configPath = writeLocalConfig(config, envPaths);

  const adapters = resolveAdapters(tool);
  const installed = [];

  if (channel === "local") {
    for (const adapter of adapters) {
      const res = adapter.installGlobal(kitDir, rootDir, envPaths, {
        includeAll,
        defaultSkills,
        defaultWorkflows,
        optionalSkills,
        includeOptional,
      });
      installed.push({ tool: adapter.id, ...res });
    }
  } else if (channel !== "auto" && typeof installRemoteChannel === "function") {
    const res = await installRemoteChannel(channel, adapters, envPaths, {
      includeAll,
      defaultSkills,
      defaultWorkflows,
    });
    if (Array.isArray(res?.installed)) installed.push(...res.installed);
  }

  if (!silent) {
    if (channel === "auto") {
      console.log(`Local channel reset to 'auto' (remote cohorts.json) at ${configPath}`);
    } else {
      console.log(`Active channel set to '${channel}' at ${configPath}`);
      for (const item of installed) {
        console.log(`  [${item.tool}] ${item.installed} skills installed at ${item.path}`);
      }
      if (channel !== "local" && installed.length === 0) {
        console.log(`  Run 'shuharispec update --env ${channel}' to download and install.`);
      }
    }
  }

  return { channel, configPath, installed };
}

/**
 * Provisions an isolated sandbox environment in os.tmpdir() (or --dir) to validate
 * an environment end-to-end without touching real ~/.gemini or ~/.claude directories.
 */
export async function runTestEnv(channelArg, options = {}) {
  const {
    kitDir,
    rootDir,
    defaultSkills = [],
    defaultWorkflows = [],
    optionalSkills = [],
    includeOptional = false,
    tool = "antigravity",
    keep = false,
    dir = null,
    silent = false,
    runInitFn,
    runDoctorFn,
    installRemoteChannel = null,
  } = options;

  const channel = (channelArg || "local").toLowerCase();
  if (!VALID_CHANNELS.has(channel)) {
    throw new Error(
      `Invalid environment: '${channelArg}'. Use: staging, preprod, prod, or local`,
    );
  }

  const sandboxRoot = dir
    ? path.resolve(dir)
    : fs.mkdtempSync(path.join(os.tmpdir(), `shuharispec-sandbox-${channel}-`));

  const sandboxHome = path.join(sandboxRoot, "home");
  const sandboxProject = path.join(sandboxRoot, "project");
  fs.mkdirSync(sandboxHome, { recursive: true });
  fs.mkdirSync(sandboxProject, { recursive: true });

  const sandboxEnvPaths = resolveEnvPaths({ shuharispecHome: sandboxHome });
  const adapters = resolveAdapters(tool);
  const globalResults = [];

  if (channel === "local") {
    for (const adapter of adapters) {
      const res = adapter.installGlobal(kitDir, rootDir, sandboxEnvPaths, {
        defaultSkills,
        defaultWorkflows,
      });
      globalResults.push({ tool: adapter.id, ...res });
    }
  } else if (typeof installRemoteChannel === "function") {
    const res = await installRemoteChannel(channel, adapters, sandboxEnvPaths, {
      defaultSkills,
      defaultWorkflows,
    });
    if (Array.isArray(res?.installed)) globalResults.push(...res.installed);
    else if (Array.isArray(res)) globalResults.push(...res);
  } else {
    throw new Error(
      `Remote channel '${channel}' requires a download handler (shuharispec update). Use 'local' to validate the current workspace.`,
    );
  }

  const initResult = runInitFn(sandboxProject, new Set(), {
    silent: true,
    toolOption: tool,
    envPaths: sandboxEnvPaths,
  });
  const doctorReport = runDoctorFn(sandboxProject, {
    silent: true,
    toolOption: tool,
    envPaths: sandboxEnvPaths,
  });

  if (!keep && !dir) {
    fs.rmSync(sandboxRoot, { recursive: true, force: true });
  }

  if (!silent) {
    console.log(`ShuhariSpec test-env [${channel}] -> ${keep || dir ? sandboxRoot : "(cleaned after test)"}`);
    for (const g of globalResults) {
      console.log(`  Global [${g.tool}]: ${g.installed} skills -> ${g.path}`);
    }
    console.log(`  Sandbox project: ${sandboxProject} (gaps: ${doctorReport.gaps.length})`);
  }

  return {
    channel,
    sandboxRoot: keep || dir ? sandboxRoot : null,
    globalResults,
    initResult,
    doctorReport,
  };
}
