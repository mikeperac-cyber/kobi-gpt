// PostToolUse: lint an edited frontend .ts/.tsx file with the project's oxlint and hand its findings to Claude.
// The project's rules only warn (CI never fails on them), so findings are context for Claude, never a block.
const fs = require("fs");
const path = require("path");
const { spawnSync } = require("child_process");
const MAX_LINES = 20;
let input = "";
process.stdin.on("data", (d) => (input += d)).on("end", () => {
  let file;
  try {
    file = JSON.parse(input).tool_input?.file_path || "";
  } catch {
    return;
  }
  if (!/\.tsx?$/.test(file)) return;
  const frontend = path.join(process.env.CLAUDE_PROJECT_DIR || process.cwd(), "frontend");
  const oxlint = path.join(frontend, "node_modules/oxlint/bin/oxlint");
  const rel = path.relative(frontend, path.resolve(file)).split(path.sep).join("/");
  if (rel.startsWith("..") || path.isAbsolute(rel) || !fs.existsSync(oxlint)) return; // outside frontend, or npm install not run
  const r = spawnSync(process.execPath, [oxlint, rel], { cwd: frontend, encoding: "utf8", timeout: 20000 });
  const findings = `${r.stdout || ""}${r.stderr || ""}`.split("\n").filter((l) => /: (warning|error) /.test(l));
  if (!findings.length) return;
  const more = findings.length > MAX_LINES ? `\n...and ${findings.length - MAX_LINES} more` : "";
  console.log(JSON.stringify({ hookSpecificOutput: { hookEventName: "PostToolUse",
    additionalContext: `oxlint on frontend/${rel}:\n${findings.slice(0, MAX_LINES).join("\n")}${more}` } }));
});
