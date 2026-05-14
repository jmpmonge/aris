const BASE = "http://127.0.0.1:8000";
const API_MESSAGE = `${BASE}/message`;
const API_HISTORY = `${BASE}/history`;
const API_NOTES = `${BASE}/notes`;
const API_TASKS = `${BASE}/tasks`;
const API_EVENTS = `${BASE}/events`;

const THINKING_MSG = "ARIS está pensando...";
const HISTORY_LOADING_MSG = "Cargando historial…";
const NOTES_LOADING_MSG = "Cargando notas…";
const TASKS_LOADING_MSG = "Cargando tareas…";
const EVENTS_LOADING_MSG = "Cargando eventos…";
const UI_HINT_CONFIRM_RESCUE = "confirm_rescue";
const LISTENING_MSG = "Escuchando...";
const VOICE_UNSUPPORTED_MSG =
  "Tu navegador no permite entrada de voz en este momento.";

const msg = document.getElementById("msg");
const contextualActionBtn = document.getElementById("contextual-action-btn");
const tabHome = document.getElementById("tab-home");
const tabNotes = document.getElementById("tab-notes");
const tabTasks = document.getElementById("tab-tasks");
const tabEvents = document.getElementById("tab-events");
const secondaryStack = document.getElementById("secondary-panels");
const historyOut = document.getElementById("history-out");
const notesOut = document.getElementById("notes-out");
const tasksOut = document.getElementById("tasks-out");
const eventsOut = document.getElementById("events-out");
const tasksFeedback = document.getElementById("tasks-feedback");
const notesFeedback = document.getElementById("notes-feedback");
const pendingConfirm = document.getElementById("pending-confirm");
const pendingSaveBtn = document.getElementById("pending-save-btn");
const pendingCancelBtn = document.getElementById("pending-cancel-btn");
const appStatusEl = document.getElementById("app-status");
const appStatusLabel = document.getElementById("app-status-label");
const greetingCard = document.getElementById("greeting-card");
const greetingTitle = document.getElementById("greeting-title");
const chatRecentScroll = document.getElementById("chat-recent-scroll");
const chatRecentList = document.getElementById("chat-recent-list");
const todayEventsEl = document.getElementById("today-events");
const todayTasksEl = document.getElementById("today-tasks");
const firstVisitHint = document.getElementById("first-visit-hint");
const composerInputWrap = document.getElementById("composer-input-wrap");

const panelEls = {
  history: document.getElementById("panel-history"),
  notes: document.getElementById("panel-notes"),
  tasks: document.getElementById("panel-tasks"),
  events: document.getElementById("panel-events"),
};

const TODAY_MAX = 6;
/** @type {"text" | "voice"} */
let lastInputMode = "text";
let ttsUnsupportedLogged = false;
let isSubmitting = false;
let activeRecognition = null;
let micCancelledByUser = false;
/** @type {HTMLElement[]} */
let pendingExchangeNodes = [];
/** @type {HTMLElement | null} */
let voiceStatusTurnEl = null;

function setAppStatus(mode) {
  if (!appStatusEl || !appStatusLabel) {
    return;
  }
  appStatusEl.classList.remove(
    "app-status--idle",
    "app-status--listening",
    "app-status--busy",
    "app-status--confirm"
  );
  if (mode === "listening") {
    appStatusEl.classList.add("app-status--listening");
    appStatusLabel.textContent = "Escuchando";
  } else if (mode === "busy") {
    appStatusEl.classList.add("app-status--busy");
    appStatusLabel.textContent = "Procesando";
  } else if (mode === "confirm") {
    appStatusEl.classList.add("app-status--confirm");
    appStatusLabel.textContent = "Confirma";
  } else {
    appStatusEl.classList.add("app-status--idle");
    appStatusLabel.textContent = "Listo";
  }
}

function refreshHeaderStatusAfterMicOrPending() {
  if (pendingConfirm && !pendingConfirm.hidden) {
    setAppStatus("confirm");
  } else {
    setAppStatus("idle");
  }
}

function setBottomNavActive(tab) {
  document.querySelectorAll(".app-tab").forEach((btn) => {
    const id = btn.getAttribute("data-tab");
    btn.classList.toggle("is-active", id === tab);
  });
}

function showHomeView() {
  if (secondaryStack) {
    secondaryStack.hidden = true;
  }
  setBottomNavActive("home");
}

function showPanel(name) {
  for (const [key, el] of Object.entries(panelEls)) {
    if (!el) {
      continue;
    }
    const on = key === name;
    el.hidden = !on;
    el.classList.toggle("secondary-panel--hidden", !on);
  }
}

function initGreeting() {
  const h = new Date().getHours();
  let period = "morning";
  let greet = "Buenos días, José";
  if (h >= 12 && h < 20) {
    period = "afternoon";
    greet = "Buenas tardes, José";
  } else if (h >= 20 || h < 5) {
    period = "evening";
    greet = "Buenas noches, José";
  }
  if (greetingCard) {
    greetingCard.setAttribute("data-period", period);
  }
  if (greetingTitle) {
    greetingTitle.textContent = greet;
  }
}

