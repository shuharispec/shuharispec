import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import test from "node:test";

import { parseArgs, runDoctor, runInit } from "./cli.js";
import { resolveEnvPaths } from "./adapters/index.js";
import { readLocalConfig, runTestEnv, runUse } from "./env-manager.js";
import {
  checkForUpdate,
  hashEmail,
  resolveAssignedChannel,
  runUpdate,
  verifySha256,
} from "./update-check.js";

function makeTempDir(prefix) {
  return fs.mkdtempSync(path.join(os.tmpdir(), prefix));
}

test("parseArgs extracts command, flags, and --target", () => {
  const parsed = parseArgs(["doctor", "--target", "../my-app", "--json"]);
  assert.equal(parsed.command, "doctor");
  assert.equal(parsed.target, "../my-app");
  assert.equal(parsed.flags.has("--json"), true);

  const inline = parseArgs(["init", "--target=/tmp/demo", "--force"]);
  assert.equal(inline.command, "init");
  assert.equal(inline.target, "/tmp/demo");
  assert.equal(inline.flags.has("--force"), true);
});

test("runDoctor detects new vs legacy project and missing layers", () => {
  const tmpNew = makeTempDir("mk-new-");
  const reportNew = runDoctor(tmpNew, { silent: true });
  assert.equal(reportNew.projectType, "new");
  assert.equal(reportNew.layers["project-config.json"], false);
  assert.ok(reportNew.gaps.length > 0);

  const tmpLegacy = makeTempDir("mk-legacy-");
  fs.writeFileSync(path.join(tmpLegacy, "package.json"), '{"name":"legacy"}');
  fs.writeFileSync(path.join(tmpLegacy, ".gitlab-ci.yml"), "stages: [test]\n");
  const reportLegacy = runDoctor(tmpLegacy, { silent: true });
  assert.equal(reportLegacy.projectType, "legacy");
  assert.deepEqual(reportLegacy.detected.stacks, ["node"]);
  assert.equal(reportLegacy.detected.ciProvider, "gitlab-ci");

  fs.rmSync(tmpNew, { recursive: true, force: true });
  fs.rmSync(tmpLegacy, { recursive: true, force: true });
});

test("runInit defaults to project-only without replicating ShuhariSpec skills or rules", () => {
  const tmpTarget = makeTempDir("mk-init-");
  const res = runInit(tmpTarget, new Set(), { silent: true });

  assert.equal(fs.existsSync(path.join(res.targetAgentDir, "skills")), false);
  assert.equal(fs.existsSync(path.join(res.targetAgentDir, "workflows")), false);
  assert.equal(fs.existsSync(path.join(res.targetAgentDir, "rules")), false);
  assert.equal(fs.existsSync(path.join(res.targetAgentDir, "agent")), false);
  assert.ok(fs.existsSync(path.join(res.targetAgentDir, "memory", "MEMORY.md")));
  assert.ok(fs.existsSync(path.join(tmpTarget, "docs", "features", "README.md")));
  assert.ok(fs.existsSync(path.join(tmpTarget, "docs", "metrics", "worklog.jsonl")));
  assert.equal(fs.existsSync(path.join(tmpTarget, ".ag-kit-backups")), false);
  assert.equal(fs.existsSync(path.join(tmpTarget, ".shuharispec-backups")), false);

  fs.rmSync(tmpTarget, { recursive: true, force: true });
});

test("runInit --copy-kit --force backs up dirty/untracked files to os.tmpdir() instead of target repo", () => {
  const tmpTarget = makeTempDir("mk-force-");
  runInit(tmpTarget, new Set(["--copy-kit"]), { silent: true });
  assert.ok(fs.existsSync(path.join(tmpTarget, ".agents", "rules", "kanban-workflow.md")));

  const forced = runInit(tmpTarget, new Set(["--copy-kit", "--force"]), { silent: true });

  assert.ok(forced.backupRoot);
  assert.ok(forced.backupRoot.startsWith(path.join(os.tmpdir(), "shuharispec-backups")));
  assert.equal(fs.existsSync(path.join(tmpTarget, ".shuharispec-backups")), false);

  fs.rmSync(tmpTarget, { recursive: true, force: true });
  fs.rmSync(forced.backupRoot, { recursive: true, force: true });
});

