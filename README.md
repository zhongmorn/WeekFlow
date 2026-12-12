[English](docs/README.en.md)

# WeekFlow

WeekFlow 是一个本地桌面周报工具。打开软件，选择 `data` 里的文件，按页面填写，最后得到一份 Markdown 周报。

## 下载安装

下载：[`WeekFlow-V26.12.12.zip`](https://github.com/zhongmorn/WeekFlow/releases/download/latest/WeekFlow-V26.12.12.zip)

解压后运行文件夹里的 `WeekFlow-V26.12.12.exe`。不要把 exe 单独拖出来运行，它需要同目录的 `resources`、`locales`、dll 和 `data`。

## 1. 打开或新建周报

启动后先进入文件页。可以打开 `data` 里的已有周报，也可以新建一份。

<p>
  <img src="https://raw.githubusercontent.com/zhongmorn/WeekFlow/main/docs/screenshots/01-home.png" alt="首页：选择 data 文件或新建周报" width="900">
</p>

新建后会自动生成同名文件夹：

```text
data/
  demo-community/
    demo-community.json
    demo-community.md
    figs/
```

`json` 是可继续编辑的数据，`md` 是导出的周报，`figs` 放项目图片。

## 2. 填写基本信息

在“基本信息”里填写标题和总结。无需设置 AI 就能编辑、预览、保存和备份周报。

<p>
  <img src="https://raw.githubusercontent.com/zhongmorn/WeekFlow/main/docs/screenshots/04-basic-ai.png" alt="基本信息与 AI 接入" width="900">
</p>

### 可选的 AI 润色

1. 向管理员获取这台电脑能访问的共享网关地址和 **WeekFlow 专用虚拟密钥**。不要填模型厂商的密钥或网关管理密钥。
2. 在“基本信息”里点“设置 AI”，填写两项并保存。模型由网关分配。设置保存在当前用户的 Windows 凭据管理器中，所有周报共用。换地址需要重新输入密钥。
3. 点“测试 AI”。测试只发送一句固定的测试语。连接成功后，点“AI 润色总结”或“AI 润色本周感受”。这两项会发送周报文字和其中的图片路径，不上传图片文件。请核对结果后再保存。

<p>
  <img src="https://raw.githubusercontent.com/zhongmorn/WeekFlow/main/docs/screenshots/04-ai-config.png" alt="本机网关设置窗口" width="510">
</p>

共享网关的基础地址以 `/openai_passthrough/v1` 结尾，默认使用 `/chat/completions`。也可以填明确以 `/chat/completions` 或 `/responses` 结尾的完整网关地址。请求失败时不会自动切换接口。管理员也可以成对设置 `WEEKFLOW_GATEWAY_URL` 和 `WEEKFLOW_GATEWAY_KEY` 后重启程序。此时以环境变量为准。

**从旧版升级**时，请解压到新文件夹，复制原来的 `data` 目录，再重新设置 AI。新版忽略周报中的旧密钥，重新保存和导出备份时会去掉旧 AI 配置。旧文件和以前的备份可能仍含密钥，请勿直接分享。若曾分享含密钥的文件，请在原服务处更换密钥。

## 3. 写本周成果和感受

在左边逐条添加成果，在右边写下本周感受。点“AI 润色本周感受”只会更新右边的文字。

<p>
  <img src="https://raw.githubusercontent.com/zhongmorn/WeekFlow/main/docs/screenshots/02-results.png" alt="成果感受页面" width="900">
</p>

## 4. 管理项目进展

先在左侧选择项目，再切换“查看项目 / 填写进展 / 记录结果 / 时间流水”。结果图片会保存到该周报文件夹的 `figs` 里。

<p>
  <img src="https://raw.githubusercontent.com/zhongmorn/WeekFlow/main/docs/screenshots/03-projects.png" alt="项目进展页面" width="900">
</p>

## 5. 预览周报

“预览”里左边是 Markdown，右边是渲染效果。也可以点顶部“独立预览”打开单独窗口。

<p>
  <img src="https://raw.githubusercontent.com/zhongmorn/WeekFlow/main/docs/screenshots/05-preview.png" alt="Markdown 与渲染预览" width="900">
</p>

## 6. 保存和备份

- 点顶部“保存”会同时更新 `json` 和 `md`。
- 首页的“导出备份”会打包当前 `data` 数据。
- 软件只允许打开一个主窗口；重复打开 exe 会回到已打开的窗口。

## 许可

[MIT License](LICENSE)
