"""Entrée rapide de l'interface : `streamlit run app/serveur.py`.

Même application que main.py, servie compressée (Streamlit ne compresse pas ses fichiers) et avec une
page d'accueil complétée : langue, description, et place de la barre latérale réservée dès le premier
affichage pour que rien ne saute. `streamlit run app/main.py` marche aussi, en plus lent à charger.
"""
from __future__ import annotations

from pathlib import Path

from starlette.middleware import Middleware
from starlette.middleware.gzip import GZipMiddleware
from starlette.responses import PlainTextResponse
from starlette.routing import Route
from streamlit.starlette import App

ICI = Path(__file__).resolve().parent
# Écran d'attente : visible tout de suite, retiré dès que Streamlit a fini son premier passage (8 s au plus).
# Sans lui, Streamlit dessine des cadres gris qui bougent plusieurs fois pendant le chargement.
TETE = """<meta name="description" content="Aide à la décision pour la vente des produits forestiers des productrices rurales en Tunisie : scénarios, carte, tournées et prix.">
<link rel="preload" href="/app/static/caprasimo.woff2" as="font" type="font/woff2" crossorigin>
<link rel="preload" href="/app/static/figtree.woff2" as="font" type="font/woff2" crossorigin>
<style>
@font-face{font-family:Caprasimo;src:url(/app/static/caprasimo.woff2) format("woff2");font-display:swap}
@font-face{font-family:Figtree;src:url(/app/static/figtree.woff2) format("woff2");font-weight:300 900;font-display:swap}
body{background:#ffffff;margin:0}
.attente #root,.attente #root *{visibility:hidden!important}
#attente{display:none}.attente #attente{display:flex;position:fixed;inset:0;z-index:9;background:#ffffff;font:16px/1.5 Figtree,sans-serif;color:#2a1533}
#attente aside{width:300px;background:#33163d;flex:none;padding:16px 30px;box-sizing:border-box}
#attente p{margin:auto;display:flex;gap:12px;align-items:center;font-size:18px;font-weight:600}
#attente p::before{content:"";width:22px;height:22px;border-radius:50%;border:3px solid #ded3e2;border-top-color:#6a2c70;animation:tour .8s linear infinite}
@keyframes tour{to{transform:rotate(1turn)}}
@media(max-width:767px){#attente aside{display:none}}
@media(prefers-reduced-motion:reduce){#attente p::before{animation:none}}
</style>
<style>__STYLE__</style>
<script>
(function(){var r=document.documentElement;r.classList.add("attente");
function fin(){r.classList.remove("attente");clearInterval(t)}
var t=setInterval(function(){var a=document.querySelector("[data-testid=stApp]");
if(a&&a.getAttribute("data-test-script-state")==="notRunning"&&document.querySelector("[data-testid=stMain] [data-testid=stElementContainer]")&&!document.querySelector("[data-testid=stMain] [data-testid=stSkeleton]"))fin()},60);
setTimeout(fin,8000)})()
</script></head>""".replace("__STYLE__", (ICI / "style.css").read_text(encoding="utf-8"))
CORPS = """<div id="attente" role="status"><aside><img src="/app/static/logo.svg" alt="" width="212" height="40" style="margin-left:0"></aside><p>Chargement de l'application…</p></div>"""


class Accueil:
    """Complète le HTML de la page (les autres réponses passent sans changement)."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        debut, corps, html = None, b"", False
        # Réponse demandée en clair pour pouvoir la modifier ; GZipMiddleware la compresse ensuite.
        scope = {**scope, "headers": [h for h in scope["headers"] if h[0] != b"accept-encoding"]}

        async def envoyer(m):
            nonlocal debut, corps, html
            if m["type"] == "http.response.start":
                h = dict(m["headers"])
                html = h.get(b"content-type", b"").startswith(b"text/html") and m["status"] == 200 \
                    and not scope["path"].startswith("/component/")
                if not html:
                    if scope["path"].endswith(("/carte.js", "/carte.css")):  # sinon Cloudflare garde l'ancienne carte 4 h
                        m = {**m, "headers": [x for x in m["headers"] if x[0].lower() != b"cache-control"]
                             + [(b"cache-control", b"private, no-store")]}
                    return await send(m)
                debut = m
            elif m["type"] == "http.response.body" and html:
                corps += m.get("body", b"")
                if m.get("more_body"):
                    return
                neuf = corps.replace(b'<html lang="en">', b'<html lang="fr">', 1).replace(b"</head>", TETE.encode(), 1) \
                    .replace(b"<title>Streamlit</title>", b"<title>Projet RO</title>", 1) \
                    .replace(b'<div id="root"', CORPS.encode() + b'<div id="root"', 1)
                exclus = {b"content-length", b"etag", b"last-modified"}
                debut["headers"] = [(k, v) for k, v in debut["headers"] if k.lower() not in exclus] + \
                    [(b"content-length", str(len(neuf)).encode())]
                await send(debut)
                await send({"type": "http.response.body", "body": neuf})
            else:
                await send(m)

        await self.app(scope, receive, envoyer)


async def robots(_):
    return PlainTextResponse("User-agent: *\nDisallow:\n")


app = App("main.py", routes=[Route("/robots.txt", robots)], middleware=[Middleware(GZipMiddleware, minimum_size=1000), Middleware(Accueil)])