test("runDoctor skips GitLab adapter checks cleanly when kanban.provider is not gitlab", () => {
  const tmpTarget = makeTempDir("mk-nongitlab-");
  runInit(tmpTarget, new Set(), { silent: true });
  fs.writeFileSync(
    path.join(tmpTarget, ".agents", "project-config.json"),
    JSON.stringify({
      schemaVersion: 1,
      projectName: "demo",
      projectType: "new",
      profile: "app",
      workingLanguage: "en",
      kitMode: "workspace",
      kanban: { provider: "none" },
      git: { host: "none", branches: { integration: "main", staging: "main" } },
      ci: { provider: "none" },
      testing: { runner: "none" },
    }),
  );

  const report = runDoctor(tmpTarget, { silent: true });
  assert.equal(report.adapters.kanbanProvider, "none");
  assert.equal(report.adapters.gitlab, null);
  assert.equal(report.gaps.some((g) => g.area.startsWith("adapter:gitlab")), false);

  fs.rmSync(tmpTarget, { recursive: true, force: true });
});

test("runDoctor audits GitLab adapter artifacts when kanban.provider is gitlab", () => {
  const tmpTarget = makeTempDir("mk-gitlab-");
  runInit(tmpTarget, new Set(), { silent: true });
  fs.writeFileSync(
    path.join(tmpTarget, ".agents", "project-config.json"),
    JSON.stringify({
      schemaVersion: 1,
      projectName: "demo-gl",
      projectType: "legacy",
      profile: "app",
      workingLanguage: "en",
      kitMode: "workspace",
      kanban: { provider: "gitlab", project: "group/demo-gl" },
      git: { host: "gitlab", branches: { integration: "develop", staging: "main" } },
      ci: { provider: "gitlab-ci" },
      testing: { runner: "npm test" },
    }),
  );

  const report = runDoctor(tmpTarget, { silent: true });
  assert.equal(report.adapters.kanbanProvider, "gitlab");
  assert.equal(report.adapters.gitlab.issueTemplates, false);
  assert.equal(report.gaps.some((g) => g.area === "adapter:gitlab"), true);

  fs.rmSync(tmpTarget, { recursive: true, force: true });
});

test("runDoctor flags missing team-map.json and unignored team-contacts.local.json", () => {
  const tmpTarget = makeTempDir("mk-team-");
  runInit(tmpTarget, new Set(), { silent: true });

  const r1 = runDoctor(tmpTarget, { silent: true });
  assert.equal(r1.gaps.some((g) => g.message.includes("team-map.json")), true);

  fs.writeFileSync(path.join(tmpTarget, ".agents", "team-contacts.local.json"), "{}");
  const r2 = runDoctor(tmpTarget, { silent: true });
  assert.equal(r2.gaps.some((g) => g.area === "security" && g.severity === "high"), true);

  fs.writeFileSync(path.join(tmpTarget, ".gitignore"), ".agents/team-contacts.local.json\n");
  const r3 = runDoctor(tmpTarget, { silent: true });
  assert.equal(r3.gaps.some((g) => g.area === "security"), false);

  fs.rmSync(tmpTarget, { recursive: true, force: true });
});

test("runInit --tool claude updates CLAUDE.md idempotently without overwriting user content", () => {
  const tmpTarget = makeTempDir("mk-claude-");
  const claudeMd = path.join(tmpTarget, "CLAUDE.md");
  fs.writeFileSync(claudeMd, "# My Custom Project\n\nKeep this section intact.\n");

  const first = runInit(tmpTarget, new Set(), { silent: true, toolOption: "claude" });
  assert.ok(first.adapterUpdates.claude.includes("CLAUDE.md"));

  const afterFirst = fs.readFileSync(claudeMd, "utf8");
  assert.ok(afterFirst.includes("# My Custom Project"));
  assert.ok(afterFirst.includes("Keep this section intact."));
  assert.ok(afterFirst.includes("<!-- SHUHARISPEC:START -->"));
  assert.ok(afterFirst.includes("<!-- SHUHARISPEC:END -->"));

  const second = runInit(tmpTarget, new Set(), { silent: true, toolOption: "claude" });
  assert.equal(second.adapterUpdates.claude, undefined);
  assert.equal(fs.readFileSync(claudeMd, "utf8"), afterFirst);

  fs.rmSync(tmpTarget, { recursive: true, force: true });
});

