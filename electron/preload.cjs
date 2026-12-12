const { contextBridge, ipcRenderer } = require('electron');

contextBridge.exposeInMainWorld('weekflow', {
  command(type, payload = {}) {
    return ipcRenderer.invoke('bridge:command', { type, payload });
  },
  openReportDialog() {
    return ipcRenderer.invoke('dialog:openReport');
  },
  pickImageDialog() {
    return ipcRenderer.invoke('dialog:pickImage');
  },
  exportBackupDialog() {
    return ipcRenderer.invoke('dialog:exportBackup');
  },
  exportReport(format) {
    return ipcRenderer.invoke('dialog:exportReport', format);
  },
  onBeforeClose(callback) {
    ipcRenderer.on('editor:flush', async () => {
      try {
        await callback();
        ipcRenderer.send('editor:flushed', true);
      } catch {
        ipcRenderer.send('editor:flushed', false);
      }
    });
    ipcRenderer.send('editor:ready');
  },
  openPreviewWindow(html) {
    return ipcRenderer.invoke('preview:open', html);
  },
});