function initFirstVisitHint() {
  if (!firstVisitHint) {
    return;
  }
  try {
    if (!window.localStorage.getItem("aris_tip_seen")) {
      firstVisitHint.hidden = false;
    }
  } catch {
    firstVisitHint.hidden = false;
  }
  const dismiss = () => {
    firstVisitHint.hidden = true;
    try {
      window.localStorage.setItem("aris_tip_seen", "1");
    } catch {
      /* ignore */
    }
    document.removeEventListener("pointerdown", dismiss, true);
  };
  document.addEventListener("pointerdown", dismiss, true);
  window.setTimeout(dismiss, 14000);
}

function renderTodayEvents(items) {
  if (!todayEventsEl) {
    return;
  }
  todayEventsEl.textContent = "";
  if (!Array.isArray(items) || items.length === 0) {
    todayEventsEl.textContent = "Nada programado.";
    return;
  }
  const ul = document.createElement("ul");
  const rows = items.slice().reverse().slice(0, TODAY_MAX);
  for (const ev of rows) {
    const li = document.createElement("li");
    li.textContent = ev.title ?? "—";
    ul.appendChild(li);
  }
  todayEventsEl.appendChild(ul);
}

function renderTodayTasks(items) {
  if (!todayTasksEl) {
    return;
  }
  todayTasksEl.textContent = "";
  if (!Array.isArray(items) || items.length === 0) {
    todayTasksEl.textContent = "Sin tareas.";
    return;
  }
  const pend = items.filter((t) => !t.completed).slice().reverse();
  const rows = (pend.length ? pend : items.slice().reverse()).slice(
    0,
    TODAY_MAX
  );
  const ul = document.createElement("ul");
  for (const task of rows) {
    const li = document.createElement("li");
    if (task.completed) {
      li.classList.add("today-task--done");
    }
    li.textContent = task.title ?? "—";
    ul.appendChild(li);
  }
  todayTasksEl.appendChild(ul);
}

async function refreshTodayPanel() {
  if (!todayEventsEl || !todayTasksEl) {
    return;
  }
  todayEventsEl.textContent = "…";
  todayTasksEl.textContent = "…";
  try {
    const [re, rt] = await Promise.all([
      fetch(API_EVENTS, { cache: "no-store" }),
      fetch(API_TASKS, { cache: "no-store" }),
    ]);
    const events = re.ok ? await re.json() : [];
    const tasks = rt.ok ? await rt.json() : [];
    renderTodayEvents(events);
    renderTodayTasks(tasks);
  } catch {
    todayEventsEl.textContent = "—";
    todayTasksEl.textContent = "—";
  }
}

function syncContextualActionBtn() {
  if (!composerInputWrap || !msg || !contextualActionBtn) {
    return;
  }
  const listening = contextualActionBtn.classList.contains("is-listening");
  const has = (msg.value || "").trim().length > 0;
  composerInputWrap.classList.toggle("composer-input-wrap--empty", !has);
  const showSend = has && !listening;
  contextualActionBtn.classList.toggle("contextual-action-btn--send", showSend);
  contextualActionBtn.classList.toggle("contextual-action-btn--mic", !showSend);
  contextualActionBtn.setAttribute("aria-label", showSend ? "Enviar" : "Hablar");
}

function formatDate(iso) {
  if (!iso) return "—";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleString("es-ES", {
    dateStyle: "short",
    timeStyle: "short",
  });
}

function eventTargetElement(event) {
  const t = event.target;
  if (t instanceof Element) {
    return t;
  }
  if (t && t.parentElement instanceof Element) {
    return t.parentElement;
  }
  return null;
}

async function httpErrorDetail(res, fallbackPrefix) {
  let raw = "";
  try {
    raw = await res.text();
  } catch (err) {
    console.error("No se pudo leer el cuerpo de la respuesta de error", err);
    return `${fallbackPrefix} (${res.status}).`;
  }
  let msg = `${fallbackPrefix} (${res.status}).`;
  const trimmed = raw.trim();
  if (trimmed) {
    try {
      const j = JSON.parse(trimmed);
      if (typeof j.detail === "string") {
        msg = j.detail;
      } else if (Array.isArray(j.detail)) {
        msg = j.detail
          .map((item) =>
            item && typeof item === "object" && "msg" in item
              ? String(/** @type {{ msg?: unknown }} */ (item).msg ?? "")
              : JSON.stringify(item)
          )
          .join("; ");
      } else {
        msg = trimmed.slice(0, 300);
      }
    } catch {
      msg = trimmed.slice(0, 300);
    }
  }
  console.error("Respuesta HTTP de error", res.status, trimmed || "(vacía)");
  return msg;
}

/**
 * @param {string} text
 * @returns {HTMLElement}
 */
