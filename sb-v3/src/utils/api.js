const configured = process.env.REACT_APP_API_URL || "http://localhost:8000";
// Keep the guest cookie on the same site for either local development address.
const API_BASE = window.location.hostname === "127.0.0.1" && configured === "http://localhost:8000"
  ? "http://127.0.0.1:8000" : configured;

let guest;
let opening;

async function send(path, method, body, token) {
  const headers = { "Content-Type": "application/json" };
  if (token) headers.Authorization = `Bearer ${token}`;
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), 60000);
  try {
    const response = await fetch(API_BASE + path, {
      method, headers, body: JSON.stringify(body), signal: controller.signal,
      credentials: path === "/guest" ? "include" : "omit",
    });
    const data = await response.json();
    if (!response.ok) {
      const error = new Error(typeof data.detail === "string" ? data.detail : "Please try again.");
      error.status = response.status;
      throw error;
    }
    return data;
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

async function request(path, method = "GET", body) {
  const session = guest || await openGuest();
  try {
    return await send(path, method, body, session.access_token);
  } catch (error) {
    if (error.status !== 401) throw error;
    if (guest === session) await openGuest();
    return send(path, method, body, guest.access_token);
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

export async function askNotes(prompt) {
  const data = await request("/chat", "POST", { prompt });
  if (!data.answer) throw new Error("No answer received.");
  return data;
}

export const retryNote = (id) => request(`/notes/${id}/retry`, "POST");
export const getGraph = () => request("/graph");
