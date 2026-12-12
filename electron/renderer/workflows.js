// Track work, never the time a person spends reading a review dialog.
const pendingActions = new Set();
let closing = false;

function trackAction(promise) {
  pendingActions.add(promise);
  return promise.finally(() => pendingActions.delete(promise));
}

async function beforeClose() {
  closing = true;
  const shell = document.querySelector('.app-shell');
  shell.inert = true;
  for (const dialog of document.querySelectorAll('dialog[open]')) dialog.inert = true;
  try {
    const results = await Promise.allSettled([...pendingActions]);
    while (pendingEdit) await flushReportChanges();
    const failure = results.find(result => result.status === 'rejected');
    if (failure) throw failure.reason;
  } catch (error) {
    closing = false;
    shell.inert = false;
    for (const dialog of document.querySelectorAll('dialog[open]')) dialog.inert = false;
    throw error;
  }
}

async function fileAction(task, onError) {
  const shell = document.querySelector('.app-shell');
  if (closing || shell.inert) return;
  shell.inert = true;
  try {
    await trackAction(task());
  } catch (error) {
    if (onError) onError(error.message);
    else if (editorOpen) setStatus(error.message, true);
    else setBackupStatus(error.message);
  } finally {
    shell.inert = closing;
  }
}

function setDraftStatus(text, className = '') {
  const node = $('draftStatus');
  node.textContent = text;
  node.className = className;
}

function weekStart(cycle) {
  const parts = String(cycle || '').match(/^(\d{4})[./-](\d{1,2})[./-](\d{1,2})/);
  return parts ? Date.UTC(+parts[1], +parts[2] - 1, +parts[3]) : NaN;
}

function setWeekDefaults() {
  const defaults = state.week_defaults || {};
  const stems = new Set(libraryReports.map(item => item.stem.toLowerCase()));
  let stem = defaults.stem || '';
  let version = 2;
  while (stem && stems.has(stem.toLowerCase())) stem = `${defaults.stem}-v${version++}`;
  setValue('newStemInput', stem);
  setValue('newReportIdInput', defaults.report_id);
  setValue('newCycleInput', defaults.cycle);
  const previous = weekStart(defaults.cycle) - 7 * 86400000;
  const lastWeek = libraryReports.find(item => weekStart(item.cycle) === previous);
  const inherit = $('inheritLastBtn');
  inherit.disabled = !libraryReports.length;
  inherit.textContent = lastWeek || !libraryReports.length ? '继承上周' : '继承最近一篇';
  inherit.dataset.path = (lastWeek || libraryReports[0])?.path || '';
  $('inheritSource').innerHTML = '<option value="">空白新建</option>' + libraryReports.map(item =>
    `<option value="${escapeAttr(item.path)}">${escapeHtml([item.topic, item.stem].filter(Boolean).join(' · '))}</option>`
  ).join('');
  selectSource('');
}

function selectSource(path) {
  const source = libraryReports.find(item => item.path === path);
  setValue('inheritSource', source?.path || '');
  setValue('newTopicInput', source?.topic || '');
  $('inheritOptions').hidden = !source;
  $('newReportError').textContent = '';
  $('createFromStartBtn').textContent = source ? '继承并新建周报' : '新建文件';
}

async function createWeek(event) {
  event.preventDefault();
  const stem = $('newStemInput').value.trim();
  const error = $('newReportError');
  error.textContent = '';
  if (!stem || libraryReports.some(item => item.stem.toLowerCase() === stem.toLowerCase())) {
    error.textContent = stem ? '已有同名周报，请修改文件名。' : '请填写文件名。';
    $('newStemInput').focus();
    return;
  }
  const payload = {
    persist: true, stem, report_id: $('newReportIdInput').value.trim() || stem,
    topic: $('newTopicInput').value.trim(), cycle: $('newCycleInput').value.trim(),
  };
  if ($('inheritSource').value) {
    payload.source_path = $('inheritSource').value;
    payload.options = {
      projects: $('inheritProjects').checked, todos: $('inheritTodos').checked,
      plans: $('inheritPlans').checked, images: $('inheritProjects').checked && $('inheritImages').checked,
      feeling: $('inheritFeeling').checked,
    };
  }
  await fileAction(() => bridge('createReport', payload), message => { error.textContent = message; });
}

let review = null;

function updateSuggestionCount() {
  const count = $('polishSuggestions').querySelectorAll('input:checked').length;
  $('suggestionCount').textContent = `已选 ${count} / ${review.items.length} 项`;
  $('applyPolishBtn').disabled = !count;
}

