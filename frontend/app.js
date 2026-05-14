const BASE = "http://127.0.0.1:8000";
const API_MESSAGE = `${BASE}/message`;
const API_HISTORY = `${BASE}/history`;
const API_NOTES = `${BASE}/notes`;
const API_TASKS = `${BASE}/tasks`;

const THINKING_MSG = "ARIS está pensando...";
const HISTORY_LOADING_MSG = "Cargando historial…";
const NOTES_LOADING_MSG = "Cargando notas…";
const TASKS_LOADING_MSG = "Cargando tareas…";
const LISTENING_MSG = "Escuchando...";
const VOICE_UNSUPPORTED_MSG =
  "Tu navegador no permite entrada de voz en este momento.";
const TTS_UNSUPPORTED_MSG =
  "Tu navegador no permite salida por voz en este momento.";

const msg = document.getElementById("msg");
const send = document.getElementById("send");
const out = document.getElementById("out");
const clearBtn = document.getElementById("clear-btn");
const historyBtn = document.getElementById("history-btn");
const notesBtn = document.getElementById("notes-btn");
const tasksBtn = document.getElementById("tasks-btn");
const historyOut = document.getElementById("history-out");
const notesOut = document.getElementById("notes-out");
const tasksOut = document.getElementById("tasks-out");
const tasksFeedback = document.getElementById("tasks-feedback");
const notesFeedback = document.getElementById("notes-feedback");
const micBtn = document.getElementById("mic-btn");
const ttsToggle = document.getElementById("tts-toggle");
const ttsStopBtn = document.getElementById("tts-stop");

let isSubmitting = false;
let activeRecognition = null;
let micCancelledByUser = false;

