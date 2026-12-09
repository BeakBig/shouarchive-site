// 지원 챗봇 Worker — POST /api/chat 하나만 처리한다. 나머지 주소는 wrangler.jsonc 의 assets.run_worker_first(["/api/*"]) 때문에
// 여기까지 오지 않고 정적 파일로 나간다. 설계 · 필요한 비밀값 · 변수는 README 「지원 챗봇」.
//
// 개인정보 약속(공개 문서): 쿠키 · 추적 없음, 서버에 IP 를 저장하지 않는다.
//   - 대화 내용 · Turnstile 토큰 · IP · API 키를 로그에 남기지 않는다 (console.* 에는 고정 문구 · 숫자만).
//   - Turnstile 확인 요청에 remoteip 를 보내지 않는다.
//   - KV 에는 하루 호출 수(day:YYYY-MM-DD)만 쓴다.
import Anthropic from "@anthropic-ai/sdk";
import { STATIC_SYSTEM, SUPPORTED_LANGS, languageNote, type Lang } from "./prompt";

interface Env {
  // 비밀값 (wrangler secret put) — 없으면 챗봇은 503 chat_unavailable
  ANTHROPIC_API_KEY?: string;
  TURNSTILE_SECRET?: string;
  // 변수 (wrangler.jsonc)
  ALLOWED_ORIGIN: string;
  CHAT_DAILY_LIMIT?: string;
  CHAT_MONTHLY_LIMIT?: string;
  // KV — 하루 호출 수. 운영 환경에는 아직 만들지 않았다(wrangler.jsonc 의 TODO) → 없으면 챗봇 닫힘
  CHAT_COUNTERS?: KVNamespace;
}

const MODEL = "claude-haiku-5-5";
const MAX_TOKENS = 1500;
const MAX_USER_TURNS = 10;
const MAX_USER_CHARS = 1000;
const MAX_ASSISTANT_CHARS = 6000; // 모델 답은 1500 토큰까지 길어질 수 있어 사용자 글보다 넉넉히
const MAX_TOTAL_CHARS = 12000;
const MAX_BODY_BYTES = 40000;
const MAX_TOKEN_CHARS = 2048;
const DEFAULT_DAILY = 500;
const DEFAULT_MONTHLY = 5000;
const KV_TTL_SECONDS = 40 * 24 * 60 * 60;
const MONTH_CACHE_MS = 5 * 60 * 1000;

type ChatMessage = { role: "user" | "assistant"; content: string };

function json(status: number, error: string, extra: Record<string, unknown> = {}): Response {
  return new Response(JSON.stringify({ error, ...extra }), {
    status,
    headers: {
      "content-type": "application/json; charset=utf-8",
      "cache-control": "no-store",
      "x-content-type-options": "nosniff",
    },
  });
}

function limit(value: string | undefined, fallback: number): number {
  const n = Number(value);
  return Number.isFinite(n) && n > 0 ? Math.floor(n) : fallback;
}

/** 본문 검증 — 통과하면 정리된 값, 아니면 응답(Response). */
function validate(body: unknown): { messages: ChatMessage[]; token: string; lang: Lang } | Response {
  if (typeof body !== "object" || body === null) return json(400, "bad_request");
  const { messages, turnstileToken, lang } = body as Record<string, unknown>;
  if (!Array.isArray(messages) || messages.length === 0 || messages.length > MAX_USER_TURNS * 2) {
    return json(400, Array.isArray(messages) && messages.length > 0 ? "too_many_turns" : "bad_request");
  }
  const clean: ChatMessage[] = [];
  let total = 0;
  let userTurns = 0;
  for (let i = 0; i < messages.length; i++) {
    const m = messages[i] as Record<string, unknown> | null;
    const role = m && m.role;
    const content = m && m.content;
    // 첫 글은 user, 그 뒤로 user/assistant 번갈아 — 마지막도 user (답을 받을 차례)
    if (typeof content !== "string" || content.trim() === "" || role !== (i % 2 === 0 ? "user" : "assistant")) {
      return json(400, "bad_request");
    }
    if (role === "user") userTurns++;
    if (content.length > (role === "user" ? MAX_USER_CHARS : MAX_ASSISTANT_CHARS)) return json(400, "too_long");
    total += content.length;
    clean.push({ role: role as ChatMessage["role"], content });
  }
  if (clean[clean.length - 1].role !== "user") return json(400, "bad_request");
  if (userTurns > MAX_USER_TURNS) return json(400, "too_many_turns");
  if (total > MAX_TOTAL_CHARS) return json(400, "too_long");
  const token = typeof turnstileToken === "string" ? turnstileToken : "";
  const safeLang = (SUPPORTED_LANGS as readonly string[]).includes(lang as string) ? (lang as Lang) : "en";
  return { messages: clean, token, lang: safeLang };
}

