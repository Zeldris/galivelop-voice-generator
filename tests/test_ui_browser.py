"""F5.7: the web interface run for real in a headless Chrome over the DevTools protocol (tests/browser.py). The API
does not exist yet (F4), so the server is the static one of ``gvoice/server.py`` (in a thread, free port) and the page
opens with ``?mock=1`` (the in-browser simulator, ``gvoice/ui/mock/api-mock.js``). Every scenario ends by asserting the
page reported no exception, no console error, no CSP violation and no failed load. Skipped when no Chrome is found
(see ``GVOICE_TEST_CHROME``)."""
import json
import os
import unittest

from gvoice import server
from tests import browser

PROJECT = "example-world"
ORDER = "narrator"


class WithTmpdir(unittest.TestCase):
    def test_a_host_flatpak_chrome_gets_tmpdir_after_host_and_after_run(self):
        cmd = ["flatpak-spawn", "--host", "flatpak", "run", "com.google.Chrome"]
        self.assertEqual(browser.with_tmpdir(cmd, "/p/tmp"), [
            "flatpak-spawn", "--host", "--env=TMPDIR=/p/tmp", "flatpak", "run", "--env=TMPDIR=/p/tmp", "com.google.Chrome"])
        self.assertEqual(cmd[1], "--host")  # the input is not modified

    def test_a_host_command_that_is_not_flatpak_run_gets_it_only_after_host_and_other_commands_none(self):
        self.assertEqual(browser.with_tmpdir(["flatpak-spawn", "--host", "chromium"], "/t"),
                         ["flatpak-spawn", "--host", "--env=TMPDIR=/t", "chromium"])
        self.assertEqual(browser.with_tmpdir(["chromium-browser"], "/t"), ["chromium-browser"])


def chrome_or_stop(find=browser.find_chrome, env=None):
    """The Chrome command. Without it: in the CI (``GITHUB_ACTIONS == "true"``; ``CI`` is ignored: ``ci-local.py`` sets it on a developer machine) the test FAILS (a skipped browser
    test there hides a broken interface, REVIEW.md); elsewhere it is skipped."""
    command = find()
    if command:
        return command
    env = os.environ if env is None else env
    if env.get("GITHUB_ACTIONS") == "true":
        raise AssertionError("no Chrome/Chromium found in the CI: install one or set GVOICE_TEST_CHROME")
    raise unittest.SkipTest("no Chrome/Chromium found (set GVOICE_TEST_CHROME)")


class ChromeOrStop(unittest.TestCase):
    def test_a_found_chrome_is_returned_whatever_the_environment(self):
        self.assertEqual(chrome_or_stop(lambda: ["/x/chrome"], {"CI": "true"}), ["/x/chrome"])

    def test_without_chrome_it_is_skipped_locally(self):
        with self.assertRaises(unittest.SkipTest) as cm:
            chrome_or_stop(lambda: None, {})
        self.assertIn("no Chrome", str(cm.exception))

    def test_without_chrome_it_fails_in_the_ci_with_a_clear_message(self):
        with self.assertRaises(AssertionError) as cm:
            chrome_or_stop(lambda: None, {"GITHUB_ACTIONS": "true"})
        self.assertIn("in the CI", str(cm.exception))

    def test_ci_variable_or_false_values_do_not_count_as_the_ci(self):
        for env in ({"CI": "true"}, {"CI": "false"}, {"GITHUB_ACTIONS": "false"}, {"GITHUB_ACTIONS": "0"}, {"CI": "1", "GITHUB_ACTIONS": ""}):
            with self.assertRaises(unittest.SkipTest, msg=str(env)) as cm:
                chrome_or_stop(lambda: None, env)
            self.assertIn("no Chrome", str(cm.exception))


