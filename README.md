[English](docs/README.en.md)

# WeekFlow

WeekFlow 是一个本地桌面周报工具。打开软件，选择 `data` 里的文件，按页面填写，可以导出 Markdown、Word 或 PDF。

## 下载安装

下载 Windows 版 [`WeekFlow-V26.12.13.zip`](https://github.com/zhongmorn/WeekFlow/releases/download/latest/WeekFlow-V26.12.13.zip)

解压后运行文件夹里的 `WeekFlow-V26.12.13.exe`。不要把 exe 单独拖出来运行，它需要同目录的 `resources`、`locales`、dll 和 `data`。

## 1. 打开或新建周报

启动后先进入文件页。可以打开 `data` 里的已有周报，也可以新建一份。

<p>
  <img src="https://raw.githubusercontent.com/zhongmorn/WeekFlow/main/docs/screenshots/01-home.png" alt="首页：选择 data 文件或新建周报" width="900">
</p>

系统会填好本周日期和周次。点 **继承上周**，就能带入项目名称和未完成的待办，并把项目的“下一步”转为本周待办。可以另外勾选图片和感受。找不到上周的文件时，按钮会显示“继承最近一篇”。也可以从列表里指定某一周。有草稿时会优先用草稿内容。

新建后，每份周报都有自己的文件夹。

```text
data/
  demo-community/
    demo-community.json
    demo-community.md
    figs/
    .history/
```

`json` 是可继续编辑的数据，`md` 是导出的周报，`figs` 放项目图片。

## 2. 填写基本信息

在“基本信息”里填写标题和总结。无需设置 AI 就能编辑、预览、保存和备份周报。

<p>
  <img src="https://raw.githubusercontent.com/zhongmorn/WeekFlow/main/docs/screenshots/04-basic-ai.png" alt="基本信息与 AI 接入" width="900">
</p>

### 可选的 AI 润色

在“基本信息”里点 **设置 AI**。填一次，所有周报的润色按钮就会共用同一个接口和模型。

1. **接口地址**填服务商提供的 OpenAI 兼容地址，例如 `https://api.example.com/v1`。请将示例域名换成实际地址。
2. **API Key** 填自己的密钥，无需加 `Bearer`。本机免密服务可留空。
3. **模型名称**填服务商提供的模型名或接入点 ID。点“保存”，再点“测试 AI”。测试只发送固定测试语。

<p>
  <img src="https://raw.githubusercontent.com/zhongmorn/WeekFlow/main/docs/screenshots/04-ai-config.png" alt="填写接口地址、API Key 和模型名" width="510">
</p>

基础地址默认使用 `/chat/completions`，只填域名时使用 `/v1/chat/completions`。也可以粘贴以 `/chat/completions` 或 `/responses` 结尾的完整地址。远程接口要使用 HTTPS。本机设置保存在 Windows 凭据管理器中。换地址后需要重新输入密钥。

**先写原文，再点润色。** AI 会收到润色指令、所选范围内已有的文字和必要的行号。总结只润色你写的总结，空白处不会自动补写。结果图片和图片路径不会作为附件发送。请核对结果后再保存。

在 **设置 AI → 润色偏好** 里选风格和润色程度，还可以填写最多 2000 字的提示词，例如“保留第一人称，不改动数字和单位”。偏好保存在本机，所有周报共用。润色时提示词会发给你设置的接口，请勿填入密钥或隐私信息。

<p>
  <img src="https://raw.githubusercontent.com/zhongmorn/WeekFlow/main/docs/screenshots/04-ai-preferences.png" alt="全局润色偏好" width="510">
</p>

对照原文和建议，取消勾选想保留原文的部分，再点 **采用所选修改**。不满意可以重新润色或取消。采用后先写入草稿。

<p>
  <img src="https://raw.githubusercontent.com/zhongmorn/WeekFlow/main/docs/screenshots/06-polish.png" alt="按板块或项目选择润色建议" width="900">
</p>

**从旧版升级**时，请解压到新文件夹，把原来的整个 `data` 目录复制过去。如果界面提示未设置 AI，再填写接口。新版忽略周报中的旧密钥，重新保存和导出备份时会去掉旧 AI 配置。旧文件和以前的备份可能仍含密钥，请勿直接分享。若曾分享含密钥的文件，请在原服务处更换密钥。

## 3. 写本周成果和感受

在左边逐条添加成果，在右边写下本周感受。两边可以分别润色。

<p>
  <img src="https://raw.githubusercontent.com/zhongmorn/WeekFlow/main/docs/screenshots/02-results.png" alt="成果感受页面" width="900">
</p>

## 4. 管理项目进展

先在左侧选择项目，再切换“查看项目 / 填写进展 / 记录结果 / 时间流水”。结果图片会保存到该周报文件夹的 `figs` 里。

在 **记录结果** 页按 **Ctrl+V** 就能粘贴截图。点击缩略图可以放大查看。

“AI 润色当前项目”会处理所选项目的本周推进、下一步、结果说明和时间流水中的内容与结果。其他项目保持原样。

<p>
  <img src="https://raw.githubusercontent.com/zhongmorn/WeekFlow/main/docs/screenshots/03-projects.png" alt="项目进展页面" width="900">
</p>

## 5. 预览周报

“待跟进”页可以润色事项文字，保留勾选状态。“预览”页左边是 Markdown，右边是渲染效果。点“AI 润色整篇周报”可以一次润色所有板块，保留标题、项目名、日期和图片。也可以点顶部“独立预览”打开单独窗口。

<p>
  <img src="https://raw.githubusercontent.com/zhongmorn/WeekFlow/main/docs/screenshots/05-preview.png" alt="Markdown 与渲染预览" width="900">
</p>

点顶部 **导出**，选 Word（.docx）或 PDF。两种格式都会带上当前草稿、项目图片和时间流水，离线也能导出，无需安装 Office。

## 6. 草稿、历史和备份

- 点顶部“保存”会同时更新 `json` 和 `md`。
- 停止输入后会自动保存本机草稿。再次打开这份周报，可以接着写。
- 点 **历史版本** 对比当前内容和旧版，选好后点 **恢复为草稿**。每份周报最多保留 30 个历史版本，包括采用 AI 建议前和恢复前的内容。
- 首页的“导出备份”包含整个 `data` 目录，里面有草稿、历史版本和旧图片。请妥善保管备份。给别人看周报时，建议只发导出的文档。
- 软件只允许打开一个主窗口。重复打开 exe 会回到已打开的窗口。

<p>
  <img src="https://raw.githubusercontent.com/zhongmorn/WeekFlow/main/docs/screenshots/07-history.png" alt="对比历史版本并恢复为草稿" width="900">
</p>

## 许可

[MIT License](LICENSE)