function makeRecentUserTurn(text) {
  const wrap = document.createElement("div");
  wrap.className = "chat-thread__turn chat-thread__turn--user";
  const lab = document.createElement("span");
  lab.className = "chat-thread__label";
  lab.textContent = "Tú";
  const p = document.createElement("p");
  p.className = "chat-snippet__user";
  p.textContent = text;
  wrap.appendChild(lab);
  wrap.appendChild(p);
  return wrap;
}

/**
 * @param {string} text
 * @param {{ isLoading?: boolean, isTransient?: boolean }=} opts
 * @returns {HTMLElement}
 */
function makeRecentArisTurn(text, opts) {
  const isLoading = opts && opts.isLoading;
  const isTransient = opts && opts.isTransient;
  const wrap = document.createElement("div");
  wrap.className =
    "chat-thread__turn chat-thread__turn--aris" +
    (isTransient ? " chat-snippet--transient" : "");
  const lab = document.createElement("span");
  lab.className = "chat-thread__label";
  lab.textContent = "ARIS";
  const body = document.createElement("div");
  body.className = "response-body chat-snippet__aris";
  body.textContent = text;
  if (isLoading) {
    body.classList.add("is-loading");
  }
  wrap.appendChild(lab);
  wrap.appendChild(body);
  return wrap;
}

function scrollRecentToBottom() {
  if (!chatRecentScroll) {
    return;
  }
  requestAnimationFrame(() => {
    chatRecentScroll.scrollTop = chatRecentScroll.scrollHeight;
  });
}

function clearPendingExchange() {
  for (const n of pendingExchangeNodes) {
    if (n.parentNode) {
      n.parentNode.removeChild(n);
    }
  }
  pendingExchangeNodes = [];
}

function pushPendingExchange(userText) {
  if (!chatRecentList) {
    return;
  }
  clearPendingExchange();
  const u = makeRecentUserTurn(userText);
  const a = makeRecentArisTurn(THINKING_MSG, { isLoading: true });
  chatRecentList.appendChild(u);
  chatRecentList.appendChild(a);
  pendingExchangeNodes = [u, a];
  scrollRecentToBottom();
}

function clearVoiceStatusTurn() {
  if (voiceStatusTurnEl && voiceStatusTurnEl.parentNode) {
    voiceStatusTurnEl.parentNode.removeChild(voiceStatusTurnEl);
  }
  voiceStatusTurnEl = null;
}

function setVoiceStatusTurn(message) {
  if (!chatRecentList) {
    return;
  }
  clearVoiceStatusTurn();
  voiceStatusTurnEl = makeRecentArisTurn(message, { isTransient: true });
  chatRecentList.appendChild(voiceStatusTurnEl);
  scrollRecentToBottom();
}

function showRecentHint(message) {
  if (!chatRecentList) {
    return;
  }
  const turn = makeRecentArisTurn(message, { isTransient: true });
  chatRecentList.appendChild(turn);
  scrollRecentToBottom();
  window.setTimeout(() => {
    if (turn.parentNode) {
      turn.parentNode.removeChild(turn);
    }
  }, 4200);
}

function renderRecentFromHistory(items) {
  if (!chatRecentList) {
    return;
  }
  clearVoiceStatusTurn();
  clearPendingExchange();
  chatRecentList.replaceChildren();
  if (!Array.isArray(items) || items.length === 0) {
    chatRecentList.appendChild(makeRecentUserTurn(""));
    chatRecentList.appendChild(makeRecentArisTurn(""));
    scrollRecentToBottom();
    return;
  }
  for (const row of items) {
    chatRecentList.appendChild(makeRecentUserTurn(row.user_text ?? ""));
    chatRecentList.appendChild(makeRecentArisTurn(row.assistant_text ?? ""));
  }
  scrollRecentToBottom();
}

async function refreshRecentThread() {
  const res = await fetch(API_HISTORY, { cache: "no-store" });
  if (!res.ok) {
    throw new Error(`HTTP ${res.status}`);
  }
  const items = await res.json();
  renderRecentFromHistory(items);
}

function setPendingArisError(message) {
  if (pendingExchangeNodes.length < 2) {
    return;
  }
  const arisTurn = pendingExchangeNodes[1];
  const body = arisTurn.querySelector(".chat-snippet__aris");
  if (body) {
    body.textContent = message;
    body.classList.remove("is-loading");
  }
}