test("runUse local installs workspace kit into isolated envPaths and auto clears override", async () => {
  const tmpHome = makeTempDir("mk-use-home-");
  const envPaths = resolveEnvPaths({ shuharispecHome: tmpHome });
  const rootDir = path.resolve(".");
  const kitDir = path.join(rootDir, "kit");

  const resLocal = await runUse("local", {
    kitDir,
    rootDir,
    defaultSkills: ["refin", "setup"],
    tool: "antigravity,claude",
    envPaths,
    silent: true,
  });

  assert.equal(resLocal.channel, "local");
  assert.equal(resLocal.installed.length, 2);
  assert.ok(fs.existsSync(path.join(envPaths.geminiHome, "config", "plugins", "shuharispec", "plugin.json")));
  assert.ok(fs.existsSync(path.join(envPaths.claudeHome, "skills", "shuharispec", "plugin.json")));
  assert.equal(readLocalConfig(envPaths).channel, "local");

  await runUse("auto", { kitDir, rootDir, envPaths, silent: true });
  assert.equal(readLocalConfig(envPaths).channel, undefined);

  fs.rmSync(tmpHome, { recursive: true, force: true });
});

test("runInit --role hub scaffolds docs/portfolio/ without copying kit internals and runDoctor defaults role to standalone", () => {
  const tmpStandalone = makeTempDir("mk-role-standalone-");
  runInit(tmpStandalone, new Set(), { silent: true });
  const docStandalone = runDoctor(tmpStandalone, { silent: true });
  assert.equal(docStandalone.role, "standalone");
  assert.equal(docStandalone.docs.portfolio, false);
  fs.rmSync(tmpStandalone, { recursive: true, force: true });

  const tmpHub = makeTempDir("mk-role-hub-");
  const hubRes = runInit(tmpHub, new Set(), { silent: true, roleOption: "hub" });
  assert.equal(hubRes.portfolioScaffolded, true);
  assert.equal(fs.existsSync(path.join(tmpHub, ".agents", "skills")), false);
  assert.ok(fs.existsSync(path.join(tmpHub, "docs", "portfolio", "objectives.json")));
  assert.ok(fs.existsSync(path.join(tmpHub, "docs", "portfolio", "snapshots", ".gitkeep")));
  assert.ok(fs.existsSync(path.join(tmpHub, "docs", "portfolio", "README.md")));
  fs.rmSync(tmpHub, { recursive: true, force: true });

  assert.throws(() => runInit(os.tmpdir(), new Set(), { silent: true, roleOption: "invalid" }), /Invalid --role/);
});

test("runTestEnv local runs isolated sandbox across antigravity and claude and cleans up", async () => {
  const rootDir = path.resolve(".");
  const kitDir = path.join(rootDir, "kit");

  const result = await runTestEnv("local", {
    kitDir,
    rootDir,
    defaultSkills: ["refin", "setup"],
    tool: "antigravity,claude",
    keep: false,
    silent: true,
    runInitFn: runInit,
    runDoctorFn: runDoctor,
  });

  assert.equal(result.channel, "local");
  assert.equal(result.sandboxRoot, null);
  assert.equal(result.globalResults.length, 2);
  assert.equal(result.doctorReport.toolAdapters.antigravity.hasGlobal, true);
  assert.equal(result.doctorReport.toolAdapters.claude.hasGlobal, true);
  assert.equal(result.doctorReport.toolAdapters.claude.hasManagedBlock, true);
});

test("resolveAssignedChannel enforces precedence and zero-PII email hashing", () => {
  const betaHash = hashEmail("  Beta.Tester@Example.com ");
  assert.equal(betaHash, hashEmail("beta.tester@example.com"));

  const cohorts = {
    schemaVersion: 1,
    defaultChannel: "prod",
    members: { [betaHash]: "staging" },
  };

  assert.equal(
    resolveAssignedChannel({ cohorts, userEmail: "beta.tester@example.com" }),
    "staging",
  );
  assert.equal(
    resolveAssignedChannel({ cohorts, userEmail: "other@example.com" }),
    "prod",
  );
  assert.equal(
    resolveAssignedChannel({
      localConfig: { channel: "preprod" },
      cohorts,
      userEmail: "beta.tester@example.com",
    }),
    "preprod",
  );
  assert.equal(
    resolveAssignedChannel({
      explicitEnv: "prod",
      localConfig: { channel: "preprod" },
      cohorts,
      userEmail: "beta.tester@example.com",
    }),
    "prod",
  );
});

