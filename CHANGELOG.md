# Changelog

## 26.12.13

- Start the current week with dates, project names, unfinished tasks and next steps from a selected report. Images and reflections are optional.
- Save local drafts, compare history and restore up to 30 versions per report. Wait for pending writes on close.
- Compare AI suggestions by section or project and accept only selected edits. Keep the original draft on failed retries.
- Choose a shared writing style, editing level and custom instructions for the single configured API.
- Paste screenshots with Ctrl+V in project results and enlarge thumbnails.
- Export the current report with images and timeline tables to Word or PDF offline.

## 26.12.12-2

- Set a single OpenAI-compatible API URL, API key and model once for all reports. WeekFlow no longer requires a shared gateway.
- Polish existing wording in a summary, achievements, reflections, the selected project (including results and timeline), to-dos or a whole report. Blank fields stay blank.
- Only send the requested text and row numbers. Keep images, paths, names, dates and checkboxes local.
- Preserve focus in editable rows and refresh the sandboxed preview with local image thumbnails after polishing.

## 26.12.12

- Moved AI settings from individual reports to Windows Credential Manager. Old reports still open. Saving a report or exporting a backup strips legacy AI settings from the copy.
- Routed AI requests through the shared gateway and preserved explicit Chat Completions and Responses URLs. Test requests contain no report content.
- Kept edits intact on failed requests, incomplete replies and mismatched rows. Synchronized the latest edits before polishing.
- Restricted preview scripts and external resources. Excluded personal report files from release builds.

- Updated the README files and screenshots to match the current Electron app.
- Removed the stale PySide/macOS release planning document.

## 26.07.04

- Rebuilt the desktop app with Electron.
- Changed packaged data storage to `data/<name>/<name>.json`, `data/<name>/<name>.md`, and `data/<name>/figs/`.
- Added the start screen for opening existing `data` files or creating new reports.
- Added standalone preview, data backup export, and single-instance startup behavior.
- Reworked the project progress page into separate project views.
- Simplified AI setup to OpenAI-compatible fields and kept AI actions inside the relevant pages.
- Updated the Windows package output to publish `dist/WeekFlow-V26.07.04.zip` instead of a standalone exe.
- Updated GitHub release automation to build and publish the Electron package from `main` and tags.

## 26.03.21

- First public release.
- Added the PySide6 editor for section-based weekly report editing.
- Added JSON and Markdown export.
- Added project records, preview themes, and AI polishing.
