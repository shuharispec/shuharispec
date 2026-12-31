#!/usr/bin/env node

import { execFileSync } from "node:child_process";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";

import { auditArchitecture, scaffoldArchitecture, scanDeepInventory } from "./arch-scanner.js";
import { resolveAdapters, resolveEnvPaths } from "./adapters/index.js";
import { runTestEnv, runUse } from "./env-manager.js";
import { hashEmail, installFromRemoteChannel, runUpdate } from "./update-check.js";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const ROOT_DIR = path.resolve(__dirname, "..");
const KIT_DIR = fs.existsSync(path.join(ROOT_DIR, "kit"))
  ? path.join(ROOT_DIR, "kit")
  : fs.existsSync(path.join(ROOT_DIR, "templates")) &&
      fs.existsSync(path.join(ROOT_DIR, "plugin.json"))
    ? ROOT_DIR
    : path.join(ROOT_DIR, ".agents");

const FULL_AGENT_DIRS = [
  "rules",
  "scripts",
  "hooks",
  "schemas",
  "templates",
];

const FULL_AGENT_FILES = ["VERSION", "hooks.json"];

const PLUGIN_SKILLS = [
  "dev",
  "estimates",
  "flow",
  "gitlab-issues",
  "idea",
  "kpi",
  "lean-inception",
  "meeting",
  "miro",
  "photo",
  "portfolio",
  "proto",
  "qa",
  "refin",
  "release",
  "kaizen",
  "setup",
  "team",
];

const OPTIONAL_SKILLS = ["discord", "email", "teams", "whatsapp"];

/**
 * Prints CLI usage instructions.
 */
export function printUsage() {
  console.log(`ShuhariSpec CLI

Usage:
  shuharispec init [--target <dir>] [--tool antigravity|gemini|claude|all] [--role standalone|hub|satellite] [--with-arch] [--lang en|pt-BR] [--profile app|toolkit] [--copy-kit | --plugin] [--force]
  shuharispec doctor [--target <dir>] [--tool ...] [--deep] [--json]
  shuharispec publish-plugin [--tool antigravity|claude|all] [--all] [--dry-run]
  shuharispec use <staging|preprod|prod|local|auto> [--tool ...] [--all]
  shuharispec update [--env <staging|preprod|prod>] [--tool ...] [--check] [--yes] [--no-cache]
  shuharispec test-env <staging|preprod|prod|local> [--tool ...] [--keep] [--dir <path>]
  shuharispec cohort hash <email>
  shuharispec list

Commands:
  init            Initialize project layer (.agents/memory/, docs/, CLAUDE.md)
  doctor          Run deterministic Gap Analysis on the target project
  publish-plugin  Publish global plugin for selected tools
  use             Switch active channel ('local' installs immediately from workspace kit/)
  update          Check remote cohort/manifest and update global plugins after confirmation
  test-env        Validate an environment in an isolated sandbox without touching ~/.gemini or ~/.claude
  cohort hash     Generate normalized email SHA-256 for release/cohorts.json
  list            List available skills in the kit

Options:
  --target <dir>  Target project directory (default: current directory)
  --tool <list>   Target tools: antigravity, gemini, claude, all (default: antigravity)
  --role <role>   Project role for init: standalone (default), hub, satellite
  --with-arch     Scaffold docs/architecture/ templates during init
  --lang <lang>   Template language for init --with-arch: en (default) or pt-BR
  --profile <p>   Project profile for init --with-arch: app (default) or toolkit
  --deep          Include deterministic codebase inventory in doctor (no .env reads)
  --copy-kit      Copy full kit layers (.agents/skills, rules, etc.) into target
  --plugin        Copy only generic plugin skills into target
  --force         Overwrite existing files (backs up dirty/untracked files to os.tmpdir())
  --keep          Keep sandbox directory after test-env
  --dir <path>    Explicit sandbox directory for test-env
  --json          Structured JSON output (for doctor)
  --dry-run       Simulate plugin publish without modifying files
  --with <list>   Include optional skills (e.g. --with whatsapp,teams)
  --with-optional Include all optional skills (discord, email, teams, whatsapp)
`);
}

/**
 * Parses CLI arguments into command, flags, and --target value.
 */