test("checkForUpdate caches manifest/cohorts with TTL and degrades gracefully when offline", async () => {
  const tmpHome = makeTempDir("mk-cache-");
  const envPaths = resolveEnvPaths({ shuharispecHome: tmpHome });
  const betaEmail = "beta@example.com";
  let calls = 0;

  const mockFetch = async (url) => {
    calls++;
    if (url.endsWith("cohorts.json")) {
      return {
        ok: true,
        json: async () => ({
          defaultChannel: "prod",
          members: { [hashEmail(betaEmail)]: "staging" },
        }),
      };
    }
    return {
      ok: true,
      json: async () => ({
        channels: {
          staging: { version: "1.2.0-staging.1", tarballUrl: "https://example.com/s.tgz" },
          prod: { version: "1.1.0", tarballUrl: "https://example.com/p.tgz" },
        },
      }),
    };
  };

  const first = await checkForUpdate({
    currentVersion: "1.1.0",
    envPaths,
    userEmail: betaEmail,
    fetchImpl: mockFetch,
    now: 1000,
  });
  assert.equal(first.updateAvailable, true);
  assert.equal(first.channel, "staging");
  assert.equal(calls, 2);

  // Within 12h TTL -> uses cache (calls stays 2)
  const second = await checkForUpdate({
    currentVersion: "1.1.0",
    envPaths,
    userEmail: betaEmail,
    fetchImpl: mockFetch,
    now: 2000,
  });
  assert.equal(second.updateAvailable, true);
  assert.equal(calls, 2);

  // Offline fetch degrades gracefully
  const offlineRes = await checkForUpdate({
    currentVersion: "1.1.0",
    envPaths,
    userEmail: betaEmail,
    noCache: true,
    fetchImpl: async () => {
      throw new Error("ENOTFOUND");
    },
  });
  assert.equal(offlineRes.updateAvailable, false);
  assert.equal(offlineRes.offline, true);

  fs.rmSync(tmpHome, { recursive: true, force: true });
});

test("verifySha256 validates matching digest and rejects mismatch", () => {
  const tmpDir = makeTempDir("mk-sha-");
  const filePath = path.join(tmpDir, "sample.tgz");
  fs.writeFileSync(filePath, "shuharispec-tarball-bytes");

  const validCheck = verifySha256(
    filePath,
    "83862f1252931520873361075870917271608556066202704921849964015386",
  );
  assert.equal(validCheck.valid, false);

  const realCheck = verifySha256(filePath, validCheck.actual);
  assert.equal(realCheck.valid, true);

  fs.rmSync(tmpDir, { recursive: true, force: true });
});

test("runUpdate cancels cleanly when confirmation is declined", async () => {
  const tmpHome = makeTempDir("mk-upd-");
  const envPaths = resolveEnvPaths({ shuharispecHome: tmpHome });

  const mockFetch = async (url) => ({
    ok: true,
    json: async () =>
      url.endsWith("cohorts.json")
        ? { defaultChannel: "prod", members: {} }
        : { channels: { prod: { version: "1.2.0", tarballUrl: "https://example.com/p.tgz" } } },
  });

  const res = await runUpdate({
    currentVersion: "1.1.0",
    envPaths,
    fetchImpl: mockFetch,
    confirmFn: async () => false,
    silent: true,
  });

  assert.equal(res.updated, false);
  assert.equal(res.cancelled, true);

  fs.rmSync(tmpHome, { recursive: true, force: true });
});

test("Antigravity and Claude Code adapters install all 18 skills without workflows/ folder", async () => {
  const tmpHome = makeTempDir("mk-skills18-");
  const envPaths = resolveEnvPaths({ shuharispecHome: tmpHome });
  const rootDir = path.resolve(".");
  const kitDir = path.join(rootDir, "kit");
  const expectedSkills = [
    "dev", "estimates", "flow", "gitlab-issues", "idea", "kpi", "lean-inception",
    "meeting", "miro", "photo", "portfolio", "proto", "qa", "refin",
    "release", "kaizen", "setup", "team",
  ];

  const res = await runUse("local", {
    kitDir,
    rootDir,
    defaultSkills: expectedSkills,
    tool: "antigravity,claude",
    envPaths,
    silent: true,
  });

  assert.equal(res.installed.length, 2);
  const agPluginDir = path.join(envPaths.geminiHome, "config", "plugins", "shuharispec");
  const claudeDir = path.join(envPaths.claudeHome, "skills", "shuharispec");

  assert.equal(fs.existsSync(path.join(agPluginDir, "workflows")), false);
  for (const removed of ["pro", "pro-build", "suggest", "ticket"]) {
    assert.equal(fs.existsSync(path.join(agPluginDir, "skills", removed)), false);
  }
  for (const skill of expectedSkills) {
    assert.ok(fs.existsSync(path.join(agPluginDir, "skills", skill, "SKILL.md")), `Missing AG skill: ${skill}`);
    assert.ok(fs.existsSync(path.join(claudeDir, skill, "SKILL.md")), `Missing Claude skill: ${skill}`);
  }

  fs.rmSync(tmpHome, { recursive: true, force: true });
});

