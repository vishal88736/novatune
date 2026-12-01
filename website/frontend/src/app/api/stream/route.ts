import { NextRequest } from "next/server";

function sseError(message: string): Response {
  return new Response(
    `data: ${JSON.stringify({ type: "error", message })}\n\n`,
    {
      headers: {
        "Content-Type": "text/event-stream",
        "Cache-Control": "no-cache",
        Connection: "keep-alive",
      },
    },
  );
}

/**
 * Proxies the browser's SSE connection to website/backend's streaming chat
 * endpoint, which in turn streams from ai-engine's orchestrator. Kept as a
 * thin passthrough so the browser never talks to internal services directly.
 */
export async function POST(req: NextRequest) {
  let body: { sessionId?: unknown; message?: unknown };
  try {
    body = await req.json();
  } catch {
    return sseError("That message wasn't valid JSON.");
  }

  if (typeof body.message !== "string" || !body.message.trim()) {
    return sseError("Say something first.");
  }
  if (typeof body.sessionId !== "string" || !body.sessionId) {
    return sseError("Missing conversation session.");
  }

  const backendUrl = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

  let upstream: Response;
  try {
    upstream = await fetch(`${backendUrl}/api/v1/chat/message`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        cookie: req.headers.get("cookie") ?? "",
      },
      body: JSON.stringify({ session_id: body.sessionId, message: body.message }),
    });
  } catch {
    return sseError("VibeAI is unreachable right now.");
  }

  if (!upstream.ok || !upstream.body) {
    const detail = await upstream.text().catch(() => "");
    return sseError(detail || "VibeAI is unavailable right now.");
  }

  return new Response(upstream.body, {
    headers: {
      "Content-Type": "text/event-stream",
      "Cache-Control": "no-cache",
      Connection: "keep-alive",
    },
  });
}
