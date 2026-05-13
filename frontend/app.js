const BASE = "http://127.0.0.1:8000";
const API_MESSAGE = `${BASE}/message`;
const API_HISTORY = `${BASE}/history`;

const msg = document.getElementById("msg");
const send = document.getElementById("send");
const out = document.getElementById("out");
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

    const fields = [
      ["Usuario", row.user_text ?? ""],
      ["ARIS", row.assistant_text ?? ""],
      ["Tipo", row.intent_type ?? ""],
      ["Fecha", formatDate(row.created_at)],
    ];

    for (const [label, value] of fields) {
      const p = document.createElement("p");
      const strong = document.createElement("strong");
      strong.textContent = `${label}: `;
      p.appendChild(strong);
      p.appendChild(document.createTextNode(value));
      li.appendChild(p);
    }
    ul.appendChild(li);
  }
  historyOut.appendChild(ul);
}

send.addEventListener("click", async () => {
  const text = (msg.value || "").trim();
  if (!text) {
    out.textContent = "Escribe un mensaje antes de enviar.";
    return;
  }

  out.textContent = "Enviando…";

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
  }
});

micBtn.addEventListener("click", () => {
  out.textContent = VOICE_PENDING_MSG;
});

historyBtn.addEventListener("click", async () => {
  historyOut.textContent = "Cargando…";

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