class GotoWaitsForItsOwnLoader(unittest.TestCase):
    def test_a_late_load_of_the_previous_document_does_not_count(self):
        page = browser.Page(None, "s", [])
        page.call = lambda method, params=None, timeout=30: {"loaderId": "NEW"}
        page.evaluate = lambda expression, timeout=30: True
        events = [{"method": "Page.lifecycleEvent", "params": {"name": "load", "loaderId": "OLD"}}]
        page.pump = lambda seconds=0.2: page._event(events.pop(0)) if events else None
        real_time = browser.time.time
        ticks = iter(range(0, 10000, 5))
        browser.time.time = lambda: next(ticks)   # the 15 s deadline passes without a load of NEW
        try:
            with self.assertRaises(browser.CdpError) as cm:
                page.goto("http://x/")
        finally:
            browser.time.time = real_time
        self.assertIn("load event of http://x/", str(cm.exception))

    def test_the_load_of_the_navigated_loader_is_enough(self):
        page = browser.Page(None, "s", [])
        page.call = lambda method, params=None, timeout=30: {"loaderId": "NEW"}
        page.evaluate = lambda expression, timeout=30: True
        events = [{"method": "Page.lifecycleEvent", "params": {"name": "load", "loaderId": "OLD"}},
                  {"method": "Page.lifecycleEvent", "params": {"name": "load", "loaderId": "NEW"}}]
        page.pump = lambda seconds=0.2: page._event(events.pop(0)) if events else None
        page.goto("http://x/")


class UiBase(unittest.TestCase):
    """One server and one browser for the whole class; each test opens a fresh tab."""

    @classmethod
    def setUpClass(cls):
        # Without Chrome each test skips (or fails, in the CI) in setUp, not here: a class-level skip runs 0 tests and
        # the related-tests runner of the workflow (tests-for.py) takes the missing count for an unmatched -k pattern.
        chrome = browser.find_chrome()
        if not chrome:
            return
        try:
            cls.srv = server.make_server(0)
            cls.port = cls.srv.port
            server.start_thread(cls.srv)
            cls.browser = browser.Browser(chrome)
        except BaseException:
            cls.tearDownClass()
            raise

    @classmethod
    def tearDownClass(cls):
        if getattr(cls, "browser", None):
            cls.browser.close()
        if getattr(cls, "srv", None):
            cls.srv.shutdown()
            cls.srv.server_close()

    def setUp(self):
        if not getattr(self, "browser", None):
            chrome_or_stop()
        self.page = self.browser.new_page()
        self.browser.take_problems()
        self.addCleanup(self.close_page)

    def close_page(self):
        self.shut(self.page)

    def shut(self, page):
        """Closes the tab itself (Chromium keeps it alive when only its socket closes), then the socket."""
        page.close()
        if page in self.browser.pages:
            self.browser.pages.remove(page)

    def replace_page(self, width, height):
        self.shut(self.page)
        self.page = self.browser.new_page(width=width, height=height)

    # helpers ---------------------------------------------------------------------------------------------------
    def open(self, route="/", wait="document.querySelector('#main h1')"):
        """Opens ``route`` (a hash route) on the simulator and waits for ``wait``."""
        self.page.goto("http://127.0.0.1:%d/ui/index.html?mock=1#%s" % (self.port, route))
        self.page.wait(wait)

    def js(self, expression):
        return self.page.evaluate(expression)

    def choose(self, select_id, value):
        self.js("(() => { const s = document.getElementById(%s); s.value = %s; s.dispatchEvent(new Event('change')); })()"
                % (json.dumps(select_id), json.dumps(value)))

    def click(self, selector):
        self.page.wait("document.querySelector(%s)" % json.dumps(selector))
        self.js("document.querySelector(%s).click()" % json.dumps(selector))

    def no_problems(self):
        self.page.pump(0.3)
        self.assertEqual(self.browser.take_problems(), [])