function renderHistory(items) {
  historyOut.textContent = "";
  if (!Array.isArray(items) || items.length === 0) {
    const p = document.createElement("p");
    p.className = "history-empty";
    p.textContent = "Todavía no hay historial.";
    historyOut.appendChild(p);
    return;
  }

  const ul = document.createElement("ul");
  ul.className = "history-list";
  const rows = items.slice().reverse();

  for (const row of rows) {
    const li = document.createElement("li");
    li.className = "history-item";

    const meta = document.createElement("div");
    meta.className = "history-item-meta";
    const timeEl = document.createElement("time");
    timeEl.className = "history-date";
    const raw = row.created_at ?? "";
    if (raw) {
      timeEl.setAttribute("datetime", raw);
    }
    timeEl.textContent = formatDate(raw);
    const pill = document.createElement("span");
    pill.className = "history-intent";
    pill.textContent = row.intent_type ?? "—";
    meta.appendChild(timeEl);
    meta.appendChild(pill);

    const userWrap = document.createElement("div");
    userWrap.className = "history-msg history-msg--user";
    const userLab = document.createElement("span");
    userLab.className = "history-msg-label";
    userLab.textContent = "Tú";
    const userText = document.createElement("p");
    userText.className = "history-msg-text";
    userText.textContent = row.user_text ?? "";
    userWrap.appendChild(userLab);
    userWrap.appendChild(userText);

    const arisWrap = document.createElement("div");
    arisWrap.className = "history-msg history-msg--aris";
    const arisLab = document.createElement("span");
    arisLab.className = "history-msg-label";
    arisLab.textContent = "ARIS";
    const arisText = document.createElement("p");
    arisText.className = "history-msg-text";
    arisText.textContent = row.assistant_text ?? "";
    arisWrap.appendChild(arisLab);
    arisWrap.appendChild(arisText);

    li.appendChild(meta);
    li.appendChild(userWrap);
    li.appendChild(arisWrap);
    ul.appendChild(li);
  }
  historyOut.appendChild(ul);
}

function renderNotes(items) {
  notesOut.textContent = "";
  if (!Array.isArray(items) || items.length === 0) {
    const p = document.createElement("p");
    p.className = "history-empty";
    p.textContent = "Todavía no hay notas.";
    notesOut.appendChild(p);
    return;
  }

  const ul = document.createElement("ul");
  ul.className = "data-list notes-list";
  const rows = items.slice().reverse();

  for (const note of rows) {
    const li = document.createElement("li");
    li.className = "data-list-item note-item";

    const contentEl = document.createElement("p");
    contentEl.className = "note-content";
    contentEl.textContent = note.content ?? "";

    const timeEl = document.createElement("time");
    timeEl.className = "note-meta-date";
    const raw = note.created_at ?? "";
    if (raw) {
      timeEl.setAttribute("datetime", raw);
    }
    timeEl.textContent = formatDate(raw);

    li.appendChild(contentEl);
    li.appendChild(timeEl);

    const noteId = note.id != null ? String(note.id) : "";
    if (noteId) {
      const actions = document.createElement("div");
      actions.className = "note-actions";
      const editBtn = document.createElement("button");
      editBtn.type = "button";
      editBtn.className = "note-edit-btn";
      editBtn.textContent = "Editar";
      editBtn.setAttribute("data-note-id", noteId);
      actions.appendChild(editBtn);
      const delBtn = document.createElement("button");
      delBtn.type = "button";
      delBtn.className = "note-delete-btn";
      delBtn.textContent = "Borrar";
      delBtn.setAttribute("data-note-id", noteId);
      actions.appendChild(delBtn);
      li.appendChild(actions);
    }

    ul.appendChild(li);
  }
  notesOut.appendChild(ul);
}

function taskStatusLabel(completed) {
  return completed ? "Completada" : "Pendiente";
}

function renderEvents(items) {
  eventsOut.textContent = "";
  if (!Array.isArray(items) || items.length === 0) {
    const p = document.createElement("p");
    p.className = "history-empty";
    p.textContent = "Todavía no hay eventos.";
    eventsOut.appendChild(p);
    return;
  }

  const ul = document.createElement("ul");
  ul.className = "data-list events-list";
  const rows = items.slice().reverse();

  for (const ev of rows) {
    const li = document.createElement("li");
    li.className = "data-list-item event-item";

    const titleEl = document.createElement("p");
    titleEl.className = "event-title-line";
    titleEl.textContent = ev.title ?? "";

    const timeEl = document.createElement("time");
    timeEl.className = "event-meta-date";
    const raw = ev.created_at ?? "";
    if (raw) {
      timeEl.setAttribute("datetime", raw);
    }
    timeEl.textContent = formatDate(raw);

    li.appendChild(titleEl);
    li.appendChild(timeEl);
    ul.appendChild(li);
  }
  eventsOut.appendChild(ul);
}