function formatDate(iso) {
  if (!iso) return "—";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleString("es-ES", {
    dateStyle: "short",
    timeStyle: "short",
  });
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

  for (const row of rows) {
    const li = document.createElement("li");
    li.className = "data-list-item note-item";

    const contentEl = document.createElement("p");
    contentEl.className = "note-content";
    contentEl.textContent = row.content ?? "";

    const timeEl = document.createElement("time");
    timeEl.className = "note-meta-date";
    const raw = row.created_at ?? "";
    if (raw) {
      timeEl.setAttribute("datetime", raw);
    }
    timeEl.textContent = formatDate(raw);

    li.appendChild(contentEl);
    li.appendChild(timeEl);

    const noteId = row.id != null ? String(row.id) : "";
    if (noteId) {
      const actions = document.createElement("div");
      actions.className = "note-actions";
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

  for (const row of rows) {
    const li = document.createElement("li");
    const done = !!row.completed;
    li.className = done
      ? "data-list-item task-item task-item--done"
      : "data-list-item task-item";

    const titleEl = document.createElement("p");
    titleEl.className = "task-title-line";
    titleEl.textContent = row.title ?? "";

    const meta = document.createElement("div");
    meta.className = "task-meta";

    const statusEl = document.createElement("span");
    statusEl.className = done
      ? "task-status task-status--done"
      : "task-status task-status--pending";
    statusEl.textContent = taskStatusLabel(done);

    const timeEl = document.createElement("time");
    timeEl.className = "task-meta-date";
    const raw = row.created_at ?? "";
    if (raw) {
      timeEl.setAttribute("datetime", raw);
    }
    timeEl.textContent = formatDate(raw);

    meta.appendChild(statusEl);
    meta.appendChild(timeEl);

    li.appendChild(titleEl);
    li.appendChild(meta);

    const taskId = row.id != null ? String(row.id) : "";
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

function refreshTtsStopButton() {
  if (!ttsStopBtn) {
    return;
  }
  const syn = window.speechSynthesis;
  if (!syn) {
    ttsStopBtn.disabled = true;
    return;
  }
  ttsStopBtn.disabled = !syn.speaking && !syn.pending;
}

function stopSpeechOutput() {
  if (canUseSpeechSynthesis()) {
    window.speechSynthesis.cancel();
  }
  refreshTtsStopButton();
}

function speakArisReply(text) {
  if (!ttsToggle || !ttsToggle.checked) {
    return;
  }
  if (!canUseSpeechSynthesis()) {
    return;
  }
  const plain = String(text || "").trim();
  if (!plain) {
    return;
  }

  const syn = window.speechSynthesis;
  syn.cancel();

  const u = new SpeechSynthesisUtterance(plain);
  u.lang = "es-ES";
  const voice = pickSpanishVoice();
  if (voice) {
    u.voice = voice;
  }
  u.onstart = refreshTtsStopButton;
  u.onend = refreshTtsStopButton;
  u.onerror = refreshTtsStopButton;

  syn.speak(u);
  window.setTimeout(refreshTtsStopButton, 50);
}

if (canUseSpeechSynthesis()) {
  window.speechSynthesis.getVoices();
  window.speechSynthesis.addEventListener("voiceschanged", refreshTtsStopButton);
}

async function submitMessage() {
  const text = (msg.value || "").trim();
  if (!text) {
    out.textContent = "Escribe un mensaje antes de enviar.";
    return;
  }

  isSubmitting = true;
  out.textContent = THINKING_MSG;
  out.classList.add("is-loading");
  send.disabled = true;

  try {
    const res = await fetch(API_MESSAGE, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text }),
    });

    if (!res.ok) {
      throw new Error(`HTTP ${res.status}`);
    }

    const data = await res.json();
    const reply =
      data.text != null ? String(data.text) : JSON.stringify(data);
    out.textContent = reply;
    speakArisReply(reply);
  } catch (e) {
    out.textContent =
      "No se pudo contactar con el servidor. ¿Está el backend en http://127.0.0.1:8000?";
  } finally {
    out.classList.remove("is-loading");
    send.disabled = false;
    isSubmitting = false;
  }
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
  micBtn.classList.remove("is-listening");
  micBtn.disabled = false;
  if (!isSubmitting) {
    send.disabled = false;
  }
}

clearBtn.addEventListener("click", () => {
  msg.value = "";
  msg.focus();
});

send.addEventListener("click", () => {
  submitMessage();
});

ttsToggle.addEventListener("change", () => {
  if (ttsToggle.checked) {
    if (!canUseSpeechSynthesis()) {
      ttsToggle.checked = false;
      out.textContent = TTS_UNSUPPORTED_MSG;
      return;
    }
  } else {
    stopSpeechOutput();
  }
});

ttsStopBtn.addEventListener("click", () => {
  stopSpeechOutput();
});

micBtn.addEventListener("click", () => {
  const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
  if (!SR) {
    out.textContent = VOICE_UNSUPPORTED_MSG;
    out.classList.remove("is-loading");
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
    out.textContent = "Escucha detenida.";
    return;
  }

  const recognition = new SR();
  activeRecognition = recognition;
  recognition.lang = "es-ES";
  recognition.interimResults = false;
  recognition.continuous = false;
  recognition.maxAlternatives = 1;

  out.textContent = LISTENING_MSG;
  out.classList.remove("is-loading");
  micBtn.classList.add("is-listening");
  micBtn.disabled = true;
  send.disabled = true;

  recognition.onresult = (event) => {
    let said = "";
    for (let i = event.resultIndex; i < event.results.length; i += 1) {
      said += event.results[i][0].transcript;
    }
    said = said.trim();
    msg.value = said;
    if (said) {
      submitMessage();
    } else {
      out.textContent = "No se entendió nada. Habla de nuevo.";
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
    out.textContent = speechErrorMessage(code);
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
    out.textContent = VOICE_UNSUPPORTED_MSG;
    finishListening();
  }
});

historyBtn.addEventListener("click", async () => {
  historyOut.textContent = HISTORY_LOADING_MSG;

  try {
    const res = await fetch(API_HISTORY);
    if (!res.ok) {
      throw new Error(`HTTP ${res.status}`);
    }
    const items = await res.json();
    renderHistory(items);
  } catch (e) {
    historyOut.textContent =
      "No se pudo cargar el historial. ¿Está el backend en http://127.0.0.1:8000?";
  }
});

async function loadNotesList() {
  notesOut.textContent = NOTES_LOADING_MSG;

  try {
    const res = await fetch(API_NOTES);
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

notesBtn.addEventListener("click", () => {
  loadNotesList();
});

notesOut.addEventListener("click", async (e) => {
  const btn = e.target.closest("button.note-delete-btn");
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
    const res = await fetch(API_TASKS);
    if (!res.ok) {
      throw new Error(`HTTP ${res.status}`);
    }
    const items = await res.json();
    renderTasks(items);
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

tasksBtn.addEventListener("click", () => {
  loadTasksList();
});

tasksOut.addEventListener("click", async (e) => {
  const deleteBtn = e.target.closest("button.task-delete-btn");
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

  const btn = e.target.closest("button.task-complete-btn");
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
