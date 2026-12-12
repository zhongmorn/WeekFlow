import json
import shutil
import subprocess
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[1]


def test_electron_package_declares_runtime_and_build_scripts():
    package = json.loads((ROOT / "package.json").read_text(encoding="utf-8"))
    pyproject_text = (ROOT / "pyproject.toml").read_text(encoding="utf-8")

    assert f'version = "{package["version"]}"' in pyproject_text
    assert package["main"] == "electron/main.cjs"
    assert package["scripts"]["electron:dev"] == "electron ."
    assert ".scripts/build_electron_bridge.ps1" in package["scripts"]["electron:bridge"]
    assert ".scripts/build_electron_bridge.ps1" in package["scripts"]["electron:pack"]
    assert ".scripts/run_electron_builder.ps1" in package["scripts"]["electron:pack"]
    assert ".scripts/finalize_electron_dist.ps1" in package["scripts"]["electron:pack"]
    assert package["scripts"]["electron:dist"] == package["scripts"]["electron:pack"]
    assert "electron" in package["devDependencies"]
    assert "electron-builder" in package["devDependencies"]
    assert "rcedit" in package["devDependencies"]
    assert package["build"]["win"]["icon"] == "src/weekflow_logo.ico"
    assert package["build"]["win"]["signAndEditExecutable"] is False
    assert any(
        resource.get("from") == "data" and resource.get("to") == "data" and resource["filter"] == [".keep"]
        for resource in package["build"]["extraFiles"]
    )
    assert (ROOT / "data" / ".keep").exists()
    finalizer = (ROOT / ".scripts" / "finalize_electron_dist.ps1")
    assert finalizer.exists()
    finalizer_text = finalizer.read_text(encoding="utf-8")
    assert 'dist-electron\\win-unpacked' in finalizer_text
    assert '$distDir = Join-Path $root "dist"' in finalizer_text
    assert '$appDir = Join-Path $distDir "WeekFlow"' not in finalizer_text
    assert "ConvertFrom-Json" in finalizer_text
    assert '$versionedExeName = "WeekFlow-V$version.exe"' in finalizer_text
    assert '$zipPath = Join-Path $distDir "WeekFlow-V$version.zip"' in finalizer_text
    assert 'WeekFlow.zip' not in finalizer_text
    assert 'Copy-Item -Path (Join-Path $sourceResolved "*") -Destination $distDir' in finalizer_text
    assert 'Finalized app is missing WeekFlow.exe' in finalizer_text
    assert 'Rename-Item (Join-Path $distDir "WeekFlow.exe") $versionedExeName -Force' in finalizer_text
    assert 'Finalized app is missing $versionedExeName' in finalizer_text
    assert 'node_modules\\rcedit\\bin\\rcedit-x64.exe' in finalizer_text
    assert '--set-icon $iconPath' in finalizer_text
    assert 'rcedit failed with exit code' in finalizer_text
    assert '$zipEntries = Get-ChildItem -LiteralPath $distDir -Force' in finalizer_text
    assert 'Compress-Archive -Path $zipEntries.FullName -DestinationPath $zipPath' in finalizer_text
    assert "Remove-Item -LiteralPath $intermediateResolved -Recurse -Force" in finalizer_text

    bridge_builder = (ROOT / ".scripts" / "build_electron_bridge.ps1")
    assert bridge_builder.exists()
    bridge_builder_text = bridge_builder.read_text(encoding="utf-8")
    assert "src\\WeekFlow\\electron_bridge.py" in bridge_builder_text
    assert '"--onefile"' in bridge_builder_text
    assert '"WeekFlowBridge"' in bridge_builder_text
    assert '"dist\\bridge"' in bridge_builder_text
    assert "Electron bridge build did not create" in bridge_builder_text
    assert "Remove-Item -LiteralPath $workPath -Recurse -Force" in bridge_builder_text

    electron_builder = (ROOT / ".scripts" / "run_electron_builder.ps1")
    assert electron_builder.exists()
    electron_builder_text = electron_builder.read_text(encoding="utf-8")
    assert "WEEKFLOW_NODE" in electron_builder_text
    assert "node_modules\\electron-builder\\cli.js" in electron_builder_text
    assert "codex-runtimes" in electron_builder_text


