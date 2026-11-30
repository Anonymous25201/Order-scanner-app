const globalSessions = global._shutterSessions || (global._shutterSessions = new Map());

export default async function handler(req, res) {
  res.setHeader("Access-Control-Allow-Origin", "*");
  res.setHeader("Cache-Control", "no-cache, no-store, must-revalidate");
  res.setHeader("Pragma", "no-cache");
  res.setHeader("Expires", "0");

  const info = {};
  for (const [sid, s] of globalSessions.entries()) {
    info[sid] = {
      latest_event: s.latest_event,
      idle_s: Math.round((Date.now() - s.last_seen) / 1000)
    };
  }

  return res.status(200).json({ sessions: info, count: Object.keys(info).length });
}
