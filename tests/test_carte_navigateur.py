"""Carte de décision dans un vrai navigateur (facultatif : pip install playwright + Chrome installé).

Une page hôte joue le rôle de Streamlit. Le fond de carte est bloqué : la carte doit rester utilisable.
"""
from __future__ import annotations

import http.server
import json
import re
import shutil
import sys
import threading
from functools import partial
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RACINE / "app"))
pw = pytest.importorskip("playwright.sync_api")
CHROME = shutil.which("google-chrome") or shutil.which("chromium")
NOMS = ("01_baseline", "05_fleet_breakdown")
pytestmark = pytest.mark.skipif(CHROME is None or not all((RACINE / "runs" / n / "hubs.csv").exists() for n in NOMS),
                                reason="Chrome ou runs absents")

HOTE = """<!DOCTYPE html><body style="margin:0"><iframe id="f" style="width:100%;height:850px;border:0"></iframe><script>
window.recu=[];addEventListener('message',e=>{if(!e.data.isStreamlitMessage)return;recu.push(e.data);
if(e.data.type==='streamlit:componentReady')f.contentWindow.postMessage({type:'streamlit:render',args:__ARGS__},'*')});
f.src='index.html'</script>"""


class _Muet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


@pytest.fixture(scope="module")
def base():
    s = http.server.ThreadingHTTPServer(("127.0.0.1", 0), partial(_Muet, directory=str(RACINE / "app" / "composant_carte")))
    threading.Thread(target=s.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{s.server_port}"
    s.shutdown()


@pytest.fixture(scope="module")
def navigateur():
    with pw.sync_playwright() as p:
        b = p.chromium.launch(executable_path=CHROME, args=["--enable-unsafe-swiftshader"])
        yield b
        b.close()


@pytest.fixture
def ouvrir(base, navigateur):
    import carte
    import fichiers as F
    runs = [RACINE / "runs" / n for n in NOMS]
    d = carte.donnees_carte.__wrapped__(tuple(map(str, runs)), tuple(F.signature(r) for r in runs))
    args = json.dumps({"donnees": d, "run": NOMS[0], "semaine": 1})
    ctxs = []

    def _ouvrir(ancre="", largeur=1440):
        ctx = navigateur.new_context(viewport={"width": largeur, "height": 900})
        ctxs.append(ctx)
        page = ctx.new_page()
        page.erreurs = []
        page.on("pageerror", lambda e: page.erreurs.append(str(e)))
        page.route("**/hote.html", lambda r: r.fulfill(body=HOTE.replace("__ARGS__", args), content_type="text/html"))
        page.route(re.compile(r"^https:"), lambda r: r.abort())
        page.goto(f"{base}/hote.html{ancre}")
        f = page.frame_locator("#f")
        f.locator(".obj").first.wait_for()
        page.wait_for_timeout(400)
        return page, f
    yield _ouvrir
    for c in ctxs:
        c.close()


def test_calques_et_fond_absent(ouvrir):
    page, f = ouvrir()
    f.locator("#b-calques").click()
    n = f.locator(".obj").count()
    f.locator("[data-o=client]").uncheck()
    assert 0 < f.locator(".obj").count() < n
    f.locator("#etat").wait_for(timeout=9000)
    for v in ("flux", "att", "tournees"):
        f.locator(f"[data-v={v}]").click()
    assert page.erreurs == []


def test_recherche_selection_echap(ouvrir):
    page, f = ouvrir()
    f.locator("#q").fill("zzzz")
    f.get_by_text("Aucun résultat").wait_for(timeout=5000)
    f.locator("#q").fill("P001")
    f.locator("#res [data-i]").first.wait_for()
    f.locator("#q").press("Enter")
    assert "P001" in f.locator("#insp .type").inner_text()
    page.wait_for_timeout(400)
    assert "sel=productrice%3AP001" in page.url
    f.locator("#map").press("Escape")
    assert f.locator("#x").count() == 0
    assert page.erreurs == []


def test_changer_de_scenario_garde_le_cadrage(ouvrir):
    page, f = ouvrir()
    f.locator(".maplibregl-ctrl-zoom-in").click()
    page.wait_for_timeout(600)
    avant = page.url.split("c=")[-1]
    f.locator("#run").select_option(NOMS[1])
    page.wait_for_timeout(300)
    assert page.url.split("c=")[-1] == avant
    env = page.evaluate("recu.filter(m=>m.type==='streamlit:setComponentValue').at(-1).value")
    assert env == {"run": NOMS[1], "semaine": 1}


def test_lien_restaure_l_etat(ouvrir):
    page, f = ouvrir(f"#run={NOMS[1]}&sem=2&jour=0&vue=flux&fond=aucun&obj=hub.client&sel=hub:H01&c=36.6,8.9,10")
    assert f.locator("#run").input_value() == NOMS[1]
    assert f.locator("#semaines [aria-pressed=true]").inner_text() == "Semaine 2"
    assert f.locator("[data-v=flux]").get_attribute("aria-pressed") == "true"
    f.locator("#b-calques").click()
    assert not f.locator("[data-o=productrice]").is_checked()
    assert "H01" in f.locator("#insp .type").inner_text()
    assert page.erreurs == []


def test_etroit_et_jouer(ouvrir):
    page, f = ouvrir(largeur=420)
    assert f.locator("#calques").is_hidden()
    f.locator("#b-jouer").click()
    assert f.locator("#b-jouer").inner_text() == "■ Arrêter"
    f.locator(".camion").first.wait_for(timeout=5000)
    assert f.locator("#horloge").inner_text().startswith("Jour 1")
    f.locator("#b-jouer").click()
    assert page.evaluate("document.querySelector('#f').contentDocument.documentElement.scrollWidth <= 420")
    assert page.erreurs == []


def test_relief_et_comparaison(ouvrir):
    page, f = ouvrir()
    assert f.locator("#b-ref").is_disabled()  # la semaine normale ne se compare pas à elle-même
    f.locator("#run").select_option(NOMS[1])
    f.locator("#b-ref").click()
    assert f.locator("#b-ref").get_attribute("aria-pressed") == "true"
    f.locator("#b-3d").click()
    page.wait_for_timeout(1200)
    assert "rel=1" in page.url
    assert page.erreurs == []
