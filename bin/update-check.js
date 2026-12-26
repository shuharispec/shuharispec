import { execFileSync } from "node:child_process";
import crypto from "node:crypto";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import readline from "node:readline/promises";

import { resolveAdapters, resolveEnvPaths } from "./adapters/index.js";
import { readLocalConfig, writeLocalConfig } from "./env-manager.js";

export const DEFAULT_MANIFEST_URL =
  process.env.SHUHARISPEC_MANIFEST_URL ||
  "https://shuharispec.gitlab.io/shuharispec/manifest.json";

export const DEFAULT_COHORTS_URL =
  process.env.SHUHARISPEC_COHORTS_URL ||
  "https://shuharispec.gitlab.io/shuharispec/cohorts.json";

export const CACHE_TTL_MS = 12 * 60 * 60 * 1000;
export const FETCH_TIMEOUT_MS = 3000;

/**
 * Computes normalized lowercase SHA-256 hash of a user email for zero-PII cohort lookup.
 */
export function hashEmail(email) {
  return crypto
    .createHash("sha256")
    .update(String(email || "").trim().toLowerCase())
    .digest("hex");
}

/**
 * Reads `git config user.email` from cwd without throwing.
 */
export function getGitUserEmail(cwd = process.cwd()) {
  try {
    const email = execFileSync("git", ["config", "--get", "user.email"], {
      cwd,
      encoding: "utf8",
      stdio: ["ignore", "pipe", "ignore"],
    }).trim();
    return email || null;
  } catch {
    return null;
  }
}

/**
 * Resolves the effective channel: explicit/env > local override > remote cohort > default ("prod").
 */
export function resolveAssignedChannel({
  explicitEnv = null,
  localConfig = {},
  cohorts = null,
  userEmail = null,
} = {}) {
  const envOverride = explicitEnv || process.env.SHUHARISPEC_CHANNEL;
  if (envOverride) return envOverride.toLowerCase();
  if (localConfig?.channel) return String(localConfig.channel).toLowerCase();

  if (cohorts?.members && userEmail) {
    const hashed = hashEmail(userEmail);
    if (cohorts.members[hashed]) {
      return String(cohorts.members[hashed]).toLowerCase();
    }
  }

  return String(cohorts?.defaultChannel || "prod").toLowerCase();
}

/**
 * Fetches JSON with a strict timeout, returning { ok, data, error } without throwing.
 */
export async function fetchJsonWithTimeout(
  url,
  timeoutMs = FETCH_TIMEOUT_MS,
  fetchImpl = globalThis.fetch,
) {
  if (typeof fetchImpl !== "function") {
    return { ok: false, error: "fetch_unavailable" };
  }
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  try {
    const res = await fetchImpl(url, { signal: controller.signal });
    if (!res.ok) {
      return { ok: false, error: `http_${res.status}` };
    }
    const data = await res.json();
    return { ok: true, data };
  } catch (err) {
    return { ok: false, error: err?.name === "AbortError" ? "timeout" : "network_error" };
  } finally {
    clearTimeout(timer);
  }
}

function readUpdateCache(envPaths) {
  const cachePath = path.join(envPaths.stateDir, "update-cache.json");
  if (!fs.existsSync(cachePath)) return null;
  try {
    return JSON.parse(fs.readFileSync(cachePath, "utf8"));
  } catch {
    return null;
  }
}

function writeUpdateCache(envPaths, payload) {
  fs.mkdirSync(envPaths.stateDir, { recursive: true });
  const cachePath = path.join(envPaths.stateDir, "update-cache.json");
  fs.writeFileSync(cachePath, `${JSON.stringify(payload, null, 2)}\n`, "utf8");
}

/**
 * Checks remote cohorts.json + manifest.json (with 12h TTL cache and offline-safe fallback).
 */
