<!-- based-on: 1.3.5 -->
# Workflows and CI/CD — in-app guide

This guide describes screens inside the ShouArchive app. It is not a page on the website, so point to the in-app location, not a link.

## What a workflow is
A workflow is a chain of nodes on a canvas that ShouArchive runs one after another on this Mac: for example test, compile, sign, make an IPA, inspect, upload, fill in store info, submit. Each workflow belongs to a registered project. Open it from Project › Workflows (the project menu), then "New Workflow…" to create one: pick the project, then a template.
Workflows and app builds need no license (from ShouArchive 1.3.3). CI/CD works without a license too, with up to 5 automatic runs a day; a license removes that limit. AI integration (MCP) needs a license. Creating or running workflows through an AI tool is part of AI integration.
Nodes use the same build, signing and store code as the rest of the app, with the keys registered in the app. Starting a workflow by hand: "Run from Start" runs everything with the current project folder (or committed code); "Run with Values…" is described below.

## Node types
iOS and Mac:
- Trigger: sets when to run (manual, schedule, new commit on a branch, tag). "Verify only" runs just tests and compile, without signing.
- Project: the Xcode project folder the workflow starts from. Scheme and version are set in the Compile node.
- Test: runs xcodebuild test with the Compile node's scheme (simulator, or this Mac for Mac apps); on Android it runs Gradle unit tests (and Lint if wanted). If tests fail, later nodes don't run; if there are no tests it says "No tests", not a pass.
- Compile: xcodebuild archive into an .xcarchive; Git branch, scheme, configuration, version and build number rule (for example "Store latest + 1") are set here.
- Signing · Profile: how the app is signed: App Store, Ad Hoc, Enterprise, Development, or Direct Distribution (Mac, Developer ID with notarization), plus the profile. Each signing connected to the next node produces one distribution file, so one compile can make several.
- Make Distribution File: exports an .ipa for iOS; for Direct Distribution (Mac) a notarized Mac app (a DMG when an App Store Connect API key is registered, otherwise a zip of the notarized .app).
- Artifact Inspection: checks signing, profile, permission texts and the privacy manifest before upload; a stop condition (stop on errors, on warnings, or never) can block later nodes. For Mac DMG or zip it checks signature, notarization and Gatekeeper.
- OTA Distribution: makes the install page, manifest and QR for testers to install from Safari (for Mac, a download page and QR for the notarized .dmg or .zip). ShouArchive makes the files; they must be uploaded to your own HTTPS location.
- App Store Upload: uploads the IPA to App Store Connect with the key registered on the API Keys screen.
- App Store Info: waits until Apple finishes processing the build, attaches it to the App Store version with the same number (creating it if needed) and fills in "What's New in This Version".
- TestFlight Distribution: waits for processing, fills in "What to Test" and adds the build to TestFlight groups. With an external group it is submitted for beta review, so it always asks first.
- Submit for Review: sets the release method (manual, automatically after approval, on a date) and staged rollout, then submits for App Store review. It always asks and the confirmation cannot be turned off.
Android:
- Project (Gradle): the Gradle project, module, variants and version.
- Build APK · AAB: builds with Gradle (or with Godot for Godot games).
- Play Upload: uploads the AAB to Google Play with a track and a service account. A production track always asks for confirmation.
Any platform:
- Upload Elsewhere: uploads the distribution file somewhere other than the App Store or Google Play: S3-compatible storage (AWS, Cloudflare R2 and similar), Firebase App Distribution, GitHub Releases, SFTP (your own server) or HTTP. Secret keys and tokens are kept in the Mac keychain, not in the workflow file.
- Run Command: runs a shell command you write in a login shell (zsh), to upload to places not in the list or to send notices. The working folder is the project folder; the distribution file path, version, build number, branch and commit are passed as environment variables starting with SHOUARCHIVE_. A non-zero exit means failure. Connected right after the Project node (before compile) it runs before compiling.
- Sparkle appcast: for a notarized Mac app, makes a Sparkle appcast (EdDSA signature and deltas with generate_appcast). The connected Upload Elsewhere node does the uploading. If the app does not use Sparkle, no appcast is made.
There is no node for other CI services, other cloud builders, Windows or Linux builds, or Slack/Discord messages as a step; messengers are used for result notices and approvals (below). Do not claim any other node type exists.

