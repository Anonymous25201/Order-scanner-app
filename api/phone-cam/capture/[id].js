const globalPhoneCaptures = global._phoneCaptureQueueSessions || (global._phoneCaptureQueueSessions = new Map());
const MAX_QUEUE_PER_SESSION = 25;

export const config = {
  api: {
    bodyParser: false,
  },
};

function getSessionBucket(sid) {
  let bucket = globalPhoneCaptures.get(sid);
  if (!bucket) {
    bucket = { nextSeq: 1, items: [] };
    globalPhoneCaptures.set(sid, bucket);
  }
  return bucket;
}

export default async function handler(req, res) {
  res.setHeader("Access-Control-Allow-Origin", "*");
  res.setHeader("Access-Control-Allow-Methods", "GET, POST, OPTIONS");
  res.setHeader("Access-Control-Allow-Headers", "Content-Type, X-Capture-Id, X-Page-Num");
  res.setHeader("Cache-Control", "no-cache, no-store, must-revalidate");
  res.setHeader("Pragma", "no-cache");
  res.setHeader("Expires", "0");

  if (req.method === "OPTIONS") {
    return res.status(200).end();
  }

  const { id } = req.query || {};
  const sid = String(id || req.url.split("/").pop().split("?")[0] || "").trim();
  if (!sid) {
    return res.status(400).json({ error: "Missing session ID" });
  }

  const bucket = getSessionBucket(sid);

  if (req.method === "GET") {
    // Sync cursor without clock skew: ?peek=1
    if (String((req.query && req.query.peek) || "") === "1") {
      const last = bucket.items[bucket.items.length - 1];
      return res.status(200).json({
        latest_seq: last ? last.seq : (bucket.nextSeq - 1),
        latest_ts: last ? last.timestamp : 0,
        queued: bucket.items.length,
      });
    }

    const hasAfter = req.query && req.query.after !== undefined && req.query.after !== "";
    let matchIdx = -1;

    if (hasAfter) {
      const afterSeq = parseInt(req.query.after, 10) || 0;
      matchIdx = bucket.items.findIndex(item => item.seq > afterSeq);
    } else {
      const since = parseFloat((req.query && req.query.since) || "0") || 0;
      matchIdx = bucket.items.findIndex(item => item.timestamp > since);
    }

    if (matchIdx === -1) {
      return res.status(204).end();
    }

    const data = bucket.items[matchIdx];
    const remaining = bucket.items.length - 1 - matchIdx;

    res.setHeader("Content-Type", "image/jpeg");
    res.setHeader("Content-Length", data.buffer.length);
    res.setHeader("Access-Control-Expose-Headers", "X-Capture-Time, X-Capture-Seq, X-Capture-Remaining, X-Capture-Id, X-Page-Num");
    res.setHeader("X-Capture-Time", String(data.timestamp));
    res.setHeader("X-Capture-Seq", String(data.seq));
    res.setHeader("X-Capture-Remaining", String(remaining));
    if (data.clientId) res.setHeader("X-Capture-Id", String(data.clientId));
    if (data.pageNum) res.setHeader("X-Page-Num", String(data.pageNum));
    return res.status(200).send(data.buffer);
  }

  if (req.method === "POST") {
    const clientId = String(req.headers["x-capture-id"] || "").trim();
    const pageNum = parseInt(req.headers["x-page-num"] || "0", 10) || 0;

    // Idempotency: if retry arrives for a capture already stored, ACK immediately without duplicating
    if (clientId) {
      const existing = bucket.items.find(item => item.clientId === clientId);
      if (existing) {
        return res.status(200).json({
          status: "ok",
          duplicate: true,
          ts: existing.timestamp,
          seq: existing.seq,
          queued: bucket.items.length,
        });
      }
    }

    const chunks = [];
    for await (const chunk of req) {
      chunks.push(chunk);
    }
    const buffer = Buffer.concat(chunks);

    // Integrity check: reject truncated or non-JPEG payloads caused by network drops
    const isValidJpeg = buffer.length >= 2048 && buffer[0] === 0xFF && buffer[1] === 0xD8;
    if (!isValidJpeg) {
      return res.status(400).json({ error: "Corrupted or incomplete image payload — rejected", bytes: buffer.length });
    }

    const ts = Date.now();
    const seq = bucket.nextSeq++;
    bucket.items.push({ seq, buffer, timestamp: ts, clientId, pageNum });
    if (bucket.items.length > MAX_QUEUE_PER_SESSION) {
      bucket.items.splice(0, bucket.items.length - MAX_QUEUE_PER_SESSION);
    }
    return res.status(200).json({ status: "ok", ts, seq, queued: bucket.items.length });
  }

  return res.status(405).json({ error: "Method Not Allowed" });
}
