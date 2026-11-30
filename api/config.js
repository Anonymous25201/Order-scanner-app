import fs from "node:fs";
import path from "node:path";

function getApiKey() {
  const envKey = process.env.GEMINI_API_KEY || process.env.GOOGLE_API_KEY;
  if (envKey && envKey.trim()) {
    return envKey.trim();
  }
  try {
    const configPath = path.join(process.cwd(), "config.json");
    if (fs.existsSync(configPath)) {
      const parsed = JSON.parse(fs.readFileSync(configPath, "utf-8"));
      if (parsed.gemini_api_key && parsed.gemini_api_key.trim()) {
        return parsed.gemini_api_key.trim();
      }
    }
  } catch {
    // Ignore read errors in cloud environment
  }
  return "";
}

export default async function handler(req, res) {
  // CORS & Cache control headers
  res.setHeader("Access-Control-Allow-Origin", "*");
  res.setHeader("Access-Control-Allow-Methods", "GET, POST, OPTIONS");
  res.setHeader("Access-Control-Allow-Headers", "Content-Type");
  res.setHeader("Cache-Control", "no-cache, no-store, must-revalidate");
  res.setHeader("Pragma", "no-cache");
  res.setHeader("Expires", "0");

  if (req.method === "OPTIONS") {
    return res.status(200).end();
  }

  const activeKey = getApiKey();
  const defaultModel = process.env.DEFAULT_MODEL || "gemini-3.5-flash-lite";

  if (req.method === "GET") {
    return res.status(200).json({
      has_key: Boolean(activeKey),
      model: defaultModel
    });
  }

  if (req.method === "POST") {
    const body = typeof req.body === "string" ? JSON.parse(req.body) : (req.body || {});
    const providedKey = (body.gemini_api_key || "").trim();

    return res.status(200).json({
      status: "ok",
      has_key: Boolean(activeKey || providedKey),
      model: body.default_model || defaultModel,
      note: "On Vercel, set GEMINI_API_KEY under Project Settings > Environment Variables for permanent server security."
    });
  }

  return res.status(405).json({ error: "Method Not Allowed" });
}