def test_electron_main_uses_python_bridge_and_secure_preload():
    main_text = (ROOT / "electron" / "main.cjs").read_text(encoding="utf-8")
    preload_text = (ROOT / "electron" / "preload.cjs").read_text(encoding="utf-8")

    assert "WeekFlow.electron_bridge" in main_text
    assert "ipcMain.handle('bridge:command'" in main_text
    assert "contextIsolation: true" in main_text
    assert "nodeIntegration: false" in main_text
    assert "function appIconPath()" in main_text
    assert "path.join(app.getAppPath(), 'src', 'weekflow_logo.ico')" in main_text
    assert "icon: appIconPath()" in main_text
    assert "PYTHONIOENCODING" in main_text
    assert "contextBridge.exposeInMainWorld('weekflow'" in preload_text
    assert "bridge:command" in preload_text
    assert "dialog:exportBackup" in main_text
    assert "exportBackupDialog" in preload_text


def test_electron_main_disables_native_menu_bar():
    main_text = (ROOT / "electron" / "main.cjs").read_text(encoding="utf-8")

    assert "Menu.setApplicationMenu(null)" in main_text
    assert "autoHideMenuBar: true" in main_text


def test_electron_main_reuses_existing_window_on_second_launch():
    main_text = (ROOT / "electron" / "main.cjs").read_text(encoding="utf-8")

    assert "const gotSingleInstanceLock = app.requestSingleInstanceLock()" in main_text
    assert "if (!gotSingleInstanceLock)" in main_text
    assert "app.quit()" in main_text
    assert "app.on('second-instance'" in main_text
    assert "focusMainWindow()" in main_text
    assert "function focusMainWindow()" in main_text
    assert "mainWindow.isMinimized()" in main_text
    assert "mainWindow.restore()" in main_text
    assert "mainWindow.show()" in main_text
    assert "mainWindow.focus()" in main_text


def test_electron_renderer_contains_expected_editor_regions():
    html = (ROOT / "electron" / "renderer" / "index.html").read_text(encoding="utf-8")
    app_js = (ROOT / "electron" / "renderer" / "app.js").read_text(encoding="utf-8")
    styles = (ROOT / "electron" / "renderer" / "styles.css").read_text(encoding="utf-8")

    for region in [
        "basic-form-grid",
        "results-feeling-grid",
        "project-workspace",
        "markdown-preview",
    ]:
        assert region in html

    assert "createReport" in app_js
    assert "replaceReport" in app_js
    assert "saveCurrent" in app_js
    assert "project-workflow-step" in styles


def test_electron_renderer_uses_project_name_header_and_short_tab_labels():
    html = (ROOT / "electron" / "renderer" / "index.html").read_text(encoding="utf-8")
    app_js = (ROOT / "electron" / "renderer" / "app.js").read_text(encoding="utf-8")

    assert '<strong id="reportTitle">WeekFlow</strong>' in html
    assert "未命名周报" not in html
    assert "基本信息 / AI" not in html
    assert "成果 / 感受" not in html
    assert '<button data-section="basic" class="active">基本信息</button>' in html
    assert '<button data-section="results">成果感受</button>' in html
    assert "currentReport.topic?.trim() || 'WeekFlow'" in app_js


def test_electron_renderer_moves_save_and_preview_to_top_navigation():
    html = (ROOT / "electron" / "renderer" / "index.html").read_text(encoding="utf-8")

    topbar = html.split('<header class="topbar">', 1)[1].split("</header>", 1)[0]

    assert '<aside class="action-rail"' not in html
    assert 'id="saveBtn"' in topbar
    assert 'id="openPreviewBtn"' in topbar
    assert topbar.index('id="saveBtn"') < topbar.index('id="openPreviewBtn"')
    assert 'class="top-action-group"' in html
    assert 'id="fileActions"' in html


def test_electron_renderer_removes_top_secondary_buttons_and_helper_copy():
    html = (ROOT / "electron" / "renderer" / "index.html").read_text(encoding="utf-8")
    app_js = (ROOT / "electron" / "renderer" / "app.js").read_text(encoding="utf-8")

    topbar = html.split('<header class="topbar">', 1)[1].split("</header>", 1)[0]
    basic_page = html.split('id="page-basic"', 1)[1].split('id="page-results"', 1)[0]
    results_page = html.split('id="page-results"', 1)[1].split('id="page-projects"', 1)[0]

    assert 'id="saveAsBtn"' not in topbar
    assert 'id="polishBtn"' not in topbar
    assert 'id="testAiBtn"' not in topbar
    assert 'id="aiActions"' not in topbar
    assert "另存新版" not in html

    assert "编号会用于保存文件和周报标题" not in html
    assert "免费或试用模型通常也需要自己的 API Key" not in html
    assert "一条只写一个结果" not in html
    assert "写复盘、判断" not in html
    assert "摘要进入周报三列表格" not in html
    assert "这里显示最终周报样式" not in html
    assert "<p>" not in html

    assert 'id="testAiBtn"' in basic_page
    assert 'id="polishBtn"' not in basic_page
    assert 'id="polishBtn"' in results_page
    assert 'id="testAiBtn"' not in results_page
    assert "const saveAsButton = $('saveAsBtn')" in app_js


