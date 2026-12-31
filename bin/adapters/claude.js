import fs from "node:fs";
import path from "node:path";

import {
  copySelected,
  installPluginRuntime,
  pruneUnselectedEntries,
  selectOptionalSkillNames,
  selectSkillNames,
} from "./index.js";

const MARKER_START = "<!-- SHUHARISPEC:START -->";
const MARKER_END = "<!-- SHUHARISPEC:END -->";

const CLAUDE_MANAGED_BLOCK = `${MARKER_START}
## ShuhariSpec Process & Skills

This repository uses **ShuhariSpec** for requirements refinement (\`/refin\`), Story Point estimation (\`/estimates\`), prototyping (\`/proto\`), Kanban workflow (\`/dev\`, \`/qa\`, \`/release\`), and continuous improvement (\`/kaizen\`).

- **Project Config:** \`.agents/project-config.json\`
- **Project Memory:** \`.agents/memory/MEMORY.md\`
- **Living Feature Specs:** \`docs/features/\`
- **Global Skills Path:** \`~/.claude/skills/shuharispec/\` (or \`.claude/skills/\` when \`--copy-kit\` is enabled)
${MARKER_END}`;

/**
 * Idempotently inserts or replaces the ShuhariSpec managed marker block in CLAUDE.md.
 */
export function upsertClaudeManagedBlock(existingContent) {
  if (!existingContent) {
    return `${CLAUDE_MANAGED_BLOCK}\n`;
  }

  const startIdx = existingContent.indexOf(MARKER_START);
  const endIdx = existingContent.indexOf(MARKER_END);
  if (startIdx !== -1 && endIdx !== -1 && endIdx > startIdx) {
    const before = existingContent.slice(0, startIdx).replace(/\s+$/, "");
    const after = existingContent.slice(endIdx + MARKER_END.length).replace(/^\s+/, "");
    const parts = [before, CLAUDE_MANAGED_BLOCK, after].filter(Boolean);
    return `${parts.join("\n\n")}\n`;
  }

  const trimmed = existingContent.replace(/\s+$/, "");
  return `${trimmed}\n\n${CLAUDE_MANAGED_BLOCK}\n`;
}

/**
 * Creates the Phase 1 ToolAdapter for Claude Code (global ~/.claude/skills/shuharispec + project CLAUDE.md).
 */
export function createClaudeCodeAdapter() {
  function globalDir(envPaths) {
    return path.join(envPaths.claudeHome, "skills", "shuharispec");
  }

  function legacyDir(envPaths) {
    return path.join(envPaths.claudeHome, "skills", "mentorkit");
  }

  return {
    id: "claude",
    displayName: "Claude Code",
    globalDir,

    detect(targetDir, envPaths) {
      const hasClaudeDir = fs.existsSync(path.join(targetDir, ".claude"));
      const hasClaudeMd = fs.existsSync(path.join(targetDir, "CLAUDE.md"));
      const hasGlobal = fs.existsSync(globalDir(envPaths));
      return {
        detected: hasClaudeDir || hasClaudeMd || hasGlobal,
        details: { hasClaudeDir, hasClaudeMd, hasGlobal },
      };
    },

    installGlobal(kitDir, rootDir, envPaths, opts = {}) {
      const targetDir = globalDir(envPaths);
      const srcSkillsDir = path.join(kitDir, "skills");
      const srcOptionalDir = path.join(kitDir, "optional-skills");
      const skillNames = selectSkillNames(kitDir, opts.defaultSkills || [], opts);
      const optionalNames = selectOptionalSkillNames(kitDir, opts);
      const allSelected = [...skillNames, ...optionalNames];
      const manifestSrc = path.join(rootDir, "plugin.json");

      if (opts.dryRun) {
        return {
          dryRun: true,
          path: targetDir,
          skills: allSelected,
          installed: allSelected.length,
        };
      }

      fs.mkdirSync(targetDir, { recursive: true });
      pruneUnselectedEntries(targetDir, [
        "plugin.json",
        "bin",
        "templates",
        "schemas",
        "scripts",
        "rules",
        ".githooks",
        ".gitlab",
        ...allSelected,
      ]);
      if (fs.existsSync(manifestSrc)) {
        fs.copyFileSync(manifestSrc, path.join(targetDir, "plugin.json"));
      }

      const res = copySelected(srcSkillsDir, targetDir, skillNames, { force: true });
      const optRes = optionalNames.length
        ? copySelected(srcOptionalDir, targetDir, optionalNames, { force: true })
        : { copied: 0 };
      installPluginRuntime(kitDir, rootDir, targetDir);
      const legacyPath = legacyDir(envPaths);
      return {
        path: targetDir,
        skills: allSelected,
        installed: res.copied + optRes.copied,
        legacyPath: fs.existsSync(legacyPath) ? legacyPath : null,
      };
    },

    installProject(kitDir, targetDir, opts = {}) {
      const updated = [];
      const claudeMdPath = path.join(targetDir, "CLAUDE.md");
      const existing = fs.existsSync(claudeMdPath)
        ? fs.readFileSync(claudeMdPath, "utf8")
        : "";
      const next = upsertClaudeManagedBlock(existing);
      if (next !== existing) {
        fs.writeFileSync(claudeMdPath, next, "utf8");
        updated.push("CLAUDE.md");
      }

      if (opts.copyKit) {
        const srcSkillsDir = path.join(kitDir, "skills");
        const skillNames = selectSkillNames(kitDir, opts.defaultSkills || [], opts);
        const dstSkills = path.join(targetDir, ".claude", "skills");
        const res = copySelected(srcSkillsDir, dstSkills, skillNames, {
          force: Boolean(opts.force),
        });
        if (res.copied > 0) updated.push(`.claude/skills (${res.copied})`);
      }

      return { updated, skipped: [] };
    },

    doctor(targetDir, envPaths) {
      const claudeMdPath = path.join(targetDir, "CLAUDE.md");
      const hasClaudeMd = fs.existsSync(claudeMdPath);
      const hasManagedBlock =
        hasClaudeMd &&
        fs.readFileSync(claudeMdPath, "utf8").includes(MARKER_START) &&
        fs.readFileSync(claudeMdPath, "utf8").includes(MARKER_END);
      const hasGlobal = fs.existsSync(globalDir(envPaths));

      const gaps = [];
      if (!hasGlobal) {
        gaps.push({
          severity: "low",
          area: "adapter:claude",
          message: `Global Claude Code skills not found at ${globalDir(envPaths)}.`,
          action: "Run: shuharispec publish-plugin --tool claude (or shuharispec use local --tool claude).",
        });
      }
      const legacyPath = legacyDir(envPaths);
      if (fs.existsSync(legacyPath)) {
        gaps.push({
          severity: "high",
          area: "adapter:claude:legacy",
          message: `Legacy MentorKit skills detected at ${legacyPath} (causes duplicate skills).`,
          action: `Remove legacy skills directory: ${legacyPath}`,
        });
      }
      if (!hasManagedBlock) {
        gaps.push({
          severity: "low",
          area: "adapter:claude",
          message: "ShuhariSpec managed block missing in CLAUDE.md.",
          action: "Run: shuharispec init --tool claude.",
        });
      }

      return {
        checks: { hasGlobal, hasClaudeMd, hasManagedBlock, globalPath: globalDir(envPaths) },
        gaps,
      };
    },

    uninstallGlobal(envPaths) {
      fs.rmSync(globalDir(envPaths), { recursive: true, force: true });
    },
  };
}
