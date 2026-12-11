const globalPhoneCaptures = global._phoneCaptureSessions || (global._phoneCaptureSessions = new Map());

export const config = {
  api: {
    bodyParser: false,
  },
};

export default async function handler(req, res) {
  res.setHeader("Access-Control-Allow-Origin", "*");
  res.setHeader("Access-Control-Allow-Methods", "GET, POST, OPTIONS");
  res.setHeader("Access-Control-Allow-Headers", "Content-Type");
  res.setHeader("Cache-Control", "no-cache, no-store, must-revalidate");

  if (req.method === "OPTIONS") {
    return res.status(200).end();
  }

  const { id } = req.query || {};
  const sid = String(id || req.url.split("/").pop().split("?")[0] || "").trim();
  if (!sid) {
    return res.status(400).json({ error: "Missing session ID" });
  }

  if (req.method === "GET") {
    const since = parseFloat((req.query && req.query.since) || "0") || 0;
    const data = globalPhoneCaptures.get(sid);
    if (!data || !data.buffer || data.timestamp <= since) {
      return res.status(204).end();
    }
    res.setHeader("Content-Type", "image/jpeg");
    res.setHeader("Content-Length", data.buffer.length);
    res.setHeader("Access-Control-Expose-Headers", "X-Capture-Time");
    res.setHeader("X-Capture-Time", String(data.timestamp));
    return res.status(200).send(data.buffer);
  }

  if (req.method === "POST") {
    const chunks = [];
    for await (const chunk of req) {
      chunks.push(chunk);
    }
    const buffer = Buffer.concat(chunks);
    const ts = Date.now();
    globalPhoneCaptures.set(sid, { buffer, timestamp: ts });
    return res.status(200).json({ status: "ok", ts });
  }

  return res.status(405).json({ error: "Method Not Allowed" });
}
