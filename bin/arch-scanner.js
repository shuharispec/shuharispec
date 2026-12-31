import fs from "node:fs";
import path from "node:path";

export const ARCH_FULL_TOPICS = [
  "01-stack-and-conventions.md",
  "02-multitenancy-and-data.md",
  "03-api-and-integrations.md",
  "04-frontend-and-design-system.md",
  "05-security-iam-and-compliance.md",
  "06-quality-and-testing.md",
  "07-cloud-and-infrastructure.md",
  "08-environments-and-deploy.md",
  "09-cicd-and-engineering-tools.md",
  "10-observability-and-operations.md",
  "11-finops-and-licensing.md",
];

export const ARCH_LEAN_TOPICS = [
  "01-stack-and-conventions.md",
  "06-quality-and-testing.md",
  "09-cicd-and-engineering-tools.md",
];

const SKIP_DIRS = new Set([
  ".git",
  "node_modules",
  "dist",
  "build",
  ".next",
  "__pycache__",
  ".venv",
  "venv",
  "bin",
  "obj",
  "coverage",
  ".turbo",
]);

const ENV_EXAMPLE_NAMES = new Set([".env.example", ".env.sample", ".env.template"]);

const SECRET_PATTERNS = [
  { name: "AWS Access Key", regex: /\bAKIA[0-9A-Z]{16}\b/ },
  { name: "GitLab Token", regex: /\bglpat-[A-Za-z0-9_-]{20,}\b/ },
  { name: "GitHub Token", regex: /\bgh[pousr]_[A-Za-z0-9]{30,}\b/ },
  { name: "API Secret Key", regex: /\bsk-[A-Za-z0-9]{20,}\b/ },
  { name: "Private Key Block", regex: /-----BEGIN (?:RSA |EC |OPENSSH |DSA )?PRIVATE KEY-----/ },
  { name: "Connection String Credentials", regex: /\b(?:postgres(?:ql)?|mysql|mongodb(?:\+srv)?|redis):\/\/[^:\s<`]+:[^@\s<`]{4,}@/i },
  { name: "Inline Password", regex: /\bPassword=[^<\s{`][^;\s`]{4,}/i },
];

function isSensitiveEnvOrKeyFile(fileName) {
  const lower = fileName.toLowerCase();
  if (ENV_EXAMPLE_NAMES.has(lower)) return false;
  if (lower === ".env" || lower.startsWith(".env.")) return true;
  if (lower.endsWith(".pem") || lower.endsWith(".key") || lower.endsWith(".pfx") || lower.endsWith(".p12")) {
    return true;
  }
  return false;
}

/**
 * Parses YAML frontmatter `status` field from a markdown file.
 */
export function parseFrontmatterStatus(content) {
  const match = content.match(/^---\r?\n([\s\S]*?)\r?\n---/);
  if (!match) return "open";
  const statusLine = match[1].match(/^status:\s*([^\s#]+)/m);
  if (!statusLine) return "open";
  const val = statusLine[1].trim().toLowerCase();
  if (["open", "partial", "accepted", "n/a"].includes(val)) return val;
  return "open";
}

/**
 * Walks targetDir safely up to maxDepth, never reading real .env or private key files.
 */
export function scanDeepInventory(targetDir, { maxDepth = 3 } = {}) {
  const resolved = path.resolve(targetDir);
  const topLevel = [];
  const manifests = [];
  const apiRoutes = [];
  const dataSchemas = [];
  const iacAndContainers = [];
  const testConfigs = [];
  const ciFiles = [];
  const envVarNames = new Set();

  function walk(dir, depth) {
    let entries;
    try {
      entries = fs.readdirSync(dir, { withFileTypes: true });
    } catch {
      return;
    }

    for (const entry of entries) {
      const fullPath = path.join(dir, entry.name);
      const rel = path.relative(resolved, fullPath).replace(/\\/g, "/");

      if (entry.isDirectory()) {
        if (depth === 0) topLevel.push(`${entry.name}/`);
        if (SKIP_DIRS.has(entry.name) || depth >= maxDepth) continue;
        if (["migrations", "alembic", "prisma"].includes(entry.name.toLowerCase())) {
          dataSchemas.push(rel);
        }
        walk(fullPath, depth + 1);
        continue;
      }

      if (depth === 0) topLevel.push(entry.name);
      if (isSensitiveEnvOrKeyFile(entry.name)) continue;

      const lower = entry.name.toLowerCase();
      if (
        ["package.json", "pyproject.toml", "requirements.txt", "go.mod", "cargo.toml"].includes(lower) ||
        lower.endsWith(".csproj") ||
        lower.endsWith(".sln")
      ) {
        manifests.push(rel);
      }

      if (
        lower.startsWith("dockerfile") ||
        lower.startsWith("docker-compose") ||
        lower.endsWith(".tf") ||
        lower.endsWith(".bicep") ||
        rel.startsWith("k8s/") ||
        rel.startsWith("helm/")
      ) {
        iacAndContainers.push(rel);
      }

      if (
        /route|controller|endpoint|openapi|swagger|graphql/i.test(lower) &&
        !lower.endsWith(".test.js") &&
        !lower.endsWith(".spec.ts")
      ) {
        apiRoutes.push(rel);
      }

      if (/schema\.prisma|dbcontext|drizzle|alembic/i.test(rel)) {
        dataSchemas.push(rel);
      }

      if (
        lower.startsWith("playwright.config") ||
        lower.startsWith("jest.config") ||
        lower.startsWith("vitest.config") ||
        lower === "pytest.ini"
      ) {
        testConfigs.push(rel);
      }

      if (lower === ".gitlab-ci.yml" || rel.startsWith(".github/workflows/") || lower === "azure-pipelines.yml") {
        ciFiles.push(rel);
      }

      if (ENV_EXAMPLE_NAMES.has(lower)) {
        try {
          const lines = fs.readFileSync(fullPath, "utf8").split(/\r?\n/);
          for (const line of lines) {
            const m = line.match(/^\s*([A-Z][A-Z0-9_]{1,})\s*=/);
            if (m) envVarNames.add(m[1]);
          }
        } catch {
          // ignore unreadable example file
        }
      } else if (/\.(?:js|mjs|ts|tsx|py|cs|go|yml|yaml)$/i.test(lower)) {
        try {
          const stat = fs.statSync(fullPath);
          if (stat.size <= 256 * 1024) {
            const text = fs.readFileSync(fullPath, "utf8");
            for (const m of text.matchAll(/process\.env\.([A-Z][A-Z0-9_]{1,})/g)) {
              envVarNames.add(m[1]);
            }
            for (const m of text.matchAll(/os\.environ(?:\.get)?\(\s*["']([A-Z][A-Z0-9_]{1,})["']/g)) {
              envVarNames.add(m[1]);
            }
            for (const m of text.matchAll(/\$\{\{\s*secrets\.([A-Z][A-Z0-9_]{1,})\s*\}\}/g)) {
              envVarNames.add(m[1]);
            }
          }
        } catch {
          // ignore unreadable source file
        }
      }
    }
  }

  walk(resolved, 0);

  return {
    topLevel: topLevel.sort(),
    manifests: manifests.sort(),
    apiRoutes: apiRoutes.sort(),
    dataSchemas: [...new Set(dataSchemas)].sort(),
    iacAndContainers: iacAndContainers.sort(),
    testConfigs: testConfigs.sort(),
    ciFiles: ciFiles.sort(),
    envVarNames: [...envVarNames].sort(),
    redactionApplied: true,
  };
}

/**
 * Audits docs/architecture/ against profile expectations and secret-redaction rules.
 */
export function auditArchitecture(targetDir, projectConfig) {
  const resolved = path.resolve(targetDir);
  const archDir = path.join(resolved, "docs", "architecture");
  const enabled = projectConfig?.architecture?.enabled !== false;
  const profile = projectConfig?.profile || "app";
  const subset =
    projectConfig?.architecture?.profileSubset ||
    (profile === "toolkit" || (projectConfig?.role || "standalone") === "hub" ? "lean" : "full");
  const excluded = new Set(projectConfig?.architecture?.excludedTopics || []);

  const expectedTopics = (subset === "lean" ? ARCH_LEAN_TOPICS : ARCH_FULL_TOPICS).filter(
    (t) => !excluded.has(t),
  );

  const present = fs.existsSync(archDir);
  const hubPresent = fs.existsSync(path.join(archDir, "architecture.md"));
  const adrIndexPresent = fs.existsSync(path.join(archDir, "adr", "README.md"));

  const statusCounts = { accepted: 0, partial: 0, open: 0, "n/a": 0, missing: 0 };
  const topics = {};
  const secretFindings = [];
  const gaps = [];

  if (!enabled) {
    return {
      enabled: false,
      present,
      subset,
      hubPresent,
      adrIndexPresent,
      statusCounts,
      topics,
      secretFindings,
      gaps,
    };
  }

  if (!present) {
    gaps.push({
      severity: "low",
      area: "architecture",
      message: "Missing docs/architecture/ directory.",
      action: "Run /setup (or shuharispec init --with-arch) to scaffold Living Platform Architecture.",
    });
  } else {
    if (!hubPresent) {
      gaps.push({
        severity: "low",
        area: "architecture",
        message: "Missing docs/architecture/architecture.md hub.",
        action: "Scaffold architecture.md via /setup or shuharispec init --with-arch.",
      });
    }
    if (!adrIndexPresent) {
      gaps.push({
        severity: "low",
        area: "architecture",
        message: "Missing docs/architecture/adr/README.md index.",
        action: "Scaffold adr/README.md via /setup or shuharispec init --with-arch.",
      });
    }
  }

  for (const topicFile of expectedTopics) {
    const filePath = path.join(archDir, topicFile);
    if (!fs.existsSync(filePath)) {
      topics[topicFile] = "missing";
      statusCounts.missing++;
      if (present) {
        gaps.push({
          severity: "low",
          area: "architecture",
          message: `Missing expected architecture topic (${subset}): docs/architecture/${topicFile}`,
          action: "Create from template via /setup or mark excludedTopics in .agents/project-config.json.",
        });
      }
      continue;
    }
    const content = fs.readFileSync(filePath, "utf8");
    const status = parseFrontmatterStatus(content);
    topics[topicFile] = status;
    statusCounts[status] = (statusCounts[status] || 0) + 1;
  }

  if (present) {
    const scanFiles = (dir) => {
      for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
        const full = path.join(dir, entry.name);
        if (entry.isDirectory()) scanFiles(full);
        else if (entry.name.endsWith(".md")) {
          const text = fs.readFileSync(full, "utf8");
          for (const { name, regex } of SECRET_PATTERNS) {
            if (regex.test(text)) {
              const rel = path.relative(resolved, full).replace(/\\/g, "/");
              secretFindings.push({ file: rel, pattern: name });
              gaps.push({
                severity: "high",
                area: "security",
                message: `Potential secret (${name}) detected in ${rel}.`,
                action: "Remove secret values immediately; document only environment variable names.",
              });
            }
          }
        }
      }
    };
    scanFiles(archDir);
  }

  return {
    enabled: true,
    present,
    subset,
    hubPresent,
    adrIndexPresent,
    statusCounts,
    topics,
    secretFindings,
    gaps,
  };
}

/**
 * Scaffolds docs/architecture/ templates non-destructively in targetDir.
 */
export function scaffoldArchitecture(
  kitDir,
  targetDir,
  { lang = "en", profile = "app", role = "standalone", force = false } = {},
) {
  const resolved = path.resolve(targetDir);
  const archRoot = path.join(kitDir, "templates", "architecture");
  const langDir = fs.existsSync(path.join(archRoot, lang)) ? lang : "en";
  const srcBase = path.join(archRoot, langDir);
  if (!fs.existsSync(srcBase)) return { created: [], skipped: [] };

  const subset = profile === "toolkit" || role === "hub" ? ARCH_LEAN_TOPICS : ARCH_FULL_TOPICS;
  const filesToCopy = [
    "architecture.md",
    "adr/README.md",
    "adr/ADR-NNN-template.md",
    ...subset,
  ];

  const today = new Date().toISOString().slice(0, 10);
  const projectName = path.basename(resolved);
  const created = [];
  const skipped = [];

  for (const rel of filesToCopy) {
    const src = path.join(srcBase, rel);
    const dst = path.join(resolved, "docs", "architecture", rel);
    if (!fs.existsSync(src)) continue;
    if (fs.existsSync(dst) && !force) {
      skipped.push(`docs/architecture/${rel}`);
      continue;
    }
    fs.mkdirSync(path.dirname(dst), { recursive: true });
    const content = fs
      .readFileSync(src, "utf8")
      .replaceAll("{{DATE}}", today)
      .replaceAll("{{PROJECT_NAME}}", projectName);
    fs.writeFileSync(dst, content, "utf8");
    created.push(`docs/architecture/${rel}`);
  }

  return { created, skipped };
}
