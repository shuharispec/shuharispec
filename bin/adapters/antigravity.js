import fs from "node:fs";
import path from "node:path";

import {
  copySelected,
  installGitlabRepoTemplates,
  pruneUnselectedEntries,
  selectOptionalSkillNames,
  selectSkillNames,
} from "./index.js";

/**
 * Creates a ToolAdapter for Google Antigravity or Gemini CLI (shared ~/.gemini/config/plugins/shuharispec layout).
 */
export function createGeminiFamilyAdapter({ id, displayName }) {
  function globalDir(envPaths) {
    return path.join(envPaths.geminiHome, "config", "plugins", "shuharispec");
  }

  function legacyDir(envPaths) {
    return path.join(envPaths.geminiHome, "config", "plugins", "mentorkit");
  }

  return {
    id,
    displayName,
    globalDir,

    detect(targetDir, envPaths) {
      const hasWorkspace = fs.existsSync(path.join(targetDir, ".agents"));
      const hasGlobal = fs.existsSync(globalDir(envPaths));
      return {
        detected: hasWorkspace || hasGlobal,
        details: { hasWorkspace, hasGlobal },
      };
    },

    installGlobal(kitDir, rootDir, envPaths, opts = {}) {
      const targetDir = globalDir(envPaths);
      const skillsTargetDir = path.join(targetDir, "skills");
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

      // Sync in-place to avoid Windows EPERM on root directory deletion (#58)
      fs.mkdirSync(skillsTargetDir, { recursive: true });
      pruneUnselectedEntries(skillsTargetDir, allSelected);

      if (fs.existsSync(manifestSrc)) {
        fs.copyFileSync(manifestSrc, path.join(targetDir, "plugin.json"));
      }

      const res = copySelected(srcSkillsDir, skillsTargetDir, skillNames, {
        force: true,
      });
      const optRes = optionalNames.length
        ? copySelected(srcOptionalDir, skillsTargetDir, optionalNames, {
            force: true,
          })
        : { copied: 0 };

      const coreRule = path.join(kitDir, "rules", "kanban-workflow.md");
      if (fs.existsSync(coreRule)) {
        fs.mkdirSync(path.join(targetDir, "rules"), { recursive: true });
        fs.copyFileSync(coreRule, path.join(targetDir, "rules", "kanban-workflow.md"));
      }
      installGitlabRepoTemplates(rootDir, targetDir);

      const legacyPath = legacyDir(envPaths);
      const legacyDetected = fs.existsSync(legacyPath) ? legacyPath : null;

      return {
        path: targetDir,
        skills: allSelected,
        installed: res.copied + optRes.copied,
        legacyPath: legacyDetected,
      };
    },

    installProject(_kitDir, _targetDir, _opts = {}) {
      return { updated: [], skipped: [] };
    },

    doctor(targetDir, envPaths) {
      const hasGlobal = fs.existsSync(path.join(globalDir(envPaths), "plugin.json"));
      const hasWorkspace = fs.existsSync(path.join(targetDir, ".agents"));
      const legacyPath = legacyDir(envPaths);
      const gaps = [];
      if (!hasGlobal && !hasWorkspace) {
        gaps.push({
          severity: "medium",
          area: `adapter:${id}`,
          message: `Global ${displayName} plugin not found at ${globalDir(envPaths)}.`,
          action: `Run: shuharispec publish-plugin --tool ${id} (or shuharispec use local).`,
        });
      }
      if (fs.existsSync(legacyPath)) {
        gaps.push({
          severity: "high",
          area: `adapter:${id}:legacy`,
          message: `Legacy MentorKit plugin detected at ${legacyPath} (causes duplicate skills).`,
          action: `Remove legacy plugin directory: ${legacyPath}`,
        });
      }
      return { checks: { hasGlobal, hasWorkspace, globalPath: globalDir(envPaths) }, gaps };
    },

    uninstallGlobal(envPaths) {
      fs.rmSync(globalDir(envPaths), { recursive: true, force: true });
    },
  };
}