class Browse(UiBase):
    """Language and theme."""

    def texts(self):
        return self.js("[...document.querySelectorAll('[data-i18n]')].map(e => e.textContent.trim())")

    def test_language_switches_texts_and_the_html_lang(self):
        self.open("/", "document.querySelector('.project-card')")
        self.assertEqual(self.js("document.documentElement.lang"), "es")
        es = self.texts()
        self.assertIn("Saltar al contenido", es)
        self.choose("lang", "en")
        self.page.wait("document.documentElement.lang === 'en'")
        en = self.texts()
        self.assertEqual(len(en), len(es))
        self.assertNotEqual(en, es)
        self.assertNotIn("Saltar al contenido", en)
        self.choose("lang", "es")
        self.page.wait("document.documentElement.lang === 'es'")
        self.assertEqual(self.texts(), es)
        self.js("localStorage.clear()")
        self.no_problems()

    def test_theme_sets_the_attribute_and_the_background(self):
        self.open("/", "document.querySelector('.project-card')")
        background = lambda: self.js("getComputedStyle(document.body).backgroundColor")
        attribute = lambda: self.js("document.documentElement.dataset.theme || null")
        self.choose("theme", "light")
        self.assertEqual(attribute(), "light")
        light = background()
        self.choose("theme", "dark")
        self.assertEqual(attribute(), "dark")
        dark = background()
        self.assertNotEqual(light, dark)
        self.choose("theme", "auto")
        self.assertIsNone(attribute())   # auto: no attribute, the CSS follows prefers-color-scheme
        # the emulated media decides what auto looks like
        for scheme, expected in (("dark", dark), ("light", light)):
            self.page.call("Emulation.setEmulatedMedia", {"features": [{"name": "prefers-color-scheme", "value": scheme}]})
            self.assertEqual(background(), expected, "auto does not follow prefers-color-scheme: %s" % scheme)
        self.js("localStorage.clear()")
        self.no_problems()


