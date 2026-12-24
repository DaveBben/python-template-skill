// OpenCode: the same guard, edit check, turn-end check and pull request gate as
// the other harnesses. OpenCode 1 calls server() (1.18.29 or later); OpenCode 2
// calls setup().
import { afterEdit, beforeShell, beforeTool, turnEnd } from "../../.claude/hooks/adapter.mjs";

const SHELLS = new Set(["bash", "shell"]); // OpenCode 1's name, then 2's
const EDITS = new Set(["edit", "write", "patch", "apply_patch"]);
const PATCHED = /^\*\*\* (?:(?:Add|Update) File|Move to): (.+?)\s*$/gm;

/** Throws to refuse a tool call: the agent reads why. Returns a note for its result. */
async function before(tool, input) {
  const said = SHELLS.has(tool)
    ? await beforeShell(input.command, input.workdir)
    : /(pull|merge)_request/.test(tool)
      ? await beforeTool(tool, input)
      : {};
  if (said.refused) throw new Error(said.refused);
  // A plugin cannot put a question to the person, so the agent passes it on.
  const told = [said.ask, said.tell].filter(Boolean).map((text) => `Tell the user: ${text}`);
  return [said.note, ...told].filter(Boolean).join("\n\n");
}

/** What ruff or uv found in the files a tool wrote, or "". */
async function after(input) {
  const patched = [...String(input.patchText ?? "").matchAll(PATCHED)].map((match) => match[1]);
  const files = [input.filePath ?? input.path, ...patched].filter(Boolean);
  const said = await Promise.all(files.map((file) => afterEdit(file)));
  return said.map(({ refused }) => refused).filter(Boolean).join("\n");
}

/** Both checks around one tool call; add() puts text at the end of its result. */
function toolChecks() {
  const notes = new Map();
  return {
    before: async (tool, id, input) => notes.set(id, await before(tool, input)),
    after: async (tool, id, input, add) => {
      const found = EDITS.has(tool) ? await after(input) : notes.get(id);
      notes.delete(id);
      if (found) add(found);
    },
  };
}

/** When a session's turn ends: ./check, and one more turn when it fails. A turn cut short isn't checked. */
function turnCheck({ parentOf, prompt, tell }) {
  const sentBack = new Set();
  return async (id, cutShort) => {
    if (cutShort) return void sentBack.delete(id);
    if (await parentOf(id)) return; // a subagent: its parent's turn is checked
    const { refused, tell: message } = await turnEnd(sentBack.delete(id));
    if (message) await tell(message);
    if (!refused) return;
    sentBack.add(id);
    await prompt(id, refused);
  };
}

export default {
  id: "checks",

  async server({ client }) {
    const tools = toolChecks();
    const cutShort = new Set();
    const ended = turnCheck({
      parentOf: async (id) => (await client.session.get({ path: { id } })).data?.parentID,
      prompt: (id, text) =>
        client.session.promptAsync({ path: { id }, body: { parts: [{ type: "text", text }] } }),
      tell: (message) =>
        client.tui.showToast({ body: { message, variant: "warning" } }).catch(() => {}),
    });
    return {
      "tool.execute.before": ({ tool, callID }, { args }) => tools.before(tool, callID, args),
      "tool.execute.after": ({ tool, callID, args }, output) =>
        tools.after(tool, callID, args, (text) => (output.output += `\n\n${text}`)),
      event: async ({ event: { type, properties } }) => {
        const id = properties?.sessionID;
        if (type === "session.error") cutShort.add(id); // it failed, or the user stopped it
        if (type === "session.idle") await ended(id, cutShort.delete(id));
      },
    };
  },

  async setup(ctx) {
    const tools = toolChecks();
    const ended = turnCheck({
      parentOf: async (id) => (await ctx.session.get({ sessionID: id })).parentID,
      prompt: (sessionID, text) => ctx.session.prompt({ sessionID, text }),
      tell: (message) => console.error(message),
    });
    await ctx.tool.hook("execute.before", ({ tool, id, input }) => tools.before(tool, id, input));
    await ctx.tool.hook("execute.after", ({ tool, id, input, result }) =>
      tools.after(tool, id, input, (text) => result?.content?.push({ type: "text", text })),
    );
    const stream = new AbortController();
    (async () => {
      for await (const event of ctx.event.subscribe({ signal: stream.signal })) {
        const how = /^session\.execution\.(succeeded|failed|interrupted)$/.exec(event.type)?.[1];
        if (how) await ended(event.data.sessionID, how !== "succeeded");
      }
    })().catch((error) => stream.signal.aborted || console.error(error));
    return () => stream.abort();
  },
};
