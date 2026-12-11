// Edge-case checks for the two project hooks. Run from the repo root: node .claude/hooks/check-hooks.js .
const { spawnSync } = require("child_process");
const fs = require("fs");
const path = require("path");
const root = path.resolve(process.argv[2] || ".");
const env = { ...process.env, CLAUDE_PROJECT_DIR: root };
const run = (script, stdin, extraEnv = {}) =>
  spawnSync(process.execPath, [path.join(root, ".claude/hooks", script)], { input: stdin, encoding: "utf8", env: { ...env, ...extraEnv } });
const edit = (file, tool = "Edit") => JSON.stringify({ tool_name: tool, tool_input: { file_path: file } });
let bad = 0;
const check = (name, ok, r) => { if (!ok) bad++; console.log(`${ok ? "ok  " : "FAIL"} ${name}${ok ? "" : `  -> exit ${r.status} out=${JSON.stringify(r.stdout)} err=${JSON.stringify(r.stderr)}`}`); };

// guard-env
const G = "guard-env.js";
for (const f of [".env", ".env.local", ".env.production", "C:\\a b\\.ENV"]) { const r = run(G, edit(f)); check(`guard blocks ${f}`, r.status === 2, r); }
for (const f of [".env.example", ".env.sample", ".env.template", ".envrc", "env.ts", "src/.environment.ts", "README.md", "C:\\x\\notes.env.md"]) { const r = run(G, edit(f)); check(`guard allows ${f}`, r.status === 0 && !r.stderr, r); }
for (const [name, stdin] of [["empty stdin", ""], ["bad JSON", "{oops"], ["no tool_input", "{}"], ["no file_path", '{"tool_input":{}}'], ["MultiEdit", edit(".env", "MultiEdit")]]) {
  const r = run(G, stdin); check(`guard ${name}`, name === "MultiEdit" ? r.status === 2 : r.status === 0 && !r.stderr, r);
}

// oxlint-edit
const O = "oxlint-edit.js";
const fe = path.join(root, "frontend", "src");
const tmp = path.join(fe, "__hookcheck.ts"), clean = path.join(fe, "__hookclean.ts"), many = path.join(fe, "__hookmany.ts");
fs.writeFileSync(tmp, "export const x = 1;\ndebugger;\n");
fs.writeFileSync(clean, "export const x = 1;\n");
fs.writeFileSync(many, "export const x = 1;\n" + "debugger;\n".repeat(200));
try {
  let r = run(O, edit(tmp)); check("oxlint reports a warning as JSON context", r.status === 0 && JSON.parse(r.stdout).hookSpecificOutput.additionalContext.includes("no-debugger"), r);
  r = run(O, edit(clean)); check("oxlint silent on a clean file", r.status === 0 && !r.stdout && !r.stderr, r);
  r = run(O, edit(many)); check("oxlint output stays short on 200 warnings", r.status === 0 && r.stdout.length < 6000, r);
  for (const f of [path.join(root, "backend/app/main.py"), path.join(root, "README.md"), "C:\\elsewhere\\x.ts", path.join(root, "frontend/../backend/x.ts")]) {
    r = run(O, edit(f)); check(`oxlint ignores ${f}`, r.status === 0 && !r.stdout && !r.stderr, r);
  }
  r = run(O, edit("C:\\nowhere\\frontend\\src\\a.ts"), { CLAUDE_PROJECT_DIR: "C:\\nowhere" }); check("oxlint quiet when oxlint is not installed", r.status === 0 && !r.stdout && !r.stderr, r);
  for (const [name, stdin] of [["empty stdin", ""], ["bad JSON", "{oops"], ["no tool_input", "{}"]]) { r = run(O, stdin); check(`oxlint ${name}`, r.status === 0 && !r.stderr, r); }
  r = run(O, edit(path.join(fe, "does-not-exist.ts"))); check("oxlint on a missing file stays quiet", r.status === 0 && !r.stderr, r);
} finally { for (const f of [tmp, clean, many]) fs.rmSync(f, { force: true }); }
console.log(bad ? `${bad} FAILED` : "all passed");
process.exit(bad ? 1 : 0);
