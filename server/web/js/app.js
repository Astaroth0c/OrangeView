/* =================================================================== */
/*  OrangeView - aplicação web (SPA)                                   */
/* =================================================================== */
"use strict";

const $  = (sel, el = document) => el.querySelector(sel);
const $$ = (sel, el = document) => [...el.querySelectorAll(sel)];

const esc = (s) => String(s ?? "")
  .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;")
  .replace(/"/g, "&quot;").replace(/'/g, "&#39;");

const fmtBytes = (n) => {
  if (n == null) return "-";
  if (n >= 1073741824) return (n / 1073741824).toFixed(2) + " GB";
  if (n >= 1048576) return (n / 1048576).toFixed(1) + " MB";
  return Math.round(n / 1024) + " KB";
};

const dtf = new Intl.DateTimeFormat("pt-BR", {
  day: "2-digit", month: "2-digit", year: "numeric",
  hour: "2-digit", minute: "2-digit", second: "2-digit",
});
const fmtTs = (ts) => dtf.format(new Date(ts * 1000));

const fmtAgo = (ts) => {
  const d = Math.floor(Date.now() / 1000 - ts);
  if (d < 5) return "agora";
  if (d < 60) return `há ${d} s`;
  if (d < 3600) return `há ${Math.floor(d / 60)} min`;
  if (d < 86400) return `há ${Math.floor(d / 3600)} h`;
  return `há ${Math.floor(d / 86400)} d`;
};

const fmtUptime = (s) => {
  const h = Math.floor(s / 3600), m = Math.floor((s % 3600) / 60);
  if (h > 0) return `${h} h ${m} min`;
  if (m > 0) return `${m} min`;
  return `${Math.floor(s)} s`;
};

/* ------------------------------------------------------------------- */
/*  Token de acesso (proteção do servidor)                             */
/* ------------------------------------------------------------------- */
const TOKEN_KEY = "ov_token";
const getToken = () => localStorage.getItem(TOKEN_KEY) || "";
const setToken = (t) => localStorage.setItem(TOKEN_KEY, (t || "").trim());

/** Acrescenta o token em URLs de mídia (<img>, <video>, HLS, downloads). */
const withToken = (url) => {
  if (!url) return url;
  const sep = url.includes("?") ? "&" : "?";
  return `${url}${sep}token=${encodeURIComponent(getToken())}`;
};

class ApiError extends Error {
  constructor(message, status) { super(message); this.status = status; }
}

/* ------------------------------------------------------------------- */
/*  Cliente da API                                                     */
/* ------------------------------------------------------------------- */
const api = {
  async req(path, opts = {}) {
    const headers = { "Content-Type": "application/json",
                      ...(opts.headers || {}) };
    if (getToken()) headers["X-OrangeView-Token"] = getToken();
    const res = await fetch(path, { ...opts, headers });
    if (!res.ok) {
      let detail = res.statusText;
      try { detail = (await res.json()).detail || detail; } catch { /* ignora */ }
      throw new ApiError(detail, res.status);
    }
    return res.status === 204 ? null : res.json();
  },
  get: (p) => api.req(p),
  post: (p, body) => api.req(p, { method: "POST", body: JSON.stringify(body ?? {}) }),
  put: (p, body) => api.req(p, { method: "PUT", body: JSON.stringify(body ?? {}) }),
  del: (p) => api.req(p, { method: "DELETE" }),
  /** Baixa um arquivo respeitando o token (exportação de backup). */
  async download(path, filename) {
    const headers = {};
    if (getToken()) headers["X-OrangeView-Token"] = getToken();
    const res = await fetch(path, { headers });
    if (!res.ok) throw new ApiError(res.statusText, res.status);
    const blob = await res.blob();
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = filename;
    a.click();
    URL.revokeObjectURL(a.href);
  },
};

/* ------------------------------------------------------------------- */
/*  Estado                                                             */
/* ------------------------------------------------------------------- */
const state = {
  page: "dashboard",
  cameras: new Map(),       // id -> câmera
  health: null,
  ws: null,
  players: new Map(),       // id -> {video, hls}
  evFilters: { cam: "", type: "" },
};

const STATUS_LABEL = {
  online: "ONLINE", starting: "INICIANDO",
  offline: "OFFLINE", error: "SEM SINAL",
};

/* ------------------------------------------------------------------- */
/*  Toasts                                                             */
/* ------------------------------------------------------------------- */
function toast(title, message = "", kind = "info", ms = 5000) {
  const icon = { motion: "i-alert", ok: "i-cam", warn: "i-alert",
                 err: "i-alert", info: "i-bell" }[kind] || "i-bell";
  const el = document.createElement("div");
  el.className = `toast ${kind}`;
  el.innerHTML = `<svg><use href="#${icon}"/></svg>
    <div><b>${esc(title)}</b>${message ? `<small>${esc(message)}</small>` : ""}</div>`;
  $("#toast-root").appendChild(el);
  setTimeout(() => { el.style.opacity = "0"; el.style.transition = "opacity .3s"; }, ms - 300);
  setTimeout(() => el.remove(), ms);
}

/* ------------------------------------------------------------------- */
/*  Navegação                                                          */
/* ------------------------------------------------------------------- */
const PAGE_TITLES = {
  dashboard: "Painel", cameras: "Câmeras", recordings: "Gravações",
  events: "Eventos", settings: "Configurações",
};

function setPage(page) {
  state.page = page;
  $$(".page").forEach((p) => (p.hidden = p.id !== `page-${page}`));
  $$(".nav-item").forEach((b) => b.classList.toggle("active", b.dataset.page === page));
  $("#page-title").textContent = PAGE_TITLES[page] || page;
  ({ dashboard: renderDashboard, cameras: renderCameras,
     recordings: renderRecordings, events: renderEvents,
     settings: renderSettings }[page] || (() => {}))();
}

/* ------------------------------------------------------------------- */
/*  Players HLS                                                        */
/* ------------------------------------------------------------------- */
function attachHls(video, url, onFatal) {
  if (window.Hls && Hls.isSupported()) {
    const hls = new Hls({ liveSyncDurationCount: 3, maxBufferLength: 10,
                          manifestLoadingTimeOut: 12000 });
    hls.loadSource(url);
    hls.attachMedia(video);
    hls.on(Hls.Events.ERROR, (_evt, data) => { if (data.fatal) onFatal?.(data.type); });
    return hls;
  }
  if (video.canPlayType("application/vnd.apple.mpegurl")) {
    video.src = url;
    video.addEventListener("error", () => onFatal?.("network"), { once: true });
  }
  return null;
}

function destroyPlayer(camId) {
  const p = state.players.get(camId);
  if (!p) return;
  try { p.hls?.destroy(); } catch { /* ignora */ }
  try { p.video?.pause(); p.video?.removeAttribute("src"); p.video?.load(); } catch { /* ignora */ }
  state.players.delete(camId);
}

function makeVideoEl(cam) {
  const video = document.createElement("video");
  video.muted = true;
  video.autoplay = true;
  video.playsInline = true;
  video.poster = withToken(cam.snapshot_url);
  return video;
}

/* ------------------------------------------------------------------- */
/*  Painel                                                             */
/* ------------------------------------------------------------------- */
async function loadStats() {
  try {
    const s = await api.get("/api/stats");
    $("#stats").innerHTML = `
      <div class="stat-card"><div class="stat-ico"><svg><use href="#i-cam"/></svg></div>
        <div><div class="stat-num">${s.cameras}</div><div class="stat-lbl">Câmeras cadastradas</div></div></div>
      <div class="stat-card"><div class="stat-ico green"><svg><use href="#i-play"/></svg></div>
        <div><div class="stat-num">${s.online}</div><div class="stat-lbl">Online agora</div></div></div>
      <div class="stat-card"><div class="stat-ico red"><svg><use href="#i-cam-off"/></svg></div>
        <div><div class="stat-num">${s.offline}</div><div class="stat-lbl">Offline</div></div></div>
      <div class="stat-card"><div class="stat-ico blue"><svg><use href="#i-bell"/></svg></div>
        <div><div class="stat-num">${s.events_24h}</div><div class="stat-lbl">Eventos (24 h)</div></div></div>
      <div class="stat-card"><div class="stat-ico"><svg><use href="#i-hdd"/></svg></div>
        <div><div class="stat-num">${fmtBytes(s.recordings_mb * 1048576)}</div>
        <div class="stat-lbl">${s.recordings} gravações</div></div></div>`;
    const evBadge = $("#nav-ev-count");
    evBadge.textContent = s.events_24h > 0 ? s.events_24h : "";
    evBadge.classList.toggle("hot", s.events_24h > 0);
    $("#nav-cam-count").textContent = s.cameras > 0 ? s.cameras : "";
  } catch { /* servidor indisponível */ }
}

function tileHtml(cam) {
  return `
    <div class="vid-wrap">
      <div class="tile-top">
        <span class="status-badge ${cam.status}">
          <span class="sd"></span>${STATUS_LABEL[cam.status] || cam.status.toUpperCase()}
        </span>
      </div>
      <div class="tile-btns">
        ${cam.record ? '<span class="icon-btn" title="Gravando" style="background:transparent;border:0;pointer-events:none"><span class="rec-dot"></span></span>' : ""}
        ${cam.ptz ? '<button class="icon-btn ptz-open" title="Abrir com PTZ"><svg><use href="#i-cpu"/></svg></button>' : ""}
        <button class="icon-btn expand-open" title="Ampliar"><svg><use href="#i-expand"/></svg></button>
      </div>
      <div class="no-signal"><svg><use href="#i-cam-off"/></svg><span>Sem sinal da câmera</span></div>
      <div class="tile-overlay">
        <div class="tile-title">
          <div class="nm">${esc(cam.name)}</div>
          <div class="lc">${esc(cam.location || "sem local definido")}</div>
        </div>
      </div>
    </div>`;
}

function renderTile(cam) {
  const tile = document.createElement("div");
  tile.className = `tile ${cam.status}`;
  tile.dataset.camId = cam.id;
  tile.innerHTML = tileHtml(cam);
  const wrap = $(".vid-wrap", tile);
  const video = makeVideoEl(cam);
  wrap.prepend(video);
  state.players.set(cam.id, { video, hls: null });

  if (cam.enabled && cam.status !== "offline") startTilePlayer(cam, tile, video);

  tile.addEventListener("click", (ev) => {
    if (ev.target.closest(".icon-btn")) return;
    openPlayerModal(cam.id);
  });
  $(".expand-open", tile).addEventListener("click", () => openPlayerModal(cam.id));
  const ptzBtn = $(".ptz-open", tile);
  if (ptzBtn) ptzBtn.addEventListener("click", () => openPlayerModal(cam.id, true));
  return tile;
}

function startTilePlayer(cam, tile, video, attempt = 0) {
  destroyPlayer(cam.id);
  state.players.set(cam.id, { video, hls: null });
  const hls = attachHls(video, withToken(cam.hls_url), () => {
    tile.classList.remove("online");
    tile.classList.add("error");
    if (attempt < 20) {
      setTimeout(() => {
        if (tile.isConnected && state.page === "dashboard") {
          startTilePlayer(cam, tile, video, attempt + 1);
        }
      }, 5000);
    }
  });
  const entry = state.players.get(cam.id);
  if (entry) entry.hls = hls;
  video.play?.().catch(() => {});
}

function updateTileStatus(camId, status) {
  const tile = $(`.tile[data-cam-id="${camId}"]`);
  if (!tile) return;
  tile.classList.remove("online", "starting", "offline", "error");
  tile.classList.add(status);
  const badge = $(".status-badge", tile);
  badge.className = `status-badge ${status}`;
  badge.innerHTML = `<span class="sd"></span>${STATUS_LABEL[status] || status.toUpperCase()}`;
}

async function renderDashboard() {
  await loadStats();
  const cams = [...state.cameras.values()];
  const grid = $("#cam-grid");
  // destrói players antigos
  for (const id of [...state.players.keys()]) destroyPlayer(id);
  grid.innerHTML = "";
  if (!cams.length) {
    grid.innerHTML = `<div class="empty" style="grid-column:1/-1">
      Nenhuma câmera cadastrada ainda.<br><br>
      <button class="btn primary" onclick="openCameraForm()">+ Adicionar primeira câmera</button>
    </div>`;
    return;
  }
  for (const cam of cams) grid.appendChild(renderTile(cam));
}

/* ------------------------------------------------------------------- */
/*  Modal do player + PTZ                                              */
/* ------------------------------------------------------------------- */
function buildPtzPad(camId) {
  const pad = document.createElement("div");
  pad.innerHTML = `
    <div class="ptz-pad">
      <button class="ptz-btn" data-act="zoom_out" title="Zoom -"><svg><use href="#i-zout"/></svg></button>
      <button class="ptz-btn" data-act="up" title="Para cima"><svg><use href="#i-up"/></svg></button>
      <button class="ptz-btn" data-act="zoom_in" title="Zoom +"><svg><use href="#i-zin"/></svg></button>
      <button class="ptz-btn" data-act="left" title="Esquerda"><svg><use href="#i-left"/></svg></button>
      <button class="ptz-btn center" data-act="home" title="Posição inicial"><svg><use href="#i-home"/></svg></button>
      <button class="ptz-btn" data-act="right" title="Direita"><svg><use href="#i-right"/></svg></button>
      <button class="ptz-btn" data-act="down" title="Para baixo"><svg><use href="#i-down"/></svg></button>
      <div></div>
      <button class="ptz-btn" data-act="stop" title="Parar"><svg><use href="#i-stop"/></svg></button>
    </div>
    <div class="ptz-title">Mantenha pressionado para mover</div>
    <div class="ptz-presets">
      <span class="ptz-presets-lbl">Presets</span>
      <div class="preset-chips">
        ${[1, 2, 3, 4, 5].map((n) =>
          `<button class="preset-chip" data-preset="${n}" title="Ir para preset ${n}">P${n}</button>`).join("")}
        <button class="preset-chip save" data-preset="save" title="Salvar a posição atual no preset selecionado">Salvar</button>
      </div>
      <select class="input select preset-num" title="Número do preset">
        ${[1, 2, 3, 4, 5, 6, 7, 8, 9].map((n) => `<option value="${n}">${n}</option>`).join("")}
      </select>
    </div>`;
  let timer = null;
  const send = (act) => api.post(`/api/cameras/${camId}/ptz`,
    { action: act, speed: 0.6, duration: 0.55 })
    .catch((e) => toast("PTZ", e.message, "err", 3500));

  $$(".ptz-btn[data-act]", pad).forEach((btn) => {
    const act = btn.dataset.act;
    btn.addEventListener("pointerdown", (ev) => {
      ev.preventDefault();
      btn.classList.add("holding");
      if (act === "home" || act === "stop") { send(act); return; }
      send(act);
      timer = setInterval(() => send(act), 800);
    });
    const release = () => {
      if (timer) { clearInterval(timer); timer = null; }
      btn.classList.remove("holding");
      if (act !== "home" && act !== "stop") send("stop");
    };
    btn.addEventListener("pointerup", release);
    btn.addEventListener("pointercancel", release);
    btn.addEventListener("pointerleave", release);
  });

  // presets ONVIF (v1.1)
  $$(".preset-chip", pad).forEach((chip) => {
    chip.addEventListener("click", async () => {
      const num = parseInt($(".preset-num", pad).value) || 1;
      const isSave = chip.dataset.preset === "save";
      try {
        await api.post(`/api/cameras/${camId}/ptz/preset`,
          { number: num, action: isSave ? "set" : "goto" });
        toast("PTZ preset", isSave ? `posição salva no preset ${num}`
          : `movendo para o preset ${num}`, "ok", 2500);
      } catch (e) {
        toast("PTZ preset", e.message, "err", 3500);
      }
    });
  });
  return pad;
}

function openPlayerModal(camId, focusPtz = false) {
  const cam = state.cameras.get(camId);
  if (!cam) return;
  const root = $("#modal-root");
  root.innerHTML = `
    <div class="modal-backdrop">
      <div class="modal player-modal">
        <div class="modal-head">
          <h3>${esc(cam.name)} <span class="chip ${cam.status === "online" ? "green" : "red"}">${STATUS_LABEL[cam.status]}</span></h3>
          <button class="icon-btn modal-close"><svg><use href="#i-x"/></svg></button>
        </div>
        <div class="vid-frame"><video muted autoplay playsinline></video></div>
        <div class="player-controls">
          <div class="left">
            ${cam.audio ? '<button class="btn small" id="pm-audio"><svg><use href="#i-mic"/></svg> Ativar áudio</button>' : ""}
            <button class="btn small" id="pm-snap"><svg><use href="#i-download"/></svg> Snapshot</button>
            <button class="btn small" id="pm-grab" title="Captura um quadro novo direto da câmera"><svg><use href="#i-download"/></svg> Foto nova</button>
            <button class="btn small ghost" id="pm-restart"><svg><use href="#i-refresh"/></svg> Reconectar</button>
          </div>
          <div class="right" id="pm-ptz-slot"></div>
        </div>
        ${cam.ptz ? '<div class="modal-body" style="padding-top:0" id="pm-ptz"></div>' : ""}
      </div>
    </div>`;

  const video = $("video", root);
  const start = () => attachHls(video, withToken(cam.hls_url), () =>
    toast(cam.name, "sem sinal - tentando reconectar", "warn", 3000));
  start();
  video.play?.().catch(() => {});

  $(".modal-close", root).addEventListener("click", () => closeModal());
  $(".modal-backdrop", root).addEventListener("click", (ev) => {
    if (ev.target === ev.currentTarget) closeModal();
  });
  $("#pm-snap", root)?.addEventListener("click", () =>
    window.open(`${withToken(cam.snapshot_url)}&t=${Date.now()}`, "_blank"));
  $("#pm-grab", root)?.addEventListener("click", async (ev) => {
    const btn = ev.currentTarget;
    btn.disabled = true;
    btn.innerHTML = '<svg><use href="#i-refresh"/></svg> Capturando…';
    try {
      const res = await fetch(withToken(`/api/cameras/${camId}/grab.jpg`),
        { method: "POST" });
      if (!res.ok) throw new Error((await res.json().catch(() => ({}))).detail || "falha");
      const blob = await res.blob();
      const a = document.createElement("a");
      a.href = URL.createObjectURL(blob);
      a.download = `orangeview-cam${camId}-${Date.now()}.jpg`;
      a.click();
      URL.revokeObjectURL(a.href);
      toast("Foto capturada", "quadro novo baixado", "ok", 3000);
    } catch (e) {
      toast("Foto", e.message, "err", 3500);
    } finally {
      btn.disabled = false;
      btn.innerHTML = '<svg><use href="#i-download"/></svg> Foto nova';
    }
  });
  $("#pm-restart", root)?.addEventListener("click", async () => {
    await api.post(`/api/cameras/${camId}/start`).catch(() => {});
    start();
    toast(cam.name, "reconectando…", "info", 2500);
  });
  const audioBtn = $("#pm-audio", root);
  if (audioBtn) audioBtn.addEventListener("click", () => {
    video.muted = !video.muted;
    audioBtn.innerHTML = video.muted
      ? '<svg><use href="#i-mic"/></svg> Ativar áudio'
      : '<svg><use href="#i-mic"/></svg> Silenciar';
  });

  const ptzArea = $("#pm-ptz", root);
  if (ptzArea) {
    if (focusPtz) $(".modal", root).style.width = "min(700px, 100%)";
    ptzArea.appendChild(buildPtzPad(camId));
  }
}

function closeModal() {
  const root = $("#modal-root");
  const video = $("video", root);
  if (video) { try { video.pause(); video.removeAttribute("src"); video.load(); } catch { /* ignora */ } }
  root.innerHTML = "";
}

document.addEventListener("keydown", (ev) => {
  if (ev.key !== "Escape") return;
  const zoneRoot = $("#zone-root");
  if (zoneRoot) { zoneRoot.remove(); return; }
  closeModal();
});

/* ------------------------------------------------------------------- */
/*  Página Câmeras                                                     */
/* ------------------------------------------------------------------- */
async function renderCameras() {
  const list = $("#cam-list");
  const cams = [...state.cameras.values()];
  if (!cams.length) {
    list.innerHTML = `<div class="empty">Nenhuma câmera cadastrada. Clique em
      <b>Adicionar câmera</b> ou use <b>Descobrir na rede</b> para encontrar
      câmeras ONVIF automaticamente.</div>`;
    return;
  }
  list.innerHTML = "";
  for (const cam of cams) {
    const row = document.createElement("div");
    row.className = "row-card";
    row.innerHTML = `
      <div class="row-thumb" style="background-image:url('${withToken(cam.snapshot_url)}&t=${Math.floor(Date.now() / 15000)}')"></div>
      <div class="row-main">
        <div class="row-title">${esc(cam.name)}
          <span class="chip ${cam.status === "online" ? "green" : "red"}">${STATUS_LABEL[cam.status]}</span>
          ${cam.brand === "yoosee" ? '<span class="chip orange">Yoosee</span>' : ""}
          ${cam.ptz ? '<span class="chip blue">PTZ</span>' : ""}
          ${cam.audio ? '<span class="chip">áudio</span>' : ""}
          ${cam.record ? '<span class="chip red">REC</span>' : ""}
        </div>
        <div class="row-sub">${esc(cam.location || "sem local")}</div>
        <div class="row-sub">${esc(cam.source_url || "sem URL de origem")}</div>
      </div>
      <div class="row-actions">
        ${cam.enabled
          ? `<button class="btn small warn-act stop"><svg><use href="#i-stop"/></svg> Parar</button>`
          : `<button class="btn small start"><svg><use href="#i-play"/></svg> Iniciar</button>`}
        <button class="btn small edit"><svg><use href="#i-edit"/></svg> Editar</button>
        <button class="btn small danger del"><svg><use href="#i-trash"/></svg> Excluir</button>
      </div>`;
    $(".start", row)?.addEventListener("click", async () => {
      await api.post(`/api/cameras/${cam.id}/start`);
      toast(cam.name, "iniciando transmissão", "info", 2500);
      refreshCameras();
    });
    $(".stop", row)?.addEventListener("click", async () => {
      await api.post(`/api/cameras/${cam.id}/stop`);
      refreshCameras();
    });
    $(".edit", row).addEventListener("click", () => openCameraForm(cam.id));
    $(".del", row).addEventListener("click", async () => {
      if (!confirm(`Excluir a câmera "${cam.name}"? As gravações dela também serão removidas.`)) return;
      await api.del(`/api/cameras/${cam.id}`);
      state.cameras.delete(cam.id);
      toast(cam.name, "câmera excluída", "ok", 3000);
      refreshCameras();
    });
    list.appendChild(row);
  }
}

async function refreshCameras() {
  const cams = await api.get("/api/cameras");
  state.cameras = new Map(cams.map((c) => [c.id, c]));
  if (state.page === "cameras") renderCameras();
  if (state.page === "dashboard") renderDashboard();
  else loadStats();
}

function openShareForm() {
  const root = $("#modal-root");
  root.innerHTML = `
    <div class="modal-backdrop">
      <div class="modal narrow">
        <div class="modal-head"><h3>Adicionar câmera por compartilhamento</h3><button class="icon-btn modal-close"><svg><use href="#i-x"/></svg></button></div>
        <div class="modal-body">
          <p class="panel-hint">Leia ou cole o convite Yoosee/YCC365. O OrangeView vai procurar a câmera na rede local, testar a conexão e cadastrá-la automaticamente quando conseguir acessar o vídeo.</p>
          <div class="form-row"><label>Link ou convite QR</label><textarea id="share-url" class="input" rows="3" placeholder="Cole aqui o link de compartilhamento..."></textarea></div>
          <div id="share-inspect-result" class="form-note"></div>
          <div class="form-row"><button class="btn" id="share-inspect">Validar convite</button></div>
          <div id="share-details" hidden></div>
          <div id="share-credentials" hidden>
            <div class="form-row"><label>Usuário local da câmera</label><input id="share-username" class="input" value="admin" autocomplete="username"></div>
            <div class="form-row"><label>Senha local da câmera</label><input id="share-password" class="input" type="password" autocomplete="current-password" placeholder="Digite a senha da câmera"></div>
            <p class="panel-hint">Essa senha é a da conexão local RTSP/ONVIF, não o código do convite.</p>
          </div>
        </div>
        <div class="modal-foot"><button class="btn" id="share-cancel">Fechar</button><button class="btn primary" id="share-save" disabled>Localizar e adicionar</button></div>
      </div>
    </div>`;
  const close=()=>closeModal();
  $(".modal-close",root).addEventListener("click",close);
  $("#share-cancel",root).addEventListener("click",close);
  let inspected=false;
  $("#share-inspect",root).addEventListener("click",async()=>{
    const url=$("#share-url",root).value.trim(), out=$("#share-inspect-result",root);
    if(!url){out.className="form-note err";out.textContent="Leia o QR Code ou cole o link do convite primeiro.";return;}
    out.className="form-note warn";out.textContent="Validando convite…";
    try{
      const data=await api.post("/api/shares/inspect",{url});
      inspected=true;
      out.className=data.expired?"form-note err":"form-note ok";
      out.textContent=(data.brand==="yoosee"?"Yoosee":"YCC365")+" reconhecido. Dispositivo: "+(data.device_id||"não informado")+". "+(data.expires_at?"Validade: "+new Date(data.expires_at*1000).toLocaleString("pt-BR")+". ":"")+data.message;
      $("#share-details",root).hidden=false;
      $("#share-details",root).textContent="Permissão: "+(data.permission||"não informada")+" · Próxima etapa: busca automática na rede local.";
      $("#share-save",root).disabled=!!data.expired;
    }catch(e){inspected=false;out.className="form-note err";out.textContent=e.message;$("#share-save",root).disabled=true;}
  });
  $("#share-save",root).addEventListener("click",async()=>{
    if(!inspected)return;
    const btn=$("#share-save",root), out=$("#share-inspect-result",root);
    btn.disabled=true;btn.textContent="Procurando câmera na rede…";
    try{
      const payload={
        url:$("#share-url",root).value.trim(),
        username:$("#share-username",root)?.value.trim()||"admin",
        password:$("#share-password",root)?.value||""
      };
      let result=await api.post("/api/shares/auto-add",payload);
      if(result.needs_selection){
        const ips=(result.candidates||[]).map(d=>d.ip);
        const selected=window.prompt(
          "Mais de uma câmera respondeu. Digite o IP da câmera compartilhada:\n"+ips.join("\n"),
          ips[0]||""
        );
        if(!selected){
          out.className="form-note warn";
          out.textContent="Seleção cancelada. Nenhuma câmera foi cadastrada.";
          btn.textContent="Selecionar câmera";
          btn.disabled=false;
          return;
        }
        result=await api.post("/api/shares/auto-add",{...payload,selected_ip:selected.trim()});
      }
      if(result.ok){
        toast("Câmera adicionada!",result.message,"ok",6000);
        close();
        await refreshCameras();
        await loadShareInvites();
        return;
      }
      out.className=result.needs_password?"form-note warn":"form-note err";
      out.textContent=result.message+(result.candidates?.length?" IP(s) localizado(s): "+result.candidates.map(d=>d.ip).join(", "):"");
      if(result.needs_password){
        $("#share-credentials",root).hidden=false;
        $("#share-password",root).focus();
        btn.textContent="Tentar novamente";
        btn.disabled=false;
      }else{
        btn.textContent="Tentar busca novamente";
        btn.disabled=false;
      }
      await loadShareInvites();
    }catch(e){
      out.className="form-note err";out.textContent=e.message;
      btn.textContent="Tentar novamente";btn.disabled=false;
    }
  });
}
async function loadShareInvites(){
  const target=$("#share-list");if(!target)return;
  try{
    const shares=await api.get("/api/shares");target.innerHTML="";
    if(!shares.length){target.textContent="Nenhum convite importado.";return;}
    for(const share of shares){
      const chip=document.createElement("span");chip.className="device-chip";
      const label=document.createElement("span");label.textContent=(share.brand==="yoosee"?"Yoosee":"YCC365")+" · "+(share.device_id||"ID não informado")+" · Pendente";
      const del=document.createElement("button");del.className="btn ghost small";del.textContent="Remover";
      del.addEventListener("click",async()=>{await api.del("/api/shares/"+share.id);await loadShareInvites();});
      chip.append(label,del);target.appendChild(chip);
    }
  }catch(e){target.textContent="Não foi possível carregar os convites: "+e.message;}
}
$("#btn-share-cam")?.addEventListener("click",openShareForm);

$("#btn-discover").addEventListener("click", async (ev) => {
  const btn = ev.currentTarget;
  btn.disabled = true;
  $("#discover-result").textContent = "Procurando câmeras na rede local…";
  try {
    const res = await api.post("/api/discover");
    const out = $("#discover-result");
    if (!res.ok) { out.textContent = res.message; return; }
    out.innerHTML = "";
    const chips = document.createElement("div");
    chips.className = "device-chips";
    for (const d of res.devices) {
      const chip = document.createElement("button");
      chip.className = "device-chip";
      chip.innerHTML = `<svg><use href="#i-cam"/></svg> ${esc(d.ip)}${d.ports?.length ? " · portas " + esc(d.ports.join(", ")) : ""}
        ${d.brand_guess === "yoosee" ? '<span class="chip orange">Yoosee / YCC365 provável</span>' : ""}`;
      chip.addEventListener("click", () => openCameraForm(null, d.ip, d.brand_guess));
      chips.appendChild(chip);
    }
    out.appendChild(document.createTextNode(res.message + " Clique para adicionar:"));
    out.appendChild(chips);
  } catch (e) {
    $("#discover-result").textContent = `erro: ${e.message}`;
  } finally {
    btn.disabled = false;
  }
});

/* ------------------------------------------------------------------- */
/*  Formulário de câmera (adicionar/editar)                            */
/* ------------------------------------------------------------------- */
function openCameraForm(camId = null, presetIp = "", presetBrand = "") {
  const cam = camId ? state.cameras.get(camId) : null;
  const root = $("#modal-root");
  let zones = cam && Array.isArray(cam.motion_zones) ? [...cam.motion_zones] : [];
  root.innerHTML = `
    <div class="modal-backdrop">
      <div class="modal narrow">
        <div class="modal-head">
          <h3>${cam ? "Editar câmera" : "Adicionar câmera"}</h3>
          <button class="icon-btn modal-close"><svg><use href="#i-x"/></svg></button>
        </div>
        <div class="modal-body">
          <div class="cam-form">
            <div class="form-row full">
              <button type="button" class="btn ghost" id="cf-qr-start">▦ Ler QR Code da câmera</button>
              <small>Use a câmera deste dispositivo para ler o código da etiqueta. O conteúdo será analisado antes de preencher os campos.</small>
              <div id="cf-qr-reader" hidden style="width:100%;max-width:420px;margin-top:10px"></div>
              <div id="cf-qr-result" class="form-note" hidden></div>
            </div>
            <div class="form-row full">
              <label>Nome da câmera *</label>
              <input class="input" id="cf-name" placeholder="ex.: Portão da frente"
                     value="${esc(cam?.name || "")}">
            </div>
            <div class="form-row">
              <label>IP / host <small>para detecção automática e PTZ</small></label>
              <input class="input" id="cf-ip" placeholder="192.168.1.120" value="${esc(cam?.ip || presetIp)}">
            </div>
            <div class="form-row">
              <label>Marca / protocolo</label>
              <select class="input" id="cf-brand">
                <option value="yoosee" ${(!cam && !presetBrand) || (cam?.brand || presetBrand) === "yoosee" ? "selected" : ""}>Yoosee / YCC365</option>
                <option value="onvif" ${cam?.brand === "onvif" || presetBrand === "onvif" ? "selected" : ""}>ONVIF genérico</option>
                <option value="generic" ${cam?.brand === "generic" || presetBrand === "generic" ? "selected" : ""}>RTSP manual</option>
              </select>
            </div>
            <div class="form-row">
              <label>Usuário</label>
              <input class="input" id="cf-user" placeholder="admin" value="${esc(cam?.username || "admin")}">
            </div>
            <div class="form-row">
              <label>Senha</label>
              <input class="input" type="password" id="cf-pass" placeholder="" value="${esc(cam?.password || "")}">
            </div>
            <div class="form-row">
              <label>Porta RTSP</label>
              <input class="input" type="number" id="cf-rtsp" placeholder="8554" value="${cam?.rtsp_port || ""}">
            </div>
            <div class="form-row">
              <label>Porta ONVIF</label>
              <input class="input" type="number" id="cf-onvif" placeholder="8899" value="${cam?.onvif_port || ""}">
            </div>
            <div class="form-row full">
              <label>URL RTSP <small>preenchida automaticamente pela detecção, ou informe manualmente</small></label>
              <input class="input" id="cf-url" placeholder="rtsp://admin:senha@192.168.1.120:8554/live1.264"
                     value="${esc(cam?.source_url || "")}">
            </div>
            <div class="form-row full">
              <label>Local</label>
              <input class="input" id="cf-location" placeholder="ex.: Sala, Portão, Quintal" value="${esc(cam?.location || "")}">
            </div>
            <div class="form-row full" style="display:flex;gap:16px">
              <label class="switch"><input type="checkbox" id="cf-enabled" ${!cam || cam.enabled ? "checked" : ""}> Ativa</label>
              <label class="switch"><input type="checkbox" id="cf-audio" ${cam?.audio ? "checked" : ""}> Áudio</label>
              <label class="switch"><input type="checkbox" id="cf-record" ${cam?.record ? "checked" : ""}> Gravação contínua</label>
              <label class="switch"><input type="checkbox" id="cf-ptz" ${cam?.ptz ? "checked" : ""}> PTZ (movimento)</label>
            </div>
            <div class="form-row full" id="cf-ptz-mode-row" ${cam?.ptz ? "" : "hidden"}>
              <label>Modo do PTZ</label>
              <select class="input" id="cf-ptz-mode">
                <option value="onvif" ${cam?.ptz_mode !== "http" ? "selected" : ""}>ONVIF (recomendado)</option>
                <option value="http" ${cam?.ptz_mode === "http" ? "selected" : ""}>HTTP (template)</option>
              </select>
            </div>
            <div class="form-row full" id="cf-ptz-url-row" ${cam?.ptz_mode === "http" ? "" : "hidden"}>
              <label>Template PTZ HTTP <small>variáveis: {ip} {user} {pass} {action} {preset}</small></label>
              <input class="input" id="cf-ptz-url" placeholder="http://{ip}/cgi-bin/ptz?cmd={action}" value="${esc(cam?.ptz_url_template || "")}">
            </div>
            <div class="form-row full form-sep">
              <label class="switch"><input type="checkbox" id="cf-motion" ${!cam || cam.motion_enabled !== false ? "checked" : ""}> Detectar movimento nesta câmera</label>
            </div>
            <div class="form-row">
              <label>Agenda de monitoramento <small>ativa apenas neste horário (vazio = sempre)</small></label>
              <div class="schedule-wrap">
                <input type="time" id="cf-mstart" class="input" value="${esc(cam?.motion_start || "")}">
                <span class="schedule-sep">até</span>
                <input type="time" id="cf-mend" class="input" value="${esc(cam?.motion_end || "")}">
              </div>
            </div>
            <div class="form-row full">
              <label>Zonas de exclusão <small>desenhe áreas (ex.: calçada, árvores) onde movimento deve ser ignorado</small></label>
              <div class="zones-bar">
                <span id="cf-zones-count">${zones.length ? `${zones.length} zona(s) configurada(s)` : "nenhuma zona configurada"}</span>
                <button class="btn small ghost" id="cf-zones-edit"><svg><use href="#i-edit"/></svg> Desenhar zonas</button>
              </div>
            </div>
            <div id="cf-note" class="form-note"></div>
          </div>
        </div>
        <div class="modal-foot">
          <button class="btn" id="cf-probe"><svg><use href="#i-search"/></svg> ${cam ? "Testar conexão" : "Detectar automaticamente"}</button>
          <button class="btn primary" id="cf-save"><svg><use href="#i-plus"/></svg> ${cam ? "Salvar" : "Adicionar"}</button>
        </div>
      </div>
    </div>`;

  let qrScanner = null;
  const stopQrScanner = async () => {
    if (!qrScanner) return;
    try { await qrScanner.stop(); } catch { /* scanner já parado */ }
    try { await qrScanner.clear(); } catch { /* ignora */ }
    qrScanner = null;
    $("#cf-qr-reader", root).hidden = true;
  };
  const applyQrPayload = (raw) => {
    const result = $("#cf-qr-result", root);
    result.hidden = false;
    let data = {};
    const value = String(raw || "").trim();
    let parsedUrl = null;
    try {
      const parsed = JSON.parse(value);
      if (parsed && typeof parsed === "object" && !Array.isArray(parsed)) data = parsed;
    } catch { /* pode ser URL, IP, UID ou texto proprietário */ }
    try {
      parsedUrl = new URL(value);
    } catch { /* não é uma URL absoluta */ }
    const params = parsedUrl ? parsedUrl.searchParams : null;
    const pick = (...keys) => {
      for (const key of keys) {
        const foundKey = Object.keys(data).find((candidate) => candidate.toLowerCase() === key.toLowerCase());
        const found = foundKey ? data[foundKey] : undefined;
        if (found != null && String(found).trim()) return String(found).trim();
        if (params) {
          const paramKey = [...params.keys()].find((candidate) => candidate.toLowerCase() === key.toLowerCase());
          const param = paramKey ? params.get(paramKey) : "";
          if (param != null && String(param).trim()) return String(param).trim();
        }
      }
      return "";
    };
    const rtsp = pick("rtsp", "rtsp_url", "url", "stream", "source_url");
    const ip = pick("ip", "host", "address", "ip_address");
    const user = pick("username", "user", "login");
    const pass = pick("password", "passwd", "pwd");
    const port = pick("rtsp_port", "port");
    const brand = pick("brand", "manufacturer", "vendor");
    const isYooseeShare = !!parsedUrl
      && /(^|\.)share\.yoosee\.com$/i.test(parsedUrl.hostname)
      && /\/share\/index\.html$/i.test(parsedUrl.pathname);
    const isYcc365Share = !!parsedUrl
      && /(ycc365|closeli)/i.test(parsedUrl.hostname);
    if (isYooseeShare || isYcc365Share) {
      const inviteCode = pick("InviteCode");
      const deviceId = pick("DeviceID", "device_id", "did");
      const sharerName = pick("SharerName");
      const expireRaw = pick("ExpireTime");
      const expireDate = /^\d+$/.test(expireRaw)
        ? new Date(Number(expireRaw) * 1000).toLocaleString()
        : "";
      $("#cf-brand", root).value = "yoosee";
      result.className = "form-note warn";
      result.textContent = (isYooseeShare ? "Convite de compartilhamento Yoosee reconhecido" : "Convite de compartilhamento YCC365 reconhecido")
        + (deviceId ? " (dispositivo " + deviceId + ")" : "")
        + (sharerName ? ". Compartilhado por " + sharerName : "")
        + (expireDate ? ". Convite válido até " + expireDate : "")
        + ". Este QR concede acesso pelo aplicativo Yoosee; não contém IP local, usuário/senha RTSP nem endereço de vídeo. Abra o convite no Yoosee com a conta autorizada. Para cadastrar no OrangeView, informe o IP local e as credenciais/protocolo da câmera. "
        + (inviteCode ? "O código de convite foi detectado, mas não será usado como senha." : "");
      const saveInvite = document.createElement("button");
      saveInvite.type = "button";
      saveInvite.className = "btn small";
      saveInvite.textContent = "Guardar convite no OrangeView";
      saveInvite.addEventListener("click", async () => {
        saveInvite.disabled = true;
        try {
          await api.post("/api/shares", { url: value });
          saveInvite.textContent = "Convite guardado";
          toast("Convite importado", "Metadados salvos; conexão P2P ainda depende de SDK autorizado.", "ok");
          await loadShareInvites();
        } catch (error) {
          saveInvite.disabled = false;
          toast("Falha ao guardar convite", error.message, "err");
        }
      });
      result.appendChild(document.createElement("br"));
      result.appendChild(saveInvite);
      return;
    }
    if (rtsp || /^rtsp:\/\//i.test(value)) {
      const url = rtsp || value;
      $("#cf-url", root).value = url;
      try {
        const parsed = new URL(url);
        if (parsed.hostname) $("#cf-ip", root).value = parsed.hostname;
        if (parsed.username) $("#cf-user", root).value = decodeURIComponent(parsed.username);
        if (parsed.password) $("#cf-pass", root).value = decodeURIComponent(parsed.password);
        if (parsed.port) $("#cf-rtsp", root).value = parsed.port;
      } catch { /* mantém URL integral */ }
      if (ip) $("#cf-ip", root).value = ip;
      if (user) $("#cf-user", root).value = user;
      if (pass) $("#cf-pass", root).value = pass;
      if (port && /^\\d+$/.test(port)) $("#cf-rtsp", root).value = port;
      result.className = "form-note ok";
      result.textContent = "QR reconhecido: endereço RTSP preenchido. Confira usuário e senha e teste a conexão.";
      return;
    }
    if (ip || /^\\d{1,3}(?:\\.\\d{1,3}){3}$/.test(value)) {
      $("#cf-ip", root).value = ip || value;
      if (user) $("#cf-user", root).value = user;
      if (pass) $("#cf-pass", root).value = pass;
      if (port && /^\\d+$/.test(port)) $("#cf-rtsp", root).value = port;
      if (/yoosee|ycc365|gwell/i.test(brand + " " + value)) $("#cf-brand", root).value = "yoosee";
      result.className = "form-note ok";
      result.textContent = "QR reconhecido: IP e dados disponíveis preenchidos. Agora use Detectar automaticamente.";
      return;
    }
    const uid = pick("uid", "uuid", "id", "device_id", "sn", "serial", "did");
    result.className = "form-note warn";
    result.textContent = uid
      ? "Este QR contém um identificador da câmera (" + uid + "), mas não um endereço RTSP/IP. O identificador foi reconhecido; será necessário localizar a câmera na rede ou informar os dados locais. QR P2P proprietário não garante conexão direta."
      : "O QR foi lido, mas seu formato não contém IP nem URL RTSP reconhecível. Conteúdo: " + value.slice(0, 240);
  };
  $("#cf-qr-start", root).addEventListener("click", async () => {
    if (!window.Html5Qrcode) {
      toast("Leitor QR", "Não foi possível carregar o mecanismo de leitura. Verifique a internet.", "err");
      return;
    }
    const reader = $("#cf-qr-reader", root);
    reader.hidden = false;
    try {
      qrScanner = new Html5Qrcode("cf-qr-reader");
      await qrScanner.start(
        { facingMode: "environment" },
        { fps: 10, qrbox: { width: 230, height: 230 } },
        async (decoded) => {
          await stopQrScanner();
          applyQrPayload(decoded);
        },
        () => {}
      );
    } catch (e) {
      await stopQrScanner();
      const result = $("#cf-qr-result", root);
      result.hidden = false;
      result.className = "form-note err";
      result.textContent = "Não foi possível abrir a câmera: " + e.message + ". Verifique a permissão e use HTTPS ou localhost.";
    }
  });
  const note = $("#cf-note", root);
  const setNote = (kind, html) => { note.className = `form-note ${kind}`; note.innerHTML = html; };

  $(".modal-close", root).addEventListener("click", async () => { await stopQrScanner(); closeModal(); });
  $(".modal-backdrop", root).addEventListener("click", (ev) => {
    if (ev.target === ev.currentTarget) closeModal();
  });

  const ptzModeRow = $("#cf-ptz-mode-row", root);
  const ptzUrlRow = $("#cf-ptz-url-row", root);
  $("#cf-ptz", root).addEventListener("change", (ev) => {
    ptzModeRow.hidden = !ev.target.checked;
    ptzUrlRow.hidden = !ev.target.checked || $("#cf-ptz-mode", root).value !== "http";
  });
  $("#cf-ptz-mode", root).addEventListener("change", (ev) => {
    ptzUrlRow.hidden = ev.target.value !== "http";
  });

  const zonesCount = () => {
    $("#cf-zones-count", root).textContent = zones.length
      ? `${zones.length} zona(s) configurada(s)` : "nenhuma zona configurada";
  };
  $("#cf-zones-edit", root)?.addEventListener("click", async (ev) => {
    const btn = ev.currentTarget;
    btn.disabled = true;
    btn.innerHTML = '<svg><use href="#i-refresh"/></svg> Capturando imagem…';
    let img = withToken((cam ? cam.snapshot_url : "") || "");
    if (cam) {
      try {
        // pede um quadro novo ao servidor para desenhar sobre a cena atual
        const res = await fetch(withToken(`/api/cameras/${cam.id}/grab.jpg`),
          { method: "POST" });
        if (res.ok) img = URL.createObjectURL(await res.blob());
      } catch { /* usa o último snapshot */ }
    }
    btn.disabled = false;
    btn.innerHTML = '<svg><use href="#i-edit"/></svg> Desenhar zonas';
    if (!img) {
      toast("Zonas", "a câmera precisa estar online para capturar uma imagem", "warn", 4000);
      return;
    }
    openZoneEditor(img, zones, (newZones) => {
      zones = newZones;
      zonesCount();
    });
  });

  // Detecção automática / teste
  $("#cf-probe", root).addEventListener("click", async (ev) => {
    const btn = ev.currentTarget;
    const ip = $("#cf-ip", root).value.trim();
    if (!ip) { setNote("err", "Informe o <b>IP</b> da câmera para detectar automaticamente."); return; }
    btn.disabled = true;
    btn.innerHTML = '<svg><use href="#i-refresh"/></svg> Testando…';
    setNote("warn", "Testando portas RTSP (8554/554) e caminhos do Yoosee (live1.264, live2.264…) - pode levar até 1 minuto.");
    try {
      const res = await api.post("/api/probe", {
        ip,
        username: $("#cf-user", root).value.trim(),
        password: $("#cf-pass", root).value,
        brand: $("#cf-brand", root).value,
      });
      if (res.ok) {
        $("#cf-url", root).value = res.source_url;
        $("#cf-rtsp", root).value = res.rtsp_port;
        if (res.onvif_port) $("#cf-onvif", root).value = res.onvif_port;
        if (res.audio) $("#cf-audio", root).checked = true;
        const v = res.video || {};
        setNote("ok", `<b>Conectado!</b> ${esc(res.source_url)}<br>
          Vídeo: ${esc(v.codec || "?")} ${v.width || "?"}x${v.height || "?"} ·
          Áudio: ${res.audio ? "sim" : "não"} ·
          ONVIF: ${res.onvif_port ? "porta " + res.onvif_port : "não detectado"}`);
      } else {
        setNote("err", `<b>Não conectou.</b> ${esc(res.note || "Verifique o IP e as credenciais.")}
          <details class="attempts"><summary>Ver tentativas (${res.attempts.length})</summary>
          <pre>${esc(res.attempts.map((a) => `${a.ok ? "OK " : "-- "} ${a.url}${a.error ? " - " + a.error : ""}`).join("\n"))}</pre></details>`);
      }
    } catch (e) {
      setNote("err", `erro: ${esc(e.message)}`);
    } finally {
      btn.disabled = false;
      btn.innerHTML = `<svg><use href="#i-search"/></svg> ${cam ? "Testar conexão" : "Detectar automaticamente"}`;
    }
  });

  // Salvar
  $("#cf-save", root).addEventListener("click", async () => {
    const payload = {
      name: $("#cf-name", root).value.trim(),
      ip: $("#cf-ip", root).value.trim(),
      brand: $("#cf-brand", root).value,
      username: $("#cf-user", root).value.trim(),
      password: $("#cf-pass", root).value,
      rtsp_port: parseInt($("#cf-rtsp", root).value) || null,
      onvif_port: parseInt($("#cf-onvif", root).value) || null,
      source_url: $("#cf-url", root).value.trim(),
      location: $("#cf-location", root).value.trim(),
      enabled: $("#cf-enabled", root).checked,
      audio: $("#cf-audio", root).checked,
      record: $("#cf-record", root).checked,
      ptz: $("#cf-ptz", root).checked,
      ptz_mode: $("#cf-ptz-mode", root).value,
      ptz_url_template: $("#cf-ptz-url", root).value.trim(),
      motion_enabled: $("#cf-motion", root).checked,
      motion_start: $("#cf-mstart", root).value,
      motion_end: $("#cf-mend", root).value,
      motion_zones: zones,
    };
    if (!payload.name) { setNote("err", "O <b>nome</b> é obrigatório."); return; }
    if (!payload.source_url && !payload.ip) {
      setNote("err", "Informe a <b>URL RTSP</b> ou use a <b>detecção automática</b> com o IP.");
      return;
    }
    try {
      if (cam) {
        await api.put(`/api/cameras/${cam.id}`, payload);
        toast("Câmera atualizada", payload.name, "ok");
      } else {
        await api.post("/api/cameras", payload);
        toast("Câmera adicionada", payload.name, "ok");
      }
      closeModal();
      refreshCameras();
    } catch (e) {
      setNote("err", esc(e.message));
    }
  });
}

$("#btn-add-cam").addEventListener("click", () => openCameraForm());
window.openCameraForm = openCameraForm;

/* ------------------------------------------------------------------- */
/*  Editor de zonas de exclusão (v1.1)                                 */
/*  Abre em um container próprio para não fechar o formulário da       */
/*  câmera (que vive no #modal-root).                                  */
/* ------------------------------------------------------------------- */
function openZoneEditor(imgUrl, initialZones = [], onSave) {
  let root = $("#zone-root");
  if (root) root.remove();
  root = document.createElement("div");
  root.id = "zone-root";
  document.body.appendChild(root);
  let zones = initialZones.map((z) => ({ ...z }));
  let drag = null;
  root.innerHTML = `
    <div class="modal-backdrop">
      <div class="modal" style="width:min(880px,100%)">
        <div class="modal-head">
          <h3>Zonas de exclusão de movimento</h3>
          <button class="icon-btn modal-close"><svg><use href="#i-x"/></svg></button>
        </div>
        <div class="modal-body">
          <p class="zone-hint">Arraste sobre a imagem para desenhar áreas onde o movimento
          deve ser <b>ignorado</b> (árvores, rua com passagem de carros, telas...).
          O movimento fora delas continua gerando alertas.</p>
          <div class="zone-canvas-wrap">
            <img id="ze-img" src="${imgUrl}" alt="cena da câmera">
            <canvas id="ze-canvas"></canvas>
          </div>
          <div class="zone-list" id="ze-list"></div>
        </div>
        <div class="modal-foot">
          <button class="btn ghost" id="ze-clear"><svg><use href="#i-trash"/></svg> Limpar todas</button>
          <button class="btn primary" id="ze-save"><svg><use href="#i-plus"/></svg> Salvar zonas</button>
        </div>
      </div>
    </div>`;

  const img = $("#ze-img", root);
  const canvas = $("#ze-canvas", root);
  const ctx = canvas.getContext("2d");

  const redraw = () => {
    const w = canvas.width, h = canvas.height;
    ctx.clearRect(0, 0, w, h);
    zones.forEach((z, i) => {
      ctx.fillStyle = "rgba(255,122,26,0.22)";
      ctx.strokeStyle = "#ff7a1a";
      ctx.lineWidth = 2;
      ctx.fillRect(z.x * w, z.y * h, z.w * w, z.h * h);
      ctx.strokeRect(z.x * w, z.y * h, z.w * w, z.h * h);
      ctx.fillStyle = "#ff7a1a";
      ctx.font = "bold 13px sans-serif";
      ctx.fillText(`zona ${i + 1}`, z.x * w + 6, z.y * h + 18);
    });
    if (drag) {
      ctx.strokeStyle = "#ffd28a";
      ctx.setLineDash([6, 4]);
      ctx.strokeRect(drag.x * w, drag.y * h, drag.w * w, drag.h * h);
      ctx.setLineDash([]);
    }
    const list = $("#ze-list", root);
    list.innerHTML = zones.length
      ? zones.map((z, i) =>
        `<span class="zone-tag">zona ${i + 1}
           <button data-idx="${i}" title="Remover">×</button></span>`).join("")
      : '<span class="zone-none">nenhuma zona - arraste sobre a imagem</span>';
    $$("#ze-list button", root).forEach((b) => b.addEventListener("click", () => {
      zones.splice(parseInt(b.dataset.idx), 1);
      redraw();
    }));
  };

  const fit = () => {
    const wrap = $(".zone-canvas-wrap", root);
    const w = wrap.clientWidth;
    const scale = Math.min(1, w / (img.naturalWidth || w));
    img.style.width = `${Math.round((img.naturalWidth || w) * scale)}px`;
    canvas.width = img.clientWidth;
    canvas.height = img.clientHeight;
    redraw();
  };
  img.onload = fit;
  window.addEventListener("resize", fit);

  const pos = (ev) => {
    const r = canvas.getBoundingClientRect();
    return {
      x: Math.min(Math.max((ev.clientX - r.left) / r.width, 0), 1),
      y: Math.min(Math.max((ev.clientY - r.top) / r.height, 0), 1),
    };
  };
  canvas.addEventListener("pointerdown", (ev) => {
    const p = pos(ev);
    drag = { x: p.x, y: p.y, w: 0, h: 0 };
    canvas.setPointerCapture(ev.pointerId);
  });
  canvas.addEventListener("pointermove", (ev) => {
    if (!drag) return;
    const p = pos(ev);
    drag.w = Math.max(p.x - drag.x, 0);
    drag.h = Math.max(p.y - drag.y, 0);
    redraw();
  });
  canvas.addEventListener("pointerup", () => {
    if (drag && drag.w > 0.02 && drag.h > 0.02) zones.push({ ...drag });
    drag = null;
    redraw();
  });

  const closeZone = () => { root.remove(); };
  $(".modal-close", root).addEventListener("click", closeZone);
  $(".modal-backdrop", root).addEventListener("click", (ev) => {
    if (ev.target === ev.currentTarget) closeZone();
  });
  $("#ze-clear", root).addEventListener("click", () => { zones = []; redraw(); });
  $("#ze-save", root).addEventListener("click", () => {
    const saved = zones.map((z) => ({ ...z }));
    onSave?.(saved);
    closeZone();
    toast("Zonas de exclusão", `${saved.length} zona(s) salva(s) - salve a câmera para aplicar`, "ok", 3500);
  });
}

/* ------------------------------------------------------------------- */
/*  Página Gravações                                                   */
/* ------------------------------------------------------------------- */
async function renderRecordings() {
  const sel = $("#rec-filter-cam");
  const current = sel.value;
  sel.innerHTML = `<option value="">Todas as câmeras</option>` +
    [...state.cameras.values()].map((c) =>
      `<option value="${c.id}" ${String(c.id) === current ? "selected" : ""}>${esc(c.name)}</option>`).join("");
  if (!sel.value && current) sel.value = current;

  const recs = await api.get("/api/recordings");
  const camId = parseInt(sel.value) || null;
  const filtered = camId ? recs.filter((r) => r.camera_id === camId) : recs;
  $("#rec-summary").textContent =
    `${filtered.length} arquivo(s) · ${fmtBytes(filtered.reduce((s, r) => s + r.size, 0))}`;

  const list = $("#rec-list");
  if (!filtered.length) {
    list.innerHTML = `<div class="empty">Nenhuma gravação ainda. Ative <b>Gravação contínua</b>
      em uma câmera para começar a gravar em segmentos de 10 minutos.</div>`;
    return;
  }
  list.innerHTML = "";
  for (const rec of filtered.slice(0, 300)) {
    const row = document.createElement("div");
    row.className = "row-card";
    row.innerHTML = `
      <div class="row-thumb" style="display:grid;place-items:center;color:#566076">
        <svg style="width:30px;height:30px"><use href="#i-film"/></svg></div>
      <div class="row-main">
        <div class="row-title">${esc(rec.camera_name)} <span class="chip">${esc(rec.path.split("/").pop())}</span></div>
        <div class="row-sub">${fmtTs(rec.ts)} · ${fmtBytes(rec.size)}</div>
      </div>
      <div class="row-actions">
        <button class="btn small play"><svg><use href="#i-play"/></svg> Reproduzir</button>
        <a class="btn small ghost" href="${withToken(rec.url)}" download>
          <svg><use href="#i-download"/></svg> Baixar</a>
        <button class="btn small danger del"><svg><use href="#i-trash"/></svg></button>
      </div>`;
    $(".play", row).addEventListener("click", () => {
      const root = $("#modal-root");
      root.innerHTML = `
        <div class="modal-backdrop">
          <div class="modal player-modal">
            <div class="modal-head">
              <h3>${esc(rec.camera_name)} - ${esc(rec.path.split("/").pop())}</h3>
              <button class="icon-btn modal-close"><svg><use href="#i-x"/></svg></button>
            </div>
            <div class="vid-frame"><video controls autoplay src="${withToken(rec.url)}" type="video/mp4"></video></div>
          </div>
        </div>`;
      $(".modal-close", root).addEventListener("click", closeModal);
      $(".modal-backdrop", root).addEventListener("click", (ev) => {
        if (ev.target === ev.currentTarget) closeModal();
      });
    });
    $(".del", row).addEventListener("click", async () => {
      if (!confirm("Excluir esta gravação?")) return;
      await api.del(`/api/recordings?path=${encodeURIComponent(rec.path)}`);
      renderRecordings();
    });
    list.appendChild(row);
  }
}
$("#rec-filter-cam").addEventListener("change", renderRecordings);

/* ------------------------------------------------------------------- */
/*  Página Eventos                                                     */
/* ------------------------------------------------------------------- */
async function renderEvents() {
  const camSel = $("#ev-filter-cam");
  const cur = camSel.value;
  camSel.innerHTML = `<option value="">Todas as câmeras</option>` +
    [...state.cameras.values()].map((c) =>
      `<option value="${c.id}" ${String(c.id) === cur ? "selected" : ""}>${esc(c.name)}</option>`).join("");
  if (!camSel.value && cur) camSel.value = cur;

  state.evFilters = { cam: camSel.value, type: $("#ev-filter-type").value };
  const params = new URLSearchParams();
  if (camSel.value) params.set("camera_id", camSel.value);
  if (state.evFilters.type) params.set("type", state.evFilters.type);
  params.set("limit", "200");

  const events = await api.get(`/api/events?${params}`);
  $("#ev-summary").textContent = `${events.length} evento(s)`;
  const list = $("#ev-list");
  if (!events.length) {
    list.innerHTML = `<div class="empty">Nenhum evento registrado. Eventos de
      <b>movimento</b>, conexão e desconexão das câmeras aparecem aqui.</div>`;
    return;
  }
  list.innerHTML = "";
  for (const ev of events) {
    const row = document.createElement("div");
    row.className = "row-card ev-row";
    const typeChip = {
      motion: '<span class="chip orange">Movimento</span>',
      online: '<span class="chip green">Online</span>',
      offline: '<span class="chip red">Offline</span>',
    }[ev.type] || `<span class="chip">${esc(ev.type)}</span>`;
    row.innerHTML = `
      ${ev.snapshot_url
        ? `<div class="row-thumb" style="background-image:url('${withToken(ev.snapshot_url)}')"></div>`
        : '<div class="row-thumb"></div>'}
      <div class="row-main">
        <div class="row-title">${esc(ev.camera_name || "Câmera")} ${typeChip}</div>
        <div class="row-sub">${esc(ev.message || "")}</div>
        <div class="row-sub">${fmtAgo(ev.ts)} · ${fmtTs(ev.ts)}</div>
      </div>`;
    if (ev.snapshot_url) {
      row.addEventListener("click", () => {
        const root = $("#modal-root");
        root.innerHTML = `
          <div class="modal-backdrop">
            <div class="modal" style="width:min(760px,100%)">
              <div class="modal-head">
                <h3>${esc(ev.camera_name || "")} - ${esc(ev.type === "motion" ? "Movimento" : ev.type)}</h3>
                <button class="icon-btn modal-close"><svg><use href="#i-x"/></svg></button>
              </div>
              <div class="modal-body">
                <img src="${withToken(ev.snapshot_url)}" style="width:100%;border-radius:10px;display:block">
                <p style="color:var(--mut);font-size:13px;margin:10px 0 0">
                  ${esc(ev.message || "")} · ${fmtTs(ev.ts)}</p>
              </div>
            </div>
          </div>`;
        $(".modal-close", root).addEventListener("click", closeModal);
        $(".modal-backdrop", root).addEventListener("click", (e) => {
          if (e.target === e.currentTarget) closeModal();
        });
      });
    }
    list.appendChild(row);
  }
}
$("#ev-filter-cam").addEventListener("change", renderEvents);
$("#ev-filter-type").addEventListener("change", renderEvents);

/* ------------------------------------------------------------------- */
/*  Página Configurações                                               */
/* ------------------------------------------------------------------- */
async function renderSettings() {
  const [settings, health, sys] = await Promise.all([
    api.get("/api/settings"), api.get("/api/health"),
    api.get("/api/system").catch(() => null),
  ]);
  state.health = health;
  $("#demo-banner").hidden = !health.demo;
  $("#demo-tools").hidden = !health.demo;

  const sensPct = (parseFloat(settings.motion_sensitivity) * 100).toFixed(1);
  const sensSlider = $("#set-sensitivity");
  sensSlider.value = sensPct;
  $("#set-sensitivity-out").textContent = `${sensPct}%`;
  const coolSlider = $("#set-cooldown");
  coolSlider.value = settings.motion_cooldown;
  $("#set-cooldown-out").textContent = `${settings.motion_cooldown} s`;
  $("#set-retention").value = settings.retention_days;
  $("#set-webhook").value = settings.webhook_url || "";
  $("#set-tg-token").value = settings.telegram_token || "";
  $("#set-tg-chat").value = settings.telegram_chat_id || "";

  $("#server-info").innerHTML = `
    <div class="kv"><span>Versão</span><b>OrangeView v${esc(health.version)}</b></div>
    <div class="kv"><span>Tempo ligado</span><b>${fmtUptime(health.uptime)}</b></div>
    <div class="kv"><span>Câmeras online</span><b>${health.cameras_online}/${health.cameras}</b></div>
    <div class="kv"><span>ffmpeg</span><b>${health.ffmpeg ? "disponível" : "não encontrado"}</b></div>
    <div class="kv"><span>Modo demonstração</span><b>${health.demo ? "ativo" : "desativado"}</b></div>`;

  const sysEl = $("#system-info");
  if (sys) {
    const memPct = sys.memory?.total
      ? Math.round((sys.memory.used / sys.memory.total) * 100) : null;
    const diskPct = sys.disk?.total
      ? Math.round((sys.disk.used / sys.disk.total) * 100) : null;
    sysEl.innerHTML = `
      <div class="kv"><span>Sistema</span><b>${esc(sys.platform)}</b></div>
      <div class="kv"><span>Python / ffmpeg</span><b>${esc(sys.python)} / ${esc(sys.ffmpeg || "?")}</b></div>
      <div class="kv"><span>CPUs</span><b>${sys.cpu_count}</b></div>
      <div class="kv"><span>Memória</span><b>${fmtBytes(sys.memory?.used)} de ${fmtBytes(sys.memory?.total)}${memPct != null ? ` (${memPct}%)` : ""}</b></div>
      <div class="kv"><span>Disco dos dados</span><b>${fmtBytes(sys.disk?.used)} de ${fmtBytes(sys.disk?.total)}${diskPct != null ? ` (${diskPct}%)` : ""}</b></div>
      <div class="kv"><span>Gravações</span><b>${sys.recordings} arquivo(s) - ${fmtBytes(sys.recordings_size)}</b></div>
      <div class="diskbar"><div class="diskbar-fill ${diskPct > 85 ? "hot" : ""}" style="width:${diskPct || 0}%"></div></div>`;
  } else {
    sysEl.innerHTML = '<div class="kv"><span>Sistema</span><b>indisponível</b></div>';
  }

  sensSlider.oninput = () => {
    $("#set-sensitivity-out").textContent = `${parseFloat(sensSlider.value).toFixed(1)}%`;
  };
  coolSlider.oninput = () => {
    $("#set-cooldown-out").textContent = `${coolSlider.value} s`;
  };
}

$("#btn-save-settings").addEventListener("click", async () => {
  try {
    await api.post("/api/settings", {
      motion_sensitivity: parseFloat($("#set-sensitivity").value) / 100,
      motion_cooldown: parseFloat($("#set-cooldown").value),
      retention_days: parseInt($("#set-retention").value) || 7,
      webhook_url: $("#set-webhook").value.trim(),
      telegram_token: $("#set-tg-token").value.trim(),
      telegram_chat_id: $("#set-tg-chat").value.trim(),
    });
    toast("Configurações salvas", "", "ok");
  } catch (e) {
    toast("Erro ao salvar", e.message, "err");
  }
});

$("#btn-telegram-test").addEventListener("click", async (ev) => {
  const btn = ev.currentTarget;
  btn.disabled = true;
  try {
    await api.post("/api/settings", {
      telegram_token: $("#set-tg-token").value.trim(),
      telegram_chat_id: $("#set-tg-chat").value.trim(),
    });
    const res = await api.post("/api/notify/test");
    if (res.telegram === true) toast("Telegram", "mensagem de teste enviada!", "ok");
    else toast("Telegram", res.telegram_error || "falha no envio - verifique token/chat id", "err", 6000);
  } catch (e) {
    toast("Telegram", e.message, "err");
  } finally {
    btn.disabled = false;
  }
});

$("#btn-export").addEventListener("click", async () => {
  try {
    await api.download("/api/config/export", "orangeview-backup.json");
    toast("Backup", "arquivo orangeview-backup.json baixado", "ok");
  } catch (e) {
    toast("Backup", e.message, "err");
  }
});

$("#btn-import").addEventListener("click", () => {
  const input = document.createElement("input");
  input.type = "file";
  input.accept = "application/json,.json";
  input.onchange = async () => {
    const file = input.files?.[0];
    if (!file) return;
    if (!confirm("Importar câmeras do backup? (as câmeras atuais são mantidas; marque a opção abaixo para substituir tudo)")) return;
    try {
      const data = JSON.parse(await file.text());
      const replace = confirm("Substituir TODAS as câmeras atuais pelas do backup?\n\nOK = substituir tudo\nCancelar = apenas adicionar as câmeras do backup");
      const res = await api.post("/api/config/import",
        { cameras: data.cameras || [], settings: data.settings || {}, replace });
      toast("Backup restaurado", `${res.added} câmera(s) importada(s)`, "ok");
      refreshCameras();
    } catch (e) {
      toast("Backup", `falha ao importar: ${e.message}`, "err", 6000);
    }
  };
  input.click();
});

$("#btn-demo-reset").addEventListener("click", async () => {
  if (!confirm("Recriar as câmeras de demonstração? As câmeras atuais serão removidas.")) return;
  await api.post("/api/demo/seed", { reset: true });
  toast("Câmeras de demonstração recriadas", "", "ok");
  await refreshCameras();
});

/* Atualizações do aplicativo desktop (Electron). */
(function setupDesktopUpdater(){
  const checkBtn=$("#btn-check-updates"), installBtn=$("#btn-install-update"), status=$("#update-status");
  if(!checkBtn || !status) return;
  if(!window.orangeview?.isDesktop){
    checkBtn.disabled=true;
    status.textContent="Atualizações automáticas disponíveis na versão desktop instalada."; 
    return;
  }
  status.textContent="OrangeView v"+(state.health?.version||"")+" instalado."; 
  checkBtn.addEventListener("click",async()=>{
    checkBtn.disabled=true;status.textContent="Verificando atualizações…";
    try{const result=await window.orangeview.checkForUpdates();if(!result?.ok)status.textContent=result?.message||"Não foi possível iniciar a verificação.";}
    catch(error){status.textContent="Erro ao verificar: "+error.message;}
    finally{checkBtn.disabled=false;}
  });
  installBtn.addEventListener("click",async()=>{
    installBtn.disabled=true;status.textContent="Reiniciando para instalar a atualização…";
    try{await window.orangeview.installUpdate();}
    catch(error){installBtn.disabled=false;status.textContent="Falha ao iniciar instalação: "+error.message;}
  });
  window.orangeview.onUpdateStatus((data)=>{
    if(data.status==="checking")status.textContent="Consultando o servidor de atualizações…";
    else if(data.status==="available")status.textContent="Nova versão "+data.version+" encontrada. Download iniciado…";
    else if(data.status==="downloading")status.textContent="Baixando atualização: "+data.percent+"%."; 
    else if(data.status==="downloaded"){status.textContent="Atualização "+data.version+" pronta para instalar.";installBtn.hidden=false;}
    else if(data.status==="not-available")status.textContent="Você já está usando a versão mais recente (v"+(data.version||"") +").";
    else if(data.status==="error")status.textContent="Não foi possível atualizar: "+(data.message||"erro desconhecido");
  });
})();

/* ------------------------------------------------------------------- */
/*  WebSocket (eventos em tempo real)                                  */
/* ------------------------------------------------------------------- */
function connectWs() {
  const proto = location.protocol === "https:" ? "wss:" : "ws:";
  const auth = getToken() ? `?token=${encodeURIComponent(getToken())}` : "";
  const ws = new WebSocket(`${proto}//${location.host}/ws/events${auth}`);
  state.ws = ws;

  ws.onopen = () => {
    $("#ws-dot").className = "dot ok";
    $("#ws-label").textContent = "Conectado";
  };
  ws.onclose = () => {
    $("#ws-dot").className = "dot bad";
    $("#ws-label").textContent = "Reconectando…";
    setTimeout(connectWs, 3000);
  };
  ws.onerror = () => ws.close();
  ws.onmessage = (msg) => {
    let data;
    try { data = JSON.parse(msg.data); } catch { return; }

    if (data.type === "camera_status") {
      const cam = state.cameras.get(data.camera_id);
      if (cam) {
        cam.status = data.status;
        updateTileStatus(data.camera_id, data.status);
        if (data.status === "online") loadStats();
      }
      if (data.status === "error" && data.camera_name) {
        toast(data.camera_name, data.message || "sem sinal", "warn", 4000);
      }
      return;
    }

    if (data.type === "event") {
      const ev = data.event || {};
      if (ev.type === "motion") {
        toast("Movimento detectado", ev.camera_name || "", "motion");
        const tile = $(`.tile[data-cam-id="${ev.camera_id}"]`);
        if (tile) {
          tile.classList.remove("motion-pulse");
          void tile.offsetWidth;
          tile.classList.add("motion-pulse");
        }
        loadStats();
        if (state.page === "events") renderEvents();
      } else if (ev.type === "offline") {
        toast(ev.camera_name || "Câmera", "desconectou", "warn");
      } else if (ev.type === "online") {
        toast(ev.camera_name || "Câmera", "conectada", "ok");
      }
    }
  };
}

/* ------------------------------------------------------------------- */
/*  Inicialização                                                      */
/* ------------------------------------------------------------------- */
$$(".nav-item").forEach((b) =>
  b.addEventListener("click", () => setPage(b.dataset.page)));
$("#btn-refresh-dash").addEventListener("click", () => renderDashboard());

setInterval(() => {
  $("#top-clock").textContent =
    new Intl.DateTimeFormat("pt-BR", { weekday: "short", day: "2-digit",
      month: "short", hour: "2-digit", minute: "2-digit" }).format(new Date());
}, 1000);

(async function boot() {
  try {
    state.health = await api.get("/api/health");
    $("#demo-banner").hidden = !state.health.demo;
  } catch (e) {
    if (e.status === 401) { showTokenGate(); return; }
    toast("Servidor indisponível", "verifique se o OrangeView está rodando", "err", 8000);
  }
  try {
    const cams = await api.get("/api/cameras");
    state.cameras = new Map(cams.map((c) => [c.id, c]));
  } catch (e) {
    if (e.status === 401) { showTokenGate(); return; }
  }
  setPage("dashboard");
  connectWs();
})();

/* ------------------------------------------------------------------- */
/*  Portão de acesso (token do servidor)                               */
/* ------------------------------------------------------------------- */
function showTokenGate(errorMsg = "") {
  const root = $("#modal-root");
  root.innerHTML = `
    <div class="modal-backdrop gate">
      <div class="modal narrow">
        <div class="modal-head">
          <h3><svg style="width:22px;height:22px"><use href="#i-logo"/></svg> Acesso ao OrangeView</h3>
        </div>
        <div class="modal-body">
          <p style="color:var(--mut);font-size:14px;margin:0 0 14px">
            Este servidor exige um <b>token de acesso</b>. Informe o valor
            configurado no servidor (opção <code>--token</code> ou variável
            <code>ORANGEVIEW_TOKEN</code>).</p>
          <div class="form-row">
            <label>Token de acesso</label>
            <input class="input" id="gate-token" type="password"
                   placeholder="token do servidor" autofocus>
          </div>
          <div id="gate-error" class="form-note err" ${errorMsg ? "" : "hidden"}>
            ${esc(errorMsg || "")}
          </div>
        </div>
        <div class="modal-foot">
          <button class="btn primary" id="gate-ok"><svg><use href="#i-cam"/></svg> Entrar</button>
        </div>
      </div>
    </div>`;
  $("#ws-dot").className = "dot bad";
  $("#ws-label").textContent = "Bloqueado";
  const submit = () => {
    const value = $("#gate-token").value.trim();
    if (!value) return;
    setToken(value);
    location.reload();
  };
  $("#gate-ok").addEventListener("click", submit);
  $("#gate-token").addEventListener("keydown", (ev) => {
    if (ev.key === "Enter") submit();
  });
  $("#gate-token").focus();
}