test("runDoctor stays compatible with legacy repositories that still have .agents/workflows/", () => {
  const tmpLegacy = makeTempDir("mk-legacy-wf-");
  fs.mkdirSync(path.join(tmpLegacy, ".agents", "workflows"), { recursive: true });
  fs.writeFileSync(path.join(tmpLegacy, ".agents", "workflows", "dev.md"), "# legacy\n");
  runInit(tmpLegacy, new Set(), { silent: true });

  const report = runDoctor(tmpLegacy, { silent: true });
  assert.equal(report.layers.workflows, true);
  assert.ok(fs.existsSync(path.join(tmpLegacy, ".agents", "workflows", "dev.md")));

  fs.rmSync(tmpLegacy, { recursive: true, force: true });
});

test("Optional skills (discord, email, teams, whatsapp) are NOT installed by default and install only when opted in", async () => {
  const tmpHome = makeTempDir("mk-opt-");
  const envPaths = resolveEnvPaths({ shuharispecHome: tmpHome });
  const rootDir = path.resolve(".");
  const kitDir = path.join(rootDir, "kit");
  const coreSkills = ["dev", "flow", "refin"];

  // Default: zero optional skills installed
  await runUse("local", {
    kitDir,
    rootDir,
    defaultSkills: coreSkills,
    tool: "antigravity,claude",
    envPaths,
    silent: true,
  });

  const agSkills = path.join(envPaths.geminiHome, "config", "plugins", "shuharispec", "skills");
  const claudeSkills = path.join(envPaths.claudeHome, "skills", "shuharispec");
  for (const opt of ["discord", "email", "teams", "whatsapp"]) {
    assert.equal(fs.existsSync(path.join(agSkills, opt)), false);
    assert.equal(fs.existsSync(path.join(claudeSkills, opt)), false);
  }

  // Selective opt-in (--with whatsapp,teams)
  const selective = await runUse("local", {
    kitDir,
    rootDir,
    defaultSkills: coreSkills,
    optionalSkills: ["whatsapp", "teams"],
    tool: "antigravity,claude",
    envPaths,
    silent: true,
  });
  assert.equal(selective.installed[0].installed, 5);
  assert.ok(fs.existsSync(path.join(agSkills, "whatsapp", "SKILL.md")));
  assert.ok(fs.existsSync(path.join(agSkills, "teams", "SKILL.md")));
  assert.equal(fs.existsSync(path.join(agSkills, "discord")), false);
  assert.equal(fs.existsSync(path.join(agSkills, "email")), false);
  assert.ok(fs.existsSync(path.join(claudeSkills, "whatsapp", "SKILL.md")));

  // Full opt-in (--with-optional)
  const allOpt = await runUse("local", {
    kitDir,
    rootDir,
    defaultSkills: coreSkills,
    includeOptional: true,
    tool: "antigravity",
    envPaths,
    silent: true,
  });
  assert.equal(allOpt.installed[0].installed, 7);
  for (const opt of ["discord", "email", "teams", "whatsapp"]) {
    assert.ok(fs.existsSync(path.join(agSkills, opt, "SKILL.md")));
  }

  fs.rmSync(tmpHome, { recursive: true, force: true });
});