function renderTasks(items) {
  tasksOut.textContent = "";
  if (!Array.isArray(items) || items.length === 0) {
    const p = document.createElement("p");
    p.className = "history-empty";
    p.textContent = "Todavía no hay tareas.";
    tasksOut.appendChild(p);
    return;
  }

  const ul = document.createElement("ul");
  ul.className = "data-list tasks-list";
  const rows = items.slice().reverse();

  for (const task of rows) {
    const li = document.createElement("li");
    const done = !!task.completed;
    li.className = done
      ? "data-list-item task-item task-item--done"
      : "data-list-item task-item";

    const titleEl = document.createElement("p");
    titleEl.className = "task-title-line";
    titleEl.textContent = task.title ?? "";

    const meta = document.createElement("div");
    meta.className = "task-meta";

    const statusEl = document.createElement("span");
    statusEl.className = done
      ? "task-status task-status--done"
      : "task-status task-status--pending";
    statusEl.textContent = taskStatusLabel(done);

    const timeEl = document.createElement("time");
    timeEl.className = "task-meta-date";
    const raw = task.created_at ?? "";
    if (raw) {
      timeEl.setAttribute("datetime", raw);
    }
    timeEl.textContent = formatDate(raw);

    meta.appendChild(statusEl);
    meta.appendChild(timeEl);

    li.appendChild(titleEl);
    li.appendChild(meta);

    const taskId = task.id != null ? String(task.id) : "";
    if (taskId) {
      const actions = document.createElement("div");
      actions.className = "task-actions";
      if (!done) {
        const btn = document.createElement("button");
        btn.type = "button";
        btn.className = "task-complete-btn";
        btn.textContent = "Completar";
        btn.setAttribute("data-task-id", taskId);
        actions.appendChild(btn);
      }
      const editBtn = document.createElement("button");
      editBtn.type = "button";
      editBtn.className = "task-edit-btn";
      editBtn.textContent = "Editar";
      editBtn.setAttribute("data-task-id", taskId);
      actions.appendChild(editBtn);
      const delBtn = document.createElement("button");
      delBtn.type = "button";
      delBtn.className = "task-delete-btn";
      delBtn.textContent = "Borrar";
      delBtn.setAttribute("data-task-id", taskId);
      actions.appendChild(delBtn);
      li.appendChild(actions);
    }

    ul.appendChild(li);
  }
  tasksOut.appendChild(ul);
}

function canUseSpeechSynthesis() {
  return typeof window.speechSynthesis !== "undefined" && window.speechSynthesis;
}

function pickSpanishVoice() {
  if (!canUseSpeechSynthesis()) {
    return null;
  }
  const voices = window.speechSynthesis.getVoices();
  const es = voices.find(
    (v) => v.lang && v.lang.toLowerCase().startsWith("es")
  );
  return es || null;
}

function noopUtteranceHook() {}

function stopSpeechOutput() {
  if (canUseSpeechSynthesis()) {
    window.speechSynthesis.cancel();
  }
}

function speakArisReply(text) {
  if (lastInputMode !== "voice") {
    return;
  }
  if (!canUseSpeechSynthesis()) {
    if (!ttsUnsupportedLogged) {
      ttsUnsupportedLogged = true;
      console.info(
        "[ARIS] speechSynthesis no disponible; se omite la lectura automática de respuestas."
      );
    }
    return;
  }
  const plain = String(text || "").trim();
  if (!plain) {
    return;
  }

  stopSpeechOutput();

  const syn = window.speechSynthesis;
  const u = new SpeechSynthesisUtterance(plain);
  u.lang = "es-ES";
  const voice = pickSpanishVoice();
  if (voice) {
    u.voice = voice;
  }
  u.onstart = noopUtteranceHook;
  u.onend = noopUtteranceHook;
  u.onerror = noopUtteranceHook;

  syn.speak(u);
}

if (canUseSpeechSynthesis()) {
  window.speechSynthesis.getVoices();
}

function hidePendingConfirmCard() {
  if (!pendingConfirm) {
    return;
  }
  pendingConfirm.hidden = true;
  pendingConfirm.setAttribute("aria-hidden", "true");
  if (contextualActionBtn && contextualActionBtn.classList.contains("is-listening")) {
    setAppStatus("listening");
  } else {
    setAppStatus("idle");
  }
}

function syncConfirmRescueFromPayload(payload) {
  if (!pendingConfirm) {
    return;
  }
  const hint =
    payload && typeof payload.ui_hint === "string" ? payload.ui_hint : null;
  if (hint === UI_HINT_CONFIRM_RESCUE) {
    pendingConfirm.hidden = false;
    pendingConfirm.setAttribute("aria-hidden", "false");
    setAppStatus("confirm");
  } else {
    pendingConfirm.hidden = true;
    pendingConfirm.setAttribute("aria-hidden", "true");
    if (contextualActionBtn && contextualActionBtn.classList.contains("is-listening")) {
      setAppStatus("listening");
    } else {
      setAppStatus("idle");
    }
  }
}

