const RE_TUNNEL_URL = /^https:\/\/[a-z0-9-]+\.trycloudflare\.com$/i;

function timingSafeEqual(a, b) {
  const enc = new TextEncoder();
  const ba = enc.encode(a || "");
  const bb = enc.encode(b || "");
  if (ba.length !== bb.length || ba.length === 0) return false;
  let diff = 0;
  for (let i = 0; i < ba.length; i++) diff |= ba[i] ^ bb[i];
  return diff === 0;
}

function offlineHtml() {
  return `<!DOCTYPE html>
<html lang="es">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1, maximum-scale=1, viewport-fit=cover">
<meta http-equiv="refresh" content="12">
<title>El Socio · Mac apagado</title>
<meta name="apple-mobile-web-app-capable" content="yes">
<meta name="apple-mobile-web-app-status-bar-style" content="black-translucent">
<meta name="theme-color" content="#0a0a0a">
<style>
  *{box-sizing:border-box}
  html,body{margin:0;min-height:100%;background:#0a0a0a;color:#f8fafc;
    font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,sans-serif;}
  body{display:flex;align-items:center;justify-content:center;padding:24px;}
  .box{width:100%;max-width:340px;background:#141416;border:1px solid #2a2a2d;
    border-radius:20px;padding:28px 22px;text-align:center;}
  .dot{width:12px;height:12px;border-radius:50%;background:#d4a62a;margin:0 auto 14px;}
  h1{margin:0 0 8px;font-size:19px;font-weight:700;}
  p{margin:0 0 18px;font-size:13px;line-height:1.5;color:#94a3b8;}
  button{width:100%;padding:13px;border:0;border-radius:14px;background:#9c1c2e;
    color:#fff;font-size:14px;font-weight:600;cursor:pointer;}
</style>
</head>
<body>
  <div class="box">
    <div class="dot"></div>
    <h1>El Socio en pausa</h1>
    <p>Tu Mac está apagado o reconectando. Apenas lo enciendas, esta app vuelve a cargar tus datos reales sola.</p>
    <button onclick="location.reload()">Reintentar ahora</button>
  </div>
</body>
</html>`;
}

export default {
  async fetch(request, env) {
    const url = new URL(request.url);

    // Endpoint privado para que el Mac actualice la URL del túnel al encender
    if (url.pathname === "/__tunel_update" && request.method === "POST") {
      const key = request.headers.get("X-Update-Key") || "";
      if (!env.UPDATE_KEY || !timingSafeEqual(key, env.UPDATE_KEY)) {
        return new Response(JSON.stringify({ ok: false, error: "unauthorized" }), {
          status: 401,
          headers: { "Content-Type": "application/json; charset=utf-8" },
        });
      }
      let body;
      try {
        body = await request.json();
      } catch {
        return new Response(JSON.stringify({ ok: false, error: "bad_json" }), {
          status: 400,
          headers: { "Content-Type": "application/json; charset=utf-8" },
        });
      }
      const target = String((body && body.url) || "").trim().replace(/\/+$/, "");
      if (!RE_TUNNEL_URL.test(target)) {
        return new Response(JSON.stringify({ ok: false, error: "invalid_tunnel_url" }), {
          status: 400,
          headers: { "Content-Type": "application/json; charset=utf-8" },
        });
      }
      await env.ELSOCIO_KV.put("tunnel_url", target);
      return new Response(JSON.stringify({ ok: true }), {
        status: 200,
        headers: { "Content-Type": "application/json; charset=utf-8" },
      });
    }

    // Raíz va directo al monitor móvil
    if (url.pathname === "/" && request.method === "GET") {
      return Response.redirect(new URL("/monitor.html", url.origin).toString(), 302);
    }

    const base = (await env.ELSOCIO_KV.get("tunnel_url")) || "";
    if (!base || !RE_TUNNEL_URL.test(base)) {
      if (url.pathname.startsWith("/api/")) {
        return new Response(JSON.stringify({ error: "mac_offline" }), {
          status: 503,
          headers: { "Content-Type": "application/json; charset=utf-8", "Cache-Control": "no-store" },
        });
      }
      return new Response(offlineHtml(), {
        status: 503,
        headers: { "Content-Type": "text/html; charset=utf-8", "Cache-Control": "no-store" },
      });
    }

    const targetUrl = new URL(url.pathname + url.search, base);
    const fwdHeaders = new Headers(request.headers);
    fwdHeaders.set("Host", targetUrl.host);
    fwdHeaders.set("X-Forwarded-Proto", "https");
    const clientIp = request.headers.get("CF-Connecting-IP");
    if (clientIp) fwdHeaders.set("X-Forwarded-For", clientIp);

    const hasBody = !["GET", "HEAD"].includes(request.method.toUpperCase());
    try {
      const upstream = await fetch(targetUrl.toString(), {
        method: request.method,
        headers: fwdHeaders,
        body: hasBody ? request.body : undefined,
        redirect: "manual",
      });

      // Cloudflare devuelve 530 / 502 cuando el túnel del Mac está apagado
      if (upstream.status === 530 || upstream.status === 502) {
        if (url.pathname.startsWith("/api/")) {
          return new Response(JSON.stringify({ error: "mac_offline" }), {
            status: 503,
            headers: { "Content-Type": "application/json; charset=utf-8", "Cache-Control": "no-store" },
          });
        }
        return new Response(offlineHtml(), {
          status: 503,
          headers: { "Content-Type": "text/html; charset=utf-8", "Cache-Control": "no-store" },
        });
      }

      const respHeaders = new Headers(upstream.headers);
      respHeaders.delete("alt-svc");
      return new Response(upstream.body, {
        status: upstream.status,
        statusText: upstream.statusText,
        headers: respHeaders,
      });
    } catch {
      if (url.pathname.startsWith("/api/")) {
        return new Response(JSON.stringify({ error: "mac_offline" }), {
          status: 503,
          headers: { "Content-Type": "application/json; charset=utf-8", "Cache-Control": "no-store" },
        });
      }
      return new Response(offlineHtml(), {
        status: 503,
        headers: { "Content-Type": "text/html; charset=utf-8", "Cache-Control": "no-store" },
      });
    }
  },
};
