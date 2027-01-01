<!-- based-on: 1.3.5 -->
# AI integration (MCP) — in-app guide

This guide describes screens inside the ShouArchive app. It is not a page on the website, so point to the in-app location, not a link.

## What it is
ShouArchive can act as an MCP server for AI tools that support MCP, such as Claude Code, Claude Desktop, Codex (CLI and app), Cursor, Gemini CLI, VS Code (GitHub Copilot) and Windsurf. Other MCP tools that run a local stdio server can use it too. The AI tool starts ShouArchive itself with the `--mcp` argument; ShouArchive then runs without a window as a local server on the same Mac. No separate server, account or download is needed.
Through it an AI tool can read and, with approval, change things ShouArchive already manages on that Mac: provisioning profiles and devices, artifact inspection (IPA, APK, AAB), App Store Connect (app info, store text, screenshots, review submission, release, TestFlight, customer reviews), Google Play (listing, images, tracks, reviews), projects, workflows (create, edit, run, stop), build history, dev notes and to-dos, OTA install pages, uploading a file to a configured upload destination, project caches, and messenger setup help.
It needs a license (from ShouArchive 1.3.3, the only other thing that does is more than 5 automatic CI/CD runs a day): it works with a license (and during a free period, if one is announced). There is no trial from app 1.3.5.

## Where to find it in the app
Tools › MCP. The sub-bar at the bottom has two parts: "Run tools · approvals" (switches, connected AI tools, recent action requests, the list of tools and the approval mode of each) and "Connection settings" (how to connect each AI tool).
Two switches control it, both off by default:
- "Allow AI tools to connect": when off, an AI tool can see the tool list but every call only returns a note asking to turn this on. When on, AI tools can use the read tools.
- "Allow action requests": when on, AI tools can request the action tools (the ones that change things). Each request shows an approval window.
A switch that was turned on outside the app (for example by editing preferences) is not honored; it is turned off again when the screen opens.

## How to connect an AI tool
Easiest: in "Run tools · approvals", the "Install in AI tool" list has a row per AI tool with Install, Reinstall and Remove buttons and a status (Installed, Not installed, Not found on this Mac, or installed for a ShouArchive in another location, which means reinstall). The app writes the ShouArchive entry into that tool's configuration (a backup of the file is kept) or runs the tool's own add command.
Manual: open "Connection settings", pick your AI tool, and copy the snippet the app shows. The snippet always uses the path of the ShouArchive app that is running, with the `--mcp` argument. What the app shows for each tool:
- Claude Code: a command to paste into Terminal (it adds the server for your user, so it works from any folder). After that, new Claude Code sessions show the ShouArchive tools.
- Claude Desktop: JSON for `mcpServers` in ~/Library/Application Support/Claude/claude_desktop_config.json; restart Claude afterwards.
- Cursor: JSON for `mcpServers` in ~/.cursor/mcp.json.
- Gemini CLI: JSON for `mcpServers` in ~/.gemini/settings.json.
- Windsurf: JSON for `mcpServers` in ~/.codeium/windsurf/mcp_config.json.
- Codex (CLI and app): a TOML block for ~/.codex/config.toml. It includes a longer tool timeout so the approval window can wait.
- VS Code (GitHub Copilot): JSON for mcp.json, opened with Command Palette › "MCP: Open User Configuration"; then switch Copilot Chat to Agent mode.
- Other MCP tools: the command and argument to add as a stdio server. Tools that take mcpServers JSON (for example LM Studio or Cline) use the same format as Cursor.
If the config file already has other servers, only add the shouarchive entry inside mcpServers (servers in VS Code).
For Claude Code, the Install row also lets you choose which ShouArchive tools Claude Code itself may call without its own permission prompt (nothing, read and light tools, or all). ShouArchive's own approval still applies on top.
The AI tool and ShouArchive must run on the same Mac, in a logged-in session, because the approval window appears on that Mac's screen.