async function submitMessageWithText(text, opts) {
  const trimmed = (text || "").trim();
  if (!trimmed) {
    showRecentHint("Escribe un mensaje antes de enviar.");
    return;
  }

  clearVoiceStatusTurn();

  const mode = opts && opts.setInputMode;
  if (mode === "voice") {
    lastInputMode = "voice";
  } else if (mode === "text") {
    lastInputMode = "text";
  }

  isSubmitting = true;
  setAppStatus("busy");
  pushPendingExchange(trimmed);
  if (contextualActionBtn) {
    contextualActionBtn.disabled = true;
  }
  if (pendingSaveBtn) {
    pendingSaveBtn.disabled = true;
  }
  if (pendingCancelBtn) {
    pendingCancelBtn.disabled = true;
  }

  try {
    const res = await fetch(API_MESSAGE, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text: trimmed }),
    });

    if (!res.ok) {
      throw new Error(`HTTP ${res.status}`);
    }

    const data = await res.json();
    const reply =
      data.text != null ? String(data.text) : JSON.stringify(data);
    speakArisReply(reply);
    syncConfirmRescueFromPayload(data);
    refreshTodayPanel();
    msg.value = "";
    syncContextualActionBtn();
    try {
      await refreshRecentThread();
    } catch (histErr) {
      console.error("Historial no actualizado tras enviar mensaje", histErr);
      clearPendingExchange();
      if (chatRecentList) {
        chatRecentList.appendChild(makeRecentUserTurn(trimmed));
        chatRecentList.appendChild(makeRecentArisTurn(reply));
        scrollRecentToBottom();
      }
    }
  } catch (e) {
    setPendingArisError(
      "No se pudo contactar con el servidor. ¿Está el backend en http://127.0.0.1:8000?"
    );
    hidePendingConfirmCard();
  } finally {
    if (contextualActionBtn) {
      contextualActionBtn.disabled = false;
    }
    syncContextualActionBtn();
    if (pendingSaveBtn) {
      pendingSaveBtn.disabled = false;
    }
    if (pendingCancelBtn) {
      pendingCancelBtn.disabled = false;
    }
    isSubmitting = false;
    if (pendingConfirm && !pendingConfirm.hidden) {
      setAppStatus("confirm");
    } else if (
      !contextualActionBtn ||
      !contextualActionBtn.classList.contains("is-listening")
    ) {
      setAppStatus("idle");
    }
  }
}

async function submitMessage() {
  await submitMessageWithText(msg.value, { setInputMode: "text" });
}

function speechErrorMessage(code) {
  if (code === "not-allowed") return "Permiso de micrófono denegado.";
  if (code === "no-speech") return "No se detectó voz. Prueba de nuevo.";
  if (code === "audio-capture") return "No se pudo acceder al micrófono.";
  if (code === "network") return "Error de red en el reconocimiento.";
  if (code === "aborted") return "Escucha cancelada.";
  return "Error de voz. Prueba de nuevo.";
}

function finishListening() {
  if (!contextualActionBtn) {
    return;
  }
  contextualActionBtn.classList.remove("is-listening");
  if (!isSubmitting) {
    contextualActionBtn.disabled = false;
  }
  syncContextualActionBtn();
  refreshHeaderStatusAfterMicOrPending();
}

function runSpeechRecognition() {
  if (!contextualActionBtn) {
    return;
  }
  const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
  if (!SR) {
    setVoiceStatusTurn(VOICE_UNSUPPORTED_MSG);
    hidePendingConfirmCard();
    return;
  }

  if (activeRecognition) {
    micCancelledByUser = true;
    try {
      activeRecognition.abort();
    } catch (e) {
      /* ignore */
    }
    activeRecognition = null;
    finishListening();
    setVoiceStatusTurn("Escucha detenida.");
    hidePendingConfirmCard();
    return;
  }

  const recognition = new SR();
  activeRecognition = recognition;
  recognition.lang = "es-ES";
  recognition.interimResults = false;
  recognition.continuous = false;
  recognition.maxAlternatives = 1;

  setVoiceStatusTurn(LISTENING_MSG);
  setAppStatus("listening");
  contextualActionBtn.classList.add("is-listening");
  contextualActionBtn.disabled = true;
  syncContextualActionBtn();

  recognition.onresult = (event) => {
    let said = "";
    for (let i = event.resultIndex; i < event.results.length; i += 1) {
      said += event.results[i][0].transcript;
    }
    said = said.trim();
    msg.value = said;
    syncContextualActionBtn();
    if (said) {
      void submitMessageWithText(said, { setInputMode: "voice" });
    } else {
      showRecentHint("No se entendió nada. Habla de nuevo.");
      hidePendingConfirmCard();
    }
  };

  recognition.onerror = (event) => {
    activeRecognition = null;
    const code = event.error || "";
    if (code === "aborted" && micCancelledByUser) {
      micCancelledByUser = false;
      finishListening();
      return;
    }
    micCancelledByUser = false;
    setVoiceStatusTurn(speechErrorMessage(code));
    hidePendingConfirmCard();
    finishListening();
  };

  recognition.onend = () => {
    activeRecognition = null;
    finishListening();
  };

  try {
    recognition.start();
  } catch (e) {
    activeRecognition = null;
    setVoiceStatusTurn(VOICE_UNSUPPORTED_MSG);
    hidePendingConfirmCard();
    finishListening();
  }
}

