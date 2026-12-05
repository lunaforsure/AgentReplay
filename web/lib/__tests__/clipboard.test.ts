import assert from "node:assert/strict";
import test from "node:test";

import { copyTextToClipboard } from "../clipboard.ts";

test("copyTextToClipboard returns true when writeText succeeds", async () => {
    let written = "";
    const ok = await copyTextToClipboard("hello", {
        writeText: async (text) => {
            written = text;
        },
    });

    assert.equal(ok, true);
    assert.equal(written, "hello");
});

test("copyTextToClipboard returns false when clipboard is unavailable", async () => {
    assert.equal(await copyTextToClipboard("hello", null), false);
    assert.equal(await copyTextToClipboard("hello", {} as never), false);
});

test("copyTextToClipboard returns false when writeText rejects", async () => {
    const ok = await copyTextToClipboard("hello", {
        writeText: async () => {
            throw new Error("Permission denied");
        },
    });

    assert.equal(ok, false);
});