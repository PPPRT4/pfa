const API_BASE = process.env.REACT_APP_API_URL || "http://localhost:8000";

export function signOut() {
  ["sb_token", "sb_user", "sb_user_id", "sb_notes"].forEach((key) => sessionStorage.removeItem(key));
}

export async function request(path, method = "GET", body, authenticated = true) {
  const token = authenticated && sessionStorage.getItem("sb_token");
  const headers = { "Content-Type": "application/json" };
  if (token) headers.Authorization = `Bearer ${token}`;

  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), 60000);
  try {
    const response = await fetch(API_BASE + path, {
      method, headers, body: JSON.stringify(body), signal: controller.signal,
    });
    if (response.status === 401 && token && token === sessionStorage.getItem("sb_token")) {
      signOut();
      window.location.replace("/login");
    }
    const data = await response.json();
    if (!response.ok) {
      throw new Error(typeof data.detail === "string" ? data.detail : "Please check your input and try again.");
    }
    return data;
  } finally {
    clearTimeout(timer);
  }
}

export async function signIn(email, password, username) {
  if (username) {
    await request("/register", "POST", { username, email, password }, false);
  }
  const user = await request("/login", "POST", { email, password }, false);
  sessionStorage.setItem("sb_token", user.access_token);
  sessionStorage.setItem("sb_user", user.username);
  sessionStorage.setItem("sb_user_id", user.user_id);
}

export const getNotes = () => request("/notes");

export async function postNote(content, requestId) {
  const result = await request("/add-note", "POST", { content, request_id: requestId });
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
