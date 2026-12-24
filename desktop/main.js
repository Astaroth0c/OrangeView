/* OrangeView - processo principal do Electron (Windows/Linux)          */
"use strict";

const { app, BrowserWindow, Menu, shell, dialog } = require("electron");
const fs = require("fs");
const path = require("path");

// ------------------------------------------------------------------- //
//  URL do servidor OrangeView                                         //
//  Ordem de prioridade: variável ORANGEVIEW_URL -> config.json ->     //
//  http://localhost:8000                                              //
// ------------------------------------------------------------------- //
function serverUrl() {
  if (process.env.ORANGEVIEW_URL) return process.env.ORANGEVIEW_URL;
  try {
    const cfg = JSON.parse(fs.readFileSync(path.join(__dirname, "config.json"), "utf8"));
    if (cfg.serverUrl) return cfg.serverUrl;
  } catch { /* config.json ausente ou inválido */ }
  return "http://localhost:8000";
}

let mainWindow = null;

const gotLock = app.requestSingleInstanceLock();
if (!gotLock) {
  app.quit();
} else {
  app.on("second-instance", () => {
    if (mainWindow) {
      if (mainWindow.isMinimized()) mainWindow.restore();
      mainWindow.focus();
    }
  });
}

function createWindow() {
  mainWindow = new BrowserWindow({
    width: 1360,
    height: 840,
    minWidth: 1020,
    minHeight: 640,
    backgroundColor: "#0b0d12",
    title: "OrangeView",
    autoHideMenuBar: false,
    webPreferences: {
      preload: path.join(__dirname, "preload.js"),
      contextIsolation: true,
      nodeIntegration: false,
      spellcheck: false,
    },
  });

  mainWindow.loadURL(serverUrl());

  // Links externos abrem no navegador padrão
  mainWindow.webContents.setWindowOpenHandler(({ url }) => {
    if (url.startsWith("http")) shell.openExternal(url);
    return { action: "deny" };
  });

  mainWindow.on("closed", () => { mainWindow = null; });
}

function buildMenu() {
  const template = [
    {
      label: "Arquivo",
      submenu: [
        {
          label: "Recarregar",
          accelerator: "CmdOrCtrl+R",
          click: (_i, win) => win?.reload(),
        },
        { type: "separator" },
        { label: "Sair", role: "quit" },
      ],
    },
    {
      label: "Exibir",
      submenu: [
        {
          label: "Tela cheia",
          accelerator: "F11",
          click: (_i, win) => win?.setFullScreen(!win.isFullScreen()),
        },
        { role: "zoomIn", label: "Ampliar" },
        { role: "zoomOut", label: "Reduzir" },
        { role: "resetZoom", label: "Zoom padrão" },
        { type: "separator" },
        { role: "toggleDevTools", label: "Ferramentas do desenvolvedor" },
      ],
    },
    {
      label: "Ajuda",
      submenu: [
        {
          label: "Sobre o OrangeView",
          click: () => {
            dialog.showMessageBox({
              type: "info",
              title: "Sobre o OrangeView",
              message: "OrangeView v1.1.0",
              detail: "Sistema de monitoramento de câmeras compatível com " +
                      "Yoosee/YCC365, ONVIF e RTSP.\n\n" +
                      "Servidor: " + serverUrl(),
            });
          },
        },
      ],
    },
  ];
  Menu.setApplicationMenu(Menu.buildFromTemplate(template));
}

app.whenReady().then(() => {
  buildMenu();
  createWindow();
  app.on("activate", () => {
    if (BrowserWindow.getAllWindows().length === 0) createWindow();
  });
});

app.on("window-all-closed", () => {
  // fecha de vez no Windows e no Linux
  app.quit();
});