class Screens(UiBase):
    # Sondeo de maquetación (as in gimg): the page does not scroll sideways, nothing visible leaves the window and no
    # element in flow overlaps its next sibling. Returns the list of readable problems.
    FIT_PROBE = r"""(() => {
      const W = innerWidth, out = [];
      const name = e => e.tagName.toLowerCase() + (e.id ? '#' + e.id : '') + [...e.classList].map(c => '.' + c).join('');
      const shown = e => { const r = e.getBoundingClientRect(), cs = getComputedStyle(e);
        return r.width > 0 && r.height > 0 && cs.visibility !== 'hidden' && !e.closest('.sr-only'); };
      if (document.documentElement.scrollWidth > W + 1) out.push('página ' + document.documentElement.scrollWidth + ' px de ancho');
      const clipped = e => { for (let a = e.parentElement; a; a = a.parentElement) {
        const o = getComputedStyle(a).overflowX; if (o !== 'visible') return true; } return false; };
      const side = (e, n) => !n || ['absolute', 'fixed'].includes(getComputedStyle(n).position) ||
        ['absolute', 'fixed'].includes(getComputedStyle(e).position);
      const overlap = (r, q) => Math.min(r.right, q.right) - Math.max(r.left, q.left) > 2 &&
        Math.min(r.bottom, q.bottom) - Math.max(r.top, q.top) > 2;
      for (const e of document.querySelectorAll('body *')) {   // una sola pasada por el DOM
        if (!shown(e) || (e.closest('svg') && e.tagName.toLowerCase() !== 'svg')) continue;   // the parts of an icon touch by design
        const r = e.getBoundingClientRect(), cs = getComputedStyle(e);
        if ((r.right > W + 1 || r.left < -1) && !clipped(e)) out.push(name(e) + ' sale del ancho (' + Math.round(r.left) + '..' + Math.round(r.right) + ')');
        const n = e.nextElementSibling;
        if (n && shown(n) && cs.display !== 'contents' && !side(e, n) && overlap(r, n.getBoundingClientRect()))
          out.push(name(e) + ' pisa a ' + name(n));
        const p = e.parentElement, pn = p && p.nextElementSibling;
        if (pn && shown(pn) && getComputedStyle(p).overflowY === 'visible' && !side(e, pn) && overlap(r, pn.getBoundingClientRect()))
          out.push(name(e) + ' se sale de ' + name(p) + ' y pisa a ' + name(pn));
        if (e.clientHeight > 2 && (cs.overflowY === 'hidden' || cs.overflowY === 'clip') && e.scrollHeight > e.clientHeight + 2)
          out.push(name(e) + ' corta su contenido (' + e.scrollHeight + ' > ' + e.clientHeight + ')');
        if (['auto', 'scroll'].includes(cs.overflowX) && e.scrollWidth > e.clientWidth + 1 && !e.matches('.tabs'))
          out.push(name(e) + ' se desplaza a lo ancho (' + e.scrollWidth + ' > ' + e.clientWidth + ')');
      }
      return [...new Set(out)].slice(0, 12);
    })()"""

    def test_the_fit_probe_sees_what_sticks_out_of_an_auto_overflow_box(self):
        # (el hijo se estiliza por CSSOM: la CSP no deja `style=""` en el HTML)
        self.open("/", "document.querySelector('.project-card')")
        self.assertEqual(self.js(self.FIT_PROBE), [])
        self.js("""(() => { const d = document.createElement('div'); d.id = 'probe-box'; d.style.cssText = 'overflow:auto;width:100px';
            const c = document.createElement('div'); c.style.cssText = 'width:300px;height:10px';
            d.append(c); document.body.append(d); return true; })()""")
        self.assertEqual([p for p in self.js(self.FIT_PROBE) if "probe-box" in p], ["div#probe-box se desplaza a lo ancho (300 > 100)"])

    def test_the_fit_probe_sees_what_leaves_the_window(self):
        self.replace_page(360, 800)
        self.open("/", "document.querySelector('.project-card')")
        self.js("""(() => { const d = document.createElement('div'); d.id = 'wide'; d.style.cssText = 'width:600px;height:10px';
            document.body.append(d); return true; })()""")
        found = self.js(self.FIT_PROBE)
        self.assertTrue(any("página" in p for p in found), found)
        self.assertTrue(any(p.startswith("div#wide sale del ancho") for p in found), found)

    def test_main_screens_fit_at_360_768_and_1280(self):
        order = "%s/o/%s" % (PROJECT, ORDER)
        screens = [
            ("proyectos", "/", "document.querySelector('.project-card')"),
            ("proyecto", "/p/%s" % PROJECT, "document.querySelector('#main h1') && document.querySelector('a.card')"),
            ("pedido con tomas", "/p/%s" % order, "document.querySelector('#main h1') && document.querySelectorAll('.take-card').length >= 2"),
            ("comparación A/B", "/p/%s/ab?a=2&b=3" % order, "document.querySelector('#main h1') && document.querySelector('.compare-transport')"),
        ]
        for width in (360, 768, 1280):
            self.replace_page(width, 800)
            for label, route, ready in screens:
                with self.subTest(width=width, screen=label):
                    try:
                        self.open(route, ready)
                        self.page.pump(0.3)
                        self.assertEqual(self.js(self.FIT_PROBE), [])
                    finally:   # un diálogo modal abierto inutilizaría las pantallas siguientes
                        self.js("document.querySelectorAll('dialog[open]').forEach(d => d.close())")
        self.no_problems()


