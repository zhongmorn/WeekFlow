[中文](../README.md)

# WeekFlow

WeekFlow is a local desktop app for writing structured weekly reports. Open a file from `data`, fill in each page, and export a Markdown report.

## Download

Download [`WeekFlow-V26.12.12-2.zip`](https://github.com/zhongmorn/WeekFlow/releases/download/latest/WeekFlow-V26.12.12-2.zip).

Extract the whole archive and run `WeekFlow-V26.12.12-2.exe` from that folder. Do not move the exe out by itself; it needs the nearby `resources`, `locales`, dll files, and `data`.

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

Select **设置 AI** in Basic Info. Every report and editing action uses the same endpoint and model.

1. Enter your provider’s OpenAI-compatible **Base URL**. Replace the example domain in `https://api.example.com/v1` with your actual address.
2. Enter your **API Key** without the `Bearer` prefix. Local servers that require no authentication can leave this blank.
3. Enter the **model name** or endpoint ID. Save, then click **测试 AI** to send a fixed test prompt.

<p>
  <img src="https://raw.githubusercontent.com/zhongmorn/WeekFlow/main/docs/screenshots/04-ai-config.png" alt="URL, API key and model settings" width="510">
</p>

WeekFlow appends `/chat/completions` to a base URL, or `/v1/chat/completions` to a bare host. You can also paste a full endpoint ending in `/chat/completions` or `/responses`. Remote endpoints require HTTPS. Windows Credential Manager stores the settings for the current user. Changing the address clears the key field.

Write your draft before you polish it. Only text in the selected scope and necessary row numbers go to the API. The summary button edits the existing summary. Blank fields stay blank. Image files and their attachment paths stay local. Review the results before saving.

**Upgrading from an earlier version**? Extract to a new folder, copy your existing `data` directory and set up AI again. WeekFlow ignores old AI settings in reports and omits them when saving or backing up. Old files and previous backups may still contain keys. Keep them private and rotate any key you have shared.

## 3. Write Results And Feelings

Add results on the left and write your reflection on the right. Each side has its own polish button.

<p>
  <img src="https://raw.githubusercontent.com/zhongmorn/WeekFlow/main/docs/screenshots/02-results.png" alt="Results and feelings page" width="900">
</p>

## 4. Manage Project Progress

Choose a project first, then switch between View Project, Write Progress, Record Result, and Timeline. Project images are saved in the report's `figs` folder.

The project polish button edits progress, next steps, result notes and timeline descriptions for the selected project only.

<p>
  <img src="https://raw.githubusercontent.com/zhongmorn/WeekFlow/main/docs/screenshots/03-projects.png" alt="Project progress page" width="900">
</p>

## 5. Preview The Report

You can polish to-dos without changing their checkboxes. Preview shows Markdown on the left and the rendered report on the right. Polish the whole report here while keeping titles, project names, dates and images intact. Use Independent Preview to open it in a separate window.

<p>
  <img src="https://raw.githubusercontent.com/zhongmorn/WeekFlow/main/docs/screenshots/05-preview.png" alt="Markdown and rendered preview" width="900">
</p>

## 6. Save And Back Up

- Save updates both `json` and `md`.
- Export Backup packages the current `data` folder.
- Only one main window can run at a time. Starting the exe again focuses the existing window.

## License

[MIT License](../LICENSE)
