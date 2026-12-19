import fs from "node:fs";
import path from "node:path";

export const config = {
  maxDuration: 60,
};

const DEFAULT_MODELS = [
  "gemini-3.5-flash-lite",
  "gemini-flash-lite-latest",
  "gemini-3.1-flash-lite",
  "gemini-3.5-flash",
  "gemini-3.8-flash",
  "gemini-flash-latest"
];

let keyCursor = 0;

function getApiKeys() {
  const envKeys = process.env.GEMINI_API_KEYS || process.env.GEMINI_API_KEY || process.env.GOOGLE_API_KEY || "";
  if (envKeys.trim()) {
    return envKeys.split(/[\s,;]+/).map(k => k.trim()).filter(Boolean);
  }
  try {
    const configPath = path.join(process.cwd(), "config.json");
    if (fs.existsSync(configPath)) {
      const parsed = JSON.parse(fs.readFileSync(configPath, "utf-8"));
      if (parsed.gemini_api_key && parsed.gemini_api_key.trim()) {
        return parsed.gemini_api_key.split(/[\s,;]+/).map(k => k.trim()).filter(Boolean);
      }
    }
  } catch {
    // Ignore read errors
  }
  return [];
}

export default async function handler(req, res) {
  // CORS & Cache control headers
  res.setHeader("Access-Control-Allow-Origin", "*");
  res.setHeader("Access-Control-Allow-Methods", "POST, OPTIONS");
  res.setHeader("Access-Control-Allow-Headers", "Content-Type");
  res.setHeader("Cache-Control", "no-cache, no-store, must-revalidate");
  res.setHeader("Pragma", "no-cache");
  res.setHeader("Expires", "0");

  if (req.method === "OPTIONS") {
    return res.status(200).end();
  }

  if (req.method !== "POST") {
    return res.status(405).json({ error: "Method Not Allowed" });
  }

  try {
    let body = req.body;
    if (typeof body === "string") {
      try {
        body = JSON.parse(body);
      } catch {
        return res.status(400).json({ error: "Invalid JSON body" });
      }
    }
    body = body || {};

    const payload = body.payload;
    const clientKey = (body.api_key || "").trim();
    const serverKeys = getApiKeys();
    const keysToTry = clientKey ? [clientKey] : [];
    if (!clientKey && serverKeys.length > 0) {
      const startIdx = keyCursor % serverKeys.length;
      keyCursor = (keyCursor + 1) % serverKeys.length;
      for (let i = 0; i < serverKeys.length; i++) {
        keysToTry.push(serverKeys[(startIdx + i) % serverKeys.length]);
      }
    }

    if (keysToTry.length === 0) {
      return res.status(400).json({
        error: "Gemini API key is not configured on the Vercel backend. Please configure GEMINI_API_KEY in your Vercel Project Environment Variables.",
        code: "KEY_MISSING"
      });
    }

    if (!payload) {
      return res.status(400).json({ error: "Missing 'payload' in request body" });
    }

    const requestedModel = body.model || process.env.DEFAULT_MODEL || "gemini-3.5-flash-lite";
    const modelsToTry = Array.from(new Set([requestedModel, ...DEFAULT_MODELS].filter(Boolean)));

    let lastError = null;
    const payloadJson = JSON.stringify(payload);

    for (const apiKey of keysToTry) {
      for (const model of modelsToTry) {
        const url = `https://generativelanguage.googleapis.com/v1beta/models/${model}:generateContent?key=${apiKey}`;
        try {
          const controller = new AbortController();
          const timeoutId = setTimeout(() => controller.abort(), 28000);

          const geminiRes = await fetch(url, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: payloadJson,
            signal: controller.signal
          });
          clearTimeout(timeoutId);

          if (geminiRes.ok) {
            const respData = await geminiRes.json();
            return res.status(200).json({
              success: true,
              model_used: model,
              response: respData
            });
          }

          const errText = await geminiRes.text();
          console.warn(`[GEMINI PROXY] Model ${model} returned HTTP ${geminiRes.status}: ${errText.slice(0, 200)}`);
          lastError = `HTTP ${geminiRes.status} (${model}): ${errText}`;

          // If rate limit (429) or server temporary error (503), brief jittered pause before next model/key
          if (geminiRes.status === 429 || geminiRes.status === 503) {
            await new Promise(r => setTimeout(r, 250 + Math.floor(Math.random() * 350)));
            continue;
          }
          if (geminiRes.status === 404) {
            continue;
          }
          // If 403 (invalid key / forbidden), try next key if available
          if (geminiRes.status === 403) {
            break;
          }
        } catch (fetchErr) {
          console.warn(`[GEMINI PROXY] Model ${model} fetch error:`, fetchErr.message);
          lastError = fetchErr.message;
          continue;
        }
      }
    }

    return res.status(500).json({
      error: `Failed to generate with Gemini AI: ${lastError}`,
      code: "GEMINI_ERROR"
    });
  } catch (err) {
    console.error("[GEMINI PROXY] Exception:", err);
    return res.status(500).json({ error: err.message, code: "SERVER_ERROR" });
  }
}