export function parseArgs(argv) {
  const flags = new Set();
  const args = [];
  let command = null;
  let target = null;
  let tool = null;
  let dir = null;
  let env = null;
  let withSkills = null;
  let role = null;
  let lang = null;
  let profile = null;

  for (let i = 0; i < argv.length; i++) {
    const arg = argv[i];
    if (arg === "--target" && i + 1 < argv.length) {
      target = argv[++i];
    } else if (arg.startsWith("--target=")) {
      target = arg.slice("--target=".length);
    } else if (arg === "--tool" && i + 1 < argv.length) {
      tool = argv[++i];
    } else if (arg.startsWith("--tool=")) {
      tool = arg.slice("--tool=".length);
    } else if (arg === "--dir" && i + 1 < argv.length) {
      dir = argv[++i];
    } else if (arg.startsWith("--dir=")) {
      dir = arg.slice("--dir=".length);
    } else if (arg === "--env" && i + 1 < argv.length) {
      env = argv[++i];
    } else if (arg.startsWith("--env=")) {
      env = arg.slice("--env=".length);
    } else if (arg === "--with" && i + 1 < argv.length) {
      withSkills = argv[++i];
    } else if (arg.startsWith("--with=")) {
      withSkills = arg.slice("--with=".length);
    } else if (arg === "--role" && i + 1 < argv.length) {
      role = argv[++i];
    } else if (arg.startsWith("--role=")) {
      role = arg.slice("--role=".length);
    } else if (arg === "--lang" && i + 1 < argv.length) {
      lang = argv[++i];
    } else if (arg.startsWith("--lang=")) {
      lang = arg.slice("--lang=".length);
    } else if (arg === "--profile" && i + 1 < argv.length) {
      profile = argv[++i];
    } else if (arg.startsWith("--profile=")) {
      profile = arg.slice("--profile=".length);
    } else if (arg.startsWith("-")) {
      flags.add(arg);
    } else if (!command) {
      command = arg;
    } else {
      args.push(arg);
    }
  }

  return { command, args, flags, target, tool, dir, env, withSkills, role, lang, profile };
}

function getAllEntries(dirPath, isDirectory) {
  if (!fs.existsSync(dirPath)) return [];
  return fs
    .readdirSync(dirPath, { withFileTypes: true })
    .filter((entry) => (isDirectory ? entry.isDirectory() : entry.isFile()))
    .map((entry) => entry.name)
    .sort();
}

function runGit(targetDir, args) {
  try {
    return execFileSync("git", args, {
      cwd: targetDir,
      encoding: "utf8",
      stdio: ["ignore", "pipe", "ignore"],
    }).trim();
  } catch {
    return null;
  }
}

/**
 * Inspects Git repository state, branches, remote host, and dirty paths.
 */
export function getGitState(targetDir) {
  const inside = runGit(targetDir, ["rev-parse", "--is-inside-work-tree"]);
  if (inside !== "true") {
    return {
      isRepo: false,
      branches: [],
      remoteUrl: null,
      host: "none",
      dirtyPaths: new Set(),
    };
  }

  const branchOut = runGit(targetDir, ["branch", "--format=%(refname:short)"]) || "";
  const branches = branchOut.split(/\r?\n/).map((b) => b.trim()).filter(Boolean);
  const remoteUrl = runGit(targetDir, ["remote", "get-url", "origin"]);
  const statusOut = runGit(targetDir, ["status", "--porcelain"]) || "";
  const dirtyPaths = new Set(
    statusOut
      .split(/\r?\n/)
      .filter(Boolean)
      .map((line) => line.slice(3).trim().replace(/\\/g, "/")),
  );

  let host = "other";
  if (!remoteUrl) host = "none";
  else if (remoteUrl.includes("gitlab")) host = "gitlab";
  else if (remoteUrl.includes("github")) host = "github";
  else if (remoteUrl.includes("dev.azure.com") || remoteUrl.includes("visualstudio.com")) {
    host = "azure";
  }

  return { isRepo: true, branches, remoteUrl, host, dirtyPaths };
}