/** Turnstile 토큰은 한 번만 쓸 수 있어 요청마다 서버에서 확인한다. IP(remoteip)는 보내지 않는다. */
async function verifyTurnstile(secret: string, token: string): Promise<"ok" | "failed" | "error"> {
  if (token === "" || token.length > MAX_TOKEN_CHARS) return "failed";
  try {
    const form = new FormData();
    form.append("secret", secret);
    form.append("response", token);
    const res = await fetch("https://challenges.cloudflare.com/turnstile/v0/siteverify", { method: "POST", body: form });
    if (!res.ok) return "error";
    const data = (await res.json()) as { success?: boolean };
    return data.success === true ? "ok" : "failed";
  } catch {
    return "error";
  }
}

// 이번 달 앞선 날들의 합 — 요청마다 KV 를 훑지 않게 isolate 안에서 5분 캐시한다.
let monthCache: { key: string; sum: number; at: number } | null = null;

async function priorDaysSum(kv: KVNamespace, month: string, today: string): Promise<number> {
  const cacheKey = `${month}|${today}`;
  if (monthCache && monthCache.key === cacheKey && Date.now() - monthCache.at < MONTH_CACHE_MS) return monthCache.sum;
  let sum = 0;
  let cursor: string | undefined;
  do {
    const page: KVNamespaceListResult<unknown, string> = await kv.list({ prefix: `day:${month}`, cursor });
    const keys = page.keys.map((k) => k.name).filter((name) => name !== `day:${today}`);
    const values = await Promise.all(keys.map((name) => kv.get(name)));
    for (const v of values) sum += Number(v) || 0;
    cursor = page.list_complete ? undefined : page.cursor;
  } while (cursor);
  monthCache = { key: cacheKey, sum, at: Date.now() };
  return sum;
}

/** 하루 · 한 달 상한을 확인하고 오늘 카운터를 하나 올린다(요청당 KV 쓰기 1번). 근사치다 — 동시에 몰리면 몇 건 넘을 수 있다. */
async function reserve(env: Env, kv: KVNamespace): Promise<"ok" | "daily" | "monthly"> {
  const day = new Date().toISOString().slice(0, 10); // UTC
  const month = day.slice(0, 7);
  const key = `day:${day}`;
  const today = Number(await kv.get(key)) || 0;
  if (today >= limit(env.CHAT_DAILY_LIMIT, DEFAULT_DAILY)) return "daily";
  const prior = await priorDaysSum(kv, month, day);
  if (prior + today >= limit(env.CHAT_MONTHLY_LIMIT, DEFAULT_MONTHLY)) return "monthly";
  await kv.put(key, String(today + 1), { expirationTtl: KV_TTL_SECONDS });
  return "ok";
}

function sse(data: Record<string, unknown>): Uint8Array {
  return new TextEncoder().encode(`data: ${JSON.stringify(data)}\n\n`);
}

/** 모델 오류를 화면에 보낼 코드로 — SDK 의 오류 클래스로만 가른다(문자열 비교 없음). 내용은 로그에 남기지 않는다. */
function errorCode(error: unknown): string {
  if (error instanceof Anthropic.RateLimitError) return "busy";
  if (error instanceof Anthropic.AuthenticationError || error instanceof Anthropic.PermissionDeniedError) return "chat_unavailable";
  return "api_error";
}

