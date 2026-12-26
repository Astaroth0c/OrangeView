/* OrangeView - aplicativo desktop autocontido. */
"use strict";

const { app, BrowserWindow, Menu, shell, dialog, ipcMain } = require("electron");
const { autoUpdater } = require("electron-updater");
const fs = require("fs");
const path = require("path");
const net = require("net");
const { spawn } = require("child_process");

let mainWindow = null;
let backend = null;
let backendPort = null;
let shuttingDown = false;

const gotLock = app.requestSingleInstanceLock();
if (!gotLock) app.quit();
else app.on("second-instance", () => {
  if (mainWindow) {
    if (mainWindow.isMinimized()) mainWindow.restore();
    mainWindow.focus();
  }
});

function backendExecutable() {
  const name = process.platform === "win32" ? "orangeview-server.exe" : "orangeview-server";
  return app.isPackaged
    ? path.join(process.resourcesPath, "backend", name)
    : path.join(__dirname, "..", "server", "dist", "orangeview-server", name);
}

function backendDirectory() {
  return app.isPackaged
    ? path.join(process.resourcesPath, "backend")
    : path.join(__dirname, "..", "server", "dist", "orangeview-server");
}

function getFreePort() {
  return new Promise((resolve, reject) => {
    const probe = net.createServer();
    probe.once("error", reject);
    probe.listen(0, "127.0.0.1", () => {
      const port = probe.address().port;
      probe.close(error => error ? reject(error) : resolve(port));
    });
  });
}

async function waitForBackend(url, timeoutMs = 45000) {
  const deadline = Date.now() + timeoutMs;
  let lastError;
  while (Date.now() < deadline) {
    if (backend && backend.exitCode !== null) {
      throw new Error("O serviço OrangeView encerrou durante a inicialização.");
    }
    try {
      const response = await fetch(url, { signal: AbortSignal.timeout(1500) });
      if (response.ok) return;
    } catch (error) {
      lastError = error;
    }
    await new Promise(resolve => setTimeout(resolve, 400));
  }
  throw new Error("O serviço não respondeu dentro do prazo." +
    (lastError ? "\nDetalhe: " + lastError.message : ""));
}

async function startBackend() {
  const executable = backendExecutable();
  if (!fs.existsSync(executable)) {
    throw new Error("Os componentes do servidor não foram encontrados na instalação:\n" + executable);
  }

  backendPort = await getFreePort();
  const dataDir = path.join(app.getPath("userData"), "data");
  fs.mkdirSync(dataDir, { recursive: true });

  const env = { ...process.env };
  const ffmpegDir = backendDirectory();
  env.PATH = ffmpegDir + path.delimiter + (env.PATH || "");
  env.ORANGEVIEW_FFMPEG = path.join(ffmpegDir, process.platform === "win32" ? "ffmpeg.exe" : "ffmpeg");

  backend = spawn(executable, [
    "--host", "127.0.0.1",
    "--port", String(backendPort),
    "--data-dir", dataDir,
  ], {
    cwd: backendDirectory(),
    env,
    windowsHide: true,
    stdio: ["ignore", "pipe", "pipe"],
  });

  const logFile = path.join(app.getPath("userData"), "orangeview-server.log");
  const log = fs.createWriteStream(logFile, { flags: "a" });
  backend.stdout.pipe(log);
  backend.stderr.pipe(log);
  backend.once("error", error => {
    try { log.end(); } catch {}
    console.error("Falha ao iniciar backend:", error);
  });
  backend.once("exit", () => {
    try { log.end(); } catch {}
  });

  await waitForBackend("http://127.0.0.1:" + backendPort + "/");
  return "http://127.0.0.1:" + backendPort;
}

function stopBackend() {
  if (!backend || shuttingDown) return;
  shuttingDown = true;
  const processToStop = backend;
  backend = null;
  try {
    if (process.platform === "win32" && processToStop.pid) {
      spawn("taskkill", ["/pid", String(processToStop.pid), "/T", "/F"], {
        windowsHide: true,
        stdio: "ignore",
      });
    } else {
      processToStop.kill("SIGTERM");
    }
  } catch (error) {
    console.error("Falha ao encerrar o servidor OrangeView:", error);
  }
}