test("Published Antigravity and Claude Code plugins execute doctor and init cleanly without repo clone", async () => {
  const tmpRoot = makeTempDir("mk-plugin-exec-");
  const envPaths = resolveEnvPaths({ shuharispecHome: path.join(tmpRoot, "home") });
  const rootDir = path.resolve(".");
  const kitDir = path.join(rootDir, "kit");

  await runUse("local", {
    kitDir,
    rootDir,
    defaultSkills: ["setup", "refin", "dev"],
    tool: "antigravity,claude",
    envPaths,
    silent: true,
  });

  // Re-run to verify Claude pruneUnselectedEntries preserves runtime directories
  await runUse("local", {
    kitDir,
    rootDir,
    defaultSkills: ["setup", "refin", "dev"],
    tool: "claude",
    envPaths,
    silent: true,
  });

  const pluginRoots = [
    path.join(envPaths.geminiHome, "config", "plugins", "shuharispec"),
    path.join(envPaths.claudeHome, "skills", "shuharispec"),
  ];

  for (const [idx, pluginRoot] of pluginRoots.entries()) {
    const cliPath = path.join(pluginRoot, "bin", "cli.js");
    assert.ok(fs.existsSync(cliPath), `Missing cli.js in ${pluginRoot}`);
    assert.equal(fs.existsSync(path.join(pluginRoot, "bin", "cli.test.js")), false);
    assert.ok(fs.existsSync(path.join(pluginRoot, "bin", "package.json")));
    assert.ok(fs.existsSync(path.join(pluginRoot, "templates", "memory", "MEMORY.md")));
    assert.ok(fs.existsSync(path.join(pluginRoot, "schemas", "project-config.schema.json")));
    assert.ok(fs.existsSync(path.join(pluginRoot, "scripts", "generate_team_map.py")));
    assert.ok(fs.existsSync(path.join(pluginRoot, "rules", "kanban-workflow.md")));
    assert.ok(fs.existsSync(path.join(pluginRoot, "rules", "gitlab-kanban.md")));

    const targetRepo = path.join(tmpRoot, `target-${idx}`);
    fs.mkdirSync(targetRepo, { recursive: true });

    const doctorRaw = execFileSync("node", [cliPath, "doctor", "--target", targetRepo, "--json"], {
      cwd: targetRepo,
      encoding: "utf8",
    });
    const doctorReport = JSON.parse(doctorRaw);
    assert.equal(doctorReport.projectType, "new");
    assert.ok(Array.isArray(doctorReport.gaps));

    execFileSync("node", [cliPath, "init", "--target", targetRepo], {
      cwd: targetRepo,
      encoding: "utf8",
    });
    assert.ok(fs.existsSync(path.join(targetRepo, ".agents", "memory", "MEMORY.md")));
    assert.ok(fs.existsSync(path.join(targetRepo, "docs", "features", "README.md")));
    assert.ok(fs.existsSync(path.join(targetRepo, "docs", "metrics", "worklog.jsonl")));
  }

  fs.rmSync(tmpRoot, { recursive: true, force: true });
});

test("Global Antigravity and Claude Code plugins package GitLab repo templates", async () => {
  const tmpHome = makeTempDir("mk-gitlab-templates-");
  const envPaths = resolveEnvPaths({ shuharispecHome: tmpHome });
  const rootDir = path.resolve(".");
  const kitDir = path.join(rootDir, "kit");

  await runUse("local", {
    kitDir,
    rootDir,
    defaultSkills: ["gitlab-issues", "setup"],
    tool: "antigravity,claude",
    envPaths,
    silent: true,
  });

  // Re-run to verify Claude pruneUnselectedEntries preserves .githooks/.gitlab/scripts
  await runUse("local", {
    kitDir,
    rootDir,
    defaultSkills: ["gitlab-issues", "setup"],
    tool: "claude",
    envPaths,
    silent: true,
  });

  const pluginRoots = [
    path.join(envPaths.geminiHome, "config", "plugins", "shuharispec"),
    path.join(envPaths.claudeHome, "skills", "shuharispec"),
  ];
  const expectedFiles = [
    "scripts/ci/sync_kanban.py",
    ".githooks/commit-msg",
    ".gitlab/issue_templates/Feature.md",
    ".gitlab/issue_templates/Bug.md",
    ".gitlab/issue_templates/Chore.md",
  ];

  for (const pluginRoot of pluginRoots) {
    for (const relPath of expectedFiles) {
      assert.ok(
        fs.existsSync(path.join(pluginRoot, relPath)),
        `Missing ${relPath} in ${pluginRoot}`,
      );
    }
  }

  fs.rmSync(tmpHome, { recursive: true, force: true });
});