def test_electron_basic_page_integrates_info_ai_and_inline_actions():
    html = (ROOT / "electron" / "renderer" / "index.html").read_text(encoding="utf-8")
    app_js = (ROOT / "electron" / "renderer" / "app.js").read_text(encoding="utf-8")
    styles = (ROOT / "electron" / "renderer" / "styles.css").read_text(encoding="utf-8")

    basic_page = html.split('id="page-basic"', 1)[1].split('id="page-results"', 1)[0]

    assert basic_page.count('class="section-block') == 1
    assert 'class="section-block basic-integrated-panel"' in basic_page
    assert '<input id="reportIdInput" type="hidden" />' in basic_page
    assert 'class="identity-title"' not in basic_page
    assert 'class="title-field"' not in basic_page
    assert "<strong>周报信息</strong>" not in basic_page
    assert "<h1>名称</h1>" not in basic_page
    assert "<span>名称</span>" not in basic_page
    assert "<span>标题</span>" in basic_page
    assert "<strong>AI 接入</strong>" in basic_page
    assert "<span>可选</span>" in basic_page
    assert 'aria-label="名称"' not in basic_page
    assert 'aria-label="标题"' in basic_page
    assert '<label for="summaryInput">总结</label>' in basic_page
    assert "<h2>AI 配置</h2>" not in basic_page
    assert "AI 配置" not in basic_page
    assert '<button id="configureAiBtn" type="button">设置 AI</button>' in basic_page
    assert '<button id="testAiBtn" type="button">测试 AI</button>' in basic_page
    assert '<button id="summaryPolishBtn" type="button">AI 润色总结</button>' in basic_page
    assert 'class="basic-form-grid"' in basic_page
    assert 'class="name-field"' in basic_page
    assert 'id="aiConfigStatus" role="status"' in basic_page
    assert 'id="feelingAiStatus" role="status"' in html
    assert "测试连接不会发送周报" in basic_page
    assert "接口地址、API Key 和模型名" in basic_page
    assert "待润色的文字会发送到你设置的 AI 接口" in basic_page
    assert "生成总结" not in basic_page
    assert "网关" not in html + app_js
    assert 'title="周报预览" sandbox' in html
    assert 'class="ai-optional-title"' in basic_page
    assert 'class="basic-info-fields"' not in basic_page
    assert 'class="basic-ai-fields"' not in basic_page
    assert 'class="basic-ai-grid"' not in basic_page
    assert basic_page.index('id="topicInput"') < basic_page.index('id="configureAiBtn"') < basic_page.index('id="summaryInput"')
    assert "AI 润色本周感受" not in basic_page
    assert "一句话总结" not in basic_page
    assert ">主题<" not in basic_page

    assert '<aside class="action-rail"' not in html
    assert 'id="statusBar"' not in html
    assert "summaryPolishBtn" in app_js
    for legacy_field in (
        "aiBaseUrlInput", "aiKeyInput", "aiModelInput", "aiProviderInput",
        "aiPromptInput", "base_url", "api_key", "system_prompt", "DEFAULT_AI",
    ):
        assert legacy_field not in html + app_js
    assert "state.ai_status" in app_js
    assert "'configureAi'" in app_js
    assert "bindPolish('summaryPolishBtn', 'basic_info'" in app_js
    assert ".basic-integrated-panel" in styles
    assert ".basic-form-grid" in styles
    assert ".ai-settings" in styles
    assert "--accent: #2563eb" in styles
    assert ".ai-inline-status.error" in styles
    assert ".basic-ai-grid" not in styles
    assert ".action-rail" not in styles