function isDirtyOrUntracked(targetDir, dstPath, gitState) {
  if (!gitState.isRepo) return true;
  const rel = path.relative(targetDir, dstPath).replace(/\\/g, "/");
  for (const dirty of gitState.dirtyPaths) {
    if (dirty === rel || dirty.startsWith(`${rel}/`) || rel.startsWith(`${dirty}/`)) {
      return true;
    }
  }
  return false;
}

function backupToTmpIfNeeded(targetDir, dstPath, gitState, backupRoot) {
  if (!fs.existsSync(dstPath)) return null;
  if (!isDirtyOrUntracked(targetDir, dstPath, gitState)) return null;

  const rel = path.relative(targetDir, dstPath);
  const backupDst = path.join(backupRoot, rel);
  fs.mkdirSync(path.dirname(backupDst), { recursive: true });
  fs.cpSync(dstPath, backupDst, { recursive: true, force: true });
  return backupDst;
}

function copySelected(srcDir, dstDir, names, options) {
  const { force, targetDir, gitState, backupRoot } = options;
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

    if (fs.existsSync(dst) && force && targetDir && gitState && backupRoot) {
      if (backupToTmpIfNeeded(targetDir, dst, gitState, backupRoot)) {
        backedUp++;
      }
    }

    fs.cpSync(src, dst, { recursive: true, force: true });
    copied++;
  }

  return { copied, skipped, backedUp };
}

function copyIfMissing(srcPath, dstPath, replacements = {}) {
  if (!fs.existsSync(srcPath) || fs.existsSync(dstPath)) return false;
  fs.mkdirSync(path.dirname(dstPath), { recursive: true });
  let content = fs.readFileSync(srcPath, "utf8");
  for (const [key, value] of Object.entries(replacements)) {
    content = content.replaceAll(key, value);
  }
  fs.writeFileSync(dstPath, content, "utf8");
  return true;
}

function detectLegacyAndTools(targetDir, gitState) {
  const hasFile = (rel) => fs.existsSync(path.join(targetDir, rel));
  const files = fs.existsSync(targetDir) ? fs.readdirSync(targetDir) : [];

  const stacks = [];
  if (hasFile("package.json")) stacks.push("node");
  if (hasFile("pyproject.toml") || hasFile("requirements.txt")) stacks.push("python");
  if (files.some((f) => f.endsWith(".csproj") || f.endsWith(".sln"))) stacks.push("dotnet");
  if (hasFile("go.mod")) stacks.push("go");
  if (hasFile("Cargo.toml")) stacks.push("rust");

  let ciProvider = "none";
  if (hasFile(".gitlab-ci.yml")) ciProvider = "gitlab-ci";
  else if (hasFile(".github/workflows")) ciProvider = "github-actions";
  else if (hasFile("azure-pipelines.yml")) ciProvider = "azure-pipelines";

  const isLegacy =
    stacks.length > 0 ||
    ciProvider !== "none" ||
    hasFile("src") ||
    hasFile("app") ||
    (gitState.isRepo && gitState.branches.length > 0);

  return {
    projectType: isLegacy ? "legacy" : "new",
    stacks,
    ciProvider,
    hasGitHooks: hasFile(".githooks"),
    hasGitLabTemplates: hasFile(".gitlab/issue_templates"),
  };
}

/**
 * Runs deterministic Gap Analysis on targetDir.
 */
