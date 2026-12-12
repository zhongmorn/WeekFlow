[中文](../README.md)

# WeekFlow

WeekFlow is a local desktop app for writing structured weekly reports. Open a file from `data`, fill in each page, and export a Markdown report.

## Download

Download [`WeekFlow-V26.12.12.zip`](https://github.com/zhongmorn/WeekFlow/releases/download/latest/WeekFlow-V26.12.12.zip).

Extract the whole archive and run `WeekFlow-V26.12.12.exe` from that folder. Do not move the exe out by itself; it needs the nearby `resources`, `locales`, dll files, and `data`.

## 1. Open Or Create A Report

The start page opens first. Choose an existing report from `data`, or create a new one.

<p>
  <img src="https://raw.githubusercontent.com/zhongmorn/WeekFlow/main/docs/screenshots/01-home.png" alt="Home page for opening or creating a report" width="900">
</p>

Creating a report also creates its folder:

```text
data/
  demo-community/
    demo-community.json
    demo-community.md
    figs/
```

`json` is the editable data, `md` is the exported report, and `figs` stores project images.

## 2. Fill In Basic Info

Enter a title and summary in Basic Info. You can write, preview, save and back up reports without AI.

<p>
  <img src="https://raw.githubusercontent.com/zhongmorn/WeekFlow/main/docs/screenshots/04-basic-ai.png" alt="Basic info and AI setup" width="900">
</p>

### Optional AI editing

1. Ask your administrator for a reachable shared gateway URL and a **dedicated WeekFlow virtual key**. Keep provider and gateway management keys out of the app.
2. Click **设置 AI** in Basic Info and save both values. The gateway assigns the model. Windows Credential Manager stores the settings for the current user across reports. Changing the URL clears the key field.
3. Click **测试 AI**. This sends a fixed test prompt. Generating a summary or polishing a reflection sends report text, including image paths, to the gateway. Image files stay on your computer. Review the result before saving.

<p>
  <img src="https://raw.githubusercontent.com/zhongmorn/WeekFlow/main/docs/screenshots/04-ai-config.png" alt="Local gateway settings dialog" width="510">
</p>

The shared gateway base URL ends in `/openai_passthrough/v1` and defaults to `/chat/completions`. A full gateway URL ending in `/chat/completions` or `/responses` selects that operation explicitly. Failures stop the request. Administrators can set both `WEEKFLOW_GATEWAY_URL` and `WEEKFLOW_GATEWAY_KEY` and restart the app to override local settings.

**Upgrading from an earlier version**? Extract to a new folder, copy your existing `data` directory and set up AI again. WeekFlow ignores old AI settings in reports and omits them when saving or backing up. Old files and previous backups may still contain keys. Keep them private and rotate any key you have shared.

## 3. Write Results And Feelings

Add results on the left and write your reflection on the right. The AI button here updates only the reflection.

<p>
  <img src="https://raw.githubusercontent.com/zhongmorn/WeekFlow/main/docs/screenshots/02-results.png" alt="Results and feelings page" width="900">
</p>

## 4. Manage Project Progress

Choose a project first, then switch between View Project, Write Progress, Record Result, and Timeline. Project images are saved in the report's `figs` folder.

<p>
  <img src="https://raw.githubusercontent.com/zhongmorn/WeekFlow/main/docs/screenshots/03-projects.png" alt="Project progress page" width="900">
</p>

## 5. Preview The Report

Preview shows Markdown on the left and the rendered report on the right. Use Independent Preview to open it in a separate window.

<p>
  <img src="https://raw.githubusercontent.com/zhongmorn/WeekFlow/main/docs/screenshots/05-preview.png" alt="Markdown and rendered preview" width="900">
</p>

## 6. Save And Back Up

- Save updates both `json` and `md`.
- Export Backup packages the current `data` folder.
- Only one main window can run at a time. Starting the exe again focuses the existing window.

## License

[MIT License](../LICENSE)
