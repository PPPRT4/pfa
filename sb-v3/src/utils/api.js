const configured = process.env.REACT_APP_API_URL || "http://localhost:8000";
// Keep the guest cookie on the same site for either local development address.
const API_BASE = window.location.hostname === "127.0.0.1" && configured === "http://localhost:8000"
  ? "http://127.0.0.1:8000" : configured;

let guest;
let opening;

async function readChat(response, onStage) {
  const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
  let buffer = "";
  while (true) {
    const { value, done } = await reader.read();
    buffer += value || "";
    const lines = buffer.split("\n");
    buffer = done ? "" : lines.pop();
    for (const line of lines) {
      if (!line.trim()) continue;
      const event = JSON.parse(line);
      if (event.stage) onStage(event.stage);
      if (event.error) throw Object.assign(new Error(event.error), { stage: event.failed });
      if (event.answer) return event;
    }
    if (done) throw new Error("The connection closed before the answer was verified.");
  }
}

async function send(path, method, body, token, onStage) {
  const headers = { "Content-Type": "application/json" };
  if (onStage && typeof TextDecoderStream !== "undefined") headers.Accept = "application/x-ndjson";
  if (token) headers.Authorization = `Bearer ${token}`;
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), 60000);
  try {
    const response = await fetch(API_BASE + path, {
      method, headers, body: JSON.stringify(body), signal: controller.signal,
      credentials: path === "/guest" ? "include" : "omit",
    });
    if (response.ok && onStage && response.headers?.get("content-type")?.includes("application/x-ndjson")) {
      return await readChat(response, onStage);
    }
    const data = await response.json().catch(() => ({}));
    if (!response.ok) {
      const error = new Error(typeof data.detail === "string" ? data.detail : "Please try again.");
      error.status = response.status;
      throw error;
    }
    return data;
  } catch (error) {
    if (error.name === "AbortError") throw new Error("This request timed out. Please try again.");
    if (error instanceof TypeError) throw new Error("Connection interrupted. Please try again.");
    throw error;
  } finally {
    clearTimeout(timer);
  }
}

// Share one request between concurrent renders. Only the guest cookie survives a reload.
export function openGuest() {
  if (!opening) {
    opening = send("/guest", "POST", {}).then(session => {
      if (!session.access_token || !Number.isInteger(session.user_id)) {
        throw new Error("No guest session");
      }
      if (guest && guest.user_id !== session.user_id) {
        // Never retry a draft or edit in a different notebook.
        window.location.reload();
        throw new Error("Guest session changed");
      }
      sessionStorage.setItem("sb_guest_id", String(session.user_id));
      guest = session;
      return session;
    }).finally(() => { opening = null; });
  }
  return opening;
}

async function request(path, method = "GET", body, onStage) {
  const session = guest || await openGuest();
  try {
    return await send(path, method, body, session.access_token, onStage);
  } catch (error) {
    if (error.status !== 401) throw error;
    if (guest === session) await openGuest();
    return send(path, method, body, guest.access_token, onStage);
  }
}

export const getNotes = () => request("/notes");

export async function postNote(content, requestId, imported) {
  const result = await request("/add-note", "POST", { content, request_id: requestId, imported });
  if (!result.data?.id) throw new Error("Save was not confirmed");
  return result.data;
}

export const updateNote = (id, content) => request(`/notes/${id}`, "PUT", { content });
export const deleteNote = (id) => request(`/notes/${id}`, "DELETE");

export async function askNotes(prompt, onStage) {
  const data = await request("/chat", "POST", { prompt }, onStage);
  if (!data.answer) throw new Error("No answer received.");
  return data;
}

export const retryNote = (id) => request(`/notes/${id}/retry`, "POST");
export const getGraph = () => request("/graph");
