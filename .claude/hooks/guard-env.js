// PreToolUse: Claude never edits .env files (they hold real keys); templates (.env.example/.sample/.template) stay editable.
const path = require("path");
let input = "";
process.stdin.on("data", (d) => (input += d)).on("end", () => {
  let file;
  try {
    file = path.basename(JSON.parse(input).tool_input?.file_path || "").toLowerCase();
  } catch {
    return; // unreadable hook input: never block every edit because of it
  }
  if (/^\.env(\..+)?$/.test(file) && !/^\.env\.(example|sample|template)$/.test(file)) {
    console.error(`Blocked: ${file} holds real keys. Ask the user to make this change themselves; never print its values.`);
    process.exit(2);
  }
});