if (contextualActionBtn) {
  contextualActionBtn.addEventListener("click", () => {
    if (contextualActionBtn.disabled) {
      return;
    }
    const has = (msg.value || "").trim().length > 0;
    if (has) {
      submitMessage();
    } else {
      runSpeechRecognition();
    }
  });
}

if (msg) {
  msg.addEventListener("input", syncContextualActionBtn);
  msg.addEventListener("keydown", (e) => {
    if (e.key !== "Enter" || e.shiftKey) {
      return;
    }
    if ((msg.value || "").trim().length === 0) {
      return;
    }
    e.preventDefault();
    submitMessage();
  });
}

if (pendingSaveBtn) {
  pendingSaveBtn.addEventListener("click", async () => {
    hidePendingConfirmCard();
    msg.value = "sí";
    await submitMessageWithText("sí");
  });
}

if (pendingCancelBtn) {
  pendingCancelBtn.addEventListener("click", async () => {
    hidePendingConfirmCard();
    msg.value = "no";
    await submitMessageWithText("no");
  });
}

async function loadNotesList() {
  notesOut.textContent = NOTES_LOADING_MSG;

  try {
    const res = await fetch(API_NOTES, { cache: "no-store" });
    if (!res.ok) {
      throw new Error(`HTTP ${res.status}`);
    }
    const items = await res.json();
    renderNotes(items);
  } catch (e) {
    notesOut.textContent =
      "No se pudieron cargar las notas. ¿Está el backend en http://127.0.0.1:8000?";
  }
}

function setNotesFeedback(text, clearAfterMs) {
  if (!notesFeedback) {
    return;
  }
  notesFeedback.textContent = text || "";
  if (clearAfterMs && text) {
    window.setTimeout(() => {
      if (notesFeedback.textContent === text) {
        notesFeedback.textContent = "";
      }
    }, clearAfterMs);
  }
}

if (tabHome) {
  tabHome.addEventListener("click", () => {
    showHomeView();
  });
}

if (tabNotes) {
  tabNotes.addEventListener("click", () => {
    if (secondaryStack) {
      secondaryStack.hidden = false;
    }
    showPanel("notes");
    setBottomNavActive("notes");
    loadNotesList();
  });
}

if (tabTasks) {
  tabTasks.addEventListener("click", () => {
    if (secondaryStack) {
      secondaryStack.hidden = false;
    }
    showPanel("tasks");
    setBottomNavActive("tasks");
    loadTasksList();
  });
}

if (tabEvents) {
  tabEvents.addEventListener("click", () => {
    if (secondaryStack) {
      secondaryStack.hidden = false;
    }
    showPanel("events");
    setBottomNavActive("events");
    loadEventsList();
  });
}

notesOut.addEventListener("click", async (e) => {
  const from = eventTargetElement(e);
  if (!from) {
    return;
  }
  const editBtn = from.closest("button.note-edit-btn");
  if (editBtn) {
    const noteId = editBtn.getAttribute("data-note-id");
    if (!noteId) {
      return;
    }
    const li = editBtn.closest("li.note-item");
    const contentEl = li ? li.querySelector(".note-content") : null;
    const current = contentEl ? contentEl.textContent : "";
    const next = window.prompt("Nuevo contenido de la nota:", current);
    if (next === null) {
      return;
    }
    const trimmed = String(next).trim();
    if (!trimmed) {
      setNotesFeedback("El texto no puede estar vacío.", 4000);
      return;
    }
    editBtn.disabled = true;
    const url = `${BASE}/notes/${encodeURIComponent(noteId)}`;
    try {
      const res = await fetch(url, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ content: trimmed }),
      });
      if (!res.ok) {
        const errMsg = await httpErrorDetail(res, "No se pudo guardar la nota");
        setNotesFeedback(errMsg, 5000);
        editBtn.disabled = false;
        return;
      }
      setNotesFeedback("Nota actualizada.", 3500);
      await loadNotesList();
    } catch (err) {
      console.error("Error de red al guardar nota", err);
      setNotesFeedback("Error de red al guardar.", 4000);
      editBtn.disabled = false;
    }
    return;
  }

  const btn = from.closest("button.note-delete-btn");
  if (!btn) {
    return;
  }
  const noteId = btn.getAttribute("data-note-id");
  if (!noteId) {
    return;
  }
  btn.disabled = true;
  const url = `${BASE}/notes/${encodeURIComponent(noteId)}`;
  try {
    const res = await fetch(url, { method: "DELETE" });
    if (!res.ok) {
      setNotesFeedback(
        res.status === 404 ? "Nota no encontrada." : "No se pudo borrar la nota.",
        4000
      );
      btn.disabled = false;
      return;
    }
    setNotesFeedback("Nota borrada.", 3500);
    await loadNotesList();
  } catch (err) {
    setNotesFeedback("Error de red al borrar.", 4000);
    btn.disabled = false;
  }
});

