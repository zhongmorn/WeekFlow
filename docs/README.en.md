[中文](../README.md)

# WeekFlow

WeekFlow is a local desktop app for writing structured weekly reports. Open a file from `data`, fill in each page, and export to Markdown, Word or PDF.

## Download

Download [`WeekFlow-V26.12.13.zip`](https://github.com/zhongmorn/WeekFlow/releases/download/latest/WeekFlow-V26.12.13.zip).

Extract the whole archive and run `WeekFlow-V26.12.13.exe` from that folder. Do not move the exe out by itself. It needs the nearby `resources`, `locales`, dll files, and `data`.

## 1. Open Or Create A Report

The start page opens first. Choose an existing report from `data`, or create a new one.

<p>
  <img src="https://raw.githubusercontent.com/zhongmorn/WeekFlow/main/docs/screenshots/01-home.png" alt="Home page for opening or creating a report" width="900">
</p>

WeekFlow fills in this week's dates and number. Select **继承上周** to carry over project names, incomplete tasks and next steps as to-dos. If last week's file is missing, the shortcut offers the latest report. You can also choose any listed report, include its images or reflection, or start fresh. If a draft exists, WeekFlow uses it as the source.

Each report has its own folder.

```text
data/
  demo-community/
    demo-community.json
    demo-community.md
    figs/
    .history/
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

Write your draft before you polish it. The API receives your instructions, existing text in the selected scope and the row numbers needed to match edits. The summary button edits the existing summary. Blank fields stay blank. Image files and their attachment paths stay local. Review the results before saving.

Open **设置 AI → 润色偏好** to choose a style and editing level and add up to 2,000 characters of instructions. These preferences apply to every report on this computer. They go to your API with editing requests. Leave out private information and keys.

<p>
  <img src="https://raw.githubusercontent.com/zhongmorn/WeekFlow/main/docs/screenshots/04-ai-preferences.png" alt="Writing preferences" width="510">
</p>

Compare the original with the suggestion for each section or project. Retry, cancel or select the changes you want and click **采用所选修改**. Accepting changes updates the draft.

<p>
  <img src="https://raw.githubusercontent.com/zhongmorn/WeekFlow/main/docs/screenshots/06-polish.png" alt="Select changes to apply" width="900">
</p>

**Upgrading from an earlier version**? Extract to a new folder, and copy your entire existing `data` directory into it. Configure the API if the settings page shows no connection. WeekFlow ignores old AI settings in reports and omits them when saving or backing up. Old files and previous backups may still contain keys. Keep them private and rotate any key you have shared.

## 3. Write Results And Feelings

Add results on the left and write your reflection on the right. Each side has its own polish button.

<p>
  <img src="https://raw.githubusercontent.com/zhongmorn/WeekFlow/main/docs/screenshots/02-results.png" alt="Results and feelings page" width="900">
</p>

## 4. Manage Project Progress

Choose a project first, then switch between View Project, Write Progress, Record Result, and Timeline. Project images are saved in the report's `figs` folder.

In **记录结果**, press **Ctrl+V** to attach a screenshot. Click its thumbnail to enlarge it.

The project polish button edits progress, next steps, result notes and timeline descriptions for the selected project only.

<p>
  <img src="https://raw.githubusercontent.com/zhongmorn/WeekFlow/main/docs/screenshots/03-projects.png" alt="Project progress page" width="900">
</p>

## 5. Preview The Report

You can polish to-dos without changing their checkboxes. Preview shows Markdown on the left and the rendered report on the right. Polish the whole report here while keeping titles, project names, dates and images intact. Use Independent Preview to open it in a separate window.

<p>
  <img src="https://raw.githubusercontent.com/zhongmorn/WeekFlow/main/docs/screenshots/05-preview.png" alt="Markdown and rendered preview" width="900">
</p>

Select **导出** in the toolbar and choose Word (.docx) or PDF. Both formats include your current draft, images and timeline, and work offline without Microsoft Office.

## 6. Drafts, History And Backups

- Save updates both `json` and `md`.
- WeekFlow saves drafts locally while you type. Reopening the report resumes the draft.
- Open **历史版本** to compare or restore an earlier version as a draft. Each report keeps up to 30 restore points, including the text before applying AI changes or restoring a version.
- Export Backup packages the entire `data` folder, including drafts, history and old image files. Keep the backup private. Share an exported document instead.
- Only one main window can run at a time. Starting the exe again focuses the existing window.

<p>
  <img src="https://raw.githubusercontent.com/zhongmorn/WeekFlow/main/docs/screenshots/07-history.png" alt="Preview and restore a version" width="900">
</p>

## License

[MIT License](../LICENSE)