function sendUpdateStatus(status, details = {}) {\n  if (mainWindow && !mainWindow.isDestroyed()) mainWindow.webContents.send("orangeview:update-status", { status, ...details });\n}\n\nasync function checkForUpdatesManually() {\n  if (!app.isPackaged) return { ok: false, message: "A verificação funciona na versão instalada." };\n  try { await autoUpdater.checkForUpdates(); return { ok: true }; }\n  catch (error) { sendUpdateStatus("error", { message: error.message }); return { ok: false, message: error.message }; }\n}\n\nfunction configureAutoUpdates() {
  if (!app.isPackaged) return;

  autoUpdater.logger = console;
  autoUpdater.autoDownload = true;
  autoUpdater.autoInstallOnAppQuit = true;
  autoUpdater.allowDowngrade = false;

  autoUpdater.on("checking-for-update", () => { console.log("OrangeView: verificando atualizações."); sendUpdateStatus("checking"); });
  autoUpdater.on("update-available", info => { console.log("OrangeView: atualização encontrada:", info.version); sendUpdateStatus("available", { version: info.version }); });
  autoUpdater.on("update-not-available", info => { console.log("OrangeView: aplicativo atualizado."); sendUpdateStatus("not-available", { version: info?.version || app.getVersion() }); });
  autoUpdater.on("download-progress", progress => {
    console.log("OrangeView: download da atualização", Math.round(progress.percent) + "%");\n    sendUpdateStatus("downloading", { percent: Math.round(progress.percent) });
  });
  autoUpdater.on("update-downloaded", info => {
    console.log("OrangeView: atualização", info.version, "baixada; será instalada ao fechar o aplicativo.");
    if (mainWindow && !mainWindow.isDestroyed()) {
      sendUpdateStatus("downloaded", { version: info.version });
    }
  });
  autoUpdater.on("error", error => { console.error("OrangeView: falha na atualização automática:", error); sendUpdateStatus("error", { message: error.message }); });

  const check = () => autoUpdater.checkForUpdates().catch(error => {
    console.error("OrangeView: não foi possível verificar atualizações:", error);
  });

  setTimeout(check, 12000);
  setInterval(check, 4 * 60 * 60 * 1000);
}

function createWindow(url) {
  mainWindow = new BrowserWindow({
    width: 1360,
    height: 840,
    minWidth: 1020,
    minHeight: 640,
    backgroundColor: "#0b0d12",
    title: "OrangeView",
    icon: path.join(__dirname, "assets", "orangeview.png"),
    autoHideMenuBar: false,
    webPreferences: {
      preload: path.join(__dirname, "preload.js"),
      contextIsolation: true,
      nodeIntegration: false,
      spellcheck: false,
    },
  });
  mainWindow.loadURL(url);
  mainWindow.webContents.setWindowOpenHandler(({ url: target }) => {
    if (target.startsWith("http")) shell.openExternal(target);
    return { action: "deny" };
  });
  mainWindow.on("closed", () => { mainWindow = null; });
}

function buildMenu() {
  Menu.setApplicationMenu(Menu.buildFromTemplate([
    { label: "Arquivo", submenu: [
      { label: "Recarregar", accelerator: "CmdOrCtrl+R", click: (_i, win) => win?.reload() },
      { type: "separator" }, { label: "Sair", role: "quit" },
    ]},
    { label: "Exibir", submenu: [
      { label: "Tela cheia", accelerator: "F11", click: (_i, win) => win?.setFullScreen(!win.isFullScreen()) },
      { role: "zoomIn", label: "Ampliar" }, { role: "zoomOut", label: "Reduzir" },
      { role: "resetZoom", label: "Zoom padrão" }, { type: "separator" },
      { role: "toggleDevTools", label: "Ferramentas do desenvolvedor" },
    ]},
    { label: "Ajuda", submenu: [
      { label: "Verificar atualizações", click: () => {
        if (!app.isPackaged) {
          dialog.showMessageBox({ type: "info", message: "A verificação de atualizações funciona na versão instalada." });
          return;
        }
        autoUpdater.checkForUpdates().catch(error => {
          dialog.showErrorBox("OrangeView", "Não foi possível verificar atualizações.\n" + error.message);
        });
      }},
      { label: "Sobre o OrangeView", click: () => dialog.showMessageBox({
        type: "info", title: "Sobre o OrangeView", message: "OrangeView v" + app.getVersion(),
        detail: "Aplicativo desktop com servidor local integrado.\nOs dados ficam salvos no perfil do usuário.",
      })},
    ]},
  ]));
}

ipcMain.handle("orangeview:check-updates", () => checkForUpdatesManually());\nipcMain.handle("orangeview:install-update", () => {\n  if (app.isPackaged) autoUpdater.quitAndInstall(false, true);\n  return { ok: app.isPackaged };\n});\n\napp.whenReady().then(async () => {
  buildMenu();
  configureAutoUpdates();
  try {
    const url = await startBackend();
    createWindow(url);
  } catch (error) {
    dialog.showErrorBox("Não foi possível iniciar o OrangeView", error.message +
      "\n\nConsulte o log em:\n" + path.join(app.getPath("userData"), "orangeview-server.log"));
    app.quit();
  }
  app.on("activate", () => {
    if (BrowserWindow.getAllWindows().length === 0 && backendPort) {
      createWindow("http://127.0.0.1:" + backendPort);
    }
  });
});

app.on("before-quit", stopBackend);
app.on("window-all-closed", () => app.quit());
process.on("SIGTERM", stopBackend);
process.on("SIGINT", stopBackend);
