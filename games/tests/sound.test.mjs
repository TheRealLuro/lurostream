// The games start silent. On the stream page they must be heard.   node --test games/tests/sound.test.mjs
import test from "node:test";
import assert from "node:assert/strict";
import { open } from "../lib/film.mjs";

test("the games are heard on the stream page, and your own setting stays", async () => {
  const { open } = await import("../lib/film.mjs");
  for (const game of ["strimmer", "leaf-blower"]) {
    const film = await open(game, "stream=tall&crowd=none&level=2", { width: 270, height: 480 });
    const [heard, stored, mine] = JSON.parse(await film.run(`JSON.stringify([localStorage.getItem("hms-${game}-volume"), Object.keys(localStorage).includes("hms-${game}-volume"), localStorage.getItem("hms-${game}-fps")])`));
    await film.close();
    assert.equal(heard, "1"); assert.equal(stored, false); assert.notEqual(mine, "1");
  }
});