function showSuggestions(items, payload, section) {
  review = { items: items || [], payload, section };
  $('polishDialogStatus').classList.toggle('error', false);
  $('polishSuggestions').innerHTML = review.items.map(item => `
    <section class="suggestion">
      <label><input type="checkbox" value="${escapeAttr(item.key)}" checked />${escapeHtml(item.label)}</label>
      <pre>${escapeHtml(item.before)}</pre><pre>${escapeHtml(item.after)}</pre>
    </section>
  `).join('');
  $('polishSuggestions').scrollTop = 0;
  $('polishDialogStatus').textContent = review.items.length
    ? '取消勾选即可保留该部分原文。' : 'AI 没有建议修改的内容，原文已保留。';
  updateSuggestionCount();
  if (!$('polishDialog').open) $('polishDialog').showModal();
}

async function commitReview(retry) {
  const dialog = $('polishDialog');
  const status = $('polishDialogStatus');
  const keys = Array.from($('polishSuggestions').querySelectorAll('input:checked'), input => input.value);
  if (closing || dialog.inert || (!retry && !keys.length)) return;
  dialog.inert = true;
  status.classList.toggle('error', false);
  status.textContent = retry ? '正在重新润色…' : '正在采用修改…';
  try {
    if (retry) {
      const result = await trackAction(bridge('suggestPolish', review.payload));
      showSuggestions(result.suggestions, review.payload, review.section);
    } else {
      await trackAction(bridge('applyPolish', { keys }));
      dialog.close();
      setStatus(`已采用 ${keys.length} 项修改，请检查后保存。`, false, review.section);
      review = null;
    }
  } catch (error) {
    status.textContent = error.message;
    status.classList.toggle('error', true);
  } finally {
    dialog.inert = closing;
  }
}

async function discardReview() {
  const dialog = $('polishDialog');
  if (dialog.inert || !review) return;
  dialog.inert = true;
  try {
    const result = await api.command('discardPolish');
    if (!result.ok) throw new Error(result.error.message);
    setStatus('已保留原文。', false, review.section);
  } catch {
    setStatus('原文未修改。请重新打开周报后再试。', true, review.section);
  } finally {
    review = null;
    dialog.inert = false;
    dialog.close();
  }
}

// Highlight lines not present in the opposite version without interpreting Markdown as HTML.
function highlightChanges(text, other) {
  const remaining = new Map();
  for (const line of other.split('\n')) remaining.set(line, (remaining.get(line) || 0) + 1);
  return text.split('\n').map(line => {
    const count = remaining.get(line) || 0;
    if (count) remaining.set(line, count - 1);
    return count || !line ? escapeHtml(line) : `<mark>${escapeHtml(line)}</mark>`;
  }).join('\n');
}

async function viewVersion() {
  const id = $('historySelect').value;
  const status = $('historyStatus');
  $('restoreHistoryBtn').disabled = true;
  $('historyVersion').textContent = '';
  status.textContent = '正在读取版本…';
  try {
    const result = await api.command('viewHistory', { id });
    if (!$('historyDialog').open || $('historySelect').value !== id) return;
    if (!result.ok) throw new Error(result.error.message);
    const current = state.markdown || '';
    const version = result.state.history_markdown;
    $('historyCurrent').innerHTML = highlightChanges(current, version);
    $('historyVersion').innerHTML = highlightChanges(version, current);
    document.querySelector('.history-comparison').scrollTop = 0;
    status.textContent = current === version ? '两个版本的周报文字相同。' : '已标出不同的行。恢复前会备份当前内容。';
    $('restoreHistoryBtn').disabled = false;
  } catch (error) {
    if ($('historySelect').value === id) status.textContent = error.message;
  }
}

async function openHistory() {
  await flushReportChanges();
  const result = await api.command('listHistory');
  if (!result.ok) throw new Error(result.error.message);
  const versions = result.state.history;
  const select = $('historySelect');
  select.innerHTML = versions.map(entry =>
    `<option value="${escapeAttr(entry.id)}">${escapeHtml(entry.time)} · ${escapeHtml(entry.label)}</option>`
  ).join('');
  select.disabled = !versions.length;
  $('historyCurrent').textContent = state.markdown || '';
  $('historyVersion').textContent = '';
  $('restoreHistoryBtn').disabled = true;
  $('historyStatus').textContent = '暂无可恢复的历史版本。';
  $('historyDialog').showModal();
  if (versions.length) await viewVersion();
}

