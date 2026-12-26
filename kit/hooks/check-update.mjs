#!/usr/bin/env node
/**
 * Non-blocking session/command update notifier hook.
 * Always exits 0 (offline/error safe) so it never interrupts tool calls.
 */
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

import { checkForUpdate } from "../../bin/update-check.js";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const pkgPath = path.resolve(__dirname, "..", "..", "package.json");

try {
  const pkg = JSON.parse(fs.readFileSync(pkgPath, "utf8"));
  const status = await checkForUpdate({ currentVersion: pkg.version });
  if (status.updateAvailable) {
    console.log(
      `[ShuhariSpec] Nova versao [${status.channel}] disponivel (${status.currentVersion} -> ${status.targetVersion}). Rode 'shuharispec update --env ${status.channel}'.`,
    );
  }
} catch {
  // Never fail or block a session hook on update check errors.
}