class QueueDrawer(UiBase):
    """The queue pill and its drawer on the simulator's queue (1 running, 1 queued, 1 failed)."""

    def entry(self, n):
        return "#queue-drawer .queue-entry[data-entry='%d']" % n

    def test_pill_drawer_cancel_and_clear(self):
        self.open("/", "document.querySelector('.queue-pill')")
        self.page.wait("document.querySelector('.queue-pill').textContent.includes('1 en cola')")
        self.click(".queue-pill")
        self.page.wait("!document.getElementById('queue-drawer').hidden")
        self.page.wait("document.querySelectorAll('#queue-drawer .queue-entry').length === 3")
        # la fallida dice por qué, con ✗ y texto (nunca solo color)
        failed = self.js("document.querySelector(%s).textContent" % json.dumps(self.entry(0)))
        self.assertIn("✗", failed)
        self.assertIn("out of memory", failed)
        # cancelar la confirmación no toca nada
        self.click("[data-fid=clear-all]")
        self.page.wait("document.querySelector('dialog.confirm[open]')")
        self.click("dialog.confirm button:not(.btn-danger)")
        self.page.wait("!document.querySelector('dialog.confirm[open]')")
        self.assertTrue(self.js("document.querySelector(%s).classList.contains('is-queued')" % json.dumps(self.entry(2))))
        # confirmarla cancela lo que espera
        self.click("[data-fid=clear-all]")
        self.page.wait("document.querySelector('dialog.confirm[open]')")
        self.click("dialog.confirm button.btn-danger")
        self.page.wait("document.querySelector(%s + '.is-cancelled')" % json.dumps(self.entry(2)))
        self.page.wait("!document.querySelector('.queue-pill').textContent.includes('en cola')")
        # Esc cierra el cajón
        self.page.key("Escape")
        self.page.wait("document.getElementById('queue-drawer').hidden")
        self.no_problems()

    def test_cancel_one_entry(self):
        self.open("/", "document.querySelector('.queue-pill')")
        self.click(".queue-pill")
        self.click("[data-fid=cancel-2]")
        self.page.wait("document.querySelector(%s + '.is-cancelled')" % json.dumps(self.entry(2)))
        self.no_problems()

    def test_the_open_drawer_fits_at_360_768_and_1280(self):
        for width in (360, 768, 1280):
            with self.subTest(width=width):
                self.replace_page(width, 800)
                self.open("/", "document.querySelector('.queue-pill')")
                self.click(".queue-pill")
                self.page.wait("document.querySelectorAll('#queue-drawer .queue-entry').length === 3")
                self.page.pump(0.3)
                self.assertEqual(self.js(Screens.FIT_PROBE), [])
        self.no_problems()


class SampleVoice(UiBase):
    """0.3.2: a voice from a sample, created in the dialog and seen in its order (on the simulator)."""

    def fill(self, field, value):
        self.js("(() => { const e = document.getElementById(%s); e.value = %s; e.dispatchEvent(new Event('input')); })()"
                % (json.dumps(field), json.dumps(value)))

    def test_sample_mode_creates_the_voice_and_its_order_shows_the_sample_take(self):
        self.open("/p/%s" % PROJECT, "document.querySelector('#main h1') && document.querySelector('a.card')")
        self.click(".filters .btn-primary")
        self.page.wait("document.querySelector('dialog.new-order[open]')")
        self.choose("no-origin", "sample")
        self.page.wait("document.getElementById('no-sample').offsetParent")
        self.assertEqual(self.js("[!!document.getElementById('no-design').offsetParent, !!document.getElementById('no-common').offsetParent]"), [False, False])
        self.assertEqual(self.js("document.getElementById('no-locale').value"), "es-ES")
        self.assertEqual(self.js(Screens.FIT_PROBE), [])
        for field, value in (("no-key", "ana"), ("no-sample-audio", "/home/deck/ana.wav"), ("no-sample-text", "Hola, soy Ana."),
                             ("no-sample-source", "grabación propia"), ("no-sample-license", "CC0-1.0")):
            self.fill(field, value)
        self.click("dialog.new-order button[type=submit]")
        self.page.wait("!document.querySelector('dialog.new-order')")
        self.page.wait("document.querySelector('a.order-row[aria-label=ana]')")
        row = self.js("document.querySelector('a.order-row[aria-label=ana]').textContent")
        self.assertIn("Muestra", row)
        self.assertIn("Hola, soy Ana.", row)
        self.open("/p/%s/o/ana" % PROJECT, "document.querySelector('.take-card')")
        card = self.js("document.querySelector('.take-card').textContent")
        self.assertIn("Muestra", card)
        self.assertIn("grabación propia", card)
        self.assertNotIn("semilla", self.js("document.querySelector('.take-card .take-meta').textContent"))  # the card as a whole names the seed in a criterion
        self.assertNotIn("null", card)
        self.assertTrue(self.js("[...document.querySelectorAll('button')].find(b => b.textContent.includes('Pedir más tomas')).disabled"))
        self.assertEqual(self.js(Screens.FIT_PROBE), [])
        self.no_problems()