## Templates
In "New Workflow…" choose Built-in Templates, a blank workflow or My Templates. Built-in templates: Ad Hoc Test Distribution, Enterprise Distribution, App Store Upload, Mac Direct Distribution, TestFlight Beta Distribution, Google Play Upload, APK Test Distribution (build APK, inspect, Upload Elsewhere), and CI/CD ones for iOS: Dev Build (new commit on develop or manual: test, compile, Ad Hoc signing, OTA), Beta (new commit on release/* or every day 02:00 or manual: test, compile, App Store signing, inspection, upload, TestFlight) and Release (v* tag or manual: test, compile, App Store signing, inspection, upload, store info, submit for review); and for Android (since 1.3.2): Dev Build (CI/CD · Android) (new commit on develop or manual: test, build APK, inspect, Upload Elsewhere), Beta (CI/CD · Android) (new commit on release/* or every day 02:00 or manual: test, build AAB, inspect, Play Upload) and Release (CI/CD · Android) (v* tag or manual: test, build AAB, inspect, Play Upload).
"Save as Template" (top right of the workflow panel) saves the current workflow under My Templates: nodes, connections, node settings and messenger choice, but not build settings such as the project and signing. A template with the same name is replaced. Deleting a template does not delete workflows made from it.

## Tags (@tag)
A workflow can have tags (up to 8; letters, digits and _ - . only), added with the tag icon next to the workflow name. In a dev note or to-do (Plans), write @tag in the memo (typing @ suggests the existing tags). When that note or to-do changes to done, the workflow with that tag runs. The workflow must belong to the same project as the note. Saving a note that is already done does not run it again.

## Run with Values…
"Run with Values…" on a workflow runs it once with version, build number, "What to Test", release notes and variables for Run Command nodes. The values saved in the workflow do not change, and empty fields use the workflow's values. It never asks questions in the middle of a run, so runs without a person (messenger approval, triggers) work too.

## Confirmation before a run ("Ask before running" and "Confirm and Continue")
- Each node can have "Ask before running"; by default it is off for runs you start by hand. When it asks, the run pauses at that node until someone presses "Confirm and Continue" in the app's Workflows screen, or approves from a messenger. The first answer counts and it is recorded who answered and when.
- Runs started by a trigger (schedule, commit, tag) always wait for confirmation before uploads and TestFlight (and Run Command); Submit for Review, an external TestFlight group and a Google Play production track always ask. An internal TestFlight upload can skip confirmation only if the node's internal option and the trigger's "internal tests without approval" option are both on.
- If nobody answers within the waiting time (messenger approval setting, default 1 hour, between 15 minutes and 24 hours), the run stops. Nothing is uploaded without a person.
- Since 1.3.2 the answers are listed per project under Project › History › Approvals (when, and whether it was answered in the window or in a messenger). The approval window and messenger messages also show which project the run belongs to.

## Empty fields and "Not started" (1.3.2)
- A required field left empty (for example Upload Elsewhere with no destination chosen) is no longer shown as a warning badge: select the node and its "To do" section lists what to fill in. Starting the run is blocked until it is filled.
- Such a run is shown as "Not started", separate from failures: no step ran, the notice names the node to fill in and where to fix it (Workflows › that workflow). Fill it in and run again.
- An upload that keeps retrying without progress is stopped (no progress for several minutes, or three times the file size sent without finishing) and fails with a plain message to check the network and run again.

## CI/CD (triggers)
Schedule, branch new commit and tag triggers run without anyone pressing a button, but only when CI/CD is turned on: Tools › CI/CD, switch "Turn On CI/CD". ShouArchive then runs a background runner (a login item, no window) on that Mac, even if the app window is closed.
- The Mac must be awake: these triggers run while the Mac with CI/CD turned on is awake. A schedule missed while asleep runs once afterwards.
- With a license, unlimited CI/CD is for one Mac per license. Turning it on in another Mac asks to take over, and the first Mac's CI/CD stops. A Mac without a license can also turn CI/CD on (up to 5 automatic runs a day).
- Free limit without a license (from ShouArchive 1.3.3): runs started automatically by a trigger (schedule, new commit on a branch, tag) are free up to 5 a day on each Mac, counted across all workflows, by that Mac's date. From the 6th on the run is skipped, the reason is left in the run history, and skipped runs are not made up later.
- Not counted: runs started by hand, by a messenger command or through AI integration, runs that could not start, and runs whose approval was declined. Steps and automatic retries within one run count as 1. Counted: runs that stopped because nobody answered the approval, and runs that stopped partway.
- No limit with a license (perpetual or monthly), or during a free period if one is announced. Since 1.3.5, when the 5 runs of the day are used up the app shows a strip at the top of the window that leads to the purchase information.
- The runner checks Git for new commits and tags about every 5 minutes (git fetch, without asking for passwords; if Git needs a login it fails and shows the problem). A new commit or tag that matches the branch or tag pattern (up to 10 patterns per trigger; a v1.3.0 tag gives version 1.3.0) starts the workflow on that exact commit. The first time a repository is seen it only records the current state.
- Runs go through one queue, one at a time. If the same workflow is already waiting, the new run replaces it.
- Since 1.3.2: if a schedule trigger cannot start 3 times in a row for the same reason, the messenger approvers are asked whether to stop that schedule ("Stop the schedule"); only an approver can stop it, and with no answer the schedule keeps running. The trigger node in the app shows the same question. A stopped schedule shows "Off — could not start 3 times in a row" in the trigger node, with "Turn back on" to restart it.
- Whoever can push to that repository can make this Mac run the code, so use it on a Mac you trust.

## Messengers: results, approvals, chat commands
Set up under Tools › CI/CD. "Turn On CI/CD" must be on for messengers to work.
- Result notices: when a run succeeds, fails, stops, or waits for confirmation you get a Mac notification and optionally a Slack or Discord webhook message or a Telegram bot message. They hold a summary only (workflow, trigger, time, result or the failing node in plain words); no raw logs, and file paths on this Mac are removed (if a folder or file name contains a space, the part after the space may remain).
- Messenger approval: when a run waits for confirmation, Approve and Reject buttons go to Slack, Discord or Telegram, and only a configured approver's first answer counts. The Mac connects outward to the messenger; there is no public server or open port. Slack needs a bot token and an app token (Socket Mode), Discord a bot token, Telegram a bot and chat. Each messenger has a "How to Get These" guide in the app, and the app can find channels and approver ids for you.
- Chat command: while CI/CD is on, send /shouarchive in Slack or Discord, or /run in Telegram, to get the runnable workflows as buttons. Pressing one runs it on this Mac, the result comes back as a notice, only approvers can use it, and nodes with "Ask before running" still ask.
- Tokens and webhook addresses are stored in the Mac keychain.

## Folder-only projects and Godot
- A project can be a plain folder without an Xcode or Gradle project (for example a web project): its workflows can only contain Run Command steps (with triggers).
- Godot games: turn on Godot export in the Project node. For iOS, Godot exports the Xcode project on every run and it is then compiled; for Android Godot builds the APK or AAB itself instead of Gradle. It needs the godot command in PATH or Godot.app in Applications, and a Godot export preset; if the preset has a problem, ShouArchive tells what to fix instead of changing it. Not supported yet: combining Godot export with "build committed code only", a chosen branch or trigger runs.

## Through AI tools
Workflows can also be listed, created, edited, duplicated, deleted, run and stopped from an AI tool via MCP (each with approval). See the AI integration (MCP) guide.