export async function checkForUpdate({
  currentVersion,
  envPaths = resolveEnvPaths(),
  explicitEnv = null,
  userEmail = getGitUserEmail(),
  noCache = false,
  manifestUrl = DEFAULT_MANIFEST_URL,
  cohortsUrl = DEFAULT_COHORTS_URL,
  fetchImpl = globalThis.fetch,
  now = Date.now(),
} = {}) {
  const localConfig = readLocalConfig(envPaths);
  const effectiveVersion = localConfig.installedVersion || currentVersion;

  if (!explicitEnv && localConfig.channel === "local") {
    return { updateAvailable: false, channel: "local", currentVersion: effectiveVersion };
  }

  let manifest = null;
  let cohorts = null;
  const cached = !noCache ? readUpdateCache(envPaths) : null;

  if (cached && now - Number(cached.checkedAt || 0) < CACHE_TTL_MS && cached.manifest) {
    manifest = cached.manifest;
    cohorts = cached.cohorts || null;
  } else {
    const [cohortsRes, manifestRes] = await Promise.all([
      fetchJsonWithTimeout(cohortsUrl, FETCH_TIMEOUT_MS, fetchImpl),
      fetchJsonWithTimeout(manifestUrl, FETCH_TIMEOUT_MS, fetchImpl),
    ]);
    if (!manifestRes.ok) {
      return {
        updateAvailable: false,
        offline: true,
        error: manifestRes.error,
        channel: resolveAssignedChannel({ explicitEnv, localConfig, userEmail }),
        currentVersion: effectiveVersion,
      };
    }
    manifest = manifestRes.data;
    cohorts = cohortsRes.ok ? cohortsRes.data : null;
    writeUpdateCache(envPaths, { checkedAt: now, manifest, cohorts });
  }

  const channel = resolveAssignedChannel({ explicitEnv, localConfig, cohorts, userEmail });
  const channelEntry = manifest?.channels?.[channel];
  if (!channelEntry?.version) {
    return {
      updateAvailable: false,
      channel,
      currentVersion: effectiveVersion,
    };
  }

  const updateAvailable =
    channelEntry.version !== effectiveVersion ||
    (localConfig.installedChannel && localConfig.installedChannel !== channel);

  return {
    updateAvailable,
    channel,
    currentVersion: effectiveVersion,
    targetVersion: channelEntry.version,
    tarballUrl: channelEntry.tarballUrl,
    sha256: channelEntry.sha256 || null,
    manifestEntry: channelEntry,
  };
}

/**
 * Verifies a file's SHA-256 hex digest against an expected hash.
 */
export function verifySha256(filePath, expectedHex) {
  const actual = crypto
    .createHash("sha256")
    .update(fs.readFileSync(filePath))
    .digest("hex")
    .toLowerCase();
  const expected = String(expectedHex || "").trim().toLowerCase();
  return { valid: Boolean(expected) && actual === expected, actual, expected };
}

function resolveRegistryToken(cwd = process.cwd()) {
  const envToken = (process.env.SHUHARISPEC_TOKEN || process.env.GITLAB_TOKEN || "").trim();
  if (envToken) return envToken;
  try {
    const envPath = path.join(cwd, ".env");
    if (!fs.existsSync(envPath)) return null;
    const content = fs.readFileSync(envPath, "utf8");
    for (const key of ["SHUHARISPEC_TOKEN", "GITLAB_TOKEN"]) {
      const match = content.match(new RegExp(`^\\s*${key}\\s*=\\s*["']?([^\\r\\n"']+)["']?`, "m"));
      if (match?.[1]?.trim()) return match[1].trim();
    }
  } catch {
    // ignore unreadable .env
  }
  return null;
}

/**
 * Downloads a tarball, verifies SHA-256, extracts to temp, and installs via selected adapters.
 */
export async function installFromRemoteChannel(channel, adapters, envPaths, options = {}) {
  const {
    defaultSkills = [],
    defaultWorkflows = [],
    includeAll = false,
    manifestUrl = DEFAULT_MANIFEST_URL,
    cohortsUrl = DEFAULT_COHORTS_URL,
    fetchImpl = globalThis.fetch,
    extractFn = null,
    cwd = process.cwd(),
  } = options;

  const check = await checkForUpdate({
    currentVersion: "0.0.0",
    envPaths,
    explicitEnv: channel,
    noCache: true,
    manifestUrl,
    cohortsUrl,
    fetchImpl,
  });

  if (check.offline || !check.tarballUrl) {
    throw new Error(
      `Unable to fetch remote tarball for channel '${channel}' (${check.error || "missing URL in manifest"}).`,
    );
  }

  const tmpRoot = fs.mkdtempSync(path.join(os.tmpdir(), `shuharispec-dl-${channel}-`));
  const tgzPath = path.join(tmpRoot, "package.tgz");
  const extractDir = path.join(tmpRoot, "extracted");
  fs.mkdirSync(extractDir, { recursive: true });

  try {
    const token = resolveRegistryToken(cwd);
    const fetchOpts = token ? { headers: { "PRIVATE-TOKEN": token } } : undefined;
    const res = fetchOpts
      ? await fetchImpl(check.tarballUrl, fetchOpts)
      : await fetchImpl(check.tarballUrl);
    if (!res.ok) {
      if (res.status === 401 || res.status === 403) {
        throw new Error(
          `Authentication failed (HTTP ${res.status}) while downloading package tarball for channel '${channel}': ${check.tarballUrl}\n` +
            `The GitLab Package Registry for this project is private or requires credentials.\n` +
            `Fix: set GITLAB_TOKEN (or SHUHARISPEC_TOKEN) in your environment or .env, or enable public Package Registry access in GitLab Settings > General > Visibility.`,
        );
      }
      if (res.status === 404) {
        throw new Error(
          `Package tarball not found (HTTP 404) for channel '${channel}': ${check.tarballUrl}\n` +
            `Verify that the release pipeline finished publishing to the GitLab Generic Package Registry.`,
        );
      }
      throw new Error(
        `Failed to download package tarball (HTTP ${res.status}) for channel '${channel}': ${check.tarballUrl}`,
      );
    }
    const buf = Buffer.from(await res.arrayBuffer());
    fs.writeFileSync(tgzPath, buf);

    if (check.sha256) {
      const checkHash = verifySha256(tgzPath, check.sha256);
      if (!checkHash.valid) {
        throw new Error(
          `SHA-256 invalido para ${check.tarballUrl}: esperado ${checkHash.expected}, obtido ${checkHash.actual}`,
        );
      }
    }

    if (typeof extractFn === "function") {
      extractFn(tgzPath, extractDir);
    } else {
      execFileSync("tar", ["-xzf", tgzPath, "-C", extractDir], { stdio: "pipe" });
    }

    const packageRoot = fs.existsSync(path.join(extractDir, "package"))
      ? path.join(extractDir, "package")
      : extractDir;
    const kitDir = fs.existsSync(path.join(packageRoot, "kit"))
      ? path.join(packageRoot, "kit")
      : path.join(packageRoot, ".agents");

    const installed = [];
    for (const adapter of adapters) {
      const r = adapter.installGlobal(kitDir, packageRoot, envPaths, {
        includeAll,
        defaultSkills,
        defaultWorkflows,
      });
      installed.push({ tool: adapter.id, ...r });
    }

    const localConfig = readLocalConfig(envPaths);
    localConfig.installedChannel = channel;
    localConfig.installedVersion = check.targetVersion;
    localConfig.updatedAt = new Date().toISOString();
    writeLocalConfig(localConfig, envPaths);

    return { channel, version: check.targetVersion, installed };
  } finally {
    fs.rmSync(tmpRoot, { recursive: true, force: true });
  }
}

