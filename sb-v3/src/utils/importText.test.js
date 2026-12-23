import { sections } from "./importText";

test("text imports respect paragraph boundaries and unicode code points", () => {
  const paragraph = "a".repeat(660);
  expect(sections(paragraph + "\r\n" + paragraph)).toEqual([paragraph, paragraph]);
  const parts = sections("🐚".repeat(8000));
  expect(parts).toHaveLength(10);
  expect(parts.every(p => p === "🐚".repeat(800))).toBe(true);
  for (const bad of ["  ", "\0foo", "x".repeat(8001)]) expect(() => sections(bad)).toThrow();
});
