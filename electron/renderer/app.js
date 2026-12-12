let state = null;
let currentSection = 'basic';
let projectMode = 'overview';
let selectedProjectIndex = 0;
let selectedImageIndex = -1;
let selectedRecordIndex = -1;
let renderTimer = null;
let pendingEdit = null;
let aiBusy = false;
let libraryReports = [];
let editorOpen = false;

const $ = (id) => document.getElementById(id);
const api = createWeekflowApi();

function emptyReport() {
  return {
    schema_version: 2,
    report_id: '',
    cycle: '',
    topic: '',
    one_line_summary: '',
    preview_theme: 'report',
    overview: { mainline: '', mainlines: [], judgment: '', focus: '' },
    projects: [emptyProject()],
    achievements: [],
    todos: [],
    feeling: '',
  };
}

function emptyProject() {
  return { name: '', summary: '', issue: '', next_step: '', result_images: [], records: [] };
}

function emptyRecord() {
  return { date: '', time: '', name: '', change: '', result: '' };
}

function clone(value) {
  return JSON.parse(JSON.stringify(value));
}

function createWeekflowApi() {
  if (window.weekflow) return window.weekflow;

  let localReport = emptyReport();
  let localDirty = true;
  let localStem = 'weekly-report';

  return {
    async command(type, payload = {}) {
      if (type === 'createReport') {
        localReport = emptyReport();
        localReport.report_id = payload.report_id || '1';
        localReport.topic = payload.topic || '';
        localReport.cycle = payload.cycle || '';
        localStem = payload.stem || localReport.report_id || 'weekly-report';
        localDirty = !payload.persist;
      } else if (type === 'replaceReport') {
        localReport = clone(payload.report || emptyReport());
        localDirty = true;
      } else if (type === 'saveCurrent' || type === 'saveAsNamed') {
        if (payload.stem) localStem = payload.stem;
        localDirty = false;
      } else if (['configureAi', 'testAi', 'suggestPolish', 'applyPolish'].includes(type)) {
        return { ok: false, error: { message: '请在 WeekFlow 桌面应用中使用 AI。' } };
      } else if (type !== 'listReports') {
        return { ok: false, error: { message: '请在 WeekFlow 桌面应用中操作。' } };
      }
      return { ok: true, state: makeLocalState(localReport, localDirty, localStem) };
    },
    async openReportDialog() {
      return null;
    },
    async pickImageDialog() {
      return null;
    },
    async exportBackupDialog() {
      return null;
    },
    async openPreviewWindow(html) {
      const win = window.open('', '_blank', 'width=980,height=720');
      if (win) {
        win.document.open();
        win.document.write(html || renderLocalHtml(renderLocalMarkdown(localReport)));
        win.document.close();
      }
      return true;
    },
  };
}

function makeLocalState(localReport, isDirty, currentStem) {
  const markdown = renderLocalMarkdown(localReport);
  return {
    report: clone(localReport),
    title: localReport.report_id ? `Week ${localReport.report_id}` : '未命名周报',
    markdown,
    preview_html: renderLocalHtml(markdown),
    is_dirty: isDirty,
    default_directory: '',
    current_json_path: null,
    current_markdown_path: null,
    current_stem: currentStem || localReport.report_id || 'weekly-report',
    available_reports: [],
    ai_status: { configured: false, message: '请在 WeekFlow 桌面应用中使用 AI。' },
  };
}

function renderLocalMarkdown(localReport) {
  const lines = [
    `# Week ${localReport.report_id || ''}`.trim(),
    '',
    localReport.topic ? `主题：${localReport.topic}` : '',
    localReport.one_line_summary ? `> ${localReport.one_line_summary}` : '',
    '',
    '## 本周成果',
    ...(localReport.achievements || []).map((item) => `- ${item}`),
    '',
    '## 项目进展',
    ...(localReport.projects || []).map((project) => `- ${project.name || '未命名项目'}：${project.summary || '暂无进展'}；下一步：${project.next_step || '待补充'}`),
    '',
    '## 待跟进',
    ...(localReport.todos || []).map((item) => `- ${item.done ? '[x]' : '[ ]'} ${item.text}`),
    '',
    '## 本周感受',
    localReport.feeling || '',
  ];
  return lines.filter((line, index, arr) => line || arr[index - 1]).join('\n');
}