test("runInit --with-arch --lang pt-BR scaffolds 11 canonical English-named topics with Portuguese content", () => {
  const tmpTarget = makeTempDir("mk-arch-pt-");
  const res = runInit(tmpTarget, new Set(["--with-arch"]), {
    silent: true,
    langOption: "pt-BR",
    profileOption: "app",
  });

  assert.ok(res.architectureRes);
  assert.equal(res.architectureRes.created.length, 14);
  const stackFile = path.join(tmpTarget, "docs", "architecture", "01-stack-and-conventions.md");
  assert.ok(fs.existsSync(stackFile));
  const content = fs.readFileSync(stackFile, "utf8");
  assert.match(content, /^---[\s\S]*status:\s*open/m);
  assert.match(content, /01\. Stack e Convenções de Repositório/);

  // Re-running without --force is non-destructive
  fs.writeFileSync(stackFile, content.replace("status: open", "status: accepted"), "utf8");
  const rerun = runInit(tmpTarget, new Set(["--with-arch"]), {
    silent: true,
    langOption: "pt-BR",
    profileOption: "app",
  });
  assert.equal(rerun.architectureRes.created.length, 0);
  assert.match(fs.readFileSync(stackFile, "utf8"), /status:\s*accepted/);

  fs.rmSync(tmpTarget, { recursive: true, force: true });
});

test("runDoctor --deep extracts env var names without reading real .env and flags secrets in docs/architecture", () => {
  const tmpTarget = makeTempDir("mk-deep-");
  fs.writeFileSync(path.join(tmpTarget, "package.json"), '{"name":"deep-app"}');
  fs.writeFileSync(path.join(tmpTarget, ".env"), "SUPER_SECRET_KEY=do_not_read_me\n");
  fs.writeFileSync(path.join(tmpTarget, ".env.example"), "DATABASE_URL=postgres://user:pass@localhost/db\nPORT=3000\n");
  fs.mkdirSync(path.join(tmpTarget, "src"), { recursive: true });
  fs.writeFileSync(path.join(tmpTarget, "src", "routes.js"), "export const key = process.env.API_KEY;\n");

  runInit(tmpTarget, new Set(["--with-arch"]), { silent: true, langOption: "en", profileOption: "app" });

  const report = runDoctor(tmpTarget, { silent: true, deep: true });
  assert.ok(report.deepInventory);
  assert.equal(report.deepInventory.redactionApplied, true);
  assert.ok(report.deepInventory.envVarNames.includes("DATABASE_URL"));
  assert.ok(report.deepInventory.envVarNames.includes("PORT"));
  assert.ok(report.deepInventory.envVarNames.includes("API_KEY"));
  assert.equal(report.deepInventory.envVarNames.includes("SUPER_SECRET_KEY"), false);
  assert.ok(report.deepInventory.apiRoutes.includes("src/routes.js"));
  assert.equal(report.docs.architecture.statusCounts.open, 11);

  // Inject secret pattern into docs/architecture and verify doctor emits high-severity security gap
  fs.writeFileSync(
    path.join(tmpTarget, "docs", "architecture", "05-security-iam-and-compliance.md"),
    "---\nstatus: partial\n---\nToken: glpat-1234567890abcdefghij\n",
    "utf8",
  );
  const secReport = runDoctor(tmpTarget, { silent: true });
  assert.ok(
    secReport.gaps.some((g) => g.severity === "high" && g.area === "security" && g.message.includes("GitLab Token")),
  );

  fs.rmSync(tmpTarget, { recursive: true, force: true });
});

test("runDoctor accepts lean 5-file architecture subset for toolkit profile", () => {
  const tmpTarget = makeTempDir("mk-toolkit-arch-");
  runInit(tmpTarget, new Set(["--with-arch"]), { silent: true, langOption: "en", profileOption: "toolkit" });
  fs.writeFileSync(
    path.join(tmpTarget, ".agents", "project-config.json"),
    JSON.stringify({
      schemaVersion: 1,
      projectName: "demo-kit",
      projectType: "legacy",
      profile: "toolkit",
      workingLanguage: "en",
      kitMode: "plugin",
      kanban: { provider: "none" },
      git: { host: "none", branches: { integration: "main", staging: "main" } },
      ci: { provider: "none" },
      testing: { runner: "node --test" },
    }),
  );

  const report = runDoctor(tmpTarget, { silent: true });
  assert.equal(report.docs.architecture.subset, "lean");
  assert.equal(report.docs.architecture.statusCounts.missing, 0);
  assert.equal(report.gaps.some((g) => g.area === "architecture"), false);

  fs.rmSync(tmpTarget, { recursive: true, force: true });
});
