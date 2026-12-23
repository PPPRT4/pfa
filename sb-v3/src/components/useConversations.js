import { useEffect, useState } from "react";

function read(key) {
  try { return key ? JSON.parse(sessionStorage.getItem(key)) : null; }
  catch { return null; }
}

// Keep the last ten conversations in this tab, partitioned by guest.
// History is for navigation only. Each request sends just the current question.
export default function useConversations() {
  const guest = sessionStorage.getItem("sb_guest_id");
  const key = guest && "sb_chats:" + guest;
  const [threads, setThreads] = useState(() => read(key) || []);
  const [id, setId] = useState(threads[0]?.id);
  const current = threads.find(t => t.id === id);
  const [storageError, setStorageError] = useState(false);

  useEffect(() => {
    if (!key) return;
    try {
      sessionStorage.setItem(key, JSON.stringify(threads));
      setStorageError(false);
    } catch { setStorageError(true); }
  }, [key, threads]);

  function append(question, reply) {
    const thread = {
      id: current?.id || Date.now(), title: current?.title || question.slice(0, 72),
      messages: [...(current?.messages || []), { role: "You", text: question }, reply],
    };
    setThreads([thread, ...threads.filter(t => t.id !== id)].slice(0, 10));
    setId(thread.id);
  }

  function remove(target) {
    setThreads(threads.filter(t => t.id !== target));
    if (target === id) setId(undefined);
  }

  return { current, threads, append, remove, choose: setId, storageError };
}