## Approvals
- Read tools never change anything and need no approval.
- Action tools open an approval window in ShouArchive for each request. It shows which AI tool asks, what will change (old value to new value), anything that cannot be undone and, since 1.3.3, the reason the AI tool gives for the request (the AI tool must send a reason with every action tool). Closing the window rejects the request. If nobody answers within 5 minutes, nothing runs. Some AI tools have a shorter tool-call time limit; approve within that limit.
- Each action tool has an approval mode in the tool list: "Run after approval" (default), "Run without approval" (runs right away and is recorded as "Approval skipped") or "Don't use". For changes you cannot undo, such as recreating profiles or submitting for review, "Run after approval" is recommended.
- Light tools default to "Run without approval": registering and updating projects, adding and updating to-dos and dev notes, duplicating a workflow, making an OTA install page, opening messenger setup, and sending the fixed messenger test message. They only change app data on this Mac or show a screen.
- Answering a workflow's "Confirm and Continue" step from an AI tool always requires approval; it cannot be set to run without approval. This (answer_workflow_approval) is the only tool that always asks. Every other action tool, including submit_for_review, release_version and renew_profile, starts as "Run after approval" but the user can switch it to "Run without approval" in the tool list. Do not say any other tool always requires approval.
- "Also approve from a messenger": when on (the default), an action request also sends Approve and Reject buttons to the approvers of the CI/CD messenger approval (Slack, Discord, Telegram), so you can approve away from the Mac. Only the first answer counts. This only works if CI/CD is on and a messenger approver is set up; otherwise only the approval window is used. The messenger message contains a title, a summary and the start of the values, with file paths on this Mac removed (if a folder or file name contains a space, the part after the space may remain). The answer is signed with a key on the Mac, so an AI tool cannot fake it from a terminal. Since 1.3.3 only requests and approvals created and signed by ShouArchive run, and messenger approvers set anywhere other than the app's own screens are not used.
- The list "Recent action requests" records approved, rejected, timed-out and failed requests, including those run without approval.
- Since 1.3.2 the approval window and the messenger message show which project a request is about (inferred from the bundle ID when the request does not name a project), and answered requests are also listed per project under Project › History › Approvals.
- Actions an AI tool ran are also marked "AI" in the store history and profile history.

## What the AI can and cannot see
- API keys: the App Store Connect .p8 key and Google Play service account keys stay on the Mac. AI tools get only the result of each tool they call. The key list tool returns key names and team ids, never key contents.
- There is no tool that reads, shows, adds or removes any key, token or secret, and none that changes where approvals go (messenger tokens, webhook addresses, channels, approvers). Viewing or copying key values is only possible in the app, with the Mac password or Touch ID.
- Workflows made or edited by an AI tool: it cannot put secrets (tokens, keys) into a workflow, cannot create new upload destinations, and cannot add Sparkle appcast steps. It can reuse an upload destination you already set up in the app (the secret stays in the Mac keychain), and it can add a "Run Command" step; the full command text is shown in the approval window with a warning.
- Messenger setup info omits tokens, webhook addresses, channel ids and approver ids (only how many approvers). TestFlight reads do not return tester names or emails. A demo account password for App Review is hidden in the approval window and in results.
- What happens to the results after the AI tool receives them follows the policy of that AI service.

## Limits
- It controls ShouArchive on this Mac only; there is no cloud or remote MCP endpoint.
- Tools exist for many actions but not everything the app does. Not available through MCP: entering or changing keys and tokens, creating upload destinations, and choosing messenger channels and approvers. ShouArchive does not create or price in-app purchases or subscriptions and has no sales reports. The one exception (1.3.3): AI tools can create and turn off free offer codes for a subscription that already exists; the codes are saved to a file on the Mac and never shown to the AI tool. The store checklist tool tells the user which items must still be done on the App Store Connect website (for example app privacy answers, prices and agreements).
- Starting a workflow from an AI tool (run_workflow) goes through the CI/CD runner, so CI/CD must be turned on (Tools › CI/CD); otherwise the tool answers that CI/CD is off. A run that was blocked before any step ran is reported as not started (with the node to fill in), not as a failure.
- submit_for_review can also set the release method (after approval, manual, or on a date) and the 7-day phased release before submitting (1.3.2).
- Since 1.3.3 cancel_review withdraws a version from App Review, and set_release_options changes the release method without submitting, also while waiting for review.
- Since 1.3.3 lookup_libraries checks chosen libraries for license (commercial use), known vulnerabilities, latest version and dependencies. Vulnerabilities are checked only for libraries confirmed to be public. The license category is a reference, not legal advice.
- Google Play reviews: the Play API only returns about the last week.
- If a tool you expect is missing, say you cannot confirm it exists and suggest the support email. See the generated tool list for the exact tool names.
