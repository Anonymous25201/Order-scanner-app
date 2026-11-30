const globalSessions = global._shutterSessions || (global._shutterSessions = new Map());

export default async function handler(req, res) {
  res.setHeader("Access-Control-Allow-Origin", "*");
  res.setHeader("Access-Control-Allow-Methods", "GET, POST, OPTIONS");
  res.setHeader("Access-Control-Allow-Headers", "Content-Type");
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

  let session = globalSessions.get(sid);
  if (!session) {
    session = {
      latest_event: { type: "INIT", timestamp: Date.now() },
      last_seen: Date.now()
    };
    globalSessions.set(sid, session);
  }

  if (req.method === "GET") {
    session.last_seen = Date.now();
    return res.status(200).json({
      connected: true,
      session_id: sid,
      latest_event: session.latest_event,
      server_time: Date.now()
    });
  }

  if (req.method === "POST") {
    let body = req.body;
    if (typeof body === "string") {
      try {
        body = JSON.parse(body);
      } catch {
        body = {};
      }
    }
    body = body || {};

    const event = {
      type: body.type || "CAPTURE",
      timestamp: Date.now(),
      client: req.headers["x-forwarded-for"] || "remote",
      session: sid
    };
    session.latest_event = event;
    session.last_seen = Date.now();

    return res.status(200).json({
      status: "ok",
      event: event,
      session_id: sid
    });
  }

  return res.status(405).json({ error: "Method Not Allowed" });
}