async function defaultConfirm(question) {
  const rl = readline.createInterface({ input: process.stdin, output: process.stdout });
  try {
    const answer = await rl.question(question);
    return ["s", "sim", "y", "yes"].includes(answer.trim().toLowerCase());
  } finally {
    rl.close();
  }
}

/**
 * Checks for updates and installs global tool plugins after 1 explicit confirmation.
 */
export async function runUpdate(options = {}) {
  const {
    currentVersion,
    explicitEnv = null,
    tool = "antigravity",
    includeAll = false,
    checkOnly = false,
    yes = false,
    noCache = false,
    cwd = process.cwd(),
    envPaths = resolveEnvPaths(),
    defaultSkills = [],
    defaultWorkflows = [],
    manifestUrl = DEFAULT_MANIFEST_URL,
    cohortsUrl = DEFAULT_COHORTS_URL,
    fetchImpl = globalThis.fetch,
    confirmFn = defaultConfirm,
    silent = false,
  } = options;

  const status = await checkForUpdate({
    currentVersion,
    envPaths,
    explicitEnv,
    noCache: !checkOnly || noCache,
    manifestUrl,
    cohortsUrl,
    fetchImpl,
  });

  if (status.offline) {
    if (!silent) {
      console.log(`Unable to reach remote manifest (${status.error}). Keeping local version.`);
    }
    return { updated: false, offline: true, ...status };
  }

  if (!status.updateAvailable) {
    if (!silent) {
      console.log(
        `ShuhariSpec is already up to date on channel '${status.channel}' (${status.currentVersion}).`,
      );
    }
    return { updated: false, ...status };
  }

  if (!silent) {
    console.log(
      `New version [${status.channel}] available: ${status.currentVersion} -> ${status.targetVersion}`,
    );
  }

  if (checkOnly) {
    if (!silent) {
      console.log(`Run 'shuharispec update --env ${status.channel}' to update.`);
    }
    return { updated: false, checkOnly: true, ...status };
  }

  if (!yes) {
    const confirmed = await confirmFn(
      `Confirm global update to ${status.channel} (${status.targetVersion})? [y/N] `,
    );
    if (!confirmed) {
      if (!silent) console.log("Update cancelled by user.");
      return { updated: false, cancelled: true, ...status };
    }
  }

  const adapters = resolveAdapters(tool);
  const res = await installFromRemoteChannel(status.channel, adapters, envPaths, {
    defaultSkills,
    defaultWorkflows,
    includeAll,
    manifestUrl,
    cohortsUrl,
    fetchImpl,
    cwd,
  });

  const hasLocalCopyKit = fs.existsSync(path.join(cwd, ".agents", "skills"));
  if (!silent) {
    for (const item of res.installed) {
      console.log(`  [${item.tool}] ${item.installed} skills updated at ${item.path}`);
    }
    if (hasLocalCopyKit) {
      console.log(
        "Notice: this repository uses --copy-kit (.agents/skills/). Run 'shuharispec init --copy-kit --force' to update local files.",
      );
    }
  }

  return { updated: true, hasLocalCopyKit, ...res };
}
