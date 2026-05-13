const BASE = "http://127.0.0.1:8000";
const API_MESSAGE = `${BASE}/message`;
const API_HISTORY = `${BASE}/history`;

const THINKING_MSG = "ARIS está pensando...";
const HISTORY_LOADING_MSG = "Cargando historial…";

const msg = document.getElementById("msg");
const send = document.getElementById("send");
const out = document.getElementById("out");
const clearBtn = document.getElementById("clear-btn");
const historyBtn = document.getElementById("history-btn");
const historyOut = document.getElementById("history-out");
const micBtn = document.getElementById("mic-btn");

const VOICE_PENDING_MSG =
  "Entrada por voz pendiente de activar.";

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

clearBtn.addEventListener("click", () => {
  msg.value = "";
  msg.focus();
});

send.addEventListener("click", async () => {
  const text = (msg.value || "").trim();
  if (!text) {
    out.textContent = "Escribe un mensaje antes de enviar.";
    return;
  }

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
    out.textContent = data.text ?? JSON.stringify(data);
  } catch (e) {
    out.textContent =
      "No se pudo contactar con el servidor. ¿Está el backend en http://127.0.0.1:8000?";
  } finally {
    out.classList.remove("is-loading");
    send.disabled = false;
  }
});

micBtn.addEventListener("click", () => {
  out.textContent = VOICE_PENDING_MSG;
  out.classList.remove("is-loading");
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