function renderLocalHtml(markdown) {
  const body = escapeHtml(markdown)
    .replace(/^# (.*)$/gm, '<h1>$1</h1>')
    .replace(/^## (.*)$/gm, '<h2>$1</h2>')
    .replace(/^- (.*)$/gm, '<li>$1</li>')
    .replace(/\n/g, '<br />');
  return `<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><style>body{font-family:Microsoft YaHei UI, sans-serif;line-height:1.7;color:#18324c;padding:32px;}h1,h2{color:#12375a;}li{margin:6px 0;}</style></head><body>${body}</body></html>`;
}

function report() {
  return state?.report || emptyReport();
}

function currentProject() {
  const projects = report().projects || [];
  return projects[selectedProjectIndex] || null;
}

function normalizeSelection() {
  const currentReport = report();
  if (!Array.isArray(currentReport.projects)) currentReport.projects = [];
  if (!currentReport.projects.length) currentReport.projects.push(emptyProject());
  selectedProjectIndex = clamp(selectedProjectIndex, 0, currentReport.projects.length - 1);

  const project = currentProject();
  const imageCount = project?.result_images?.length || 0;
  const recordCount = project?.records?.length || 0;
  selectedImageIndex = imageCount ? clamp(selectedImageIndex, -1, imageCount - 1) : -1;
  selectedRecordIndex = recordCount ? clamp(selectedRecordIndex, -1, recordCount - 1) : -1;
}

function clamp(value, min, max) {
  return Math.max(min, Math.min(max, value));
}

function setStatus(message, isError = false, section = currentSection) {
  const activeId = `${section}AiStatus`;
  document.querySelectorAll('.ai-inline-status').forEach((node) => {
    node.textContent = node.id === activeId ? message : '';
    node.classList.toggle('error', isError);
  });
}

async function bridge(type, payload = {}, options = {}) {
  if (type !== 'replaceReport') await flushReportChanges();
  const result = await api.command(type, payload);
  if (!result.ok) {
    const message = result.error?.message || '操作失败';
    if (!aiBusy) setStatus(message, true);
    throw new Error(message);
  }
  // A new edit creates a new report object while the previous sync is still running.
  if (type === 'replaceReport' && payload.report !== report()) return state;
  state = result.state;
  libraryReports = [...(state.available_reports || [])].sort((a, b) => b.modified_time - a.modified_time);
  if (!aiBusy && type !== 'replaceReport') setStatus('');
  normalizeSelection();
  if (type === 'createReport' || type === 'openReport' || options.openEditor) {
    editorOpen = true;
    currentSection = 'basic';
    projectMode = 'overview';
    selectedProjectIndex = 0;
    selectedImageIndex = selectedRecordIndex = -1;
    setValue('achievementInput', '');
    setValue('todoInput', '');
    if (type === 'openReport' && state.has_draft) {
      setStatus('已打开自动保存的草稿。可在「历史版本」里对比并恢复上次保存的内容。');
    }
  }
  if (editorOpen && type === 'replaceReport') {
    // Rebuilding the lists would discard the focused input and its caret.
    renderChrome(report());
    if (currentSection === 'projects') renderProjectList(report().projects);
    if (currentSection === 'preview') renderPreview(report());
  } else if (editorOpen) {
    render();
  } else {
    renderStartScreen();
  }
  return state;
}

async function loadLibrary() {
  await flushReportChanges();
  const wasOpen = editorOpen;
  setValue('reportSearch', '');
  setBackupStatus('');
  editorOpen = false;
  try {
    await bridge('listReports');
  } catch (error) {
    editorOpen = wasOpen;
    throw error;
  }
  setWeekDefaults();
}

function renderStartScreen() {
  const shell = document.querySelector('.app-shell');
  shell?.classList.toggle('library-mode', !editorOpen);
  $('reportTitle').textContent = 'WeekFlow';
  document.title = 'WeekFlow';
  const hint = $('dataDirectoryHint');
  if (hint && state?.default_directory) {
    hint.textContent = `${state.default_directory}\\data`;
    hint.title = hint.textContent;
  }
  renderReportLibrary();
}

function setBackupStatus(message) {
  const node = $('backupStatus');
  if (node) node.textContent = message || '';
}

function renderReportLibrary() {
  const container = $('reportLibrary');
  if (!container) return;
  if (!libraryReports.length) {
    container.innerHTML = '<div class="empty-library">data 文件夹里还没有周报数据。可以打开已有 JSON 文件，或新建一个文件。</div>';
    return;
  }
  const query = $('reportSearch').value.trim().toLowerCase();
  const matches = libraryReports.filter(item =>
    [item.topic, item.name, item.cycle, item.report_id].some(text => String(text || '').toLowerCase().includes(query))
  );
  container.innerHTML = matches.map((item) => {
    const title = item.topic?.trim() || item.stem || item.name;
    const details = [item.cycle, item.report_id, item.name].filter(Boolean).join(' · ');
    return `
      <div class="report-file-row">
        <div>
          <p class="report-file-title">${escapeHtml(title)}</p>
          <div class="report-file-meta">${escapeHtml(details)}${item.has_draft ? '<span class="draft-badge">有草稿</span>' : ''}</div>
        </div>
        <div class="library-actions">
          <button type="button" data-inherit-path="${escapeAttr(item.path)}">继承</button>
          <button type="button" data-open-report-path="${escapeAttr(item.path)}">打开</button>
        </div>
      </div>
    `;
  }).join('') || '<div class="empty-library">没有找到匹配的周报。</div>';
}

function updateReport(mutator, shouldRender = true) {
  setStatus('');
  const nextReport = clone(report());
  mutator(nextReport);
  state = {
    ...(state || {}),
    report: nextReport,
    is_dirty: true,
  };
  normalizeSelection();
  if (shouldRender) render();
  queueReplaceReport();
}

function updateCurrentProject(mutator, shouldRender = true) {
  updateReport((nextReport) => {
    if (!Array.isArray(nextReport.projects)) nextReport.projects = [];
    if (!nextReport.projects.length) nextReport.projects.push(emptyProject());
    mutator(nextReport.projects[selectedProjectIndex]);
  }, shouldRender);
}

function queueReplaceReport() {
  pendingEdit = { report: report(), request: null };
  setDraftStatus('正在自动保存草稿…');
  window.clearTimeout(renderTimer);
  renderTimer = window.setTimeout(() => {
    flushReportChanges().catch((error) => setStatus(error.message, true));
  }, 420);
}

async function flushReportChanges() {
  const edit = pendingEdit;
  if (!edit) return;
  window.clearTimeout(renderTimer);
  edit.failed = false;
  edit.request ??= bridge('replaceReport', { report: edit.report });
  try {
    await edit.request;
    if (pendingEdit === edit) {
      pendingEdit = null;
      updateDraftStatus();
    }
  } catch (error) {
    edit.request = null;
    edit.failed = true;
    if (pendingEdit === edit) updateDraftStatus();
    throw error;
  }
}

function render() {
  if (!state) return;
  document.querySelector('.app-shell')?.classList.toggle('library-mode', false);
  const currentReport = report();
  renderChrome(currentReport);
  renderPageVisibility();
  renderBasic(currentReport);
  renderResults(currentReport);
  renderProjects(currentReport);
  renderTodos(currentReport);
  renderPreview(currentReport);
}

function updateDraftStatus() {
  if (pendingEdit?.failed) setDraftStatus('草稿未保存，请重试', 'failed');
  else if (pendingEdit) setDraftStatus('正在自动保存草稿…');
  else if (state.has_draft) setDraftStatus('草稿已自动保存 · 待正式保存', 'saved');
  else setDraftStatus(state.is_dirty ? '尚未保存' : '已正式保存');
}

function renderChrome(currentReport) {
  $('reportTitle').textContent = currentReport.topic?.trim() || 'WeekFlow';
  $('reportTitle').title = $('reportTitle').textContent;
  updateDraftStatus();
  document.title = currentReport.topic?.trim() || 'WeekFlow';
  document.querySelectorAll('#sectionTabs button').forEach((button) => {
    button.classList.toggle('active', button.dataset.section === currentSection);
  });
}

function renderPageVisibility() {
  document.querySelectorAll('.page').forEach((page) => {
    page.classList.toggle('active', page.id === `page-${currentSection}`);
  });
}

function renderBasic(currentReport) {
  setValue('reportIdInput', currentReport.report_id);
  setValue('topicInput', currentReport.topic);
  setValue('summaryInput', currentReport.one_line_summary);

  const status = $('aiConfigStatus');
  status.textContent = state.ai_status?.message || '尚未设置';
  status.classList.toggle('configured', Boolean(state.ai_status?.configured));
}

function renderResults(currentReport) {
  renderAchievements(currentReport.achievements || []);
  setValue('feelingInput', currentReport.feeling);
}

function renderAchievements(items) {
  const container = $('achievementsList');
  if (!items.length) {
    container.innerHTML = '<div class="empty-state">还没有成果，先在上方添加一条。</div>';
    return;
  }
  container.innerHTML = items.map((item, index) => `
    <div class="list-row" data-index="${index}">
      <input data-achievement-index="${index}" value="${escapeAttr(item)}" />
      <button data-remove-achievement="${index}">删除</button>
    </div>
  `).join('');
  container.querySelectorAll('input[data-achievement-index]').forEach((input) => {
    input.addEventListener('input', (event) => {
      const index = Number(event.target.dataset.achievementIndex);
      updateReport((nextReport) => {
        nextReport.achievements[index] = event.target.value;
      }, false);
    });
  });
  container.querySelectorAll('button[data-remove-achievement]').forEach((button) => {
    button.addEventListener('click', () => {
      const index = Number(button.dataset.removeAchievement);
      updateReport((nextReport) => nextReport.achievements.splice(index, 1));
    });
  });
}

function renderProjects(currentReport) {
  renderProjectList(currentReport.projects || []);
  renderProjectModeTabs();
  renderProjectPanes();
}

function renderProjectList(projects) {
  const container = $('projectList');
  container.innerHTML = projects.map((project, index) => {
    const title = project.name?.trim() || `未命名项目 ${index + 1}`;
    const summary = project.summary?.trim() || '暂无本周推进';
    const next = project.next_step?.trim() || '下一步待补充';
    const meta = `${project.records?.length || 0} 条流水 · ${project.result_images?.length || 0} 张图片`;
    return `
      <div class="project-row ${index === selectedProjectIndex ? 'active' : ''}" data-project-index="${index}">
        <div class="project-index">${index + 1}</div>
        <div>
          <div class="project-name">${escapeHtml(title)}</div>
          <div class="project-summary-line">${escapeHtml(summary)}</div>
          <div class="project-next-line">${escapeHtml(next)}</div>
          <div class="project-meta">${escapeHtml(meta)}</div>
        </div>
      </div>
    `;
  }).join('');
  container.querySelectorAll('[data-project-index]').forEach((row) => {
    row.addEventListener('click', () => {
      selectedProjectIndex = Number(row.dataset.projectIndex);
      selectedImageIndex = -1;
      selectedRecordIndex = -1;
      setStatus('');
      render();
    });
  });
}

function renderProjectModeTabs() {
  document.querySelectorAll('#projectModeTabs button').forEach((button) => {
    button.classList.toggle('active', button.dataset.projectMode === projectMode);
  });
  document.querySelectorAll('.project-pane').forEach((pane) => {
    const mode = pane.id.replace('project', '').toLowerCase();
    pane.classList.toggle('active', mode === projectMode);
  });
}

function renderProjectPanes() {
  const project = currentProject() || emptyProject();
  renderProjectOverview(project);
  setValue('projectNameInput', project.name);
  setValue('projectSummaryInput', project.summary);
  setValue('projectNextInput', project.next_step);
  setValue('projectResultInput', project.issue);
  renderProjectImages(project);
  renderRecords(project);
}

function renderProjectOverview(project) {
  $('projectOverview').innerHTML = `
    <div class="project-overview">
      <div class="overview-title">
        <h2>${escapeHtml(project.name || '未命名项目')}</h2>
        <div class="overview-badges">
          <span>${project.records?.length || 0} 条流水</span>
          <span>${project.result_images?.length || 0} 张图片</span>
        </div>
      </div>
      <div class="overview-grid">
        <section class="overview-item">
          <h3>本周推进</h3>
          <p>${escapeHtml(project.summary || '还没有填写。切到“填写进展”补充本周实际推进。')}</p>
        </section>
        <section class="overview-item">
          <h3>下一步</h3>
          <p>${escapeHtml(project.next_step || '还没有填写。建议写清谁来做、什么时候验证。')}</p>
        </section>
        <section class="overview-item">
          <h3>结果沉淀</h3>
          <p>${escapeHtml(project.issue || '还没有结果说明。交付链接、截图说明、最终结论都放这里。')}</p>
        </section>
      </div>
    </div>
  `;
}

function renderProjectImages(project) {
  const images = project.result_images || [];
  const container = $('projectImages');
  $('removeProjectImageBtn').disabled = selectedImageIndex < 0;
  if (!images.length) {
    container.innerHTML = '<div class="empty-state">可粘贴截图或添加本机图片。</div>';
    return;
  }
  container.innerHTML = images.map((image, index) => {
    const preview = imagePreview(image);
    const name = escapeHtml(image.split('/').pop());
    return `<button type="button" class="image-row ${index === selectedImageIndex ? 'active' : ''}"
      data-image-index="${index}" title="${escapeAttr(image)}">
      ${preview ? `<img src="${preview}" loading="lazy" alt="" />` : '无法预览 · '}${name}
    </button>`;
  }).join('');
}

function renderRecords(project) {
  const records = project.records || [];
  const body = $('recordsBody');
  if (!records.length) {
    body.innerHTML = '<tr><td colspan="5" class="empty-cell">暂无流水，点击“新增记录”后填写。</td></tr>';
    return;
  }
  body.innerHTML = records.map((record, index) => `
    <tr data-record-index="${index}" class="${index === selectedRecordIndex ? 'active' : ''}">
      <td><input data-record-field="date" value="${escapeAttr(record.date || '')}" placeholder="7/1" /></td>
      <td><input data-record-field="time" value="${escapeAttr(record.time || '')}" placeholder="10:30" /></td>
      <td><input data-record-field="name" value="${escapeAttr(record.name || '')}" placeholder="会议 / 验收" /></td>
      <td><input data-record-field="change" value="${escapeAttr(record.change || '')}" placeholder="发生了什么" /></td>
      <td><input data-record-field="result" value="${escapeAttr(record.result || '')}" placeholder="结论或结果" /></td>
    </tr>
  `).join('');
}

function renderTodos(currentReport) {
  const todos = currentReport.todos || [];
  const container = $('todoList');
  if (!todos.length) {
    container.innerHTML = '<div class="empty-state">没有待跟进事项。</div>';
    return;
  }
  container.innerHTML = todos.map((item, index) => `
    <div class="list-row todo-row" data-index="${index}">
      <input type="checkbox" data-todo-done="${index}" ${item.done ? 'checked' : ''} />
      <input data-todo-text="${index}" value="${escapeAttr(item.text)}" />
      <button data-remove-todo="${index}">删除</button>
    </div>
  `).join('');
  container.querySelectorAll('[data-todo-done]').forEach((checkbox) => {
    checkbox.addEventListener('change', (event) => {
      const index = Number(event.target.dataset.todoDone);
      updateReport((nextReport) => {
        nextReport.todos[index].done = event.target.checked;
      }, false);
    });
  });
  container.querySelectorAll('[data-todo-text]').forEach((input) => {
    input.addEventListener('input', (event) => {
      const index = Number(event.target.dataset.todoText);
      updateReport((nextReport) => {
        nextReport.todos[index].text = event.target.value;
      }, false);
    });
  });
  container.querySelectorAll('[data-remove-todo]').forEach((button) => {
    button.addEventListener('click', () => {
      const index = Number(button.dataset.removeTodo);
      updateReport((nextReport) => nextReport.todos.splice(index, 1));
    });
  });
}

function renderPreview(currentReport) {
  if (currentSection !== 'preview') return;
  setValue('previewThemeInput', currentReport.preview_theme || 'report');
  $('markdownOutput').value = state.markdown || '';
  // Chromium can leave an opaque, sandboxed frame blank after hiding its tab.
  const frame = $('previewFrame');
  const next = frame.cloneNode(false);
  next.srcdoc = state.preview_html || renderLocalHtml(state.markdown || '');
  frame.replaceWith(next);
}

function setValue(id, value) {
  const node = $(id);
  if (!node) return;
  const nextValue = value ?? '';
  if (node.value !== nextValue) node.value = nextValue;
}

function bindInputs() {
  $('reportIdInput').addEventListener('input', (event) => updateReport((nextReport) => {
    nextReport.report_id = event.target.value;
  }, false));
  $('topicInput').addEventListener('input', (event) => updateReport((nextReport) => {
    nextReport.topic = event.target.value;
  }, false));
  $('summaryInput').addEventListener('input', (event) => updateReport((nextReport) => {
    nextReport.one_line_summary = event.target.value;
  }, false));
  $('feelingInput').addEventListener('input', (event) => updateReport((nextReport) => {
    nextReport.feeling = event.target.value;
  }, false));
  $('previewThemeInput').addEventListener('change', (event) => updateReport((nextReport) => {
    nextReport.preview_theme = event.target.value;
  }, false));

  $('projectNameInput').addEventListener('input', (event) => updateCurrentProject((project) => {
    project.name = event.target.value;
  }, false));
  $('projectSummaryInput').addEventListener('input', (event) => updateCurrentProject((project) => {
    project.summary = event.target.value;
  }, false));
  $('projectNextInput').addEventListener('input', (event) => updateCurrentProject((project) => {
    project.next_step = event.target.value;
  }, false));
  $('projectResultInput').addEventListener('input', (event) => updateCurrentProject((project) => {
    project.issue = event.target.value;
  }, false));
}

async function openReportFromDialog() {
  const path = await api.openReportDialog();
  if (path) await fileAction(() => bridge('openReport', { path }));
}

async function runAiAction(button, progressMessage, command, payload, successMessage) {
  if (closing || aiBusy || button.disabled) return;
  const section = payload?.section_key === 'feeling' ? 'feeling' : currentSection;
  if (command !== 'configureAi' && !state?.ai_status?.configured) {
    setStatus('请先在「基本信息」中点击「设置 AI」。', true, section);
    return;
  }
  const shell = document.querySelector('.app-shell');
  const originalText = button.textContent;
  aiBusy = true;
  shell.inert = true;
  button.disabled = true;
  button.textContent = progressMessage.replace(/^AI 正在/, '');
  setStatus(progressMessage, false, section);
  try {
    // The native settings dialog waits for user input and never edits the report.
    const request = bridge(command, payload);
    const result = await (command === 'configureAi' ? request : trackAction(request));
    if (command === 'suggestPolish') {
      setStatus('');
      showSuggestions(result.suggestions, payload, section);
    } else {
      setStatus(successMessage || result.ai_test_message || '', false, section);
    }
  } catch (error) {
    setStatus(error?.message || 'AI 操作失败，请检查设置。', true, section);
  } finally {
    aiBusy = false;
    shell.inert = closing;
    button.disabled = false;
    button.textContent = originalText;
    button.focus({ preventScroll: true });
  }
}

function bindPolish(buttonId, sectionKey, label) {
  const button = $(buttonId);
  button.addEventListener('click', () => runAiAction(
    button,
    `AI 正在润色${label}...`,
    'suggestPolish',
    { section_key: sectionKey, project_index: sectionKey === 'projects' ? selectedProjectIndex : null },
  ));
}

function bindActions() {
  $('refreshLibraryBtn').addEventListener('click', () => fileAction(loadLibrary));
  $('startOpenReportBtn').addEventListener('click', openReportFromDialog);
  $('exportBackupBtn').addEventListener('click', async () => {
    const path = await api.exportBackupDialog();
    if (!path) return;
    await fileAction(async () => {
      const nextState = await bridge('exportDataBackup', { path });
      setBackupStatus(`已导出：${nextState.backup_path || path}`);
    });
  });
  $('reportLibrary').addEventListener('click', async (event) => {
    const source = event.target.closest('button[data-inherit-path]');
    if (source) return selectSource(source.dataset.inheritPath);
    const button = event.target.closest('button[data-open-report-path]');
    if (!button) return;
    await fileAction(() => bridge('openReport', { path: button.dataset.openReportPath }));
  });
  $('newReportForm').addEventListener('submit', createWeek);

  $('sectionTabs').addEventListener('click', (event) => {
    const button = event.target.closest('button[data-section]');
    if (!button) return;
    currentSection = button.dataset.section;
    render();
  });

  $('projectModeTabs').addEventListener('click', (event) => {
    const button = event.target.closest('button[data-project-mode]');
    if (!button) return;
    projectMode = button.dataset.projectMode;
    render();
  });

  $('newReportBtn').addEventListener('click', () => fileAction(loadLibrary));
  $('openReportBtn').addEventListener('click', openReportFromDialog);
  $('saveBtn').addEventListener('click', () => fileAction(() => bridge('saveCurrent')));
  const saveAsButton = $('saveAsBtn');
  if (saveAsButton) {
    saveAsButton.addEventListener('click', () => {
      const stem = window.prompt('请输入新文件名，不含扩展名', state?.current_stem || report().report_id || 'weekly-report');
      if (stem) bridge('saveAsNamed', { stem });
    });
  }
  bindPolish('summaryPolishBtn', 'basic_info', '总结');
  bindPolish('achievementsPolishBtn', 'overview', '本周成果');
  bindPolish('polishBtn', 'feeling', '本周感受');
  bindPolish('projectPolishBtn', 'projects', '当前项目');
  bindPolish('todosPolishBtn', 'todos', '待跟进事项');
  bindPolish('reportPolishBtn', 'preview', '整篇周报');
  $('configureAiBtn').addEventListener('click', () => runAiAction(
    $('configureAiBtn'),
    '请在设置窗口中操作…',
    'configureAi',
  ));
  $('testAiBtn').addEventListener('click', () => runAiAction(
    $('testAiBtn'),
    'AI 正在测试连接...',
    'testAi',
    {},
    '',
  ));
  $('openPreviewBtn').addEventListener('click', async () => {
    await flushReportChanges();
    if (api.openPreviewWindow) {
      await api.openPreviewWindow(state?.preview_html || '');
    } else {
      window.open('', '_blank');
    }
  });

  $('addAchievementBtn').addEventListener('click', () => {
    const value = $('achievementInput').value.trim();
    if (!value) return;
    updateReport((nextReport) => nextReport.achievements.push(value));
    $('achievementInput').value = '';
  });
  $('addTodoBtn').addEventListener('click', () => {
    const value = $('todoInput').value.trim();
    if (!value) return;
    updateReport((nextReport) => nextReport.todos.push({ done: false, text: value }));
    $('todoInput').value = '';
  });
  $('addProjectBtn').addEventListener('click', () => updateReport((nextReport) => {
    nextReport.projects.push(emptyProject());
    selectedProjectIndex = nextReport.projects.length - 1;
    projectMode = 'progress';
  }));
  $('deleteProjectBtn').addEventListener('click', () => updateReport((nextReport) => {
    if (selectedProjectIndex >= 0) nextReport.projects.splice(selectedProjectIndex, 1);
    if (!nextReport.projects.length) nextReport.projects.push(emptyProject());
    selectedProjectIndex = clamp(selectedProjectIndex, 0, nextReport.projects.length - 1);
  }));
  $('moveProjectUpBtn').addEventListener('click', () => moveProject(-1));
  $('moveProjectDownBtn').addEventListener('click', () => moveProject(1));
  $('addRecordBtn').addEventListener('click', () => updateCurrentProject((project) => {
    project.records = project.records || [];
    project.records.push(emptyRecord());
    selectedRecordIndex = project.records.length - 1;
  }));
  $('deleteRecordBtn').addEventListener('click', () => updateCurrentProject((project) => {
    if (selectedRecordIndex >= 0) project.records.splice(selectedRecordIndex, 1);
    selectedRecordIndex = -1;
  }));
  $('addProjectImageBtn').addEventListener('click', async () => {
    const path = await api.pickImageDialog();
    if (path) await fileAction(() => bridge('importProjectImage', { project_index: selectedProjectIndex, source_path: path }));
  });
  $('removeProjectImageBtn').addEventListener('click', async () => {
    const project = currentProject();
    if (!project || selectedImageIndex < 0) return;
    await fileAction(() => bridge('removeProjectImage', {
      project_index: selectedProjectIndex,
      relative_path: project.result_images[selectedImageIndex],
    }));
  });

  function selectRecord(event) {
    const row = event.target.closest('tr[data-record-index]');
    if (!row) return;
    selectedRecordIndex = Number(row.dataset.recordIndex);
    $('recordsBody').querySelectorAll('tr[data-record-index]').forEach((item) => {
      item.classList.toggle('active', item === row);
    });
  }
  $('recordsBody').addEventListener('click', selectRecord);
  $('recordsBody').addEventListener('focusin', selectRecord);
  $('recordsBody').addEventListener('input', (event) => {
    const input = event.target.closest('input[data-record-field]');
    if (!input) return;
    const row = input.closest('tr[data-record-index]');
    const index = Number(row.dataset.recordIndex);
    const field = input.dataset.recordField;
    updateCurrentProject((project) => {
      project.records[index][field] = input.value;
    }, false);
  });
}

function moveProject(delta) {
  updateReport((nextReport) => {
    const target = selectedProjectIndex + delta;
    if (selectedProjectIndex < 0 || target < 0 || target >= nextReport.projects.length) return;
    const temp = nextReport.projects[selectedProjectIndex];
    nextReport.projects[selectedProjectIndex] = nextReport.projects[target];
    nextReport.projects[target] = temp;
    selectedProjectIndex = target;
  });
}

function escapeHtml(value) {
  return String(value || '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#039;');
}

function escapeAttr(value) {
  return escapeHtml(value).replace(/`/g, '&#096;');
}

async function boot() {
  bindInputs();
  bindActions();
  bindWorkflows();
  await loadLibrary();
}

boot().catch((error) => {
  console.error(error);
  setBackupStatus(error.message);
});