export function runDoctor(
  targetDir,
  { json = false, silent = false, toolOption = null, envPaths = resolveEnvPaths(), deep = false } = {},
) {
  const resolved = path.resolve(targetDir);
  if (!fs.existsSync(resolved)) {
    throw new Error(`Diretorio alvo nao encontrado: ${resolved}`);
  }

  const gitState = getGitState(resolved);
  const detected = detectLegacyAndTools(resolved, gitState);
  const agentsDir = path.join(resolved, ".agents");

  const projectConfigPath = path.join(agentsDir, "project-config.json");
  let projectConfig = null;
  if (fs.existsSync(projectConfigPath)) {
    try {
      projectConfig = JSON.parse(fs.readFileSync(projectConfigPath, "utf8"));
    } catch {
      projectConfig = null;
    }
  }
  const kitMode = projectConfig?.kitMode || "workspace";
  const role = projectConfig?.role || "standalone";

  const projectOwnedChecks = [
    ["memory/MEMORY.md", path.join(agentsDir, "memory", "MEMORY.md")],
    ["project-config.json", projectConfigPath],
    ["team-map.json", path.join(agentsDir, "team-map.json")],
  ];
  const kitLayerChecks = [
    ["rules", path.join(agentsDir, "rules")],
    ["agent", path.join(agentsDir, "agent")],
    ["skills", path.join(agentsDir, "skills")],
    ["workflows", path.join(agentsDir, "workflows")],
    ["scripts", path.join(agentsDir, "scripts")],
    ["schemas", path.join(agentsDir, "schemas")],
  ];

  const layers = Object.fromEntries(
    [...projectOwnedChecks, ...kitLayerChecks].map(([key, p]) => [key, fs.existsSync(p)]),
  );
  const archAudit = auditArchitecture(resolved, projectConfig);
  const docs = {
    features: fs.existsSync(path.join(resolved, "docs", "features")),
    specs: fs.existsSync(path.join(resolved, "docs", "specs")),
    worklog: fs.existsSync(path.join(resolved, "docs", "metrics", "worklog.jsonl")),
    portfolio: fs.existsSync(path.join(resolved, "docs", "portfolio")),
    architecture: archAudit,
  };

  const gaps = [];
  if (!gitState.isRepo) {
    gaps.push({
      severity: "medium",
      area: "git",
      message: "Diretorio nao e um repositorio Git.",
      action: "Inicializar Git (git init) antes de aplicar alteracoes em massa.",
    });
  }
  for (const [name, present] of projectOwnedChecks.map(([k]) => [k, layers[k]])) {
    if (!present) {
      let severity = "medium";
      let action = "Run: shuharispec init --target <dir> (project-only) or /setup.";
      if (name === "project-config.json") {
        severity = "high";
        action = "Run /setup to configure tools and generate .agents/project-config.json.";
      } else if (name === "team-map.json") {
        severity = "low";
        action = "Run /team init (or generate_team_map.py --init) to map users, roles, and communication plan.";
      }
      gaps.push({
        severity,
        area: "agents",
        message: `Missing project configuration: .agents/${name}`,
        action,
      });
    }
  }
  const localContactsExists = fs.existsSync(path.join(agentsDir, "team-contacts.local.json"));
  const gitignorePath = path.join(resolved, ".gitignore");
  const gitignoreLines = fs.existsSync(gitignorePath)
    ? fs
        .readFileSync(gitignorePath, "utf8")
        .split(/\r?\n/)
        .map((l) => l.trim().replace(/^\//, ""))
        .filter((l) => l && !l.startsWith("#"))
    : [];
  const localContactsIgnored = gitignoreLines.some((l) =>
    [".agents/team-contacts.local.json", ".agents/*.local.json", "*.local.json", "team-contacts.local.json"].includes(l),
  );
  if ((localContactsExists || layers["team-map.json"]) && !localContactsIgnored) {
    gaps.push({
      severity: localContactsExists ? "high" : "medium",
      area: "security",
      message: "Arquivo .gitignore nao protege .agents/team-contacts.local.json.",
      action: "Adicionar .agents/team-contacts.local.json ao .gitignore (ou executar /team init).",
    });
  }
  if (kitMode === "local") {
    for (const [name] of kitLayerChecks) {
      if (!layers[name]) {
        gaps.push({
          severity: "medium",
          area: "agents",
          message: `Missing local layer (kitMode=local): .agents/${name}`,
          action: "Run: shuharispec init --target <dir> --copy-kit.",
        });
      }
    }
  }
  if (!docs.features) {
    gaps.push({
      severity: "low",
      area: "docs",
      message: "Missing docs/features/ directory.",
      action: "Create docs/features/ via shuharispec init and map features on demand (/refin photo).",
    });
  }
  if (!docs.worklog) {
    gaps.push({
      severity: "low",
      area: "metrics",
      message: "Missing docs/metrics/worklog.jsonl file.",
      action: "Create starter docs/metrics/worklog.jsonl via shuharispec init.",
    });
  }
  gaps.push(...archAudit.gaps);
  if (role === "hub" && !fs.existsSync(path.join(resolved, "docs", "portfolio", "objectives.json"))) {
    gaps.push({
      severity: "medium",
      area: "portfolio",
      message: "Missing docs/portfolio/objectives.json for Hub repository.",
      action: "Run: shuharispec init --role hub --target <dir> or /portfolio init.",
    });
  }

  const kanbanProvider = (projectConfig?.kanban?.provider || "none").toLowerCase();
  const adapters = { kanbanProvider, gitlab: null };
  if (kanbanProvider === "gitlab") {
    const hooksPath = gitState.isRepo
      ? runGit(resolved, ["config", "--get", "core.hooksPath"]) || null
      : null;
    const gitlabChecks = {
      issueTemplates: fs.existsSync(path.join(resolved, ".gitlab", "issue_templates", "Feature.md")),
      kanbanSyncCi: fs.existsSync(path.join(resolved, ".gitlab", "kanban-sync.yml")),
      syncScript: fs.existsSync(path.join(resolved, "scripts", "ci", "sync_kanban.py")),
      commitHook: fs.existsSync(path.join(resolved, ".githooks", "commit-msg")),
      hooksActivated: hooksPath === ".githooks",
    };
    adapters.gitlab = gitlabChecks;

    if (!gitlabChecks.issueTemplates || !gitlabChecks.kanbanSyncCi || !gitlabChecks.syncScript) {
      gaps.push({
        severity: "low",
        area: "adapter:gitlab",
        message: "Artefatos do adaptador GitLab Kanban incompletos (templates/CI sync).",
        action: "Executar bootstrap_repo.py <target> --audit e aplicar com aprovacao.",
      });
    }
    if (!gitlabChecks.commitHook || !gitlabChecks.hooksActivated) {
      gaps.push({
        severity: "low",
        area: "adapter:hooks",
        message: "Hook .githooks/commit-msg ausente ou core.hooksPath nao ativado.",
        action: "Ativar opt-in via bootstrap_repo.py <target> --activate-hooks.",
      });
    }
  }

  const toolAdapters = {};
  const selectedAdapters = resolveAdapters(toolOption || "all");
  for (const adapter of selectedAdapters) {
    const detectedAdapter = adapter.detect(resolved, envPaths);
    if (toolOption || detectedAdapter.detected) {
      const adapterReport = adapter.doctor(resolved, envPaths);
      toolAdapters[adapter.id] = {
        detected: detectedAdapter.detected,
        ...adapterReport.checks,
      };
      gaps.push(...adapterReport.gaps);
    }
  }

  const report = {
    targetDir: resolved,
    projectType: detected.projectType,
    kitMode,
    role,
    git: {
      isRepo: gitState.isRepo,
      host: gitState.host,
      branches: gitState.branches,
      dirtyCount: gitState.dirtyPaths.size,
    },
    detected,
    layers,
    docs,
    adapters,
    toolAdapters,
    gaps,
    ...(deep ? { deepInventory: scanDeepInventory(resolved) } : {}),
  };

  if (!silent) {
    const keyBranches = ["main", "master", "dev", "develop"].filter((b) =>
      gitState.branches.includes(b),
    );
    const branchSummary = gitState.isRepo
      ? `${gitState.host} (${gitState.branches.length} branches${keyBranches.length ? `; principais: ${keyBranches.join(", ")}` : ""})`
      : "nao inicializado";
    if (json) {
      console.log(JSON.stringify(report, null, 2));
    } else {
      console.log(`ShuhariSpec Doctor: ${resolved}`);
      console.log(`  Type:       ${report.projectType} (kitMode: ${kitMode})`);
      console.log(`  Git:        ${branchSummary}`);
      console.log(`  Stacks:     ${detected.stacks.join(", ") || "none detected"}`);
      console.log(`  CI:         ${detected.ciProvider}`);
      console.log(`  Gaps (${gaps.length}):`);
      for (const g of gaps) {
        console.log(`    - [${g.severity.toUpperCase()}] ${g.area}: ${g.message} -> ${g.action}`);
      }
    }
  }

  return report;
}

/**
 * Installs ShuhariSpec layers into targetDir/.agents/ and starter docs/.
 */
export function runInit(
  targetDir,
  flags,
  { silent = false, toolOption = null, roleOption = null, langOption = null, profileOption = null } = {},
) {
  const resolved = path.resolve(targetDir);
  const validRoles = new Set(["standalone", "hub", "satellite"]);
  if (roleOption && !validRoles.has(roleOption)) {
    throw new Error(`Invalid --role '${roleOption}'. Expected one of: standalone, hub, satellite.`);
  }
  const role = roleOption || "standalone";
  const onlyPlugin = flags.has("--plugin") || flags.has("--generic");
  const copyKit = flags.has("--copy-kit") || flags.has("--all") || onlyPlugin;
  const force = flags.has("--force");

  const gitState = getGitState(resolved);
  const timestamp = new Date().toISOString().replace(/[:.]/g, "-");
  const backupRoot = path.join(os.tmpdir(), "shuharispec-backups", timestamp);
  const copyOpts = { force, targetDir: resolved, gitState, backupRoot };

  const targetAgentDir = path.join(resolved, ".agents");
  let skillsRes = { copied: 0, skipped: 0, backedUp: 0 };
  let layersCopied = 0;
  let layersSkipped = 0;
  let totalBackedUp = 0;

  if (copyKit) {
    const srcSkillsDir = path.join(KIT_DIR, "skills");
    const skillNames = onlyPlugin ? PLUGIN_SKILLS : getAllEntries(srcSkillsDir, true);

    skillsRes = copySelected(
      srcSkillsDir,
      path.join(targetAgentDir, "skills"),
      skillNames,
      copyOpts,
    );
    totalBackedUp += skillsRes.backedUp;

    if (!onlyPlugin) {
      for (const dirName of FULL_AGENT_DIRS) {
        const srcSub = path.join(KIT_DIR, dirName);
        if (!fs.existsSync(srcSub)) continue;
        const entries = fs.readdirSync(srcSub);
        const res = copySelected(
          srcSub,
          path.join(targetAgentDir, dirName),
          entries,
          copyOpts,
        );
        layersCopied += res.copied;
        layersSkipped += res.skipped;
        totalBackedUp += res.backedUp;
      }

      const fileRes = copySelected(KIT_DIR, targetAgentDir, FULL_AGENT_FILES, copyOpts);
      layersCopied += fileRes.copied;
      layersSkipped += fileRes.skipped;
      totalBackedUp += fileRes.backedUp;
    }
  }

  const today = new Date().toISOString().slice(0, 10);
  const templateReplacements = {
    "{{DATE}}": today,
    "{{PROJECT_NAME}}": path.basename(resolved),
    "{{PROFILE}}": "app",
    "{{WORKING_LANGUAGE}}": "en",
    "{{KANBAN_PROVIDER}}": gitState.host === "gitlab" ? "gitlab" : "none",
    "{{INTEGRATION_BRANCH}}": gitState.branches.includes("dev") ? "dev" : "main",
    "{{STAGING_BRANCH}}": "main",
    "{{CI_PROVIDER}}": "none",
    "{{TEST_RUNNER}}": "unknown",
  };

  const memoryTemplatesDir = path.join(KIT_DIR, "templates", "memory");
  for (const file of ["MEMORY.md", "project-conventions.md", "tech-decisions.md"]) {
    copyIfMissing(
      path.join(memoryTemplatesDir, file),
      path.join(targetAgentDir, "memory", file),
      templateReplacements,
    );
  }
  copyIfMissing(
    path.join(KIT_DIR, "templates", "docs", "features-README.md"),
    path.join(resolved, "docs", "features", "README.md"),
  );
  const worklogPath = path.join(resolved, "docs", "metrics", "worklog.jsonl");
  if (!fs.existsSync(worklogPath)) {
    fs.mkdirSync(path.dirname(worklogPath), { recursive: true });
    fs.writeFileSync(worklogPath, "", "utf8");
  }

  let architectureRes = null;
  if (flags.has("--with-arch")) {
    architectureRes = scaffoldArchitecture(KIT_DIR, resolved, {
      lang: langOption || "en",
      profile: profileOption || "app",
      role,
      force,
    });
  }

  let portfolioScaffolded = false;
  if (role === "hub") {
    const portfolioDir = path.join(resolved, "docs", "portfolio");
    const snapshotsDir = path.join(portfolioDir, "snapshots");
    fs.mkdirSync(snapshotsDir, { recursive: true });
    const gitkeepPath = path.join(snapshotsDir, ".gitkeep");
    if (!fs.existsSync(gitkeepPath)) fs.writeFileSync(gitkeepPath, "", "utf8");
    const objectivesPath = path.join(portfolioDir, "objectives.json");
    if (!fs.existsSync(objectivesPath)) {
      fs.writeFileSync(
        objectivesPath,
        JSON.stringify({ schemaVersion: 1, objectives: [], dependencies: [] }, null, 2) + "\n",
        "utf8",
      );
    }
    const portfolioReadmePath = path.join(portfolioDir, "README.md");
    if (!fs.existsSync(portfolioReadmePath)) {
      fs.writeFileSync(
        portfolioReadmePath,
        "# Portfolio Governance Hub\n\n- **Objectives & Dependencies:** `docs/portfolio/objectives.json`\n- **Snapshots:** `docs/portfolio/snapshots/` (immutable, generated on demand via `/portfolio sync`)\n",
        "utf8",
      );
    }
    portfolioScaffolded = true;
  }

  const adapterUpdates = {};
  const selectedAdapters = resolveAdapters(toolOption);
  for (const adapter of selectedAdapters) {
    const res = adapter.installProject(KIT_DIR, resolved, {
      copyKit,
      force,
      defaultSkills: PLUGIN_SKILLS,
    });
    if (res.updated.length > 0) {
      adapterUpdates[adapter.id] = res.updated;
    }
  }

  if (!silent) {
    const modeLabel = !copyKit
      ? "project-only (no kit replication)"
      : onlyPlugin
        ? "plugin (generic)"
        : "copy-kit (full)";
    console.log(`ShuhariSpec init [${modeLabel}] at ${targetAgentDir}`);
    if (copyKit) {
      console.log(`  Skills:    ${skillsRes.copied} installed, ${skillsRes.skipped} kept`);
      if (!onlyPlugin) {
        console.log(`  Layers:    ${layersCopied} copied, ${layersSkipped} kept`);
      }
    } else {
      console.log("  Project layer: .agents/memory/, docs/features/, docs/metrics/worklog.jsonl");
    }
    for (const [toolId, files] of Object.entries(adapterUpdates)) {
      console.log(`  Adapter [${toolId}]: ${files.join(", ")}`);
    }
    if (totalBackedUp > 0) {
      console.log(`  Tmp backup (dirty/untracked): ${backupRoot}`);
    }
  }

  return {
    targetAgentDir,
    skillsRes,
    layersCopied,
    layersSkipped,
    adapterUpdates,
    portfolioScaffolded,
    architectureRes,
    backupRoot: totalBackedUp > 0 ? backupRoot : null,
  };
}

function runPublishPlugin(
  flags,
  { toolOption = null, optionalSkills = [], envPaths = resolveEnvPaths() } = {},
) {
  const includeAll = flags.has("--all");
  const includeOptional = flags.has("--with-optional");
  const dryRun = flags.has("--dry-run");
  const adapters = resolveAdapters(toolOption);

  for (const adapter of adapters) {
    const res = adapter.installGlobal(KIT_DIR, ROOT_DIR, envPaths, {
      includeAll,
      includeOptional,
      optionalSkills,
      dryRun,
      defaultSkills: PLUGIN_SKILLS,
    });
    if (dryRun) {
      console.log(`[dry-run][${adapter.id}] Target: ${res.path}`);
      console.log(`[dry-run][${adapter.id}] Skills (${res.skills.length}): ${res.skills.join(", ")}`);
    } else {
      console.log(`ShuhariSpec plugin [${adapter.displayName}] published to: ${res.path}`);
      console.log(`  Skills published: ${res.installed}`);
      if (res.legacyPath) {
        console.warn(
          `  WARNING: Legacy MentorKit plugin detected at ${res.legacyPath}. Remove it to avoid duplicate skills.`,
        );
      }
    }
  }
}

function runList() {
  const allSkills = getAllEntries(path.join(KIT_DIR, "skills"), true);
  const pluginSet = new Set(PLUGIN_SKILLS);
  const projectSkills = allSkills.filter((s) => !pluginSet.has(s));
  const optionalSkills = getAllEntries(path.join(KIT_DIR, "optional-skills"), true);

  console.log(`Plugin Skills (${PLUGIN_SKILLS.length}):`);
  console.log(`  ${PLUGIN_SKILLS.join(", ")}`);
  console.log(`\nOptional Skills — not installed by default (${optionalSkills.length || OPTIONAL_SKILLS.length}):`);
  console.log(`  ${(optionalSkills.length ? optionalSkills : OPTIONAL_SKILLS).join(", ")}`);
  console.log(`  (Use --with <list> or --with-optional to install)`);
  if (projectSkills.length > 0) {
    console.log(`\nProject Skills (${projectSkills.length}):`);
    console.log(`  ${projectSkills.join(", ")}`);
  }
}

function readPackageVersion() {
  for (const manifestName of ["package.json", "plugin.json"]) {
    try {
      const data = JSON.parse(
        fs.readFileSync(path.join(ROOT_DIR, manifestName), "utf8"),
      );
      if (data?.version) return data.version;
    } catch {
      // try next manifest
    }
  }
  return "0.0.0";
}

const isMain =
  process.argv[1] &&
  import.meta.url === pathToFileURL(fs.realpathSync(path.resolve(process.argv[1]))).href;

if (isMain) {
  try {
    const { command, args, flags, target, tool, dir, env, withSkills, role, lang, profile } = parseArgs(process.argv.slice(2));
    const targetDir = path.resolve(target || process.cwd());
    const optionalSkills = withSkills
      ? withSkills.split(",").map((s) => s.trim().toLowerCase()).filter(Boolean)
      : [];

    if (flags.has("--help") || flags.has("-h") || !command) {
      printUsage();
      process.exit(0);
    }

    if (command === "init") {
      runInit(targetDir, flags, { toolOption: tool, roleOption: role, langOption: lang, profileOption: profile });
    } else if (command === "doctor") {
      runDoctor(targetDir, { json: flags.has("--json"), toolOption: tool, deep: flags.has("--deep") });
    } else if (command === "publish-plugin") {
      runPublishPlugin(flags, { toolOption: tool, optionalSkills });
    } else if (command === "use") {
      await runUse(args[0], {
        kitDir: KIT_DIR,
        rootDir: ROOT_DIR,
        defaultSkills: PLUGIN_SKILLS,
        optionalSkills,
        includeOptional: flags.has("--with-optional"),
        tool: tool || "antigravity",
        includeAll: flags.has("--all"),
        installRemoteChannel: installFromRemoteChannel,
      });
    } else if (command === "update") {
      await runUpdate({
        currentVersion: readPackageVersion(),
        explicitEnv: env,
        tool: tool || "antigravity",
        includeAll: flags.has("--all"),
        checkOnly: flags.has("--check"),
        yes: flags.has("--yes") || flags.has("-y"),
        noCache: flags.has("--no-cache"),
        cwd: targetDir,
        defaultSkills: PLUGIN_SKILLS,
      });
    } else if (command === "test-env") {
      await runTestEnv(args[0] || "local", {
        kitDir: KIT_DIR,
        rootDir: ROOT_DIR,
        defaultSkills: PLUGIN_SKILLS,
        tool: tool || "antigravity",
        keep: flags.has("--keep"),
        dir,
        runInitFn: runInit,
        runDoctorFn: runDoctor,
        installRemoteChannel: installFromRemoteChannel,
      });
    } else if (command === "cohort" && args[0] === "hash") {
      if (!args[1]) {
        console.error("Usage: shuharispec cohort hash <email>");
        process.exit(1);
      }
      console.log(hashEmail(args[1]));
    } else if (command === "list") {
      runList();
    } else {
      console.error(`Unknown command: ${command}`);
      printUsage();
      process.exit(1);
    }
  } catch (err) {
    console.error(`Error: ${err?.message || err}`);
    process.exit(1);
  }
}
