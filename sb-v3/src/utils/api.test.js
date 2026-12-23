const response = (data, status = 200) => Promise.resolve({
  status, ok: status === 200, json: async () => data,
});
const guest = { user_id: 4, access_token: "guest-token" };
const originalFetch = global.fetch;

beforeEach(() => {
  jest.resetModules();
  sessionStorage.clear();
  global.fetch = jest.fn();
});

afterEach(() => { global.fetch = originalFetch; });

test("one guest session starts without using previous personal credentials", async () => {
  sessionStorage.setItem("sb_token", "personal");
  const { openGuest, getNotes } = require("./api");
  fetch.mockReturnValueOnce(response(guest)).mockReturnValueOnce(response([]));
  await Promise.all([openGuest(), openGuest()]);
  expect(sessionStorage.getItem("sb_guest_id")).toBe("4");
  await getNotes();
  expect(fetch).toHaveBeenCalledTimes(2);
  expect(fetch.mock.calls[0][0]).toMatch(/\/guest$/);
  expect(fetch.mock.calls[0][1].credentials).toBe("include");
  expect(fetch.mock.calls[0][1].headers.Authorization).toBeUndefined();
  expect(fetch.mock.calls[1][1].headers.Authorization).toBe("Bearer guest-token");
});

test("expired access renews once and retries the same draft", async () => {
  const { postNote } = require("./api");
  fetch.mockReturnValueOnce(response(guest)).mockReturnValueOnce(response({}, 401))
    .mockReturnValueOnce(response({ ...guest, access_token: "renewed" }))
    .mockReturnValueOnce(response({data:{id:7}}));
  expect(await postNote("idea", "draft")).toEqual({id:7});
  expect(fetch.mock.calls[3][1].headers.Authorization).toBe("Bearer renewed");
  expect(fetch.mock.calls[3][1].body).toBe(fetch.mock.calls[1][1].body);
});

test("an offline visitor can retry opening the notebook", async () => {
  const { openGuest } = require("./api");
  fetch.mockRejectedValueOnce(new Error("offline")).mockReturnValueOnce(response(guest));
  await expect(openGuest()).rejects.toThrow("offline");
  await expect(openGuest()).resolves.toEqual(guest);
});

test("an opt-in chat decodes split progress frames and returns only the checked answer", async () => {
  const { askNotes } = require("./api");
  const { TextDecoderStream } = require("stream/web");
  const original = global.TextDecoderStream;
  global.TextDecoderStream = TextDecoderStream;
  try {
    const lines = ['{"stage":"ret', 'rieve"}\n{"stage":"validate"}\n{"answer":"checked"}\n'];
    fetch.mockReturnValueOnce(response(guest)).mockResolvedValueOnce({
      ok: true, headers: { get: () => "application/x-ndjson" },
      body: { pipeThrough: () => ({ getReader: () => ({
        read: async () => lines.length ? { value: lines.shift() } : { done: true }
      }) }) },
    });
    const stage = jest.fn();
    await expect(askNotes("where?", stage)).resolves.toEqual({ answer: "checked" });
    expect(stage.mock.calls).toEqual([["retrieve"], ["validate"]]);
  } finally { global.TextDecoderStream = original; }
});
