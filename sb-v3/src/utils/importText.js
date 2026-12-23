// Prefer paragraph and word boundaries. Never discard characters at a hard cut.
export function sections(text) {
  const chars = Array.from(text.replace(/\r\n?/g, "\n").trim());
  if (!chars.length || chars.includes("\0")) throw new Error("Choose a non-empty text file.");
  if (chars.length > 8000) throw new Error("Use a shorter document. The limit is 8,000 characters.");
  const parts = [];
  while (chars.length) {
    let end = Math.min(chars.length, 800);
    if (chars.length > 800) {
      const min = Math.max(520, chars.length - (9 - parts.length) * 800);
      const sample = chars.slice(0, 800);
      for (const boundary of ["\n", " "]) {
        const cut = sample.lastIndexOf(boundary);
        if (cut >= min) { end = cut; break; }
      }
    }
    const part = chars.splice(0, end).join("").trim();
    if (part) parts.push(part);
    while (chars.length && !chars[0].trim()) chars.shift();
  }
  return parts;
}
