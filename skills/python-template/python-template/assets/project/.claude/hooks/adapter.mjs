// Runs the hook scripts for harnesses that load code instead of a hooks file:
// OpenCode (.opencode/plugins/checks.js) and Pi (.pi/extensions/checks.ts).
// They get Claude Code's JSON, so every rule stays in guard.py, gate.py and
// post-edit.sh.
//
//   node adapter.mjs --self-test
import { spawn } from "node:child_process";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const hooks = dirname(fileURLToPath(import.meta.url));
export const root = dirname(dirname(hooks));

/**
 * One script's answer: `refused` is for the agent, `ask` is a question for the
 * person, `note` is for the agent, `tell` is for the person. Each may be absent.
 */
function run(command, args, payload) {
  return new Promise((resolve) => {
    const child = spawn(command, args, {
      cwd: root,
      env: { ...process.env, CLAUDE_PROJECT_DIR: root },
    });
    let out = "";
    let err = "";
    child.stdout.on("data", (chunk) => (out += chunk));
    child.stderr.on("data", (chunk) => (err += chunk));
    child.stdin.on("error", () => {}); // it exited without reading
    child.on("error", (error) => resolve({ tell: `${command} did not run: ${error.message}` }));
    child.on("close", (code) => {
      if (code === 2) return resolve({ refused: err.trim() });
      let said = {};
      try {
        said = JSON.parse(out);
      } catch {} // most answers are empty
      const spec = said.hookSpecificOutput ?? {};
      resolve({
        ask: spec.permissionDecisionReason,
        note: spec.additionalContext,
        tell: said.systemMessage ?? (code ? `${args[0]} failed: ${err.trim()}` : undefined),
      });
    });
    child.stdin.end(JSON.stringify(payload));
  });
}

const python = (script, ...args) => ["python3", [join(hooks, script), ...args]];

/** Before a shell command: the guard, then the pull request gate. */
export async function beforeShell(command, cwd = root) {
  const payload = { cwd, tool_name: "Bash", tool_input: { command } };
  const guarded = await run(...python("guard.py"), payload);
  return guarded.refused ? guarded : run(...python("gate.py", "pr"), payload);
}

/** Before any other tool: the gate, for an MCP tool that opens a pull request. */
export const beforeTool = (tool, input, cwd = root) =>
  run(...python("gate.py", "pr"), { cwd, tool_name: tool, tool_input: input });

/** After an edit tool wrote file. */
export const afterEdit = (file, cwd = root) =>
  run(join(hooks, "post-edit.sh"), [], { cwd, tool_input: { file_path: file } });

/** When a turn ends; again is true when the last end of turn was refused. */
export const turnEnd = (again, cwd = root) =>
  run(...python("gate.py", "stop"), { cwd, stop_hook_active: again });

if (process.argv[1] === fileURLToPath(import.meta.url) && process.argv[2] === "--self-test") {
  const { strict: assert } = await import("node:assert");
  assert.match((await beforeShell("git add -A")).refused, /blanket add/);
  assert.equal((await beforeShell("ls")).refused, undefined);
  assert.equal((await beforeTool("read", { path: "x" })).refused, undefined);
  assert.equal((await afterEdit("no-such-file.py")).refused, undefined);
  assert.match((await run("no-such-program", [], {})).tell, /did not run/);
  console.log("self-test passed");
}