async function restoreVersion() {
  const dialog = $('historyDialog');
  if (closing || dialog.inert) return;
  dialog.inert = true;
  try {
    await trackAction(bridge('restoreHistory', { id: $('historySelect').value }));
    dialog.close();
    setStatus('已恢复为草稿。检查无误后点击「保存」。');
  } catch (error) {
    $('historyStatus').textContent = error.message;
  } finally {
    dialog.inert = closing;
  }
}

function imagePreview(path) {
  const url = state.image_previews?.[path];
  return /^data:image\/(?:png|jpe?g|webp|bmp|gif);base64,[A-Za-z0-9+/=]+$/i.test(url) ? url : '';
}

function showImage(event) {
  const button = event.target.closest('button[data-image-index]');
  if (!button) return;
  selectedImageIndex = Number(button.dataset.imageIndex);
  const path = currentProject().result_images[selectedImageIndex];
  const url = imagePreview(path);
  $('projectImages').querySelectorAll('button').forEach(node => node.classList.toggle('active', node === button));
  $('removeProjectImageBtn').disabled = false;
  if (!url) return setStatus('这张图片无法预览，请检查本机文件。', true);
  $('imageName').textContent = path.split('/').pop();
  $('largeImage').src = url;
  $('imageDialog').showModal();
}

function pasteImage(event) {
  if (!editorOpen || currentSection !== 'projects' || projectMode !== 'result'
      || document.querySelector('dialog[open]') || document.querySelector('.app-shell').inert) return;
  const file = Array.from(event.clipboardData?.files || []).find(file => file.type.startsWith('image/'));
  if (!file) return;
  event.preventDefault();
  if (file.size > 20 * 1024 * 1024) {
    return setStatus('截图超过 20 MB，请缩小后再粘贴。', true);
  }
  const projectIndex = selectedProjectIndex;
  return fileAction(async () => {
    const url = await new Promise((resolve, reject) => {
      const reader = new FileReader();
      reader.onload = () => resolve(reader.result);
      reader.onerror = () => reject(new Error('无法读取剪贴板中的图片。'));
      reader.readAsDataURL(file);
    });
    await bridge('pasteProjectImage', { project_index: projectIndex, data_url: url });
    setStatus('已添加截图。');
  });
}

async function exportDocument(format) {
  $('exportMenu').open = false;
  await flushReportChanges();
  if (!api.exportReport) throw new Error('请在桌面应用中导出。');
  setStatus('正在导出…');
  const result = await api.exportReport(format);
  if (!result.ok) throw new Error(result.error.message);
  setStatus(result.path ? `已导出到 ${result.path}` : '');
}

function bindWorkflows() {
  api.onBeforeClose?.(beforeClose);
  $('reportSearch').addEventListener('input', renderReportLibrary);
  $('inheritSource').addEventListener('change', event => selectSource(event.target.value));
  $('inheritLastBtn').addEventListener('click', event => selectSource(event.currentTarget.dataset.path));
  $('inheritProjects').addEventListener('change', event => {
    $('inheritImages').disabled = !event.target.checked;
  });
  $('polishSuggestions').addEventListener('change', updateSuggestionCount);
  $('keepOriginalBtn').addEventListener('click', discardReview);
  $('polishDialog').addEventListener('cancel', event => {
    event.preventDefault();
    discardReview();
  });
  $('retryPolishBtn').addEventListener('click', () => commitReview(true));
  $('applyPolishBtn').addEventListener('click', () => commitReview(false));
  $('historyBtn').addEventListener('click', () => fileAction(openHistory));
  $('historySelect').addEventListener('change', viewVersion);
  $('restoreHistoryBtn').addEventListener('click', restoreVersion);
  $('closeHistoryBtn').addEventListener('click', () => $('historyDialog').close());
  $('historyDialog').addEventListener('cancel', event => { if ($('historyDialog').inert) event.preventDefault(); });
  $('projectImages').addEventListener('click', showImage);
  $('closeImageBtn').addEventListener('click', () => $('imageDialog').close());
  $('imageDialog').addEventListener('close', () => $('largeImage').removeAttribute('src'));
  document.addEventListener('paste', pasteImage);
  $('exportDocxBtn').addEventListener('click', () => fileAction(() => exportDocument('docx')));
  $('exportPdfBtn').addEventListener('click', () => fileAction(() => exportDocument('pdf')));
  document.addEventListener('click', event => {
    if (!event.target.closest('#exportMenu')) $('exportMenu').open = false;
  });
  document.addEventListener('keydown', event => {
    if (event.key === 'Escape') $('exportMenu').open = false;
  });
}
