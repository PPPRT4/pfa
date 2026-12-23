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

// Only show connections supported by a visible, current revision of a note.
export function knowledgeGraph(notes, data) {
  const visible = new Map(notes.map(note => [note.id, note]));
  const evidence = new Map();
  const nodes = new Map();
  const links = [];
  const entries = new Map(data.nodes.map(n => [n.id, n]));
  function vertex(id) {
    if (!nodes.has(id)) nodes.set(id, { ...entries.get(id), neighbors: [], connections: [] });
    return nodes.get(id);
  }
  for (const item of data.nodes) {
    const note = visible.get(item.noteId);
    if (!note || note.revision !== item.revision || note.processingStatus !== "completed") continue;
    Object.assign(vertex(item.id), { note, type: note.topic, label: note.title || note.content });
    for (const atom of note.aiResult.atoms) evidence.set(atom.id, { note, atom });
  }
  for (const edge of data.links) {
    const sources = edge.sources.map(ref => evidence.get(ref.atomId)).filter(Boolean);
    if (!sources.length) continue;
    const source = vertex(edge.source);
    const target = vertex(edge.target);
    const link = { id: JSON.stringify([source.id, edge.kind, target.id]), source, target,
      kind: edge.kind, label: edge.kind.toLowerCase().replaceAll("_", " "), sources };
    links.push(link);
    source.connections.push(link);
    target.connections.push(link);
    if (!source.neighbors.includes(target)) source.neighbors.push(target);
    if (!target.neighbors.includes(source)) target.neighbors.push(source);
  }
  return { nodes: Array.from(nodes.values()), links };
}

// Offer the guided example only while both original connections are visible.
export function picnicPath(graph) {
  const person = graph.nodes.find(node => node.type === "Person" && node.label === "Lina");
  if (!person) return null;
  const links = ["Lemon cake", "Green Corner"].map(label =>
    person.connections.find(link => link.target.label === label && link.sources[0]?.note.revision === 1));
  return links.every(Boolean) ? { person, links } : null;
}

// Walk either way to find connections, retaining each edge's original direction.
export function shortestPath(graph, start, end) {
  if (!start || !end || start === end) return null;
  const first = graph.nodes.find(node => node.id === start);
  if (!first) return null;
  const queue = [first];
  const previous = new Map([[first, null]]);
  for (const node of queue) {
    for (const link of node.connections) {
      const next = link.source === node ? link.target : link.source;
      if (previous.has(next)) continue;
      previous.set(next, { node, link });
      if (next.id === end) {
        const nodes = [next], links = [];
        for (let step = previous.get(next); step; step = previous.get(step.node)) {
          nodes.unshift(step.node);
          links.unshift(step.link);
        }
        return { nodes, links };
      }
      queue.push(next);
    }
  }
  return null;
}