def test_electron_ai_actions_show_immediate_progress_state():
    app_js = (ROOT / "electron" / "renderer" / "app.js").read_text(encoding="utf-8")
    html = (ROOT / "electron" / "renderer" / "index.html").read_text(encoding="utf-8")

    assert "async function runAiAction" in app_js
    assert "button.disabled = true" in app_js
    assert "setStatus(progressMessage, false, section)" in app_js
    assert "AI 正在测试连接..." in app_js
    assert "AI 正在润色${label}..." in app_js
    for page, button, status in (
        ("basic", "summaryPolishBtn", "basic"),
        ("results", "achievementsPolishBtn", "results"),
        ("results", "polishBtn", "feeling"),
        ("projects", "projectPolishBtn", "projects"),
        ("todos", "todosPolishBtn", "todos"),
        ("preview", "reportPolishBtn", "preview"),
    ):
        region = html.split(f'id="page-{page}"', 1)[1].split('id="page-', 1)[0]
        assert f'id="{button}"' in region
        assert f'id="{status}AiStatus" role="status"' in region


@pytest.mark.skipif(not shutil.which("node"), reason="Node.js is required for the renderer")
def test_ai_actions_sync_new_edits_and_unlock_after_failure():
    # Exercise the renderer with an in-memory bridge and no live AI service.
    script = r"""
const assert = require('node:assert/strict');
const vm = require('node:vm');
const fs = require('node:fs');
const nodes = new Map();
const statuses = ['basic', 'results', 'feeling', 'projects', 'todos', 'preview'];
function get(id) {
  if (!nodes.has(id)) nodes.set(id, {
    id, dataset: {}, value: '', classList: { toggle() {} }, focus() {}, querySelectorAll: () => [],
    showModal() { this.open = true; }, close() { this.open = false; },
    cloneNode() { return { ...this }; }, replaceWith(next) { nodes.set(id, next); },
    addEventListener(name, handler) { this[name] = handler; },
  });
  return nodes.get(id);
}
const document = {
  getElementById: get, querySelector: selector => selector === 'dialog[open]' ? null : get(selector),
  addEventListener(name, handler) { this[name] = handler; },
  querySelectorAll: sel => sel === '.ai-inline-status' ? statuses.map(key => get(key + 'AiStatus')) : [],
};
let configured = false;
let report = { topic: '', one_line_summary: 'original', projects: [], achievements: [], todos: [] };
let completeSync;
let beforeClose;
let createFailed = false;
let rejectDraft = false;
let finishSave;
let finishExport;
const files = [];
const calls = [];
const polished = [];
async function command(type, payload) {
  calls.push(type);
  if (type === 'createReport') {
    assert.equal(payload.persist, true);
    assert.equal(payload.source_path, 'prior');
    if (!createFailed) {
      createFailed = true;
      return {ok:false, error:{message:'disk full'}};
    }
  }
  if (type === 'saveCurrent') return new Promise(resolve => { finishSave = resolve; });
  if (type === 'configureAi') {
    assert.equal(Object.keys(payload).length, 0);
    configured = true;
  }
  if (type === 'replaceReport') {
    if (rejectDraft) return {ok:false, error:{message:'draft failed'}};
    const snapshot = structuredClone(payload.report);
    if (snapshot.topic === 'first') await new Promise(resolve => { completeSync = resolve; });
    report = snapshot;
  }
  const extra = {};
  if (type === 'listHistory') extra.history = [{id: 'one', label: 'saved', time:'2026-12-13'}];
  if (type === 'viewHistory') extra.history_markdown = '<script>version</script>';
  if (type === 'restoreHistory') report.one_line_summary = 'restored';
  if (type === 'pasteProjectImage') {
    assert.equal(payload.project_index, 1);
    assert.equal(payload.data_url, 'data:image/png;base64,QQ==');
    report.projects[1].result_images.push('figs/ref.png');
    extra.image_previews = {'figs/ref.png':payload.data_url};
  }
  if (type === 'suggestPolish') {
    assert.equal(report.topic, 'latest');
    polished.push([payload.section_key, payload.project_index]);
    if (polished.length === 2) return {ok:false, error:{message:'retry failed'}};
    if (payload.section_key === 'feeling') return { ok: false, error: { message: 'offline' } };
    extra.suggestions = [{ key: 'basic', label: 'Summary', before: 'original', after: 'polished' }];
  }
  if (type === 'applyPolish') {
    assert.deepEqual(Array.from(payload.keys), ['basic']);
    report.one_line_summary = 'polished';
  }
  const ai_status = { configured, message: configured ? 'ready' : 'unset' };
  return { ok: true, state: { report: structuredClone(report), ai_status, ...extra,
    has_draft: ['replaceReport', 'applyPolish'].includes(type),
    week_defaults: { stem:'2026-W50', report_id:'2650', cycle:'2026.12.07 - 2026.12.13' },
    available_reports: [
      { stem:'2026-W50', path:'this', cycle:'2026.12.07 - 2026.12.13', modified_time:3 },
      { stem:'2026-W49', path:'prior', cycle:'2026.11.30 - 2026.12.06', modified_time:1 },
    ],
  }};
}
const window = { weekflow: {
  command, onBeforeClose(fn) { beforeClose = fn; },
  async exportReport(format) {
    files.push(format);
    if (files.length === 3) return new Promise(resolve => { finishExport = resolve; });
    return {ok:true, path:'local'};
  }
}, setTimeout, clearTimeout };
class FileReader {
  readAsDataURL(file) { this.result = file.src; this.onload(); }
}
const context = { document, window, console, FileReader };
vm.runInNewContext(fs.readFileSync('electron/renderer/workflows.js', 'utf8'), context);
vm.runInNewContext(fs.readFileSync('electron/renderer/app.js', 'utf8'), context);
function selectPage(section) {
  get('sectionTabs').click({ target: { closest: () => ({ dataset: { section } }) } });
}
(async () => {
  await new Promise(setImmediate);
  assert.equal(get('newStemInput').value, '2026-W50-v2');
  assert.equal(get('newReportIdInput').value, '2650');
  assert.equal(get('inheritLastBtn').dataset.path, 'prior');
  get('inheritLastBtn').click({ currentTarget: get('inheritLastBtn') });
  assert.equal(get('inheritSource').value, 'prior');
  await get('newReportForm').submit({preventDefault() {}});
  assert.equal(get('newReportError').textContent, 'disk full');
  assert(!get('.app-shell').inert);
  await get('newReportForm').submit({preventDefault() {}});
  assert.deepEqual(calls.slice(-2), ['createReport', 'createReport']);
  assert.equal(get('newReportError').textContent, '');
  await get('testAiBtn').click();
  assert(!calls.includes('testAi'));
  await get('configureAiBtn').click();
  assert.equal(get('aiConfigStatus').textContent, 'ready');
  get('topicInput').input({ target: { value: 'first' } });
  const pending = context.flushReportChanges();
  get('topicInput').input({ target: { value: 'latest' } });
  completeSync();
  await pending;
  assert.equal(context.report().topic, 'latest');
  get('polishSuggestions').querySelectorAll = () => [{value:'basic'}];
  const polishing = get('summaryPolishBtn').click();
  assert(get('.app-shell').inert);
  await get('testAiBtn').click();
  await polishing;
  assert.deepEqual(calls.slice(-2), ['replaceReport', 'suggestPolish']);
  assert(get('polishDialog').open);
  assert.equal(get('summaryInput').value, 'original');
  const previousSuggestions = get('polishSuggestions').innerHTML;
  await get('retryPolishBtn').click();
  assert.equal(get('polishDialogStatus').textContent, 'retry failed');
  assert.equal(get('polishSuggestions').innerHTML, previousSuggestions);
  assert(!get('polishDialog').inert);
  await get('retryPolishBtn').click();
  assert.equal(get('summaryInput').value, 'original');
  await get('applyPolishBtn').click();
  assert(!get('polishDialog').open);
  assert.equal(get('draftStatus').className, 'saved');
  assert.equal(get('summaryInput').value, 'polished');
  selectPage('results');
  await get('achievementsPolishBtn').click();
  await get('keepOriginalBtn').click();
  assert.equal(calls.at(-1), 'discardPolish');
  assert(get('resultsAiStatus').textContent);
  get('feelingInput').value = 'original';
  get('feelingInput').input({ target: get('feelingInput') });
  await get('polishBtn').click();
  assert.equal(get('feelingAiStatus').textContent, 'offline');
  assert.equal(get('feelingInput').value, 'original');
  assert(!get('.app-shell').inert);
  assert(!get('polishBtn').disabled);
  selectPage('projects');
  get('addProjectBtn').click();
  get('addRecordBtn').click();
  let redraws = 0;
  for (const id of ['recordsBody', 'achievementsList', 'todoList']) {
    Object.defineProperty(get(id), 'innerHTML', { set() { redraws++; } });
  }
  const row = { dataset: { recordIndex: '0' } };
  get('recordsBody').click({ target: { closest: () => row } });
  const input = { closest: () => row, dataset: { recordField: 'result' }, value: 'edited' };
  get('recordsBody').input({ target: { closest: () => input } });
  await context.flushReportChanges();
  assert.equal(redraws, 0);
  assert.equal(report.projects[1].records[0].result, 'edited');
  await get('projectPolishBtn').click();
  await get('keepOriginalBtn').click();
  assert(get('projectsAiStatus').textContent);
  get('projectModeTabs').click({ target: { closest: () => ({ dataset: { projectMode: 'result' } }) } });
  const clipboardData = { files:[{type:'image/png',src:'data:image/png;base64,QQ=='}] };
  await document.paste({clipboardData, preventDefault() {}});
  assert.equal(calls.at(-1), 'pasteProjectImage');
  assert.equal(context.imagePreview('figs/ref.png'), 'data:image/png;base64,QQ==');
  assert.equal(context.imagePreview('unknown'), '');
  selectPage('todos');
  await get('todosPolishBtn').click();
  await get('keepOriginalBtn').click();
  assert(get('todosAiStatus').textContent);
  selectPage('preview');
  await get('reportPolishBtn').click();
  await get('keepOriginalBtn').click();
  assert(get('previewAiStatus').textContent);
  await get('exportDocxBtn').click();
  await get('exportPdfBtn').click();
  assert.deepEqual(files, ['docx', 'pdf']);
  get('historySelect').value = 'one';
  await get('historyBtn').click();
  assert(get('historyDialog').open);
  assert(get('historyVersion').innerHTML.includes('&lt;script&gt;version&lt;/script&gt;'));
  await get('restoreHistoryBtn').click();
  assert(!get('historyDialog').open);
  assert.equal(get('summaryInput').value, 'restored');
  assert.deepEqual(polished, [
    ['basic_info', null], ['basic_info', null], ['basic_info', null], ['overview', null], ['feeling', null],
    ['projects', 1], ['todos', null], ['preview', null],
  ]);
  rejectDraft = true;
  get('topicInput').input({target:{value:'close-time edit'}});
  await assert.rejects(beforeClose(), /draft failed/);
  assert.equal(get('draftStatus').className, 'failed');
  assert(!get('.app-shell').inert);
  rejectDraft = false;
  const saving = get('saveBtn').click();
  await new Promise(setImmediate);
  const failedClose = beforeClose();
  assert(get('.app-shell').inert);
  assert.equal(report.topic, 'close-time edit');
  finishSave({ok:false,error:{message:'save failed'}});
  await assert.rejects(failedClose, /save failed/);
  await saving;
  assert(!get('.app-shell').inert);
  const exporting = get('exportDocxBtn').click();
  let exited = false;
  const closing = beforeClose().then(() => {exited = true;});
  await new Promise(setImmediate);
  assert(!exited);
  finishExport({ok:true,path:'exported'});
  await Promise.all([exporting, closing]);
  assert(exited);
})().catch(error => { console.error(error); process.exitCode = 1; });
"""
    subprocess.run(["node", "-e", script], cwd=ROOT, check=True, timeout=15)


def test_electron_renderer_starts_from_data_file_library():
    html = (ROOT / "electron" / "renderer" / "index.html").read_text(encoding="utf-8")
    app_js = (ROOT / "electron" / "renderer" / "app.js").read_text(encoding="utf-8")

    assert 'id="startScreen"' in html
    assert 'id="reportLibrary"' in html
    assert 'id="startOpenReportBtn"' in html
    assert 'id="newStemInput"' in html
    assert 'id="newReportForm"' in html
    assert "新建并进入" not in html
    assert "新建文件" in html
    assert 'id="exportBackupBtn"' in html
    assert "listReports" in app_js
    assert "exportDataBackup" in app_js
    assert "loadLibrary" in app_js
    assert "openReportFromDialog" in app_js
    assert "$('startOpenReportBtn').addEventListener('click', openReportFromDialog)" in app_js
    assert "data 文件夹里还没有周报数据。可以打开已有 JSON 文件，或新建一个文件。" in app_js
    assert "await bridge('createReport', { report_id: '1', topic: '' })" not in app_js
