// Pi: the same guard, edit check, turn-end check and pull request gate as the
// other harnesses. Loads once the project is trusted (/trust, or pi --approve).
import type { ExtensionAPI } from "@earendil-works/pi-coding-agent";
import { afterEdit, beforeShell, beforeTool, turnEnd } from "../../.claude/hooks/adapter.mjs";

export default function (pi: ExtensionAPI) {
  let again = false;

  pi.on("tool_call", async (event, ctx) => {
    const said =
      event.toolName === "bash"
        ? await beforeShell(event.input.command, ctx.cwd)
        : /(pull|merge)_request/.test(event.toolName)
          ? await beforeTool(event.toolName, event.input, ctx.cwd)
          : {};
    if (said.tell) ctx.ui.notify(said.tell, "warning");
    if (said.note) pi.sendMessage({ customType: "checks", content: said.note, display: true });
    if (said.refused) return { block: true, reason: said.refused };
    // With nobody to ask, the reasons go to the agent, which must take them to the person.
    if (said.ask && !(ctx.hasUI && (await ctx.ui.confirm("Open this pull request?", said.ask)))) {
      return { block: true, reason: `The user has to approve this first. ${said.ask}` };
    }
  });

  pi.on("tool_result", async (event, ctx) => {
    if (event.isError || (event.toolName !== "edit" && event.toolName !== "write")) return;
    const { refused } = await afterEdit(String(event.input.path), ctx.cwd);
    if (refused) return { content: [...event.content, { type: "text", text: refused }] };
  });

  pi.on("agent_before_settle", async (event, ctx) => {
    if (event.outcome !== "completed") {
      again = false; // the user stopped it, or it failed: the next turn starts afresh
      return;
    }
    const { refused, tell } = await turnEnd(again, ctx.cwd);
    again = Boolean(refused);
    if (tell) ctx.ui.notify(tell, "warning");
    if (!refused) return;
    const entry = { type: "custom_message", customType: "checks", content: refused, display: true } as const;
    return { entries: [...event.entries, entry], continue: true };
  });
}