async function loadTasksList() {
  tasksOut.textContent = TASKS_LOADING_MSG;

  try {
    const res = await fetch(API_TASKS, { cache: "no-store" });
    if (!res.ok) {
      throw new Error(`HTTP ${res.status}`);
    }
    const items = await res.json();
    renderTasks(items);
    refreshTodayPanel();
  } catch (e) {
    tasksOut.textContent =
      "No se pudieron cargar las tareas. ¿Está el backend en http://127.0.0.1:8000?";
  }
}

function setTasksFeedback(text, clearAfterMs) {
  if (!tasksFeedback) {
    return;
  }
  tasksFeedback.textContent = text || "";
  if (clearAfterMs && text) {
    window.setTimeout(() => {
      if (tasksFeedback.textContent === text) {
        tasksFeedback.textContent = "";
      }
    }, clearAfterMs);
  }
}

async function loadEventsList() {
  eventsOut.textContent = EVENTS_LOADING_MSG;

  try {
    const res = await fetch(API_EVENTS, { cache: "no-store" });
    if (!res.ok) {
      throw new Error(`HTTP ${res.status}`);
    }
    const items = await res.json();
    renderEvents(items);
    refreshTodayPanel();
  } catch (e) {
    eventsOut.textContent =
      "No se pudieron cargar los eventos. ¿Está el backend en http://127.0.0.1:8000?";
  }
}

tasksOut.addEventListener("click", async (e) => {
  const from = eventTargetElement(e);
  if (!from) {
    return;
  }
  const editTaskBtn = from.closest("button.task-edit-btn");
  if (editTaskBtn) {
    const taskIdEdit = editTaskBtn.getAttribute("data-task-id");
    if (!taskIdEdit) {
      return;
    }
    const liEdit = editTaskBtn.closest("li.task-item");
    const titleLine = liEdit ? liEdit.querySelector(".task-title-line") : null;
    const currentTitle = titleLine ? titleLine.textContent : "";
    const nextTitle = window.prompt("Nuevo título de la tarea:", currentTitle);
    if (nextTitle === null) {
      return;
    }
    const trimmedTitle = String(nextTitle).trim();
    if (!trimmedTitle) {
      setTasksFeedback("El título no puede estar vacío.", 4000);
      return;
    }
    editTaskBtn.disabled = true;
    const patchUrl = `${BASE}/tasks/${encodeURIComponent(taskIdEdit)}`;
    try {
      const patchRes = await fetch(patchUrl, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ title: trimmedTitle }),
      });
      if (!patchRes.ok) {
        const errMsg = await httpErrorDetail(
          patchRes,
          "No se pudo guardar la tarea"
        );
        setTasksFeedback(errMsg, 5000);
        editTaskBtn.disabled = false;
        return;
      }
      setTasksFeedback("Tarea actualizada.", 3500);
      await loadTasksList();
    } catch (err) {
      console.error("Error de red al guardar tarea", err);
      setTasksFeedback("Error de red al guardar.", 4000);
      editTaskBtn.disabled = false;
    }
    return;
  }

  const deleteBtn = from.closest("button.task-delete-btn");
  if (deleteBtn) {
    const taskIdDel = deleteBtn.getAttribute("data-task-id");
    if (!taskIdDel) {
      return;
    }
    deleteBtn.disabled = true;
    const delUrl = `${BASE}/tasks/${encodeURIComponent(taskIdDel)}`;
    try {
      const delRes = await fetch(delUrl, { method: "DELETE" });
      if (!delRes.ok) {
        setTasksFeedback(
          delRes.status === 404
            ? "Tarea no encontrada."
            : "No se pudo borrar la tarea.",
          4000
        );
        deleteBtn.disabled = false;
        return;
      }
      setTasksFeedback("Tarea borrada.", 3500);
      await loadTasksList();
    } catch (err) {
      setTasksFeedback("Error de red al borrar.", 4000);
      deleteBtn.disabled = false;
    }
    return;
  }

  const btn = from.closest("button.task-complete-btn");
  if (!btn) {
    return;
  }
  const taskId = btn.getAttribute("data-task-id");
  if (!taskId) {
    return;
  }
  btn.disabled = true;
  const url = `${BASE}/tasks/${encodeURIComponent(taskId)}/complete`;
  try {
    const res = await fetch(url, { method: "PATCH" });
    if (!res.ok) {
      setTasksFeedback(
        res.status === 404
          ? "Tarea no encontrada."
          : "No se pudo completar la tarea.",
        4000
      );
      btn.disabled = false;
      return;
    }
    setTasksFeedback("Tarea completada.", 3500);
    await loadTasksList();
  } catch (err) {
    setTasksFeedback("Error de red al completar.", 4000);
    btn.disabled = false;
  }
});

window.addEventListener("DOMContentLoaded", () => {
  initGreeting();
  initFirstVisitHint();
  refreshTodayPanel();
  showHomeView();
  syncContextualActionBtn();
  void refreshRecentThread().catch(() => renderRecentFromHistory([]));
});
