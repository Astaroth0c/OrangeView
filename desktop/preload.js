/* Ponte segura entre a interface web e o Electron. */
"use strict";

const { contextBridge, ipcRenderer } = require("electron");

contextBridge.exposeInMainWorld("orangeview", {
  isDesktop: true,
  platform: process.platform,
  electronVersion: process.versions.electron,
});
