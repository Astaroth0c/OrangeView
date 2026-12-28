/* Ponte segura entre a interface web e o Electron. */
"use strict";

const { contextBridge, ipcRenderer } = require("electron");

contextBridge.exposeInMainWorld("orangeview", {
  isDesktop: true,
  platform: process.platform,
  electronVersion: process.versions.electron,
  checkForUpdates: () => ipcRenderer.invoke("orangeview:check-updates"),
  installUpdate: () => ipcRenderer.invoke("orangeview:install-update"),
  onUpdateStatus: (callback) => {
    const listener = (_event, data) => callback(data);
    ipcRenderer.on("orangeview:update-status", listener);
    return () => ipcRenderer.removeListener("orangeview:update-status", listener);
  },
});
