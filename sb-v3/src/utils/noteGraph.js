export const PERIODS = ["All time", "Today", "Last 7 days", "Last 30 days", "This month", "Last month", "This year"];

export function inPeriod(notes, period, now = new Date()) {
  const year = now.getFullYear();
  const month = now.getMonth();
  const day = now.getDate();
  const start = {
    "Today": new Date(year, month, day),
    "Last 7 days": new Date(year, month, day - 6),
    "Last 30 days": new Date(year, month, day - 29),
    "This month": new Date(year, month, 1),
    "Last month": new Date(year, month - 1, 1),
    "This year": new Date(year, 0, 1),
  }[period];
  if (!start) return notes;
  const end = period === "Last month" ? new Date(year, month, 1) : new Date(year, month, day + 1);
  return notes.filter((note) => {
    const created = new Date(note.createdAt);
    return created >= start && created < end;
  });
}

// A shared keyword gets one junction, even if hundreds of notes mention it.
export function buildGraph(notes, byCategory) {
  const groups = new Map();
  const nodes = notes.map((note) => {
    const node = {
      id: "note-" + note.id,
      label: note.title && note.title !== "Untitled" ? note.title : note.content,
      type: note.topic || note.aiResult?.type || "Idea",
      note,
      neighbors: [],
    };
    const tags = (note.content || "").match(/(?:^|\s)#[\p{L}\p{N}_-]+/gu) || [];
    const labels = byCategory ? [node.type] : [...(note.aiResult?.keywords || []), ...tags];
    for (const raw of labels) {
      if (typeof raw !== "string") continue;
      const label = raw.trim().replace(/\s+/g, " ");
      if (!label) continue;
      const id = "group-" + label.replace(/^#/, "").toLowerCase();
      if (!groups.has(id)) groups.set(id, { id, label, neighbors: [] });
      const group = groups.get(id);
      if (group.neighbors.at(-1) !== node) group.neighbors.push(node);
    }
    return node;
  });

  const links = [];
  for (const group of groups.values()) {
    if (!byCategory && group.neighbors.length < 2) continue;
    nodes.push(group);
    for (const node of group.neighbors) {
      node.neighbors.push(group);
      links.push({ source: node, target: group });
    }
  }
  return { nodes, links };
}