class SamplingAndListening(UiBase):
    """0.4.4: the sampling section of the new-order dialog, the checks of a take and its listening sheet, on the simulator."""

    def toasts(self):
        return self.js("document.getElementById('toasts').textContent")

    def fill(self, field, value):
        self.js("(() => { const e = document.getElementById(%s); e.value = %s; e.dispatchEvent(new Event('input')); })()"
                % (json.dumps(field), json.dumps(value)))

    def test_the_sampling_section_opens_flags_a_bad_field_and_fits_at_360_and_1280(self):
        for width in (360, 1280):
            self.replace_page(width, 800)
            self.open("/p/%s" % PROJECT, "document.querySelector('#main h1') && document.querySelector('a.card')")
            self.click(".filters .btn-primary")
            self.page.wait("document.querySelector('dialog.new-order[open]')")
            self.assertFalse(self.js("document.getElementById('no-sampling').open"))
            self.js("document.getElementById('no-sampling').open = true")
            self.page.pump(0.2)
            self.assertEqual(self.js(Screens.FIT_PROBE), [], width)
            self.js("document.getElementById('no-sampling').open = false")
            for field, value in (("no-key", "zed"), ("no-testtext", "Hola."), ("no-sheet-age", "adult"), ("no-sampling-topK", "0")):
                self.fill(field, value)
            self.click("dialog.new-order button[type=submit]")
            self.page.wait("!document.getElementById('no-error').hidden")
            self.assertTrue(self.js("document.getElementById('no-sampling').open"), "a bad field opens the section")
            self.assertIn("Top-k: tiene que estar entre 1 y 1000", self.js("document.getElementById('no-error').textContent"))
            self.assertEqual(self.js("!!document.querySelector('a.order-row[aria-label=zed]')"), False)  # nothing was created
            self.fill("no-sampling-topK", "40")
            self.click("dialog.new-order button[type=submit]")
            self.page.wait("!document.querySelector('dialog.new-order')")
        self.no_problems()

    def test_a_take_shows_its_checks_and_rates_and_choosing_a_failed_eliminatory_warns(self):
        self.open("/p/%s/o/%s" % (PROJECT, ORDER), "document.querySelectorAll('.take-card').length >= 3")
        card = lambda n: "document.querySelector('.take-card[data-take=\"%d\"]')" % n  # noqa: E731
        checks = self.js(card(1) + ".querySelector('.take-checks').textContent")
        self.assertIn("La toma es muy rápida", checks)
        self.assertEqual(self.js(card(1) + ".querySelectorAll('.take-checks li[data-code]').length"), 2)
        self.assertTrue(self.js("!!" + card(1) + ".querySelector('.take-checks svg')"))
        # one row per criterion; a «no» on an eliminatory one is flagged with its text visible
        self.assertEqual(self.js(card(3) + ".querySelectorAll('.listening-row').length"), 5)
        self.assertEqual(self.js("[...%s.querySelectorAll('.listening-failed')].filter(e => e.offsetParent).length" % card(3)), 1)
        row = card(1) + ".querySelector('.listening-row[data-criterion=theta]')"
        self.js("[...%s.querySelectorAll('button')].find(b => b.textContent === 'No').click()" % row)
        self.page.wait(row + ".classList.contains('is-failed')")
        self.assertEqual(self.js("%s.querySelector('button[aria-pressed=true]').textContent" % row), "No")
        self.assertTrue(self.js("!!" + row + ".querySelector('.listening-failed').offsetParent"))
        self.js("[...%s.querySelectorAll('button')].find(b => b.textContent.trim() === 'Elegir').click()" % card(3))
        self.page.wait("document.getElementById('toasts').textContent.includes('eliminatorios')")
        self.assertIn("Toma 3 elegida", self.toasts())
        self.page.wait("%s.classList.contains('is-chosen')" % card(3))   # the warning did not prevent it
        self.no_problems()


if __name__ == "__main__":
    unittest.main()
