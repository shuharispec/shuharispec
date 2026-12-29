import fs from "node:fs";
import os from "node:os";
import path from "node:path";

import { createGeminiFamilyAdapter } from "./antigravity.js";
import { createClaudeCodeAdapter } from "./claude.js";

/**
 * Resolves isolated or default home/state paths for all supported AI tools.
 * Setting `shuharispecHome` (or `SHUHARISPEC_HOME`) isolates Gemini, Claude, and state dirs.
 */
export function resolveEnvPaths(overrides = {}) {
  const home = os.homedir();
  const shuharispecHome =
    overrides.shuharispecHome ||
    process.env.SHUHARISPEC_HOME ||
    path.join(home, ".shuharispec");

  const hasIsolatedRoot = Boolean(overrides.shuharispecHome || process.env.SHUHARISPEC_HOME);

  const geminiHome =
    overrides.geminiHome ||
    process.env.GEMINI_HOME ||
    (hasIsolatedRoot ? path.join(shuharispecHome, "gemini") : path.join(home, ".gemini"));

  const claudeHome =
    overrides.claudeHome ||
    process.env.CLAUDE_HOME ||
    (hasIsolatedRoot ? path.join(shuharispecHome, "claude") : path.join(home, ".claude"));

  const stateDir =
    overrides.stateDir || process.env.SHUHARISPEC_STATE_DIR || shuharispecHome;

  return { shuharispecHome, geminiHome, claudeHome, stateDir };
}

/**
 * Removes entries in dstDir not in keepNames, syncing in-place to avoid Windows root EPERM.
 */
export function pruneUnselectedEntries(dstDir, keepNames) {
  if (!fs.existsSync(dstDir)) return;
  const keep = new Set(keepNames);
  for (const entry of fs.readdirSync(dstDir, { withFileTypes: true })) {
    if (!keep.has(entry.name)) {
      fs.rmSync(path.join(dstDir, entry.name), { recursive: true, force: true });
    }
  }
}

/**
 * Copies selected directories/files from srcDir to dstDir with optional backup on overwrite.
 */
export function copySelected(srcDir, dstDir, names, options = {}) {
  const { force = false, backupFn = null } = options;
  fs.mkdirSync(dstDir, { recursive: true });
  let copied = 0;
  let skipped = 0;
  let backedUp = 0;

  for (const name of names) {
    const src = path.join(srcDir, name);
    const dst = path.join(dstDir, name);
    if (!fs.existsSync(src)) continue;

    if (fs.existsSync(dst) && !force) {
      skipped++;
      continue;
    }

    if (fs.existsSync(dst) && force && backupFn) {
      if (backupFn(dst)) backedUp++;
    }

    fs.cpSync(src, dst, { recursive: true, force: true });
    copied++;
  }

  return { copied, skipped, backedUp };
}

/**
 * Copies GitLab repo bootstrap templates from rootDir into a global plugin directory
 * so `bootstrap_repo.py` works in plugin mode without a local repository clone.
 */
export function installGitlabRepoTemplates(rootDir, targetDir) {
  const repoTemplateFiles = [
    "scripts/ci/sync_kanban.py",
    ".githooks/commit-msg",
    ".gitlab/issue_templates/Feature.md",
    ".gitlab/issue_templates/Bug.md",
    ".gitlab/issue_templates/Chore.md",
  ];
  for (const relPath of repoTemplateFiles) {
    const srcFile = path.join(rootDir, relPath);
    if (fs.existsSync(srcFile)) {
      const dstFile = path.join(targetDir, relPath);
      fs.mkdirSync(path.dirname(dstFile), { recursive: true });
      fs.copyFileSync(srcFile, dstFile);
    }
  }
}

/**
 * Resolves skill names to install, applying optional #34-compatible filterSkills hook.
 */
export function selectSkillNames(kitDir, defaultSkills, opts = {}) {
  const srcSkillsDir = path.join(kitDir, "skills");
  let names = opts.includeAll
    ? fs
        .readdirSync(srcSkillsDir, { withFileTypes: true })
        .filter((e) => e.isDirectory())
        .map((e) => e.name)
        .sort()
    : [...defaultSkills];

  if (typeof opts.filterSkills === "function") {
    names = opts.filterSkills(names, opts);
  }
  return names;
}

/**
 * Resolves opt-in optional skill names from `kit/optional-skills/` (empty by default).
 */
export function selectOptionalSkillNames(kitDir, opts = {}) {
  const optDir = path.join(kitDir, "optional-skills");
  if (!fs.existsSync(optDir)) return [];
  const available = fs
    .readdirSync(optDir, { withFileTypes: true })
    .filter((e) => e.isDirectory())
    .map((e) => e.name)
    .sort();

  if (opts.includeOptional) return available;
  if (!opts.optionalSkills || opts.optionalSkills.length === 0) return [];

  const requested = new Set(opts.optionalSkills.map((s) => s.trim().toLowerCase()).filter(Boolean));
  return available.filter((name) => requested.has(name));
}

const ADAPTERS = {
  antigravity: createGeminiFamilyAdapter({
    id: "antigravity",
    displayName: "Google Antigravity",
  }),
  gemini: createGeminiFamilyAdapter({
    id: "gemini",
    displayName: "Gemini CLI",
  }),
  claude: createClaudeCodeAdapter(),
};

/**
 * Returns all registered Phase 1 adapter IDs.
 */
export function listAdapterIds() {
  return Object.keys(ADAPTERS);
}

/**
 * Parses `--tool <a,b|all>` into deduplicated adapter instances.
 */
export function resolveAdapters(toolOption, defaultTools = ["antigravity"]) {
  const raw = toolOption
    ? toolOption
        .split(",")
        .map((t) => t.trim().toLowerCase())
        .filter(Boolean)
    : defaultTools;

  const expanded = raw.includes("all") ? listAdapterIds() : raw;
  const unique = [...new Set(expanded)];

  return unique.map((id) => {
    const adapter = ADAPTERS[id];
    if (!adapter) {
      throw new Error(
        `Unknown tool: '${id}'. Supported: ${listAdapterIds().join(", ")}, all`,
      );
    }
    return adapter;
  });
}