function answer(env: Env, messages: ChatMessage[], lang: Lang): Response {
  const client = new Anthropic({ apiKey: env.ANTHROPIC_API_KEY });
  const stream = client.messages.stream({
    model: MODEL,
    max_tokens: MAX_TOKENS,
    output_config: { effort: "low" },
    system: [
      // 규칙 + 문서 묶음: 모든 방문자에게 같다 → 여기까지를 프롬프트 캐시에 올린다 (읽기 0.1배).
      { type: "text", text: STATIC_SYSTEM, cache_control: { type: "ephemeral" } },
      // 언어 안내는 캐시 뒤에 — 언어마다 달라도 캐시를 깨지 않는다.
      { type: "text", text: languageNote(lang) },
    ],
    messages,
  });

  const body = new ReadableStream<Uint8Array>({
    async start(controller) {
      try {
        for await (const event of stream) {
          if (event.type === "content_block_delta" && event.delta.type === "text_delta") {
            controller.enqueue(sse({ t: event.delta.text }));
          }
        }
        const final = await stream.finalMessage();
        if (final.stop_reason === "refusal") {
          controller.enqueue(sse({ error: "refused" }));
        } else {
          controller.enqueue(sse({ done: true }));
        }
      } catch (error) {
        // 내용 없이 분류 숫자만 남긴다
        console.error("chat_model_error", error instanceof Anthropic.APIError ? error.status : 0);
        try {
          controller.enqueue(sse({ error: errorCode(error) }));
        } catch {
          /* 이미 닫힘 */
        }
      }
      try {
        controller.close();
      } catch {
        /* 이미 닫힘 */
      }
    },
    cancel() {
      stream.abort(); // 방문자가 창을 닫으면 모델 호출도 끊는다
    },
  });

  return new Response(body, {
    headers: {
      "content-type": "text/event-stream; charset=utf-8",
      "cache-control": "no-store",
      "x-content-type-options": "nosniff",
    },
  });
}

export default {
  async fetch(request: Request, env: Env): Promise<Response> {
    const url = new URL(request.url);
    if (url.pathname !== "/api/chat") return json(404, "not_found");
    if (request.method !== "POST") {
      const res = json(405, "method_not_allowed");
      res.headers.set("allow", "POST");
      return res;
    }
    // 사이트 자신의 주소에서 온 요청만 (브라우저는 POST 에 Origin 을 항상 붙인다)
    if (request.headers.get("origin") !== env.ALLOWED_ORIGIN) return json(403, "bad_origin");

    const declared = Number(request.headers.get("content-length"));
    if (Number.isFinite(declared) && declared > MAX_BODY_BYTES) return json(400, "too_long");
    const raw = await request.text();
    if (raw.length > MAX_BODY_BYTES) return json(400, "too_long");
    let parsed: unknown;
    try {
      parsed = JSON.parse(raw);
    } catch {
      return json(400, "bad_request");
    }
    const checked = validate(parsed);
    if (checked instanceof Response) return checked;

    if (!env.TURNSTILE_SECRET) return json(503, "chat_unavailable");
    const turnstile = await verifyTurnstile(env.TURNSTILE_SECRET, checked.token);
    if (turnstile === "failed") return json(403, "turnstile_failed");
    if (turnstile === "error") return json(503, "chat_unavailable");

    // 키가 아직 없으면(Jin 이 넣기 전) 세지 않고 닫는다
    if (!env.ANTHROPIC_API_KEY || !env.CHAT_COUNTERS) return json(503, "chat_unavailable");

    const capped = await reserve(env, env.CHAT_COUNTERS);
    if (capped !== "ok") return json(429, "chat_limit_reached", { scope: capped });

    return answer(env, checked.messages, checked.lang);
  },
} satisfies ExportedHandler<Env>;
