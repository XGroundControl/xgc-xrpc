import assert from "node:assert/strict";
import { once } from "node:events";
import { mkdtemp, rm } from "node:fs/promises";
import net from "node:net";
import { tmpdir } from "node:os";
import path from "node:path";
import { spawn } from "node:child_process";
import { test } from "node:test";
import { events } from "../dist/index.js";

const binary = process.env.XGC2_XRPC_EVENTS_INTEROP_SERVER;
test("C++ event source resets then resumes with the TypeScript client", {skip: !binary, timeout: 10000}, async () => {
  const dir = await mkdtemp(path.join(tmpdir(), "xrpc-ev-"));
  const socket = path.join(dir, "service.sock");
  const child = spawn(binary, [socket], {stdio: ["pipe", "pipe", "inherit"]});
  const exited = once(child, "exit");
  const peers = new Set();
  // Fetch uses HTTP loopback; this transparent byte relay preserves every
  // HTTP header, chunk, shutdown and reconnect of the Unix peer.
  const bridge = net.createServer(client => {
    const upstream = net.createConnection(socket);
    peers.add(client); peers.add(upstream);
    for (const peer of [client, upstream]) {
      peer.on("error", () => { client.destroy(); upstream.destroy(); });
      peer.on("close", () => peers.delete(peer));
    }
    client.pipe(upstream).pipe(client);
  });
  const abort = new AbortController(), seen = [];
  const timer = setTimeout(() => abort.abort(), 4500);
  try {
    assert.equal(String((await once(child.stdout, "data"))[0]), "READY\n");
    bridge.listen(0, "127.0.0.1"); await once(bridge, "listening");
    await events(`http://127.0.0.1:${bridge.address().port}/events`, {
      after:"expired", signal:abort.signal,
      onReset(){seen.push("reset");},
      onEvent(frame){
        seen.push([frame.id,frame.event,frame.data]);
        if (frame.id === "two") abort.abort();
      }
    });
    assert.deepEqual(seen, ["reset", ["one","snapshot","{\n\"n\":1}"], ["two","snapshot","{\"n\":2}"]]);
  } finally {
    clearTimeout(timer);abort.abort();
    for (const peer of peers) peer.destroy();
    if (bridge.listening) await new Promise(resolve => bridge.close(resolve));
    child.stdin.end();
    await exited;
    await rm(dir,{recursive:true,force:true});
  }
});
