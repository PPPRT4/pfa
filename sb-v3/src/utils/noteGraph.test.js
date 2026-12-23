import { buildGraph, knowledgeGraph, picnicPath, shortestPath, inPeriod } from "./noteGraph";

const note = (id, keywords, createdAt) => ({ id, topic: "Idea", aiResult: { keywords }, createdAt });

test("last month uses local calendar boundaries across New Year", () => {
  const notes = [
    note(1, [], new Date(2025, 10, 30, 23, 59)),
    note(2, [], new Date(2025, 11, 1)),
    note(3, [], new Date(2025, 11, 31, 23, 59)),
    note(4, [], new Date(2026, 0, 1)),
  ];
  const now = new Date(2026, 0, 20);
  expect(inPeriod(notes, "Last month", now)).toEqual(notes.slice(1, 3));
  expect(inPeriod(notes, "Last 30 days", now)).toEqual(notes.slice(2));
  expect(inPeriod(notes, "This month", now)).toEqual(notes.slice(3));
  expect(inPeriod(notes, "All time", now)).toEqual(notes);
});

test("merges shared keywords, deduplicates mentions and keeps isolated notes", () => {
  const notes = [note(1, ["Paper", "paper", "Map"]), note(2, [" PAPER "]), note(3, [])];
  const { nodes, links } = buildGraph(notes, false);
  expect(nodes.map(n => n.id)).toEqual(["note-1", "note-2", "note-3", "group-paper"]);
  expect(links).toHaveLength(2);
  expect(nodes[2].neighbors).toHaveLength(0);
  expect(buildGraph(notes.slice(0, 1), false).links).toHaveLength(0);
  expect(buildGraph(notes, true).links).toHaveLength(3);
});

test("links explicit hashtags even without AI analysis", () => {
  const { nodes, links } = buildGraph([
    { id: 1, content: "#Café #café" },
    { id: 2, content: "Visit the #café." },
    { id: 3, content: "No tag" },
  ], false);
  expect(nodes[3].label).toBe("#Café");
  expect(links).toHaveLength(2);
});

test("knowledge edges only use evidence from visible, current revisions", () => {
  const notes = [1, 2].map(id => ({ ...note(id, []), revision: 1, processingStatus: "completed",
    aiResult: { atoms: [{ id: id + ":1:0" }] } }));
  const data = { nodes: [{ id: "note-1", noteId: 1, revision: 1 }, { id: "note-2", noteId: 2, revision: 1 },
    { id: "a", label: "Atlas" }, { id: "b", label: "FastAPI" }],
    links: [{ source: "a", target: "b", kind: "USES", sources: [
      { atomId: "1:1:0", noteId: 1 }, { atomId: "2:1:0", noteId: 2 }] }] };
  const { links } = knowledgeGraph([notes[1]], data);
  expect(links[0].sources).toHaveLength(1);
  expect(links[0].target.label).toBe("FastAPI");
  expect(knowledgeGraph([{ ...notes[0], revision: 2 }], data).nodes).toHaveLength(0);
});

test("the picnic walkthrough requires both visible connections", () => {
  const person = { type: "Person", label: "Lina", connections: [] };
  const graph = { nodes: [person] };
  for (const label of ["Lemon cake", "Green Corner"]) {
    expect(picnicPath(graph)).toBeNull();
    person.connections.push({ target: { label }, sources: [{ note: { revision: 1 } }] });
  }
  expect(picnicPath(graph).person).toBe(person);
  person.connections[0].sources[0].note.revision++;
  expect(picnicPath(graph)).toBeNull();
});

test("paths can cross a shared entity in reverse and never invent a missing connection", () => {
  const nodes = ["note1", "note2", "person", "other"].map(id => ({ id, connections: [] }));
  const edges = nodes.slice(0, 2).map(source => ({ source, target: nodes[2] }));
  edges.forEach(edge => {
    edge.source.connections.push(edge);
    edge.target.connections.push(edge);
  });
  const path = shortestPath({ nodes }, "note1", "note2");
  expect(path.nodes.map(n => n.id)).toEqual(["note1", "person", "note2"]);
  expect(path.links).toEqual(edges);
  expect(path.links[1].target.id).toBe("person");
  expect(shortestPath({ nodes }, "note1", "other")).toBeNull();
});
