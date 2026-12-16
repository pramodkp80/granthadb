#!/usr/bin/env python3
"""Export the configured GranthaDB database as a read-only Cloudflare Pages site.

Run with the project's Python environment: .venv/bin/python export_static.py
The output is written to dist/. Existing files not created by this exporter are
preserved; conflicting unmanaged files cause the export to fail.
"""

import json
import re
import shutil
import tempfile
from html.parser import HTMLParser
from pathlib import Path
from unittest.mock import patch
from urllib.parse import quote, urlsplit, urlunsplit

from sqlalchemy import create_engine
from sqlalchemy.engine import make_url
from sqlalchemy.orm import subqueryload

from config import get_db_url
from models import Grantha, Shloka, Teeka
from sanskrit_workbench import grammar_words
from workbench_index import build_workbench_indexes

ROOT = Path(__file__).resolve().parent
DIST = ROOT / "dist"
MANIFEST = ".granthadb-export.json"
ASSET_LIMIT = 20 * 1024 * 1024
SECTIONS = (
    "original_text", "transliteration", "kannada_transliteration",
    "padaccheda", "anvaya",
    "grammar",
    "english_translation", "kannada_anuvada", "word_meanings",
    "overall_summary",
)


def readonly_engine():
    """Avoid init_db/create_all and open SQLite without write permission."""
    url = make_url(get_db_url())
    if url.drivername.startswith("sqlite"):
        if not url.database or url.database == ":memory:":
            raise ValueError("The static exporter requires an existing SQLite file.")
        path = Path(url.database).resolve(strict=True)
        uri = f"sqlite:///file:{quote(str(path), safe='/')}?mode=ro&uri=true"
        return create_engine(uri)
    return create_engine(url)


def clean_url(value):
    parts = urlsplit(value)
    path = parts.path
    if not parts.scheme and not parts.netloc and path.startswith("/"):
        if re.fullmatch(r"/(?:granthas|reader|knowledge-base|grammar|roots|practice|shlokas/\d+|granthas/\d+/shlokas)", path):
            path += "/"
    return urlunsplit((parts.scheme, parts.netloc, path, parts.query, parts.fragment))


class StaticHTML(HTMLParser):
    """Preserve rendered markup while removing write controls and fixing URLs."""

    def __init__(self):
        super().__init__(convert_charrefs=False)
        self.output = []
        self.skipping = 0

    def handle_starttag(self, tag, attrs):
        values = dict(attrs)
        if self.skipping:
            if tag not in {"area", "base", "br", "col", "embed", "hr", "img",
                           "input", "link", "meta", "param", "source", "track", "wbr"}:
                self.skipping += 1
            return
        target = values.get("href") or values.get("action") or ""
        path = urlsplit(target).path.rstrip("/")
        if (tag == "a" and re.search(r"/(?:new|edit|delete)$", path)) or (
            tag == "form" and (values.get("method", "").lower() == "post"
                               or re.search(r"/(?:new|edit|delete)$", path))
        ):
            self.skipping = 1
            return
        raw = self.get_starttag_text()
        if tag in {"a", "form"}:
            raw = re.sub(
                r"""(\b(?:href|action)\s*=\s*)(["'])(.*?)\2""",
                lambda m: m.group(1) + m.group(2) + clean_url(m.group(3)) + m.group(2),
                raw, flags=re.IGNORECASE,
            )
        self.output.append(raw)

    def handle_startendtag(self, tag, attrs):
        if not self.skipping:
            self.output.append(self.get_starttag_text())

    def handle_endtag(self, tag):
        if self.skipping:
            self.skipping -= 1
        else:
            self.output.append(f"</{tag}>")

    def handle_data(self, data):
        if not self.skipping:
            self.output.append(data)

    def handle_entityref(self, name):
        if not self.skipping:
            self.output.append(f"&{name};")

    def handle_charref(self, name):
        if not self.skipping:
            self.output.append(f"&#{name};")

    def handle_comment(self, data):
        if not self.skipping:
            self.output.append(f"<!--{data}-->")

    def handle_decl(self, decl):
        if not self.skipping:
            self.output.append(f"<!{decl}>")


def static_html(html, script=None):
    parser = StaticHTML()
    parser.feed(html)
    parser.close()
    if parser.skipping:
        raise ValueError("Unclosed write control in rendered HTML")
    result = "".join(parser.output)
    result = result.replace(
        "</head>",
        '<link rel="icon" href="data:,"><style>[hidden]{display:none!important}</style></head>',
        1,
    )
    if script:
        result = result.replace("</body>", f'<script src="/static/{script}"></script></body>', 1)
    return result


def write_text(stage, relative, text):
    path = stage / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def write_json(stage, relative, value):
    write_text(stage, relative, json.dumps(value, ensure_ascii=False, separators=(",", ":")))


class ReaderGroups(HTMLParser):
    """Locate complete pre-rendered Reader groups without changing their markup."""

    VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input",
            "link", "meta", "param", "source", "track", "wbr"}

    def __init__(self, html):
        super().__init__(convert_charrefs=False)
        self.html = html
        self.offsets = [0]
        for line in html.splitlines(keepends=True):
            self.offsets.append(self.offsets[-1] + len(line))
        self.depth = 0
        self.start = None
        self.groups = []

    def position(self):
        line, column = self.getpos()
        return self.offsets[line - 1] + column

    def handle_starttag(self, tag, attrs):
        if self.depth:
            if tag not in self.VOID:
                self.depth += 1
        elif tag == "div" and "reader-group" in dict(attrs).get("class", "").split():
            self.start = self.position()
            self.depth = 1

    def handle_startendtag(self, tag, attrs):
        pass

    def handle_endtag(self, tag):
        if self.depth:
            self.depth -= 1
            if not self.depth:
                if tag != "div":
                    raise ValueError("Malformed Reader group markup.")
                end = self.position() + len(f"</{tag}>")
                self.groups.append((self.start, end, self.html[self.start:end]))
                self.start = None


def split_reader_groups(html, shlokas):
    owners = {}
    for shloka in shlokas:
        owners[("shloka", shloka["id"])] = shloka["id"]
        for teeka in shloka["teekas"]:
            owners[("teeka", teeka["id"])] = shloka["id"]
            for tippani in teeka["tippanis"]:
                owners[("tippani", tippani["id"])] = shloka["id"]
    parser = ReaderGroups(html)
    parser.feed(html)
    parser.close()
    if parser.depth:
        raise ValueError("Unclosed Reader group.")
    groups = {}
    for _, _, markup in parser.groups:
        cards = re.findall(r'data-study-card="(shloka|teeka|tippani):(\d+)"', markup)
        ids = {owners[(kind, int(record_id))] for kind, record_id in cards}
        if len(ids) != 1 or next(iter(ids)) in groups:
            raise ValueError("Reader group does not map uniquely to a Shloka.")
        groups[ids.pop()] = markup
    for start, end, _ in reversed(parser.groups):
        html = html[:start] + html[end:]
    return html, groups


def validate_asset_sizes(stage, previous=()):
    for path in stage.rglob("*"):
        if path.is_file() and path.stat().st_size >= ASSET_LIMIT:
            raise ValueError(f"Static asset exceeds the under-20 MiB limit: {path} ({path.stat().st_size} bytes)")
    if DIST.exists():
        for path in DIST.rglob("*"):
            if path.is_file() and path.relative_to(DIST).as_posix() not in previous:
                if path.stat().st_size >= ASSET_LIMIT:
                    raise ValueError(f"Unmanaged static asset exceeds the under-20 MiB limit: {path}")


def fields(record):
    return {
        name: grammar_words(record.word_meanings or [])
        if name == "grammar" else getattr(record, name)
        for name in SECTIONS
    }


def export(stage, web):
    app = web.app
    db = web.get_db()
    try:
        granthas = db.query(Grantha).options(
            subqueryload(Grantha.shlokas).subqueryload(Shloka.teekas)
            .subqueryload(Teeka.tippani_list)
        ).order_by(Grantha.grantha_name).all()
        terms = web.load_dvaita_terms()
        client = app.test_client()

        def render(route):
            response = client.get(route)
            if response.status_code != 200:
                raise RuntimeError(f"Rendering {route} returned HTTP {response.status_code}")
            return response.get_data(as_text=True)

        for route, output, script in (
            ("/", "index.html", "export-search.js"),
            ("/granthas", "granthas/index.html", None),
            ("/reader", "reader/index.html", "export-reader.js"),
            ("/knowledge-base", "knowledge-base/index.html", "export-knowledge.js"),
            ("/grammar", "grammar/index.html", None),
            ("/roots", "roots/index.html", None),
            ("/practice", "practice/index.html", None),
        ):
            write_text(stage, output, static_html(render(route), script))

        search_granthas = []
        search_shlokas = []
        reader_granthas = []
        indexes = build_workbench_indexes(granthas, web.load_sanskrit_patterns())
        for grantha in granthas:
            g = {"id": grantha.id, "grantha_name": grantha.grantha_name,
                 "author": grantha.author, "description": grantha.description,
                 "register": grantha.register or ""}
            search_granthas.append(g)
            write_text(stage, f"granthas/{grantha.id}/shlokas/index.html",
                       static_html(render(f"/granthas/{grantha.id}/shlokas")))
            reader_shlokas = []
            for shloka in grantha.shlokas:
                write_text(stage, f"shlokas/{shloka.id}/index.html",
                           static_html(render(f"/shlokas/{shloka.id}")))
                s = {"id": shloka.id, "grantha_id": grantha.id,
                     "shloka_number": shloka.shloka_number, **fields(shloka)}
                search_shlokas.append(s)
                s = {**s, "related_terms": [t["id"] for t in web.related_dvaita_terms(shloka, terms)]}
                s["teekas"] = []
                for teeka in shloka.teekas:
                    t = {"id": teeka.id, "shloka_id": shloka.id,
                         "teeka_number": teeka.teeka_number, "teeka_author": teeka.teeka_author,
                         "discourse_role": teeka.discourse_role or "",
                         **fields(teeka),
                         "related_terms": [x["id"] for x in web.related_dvaita_terms(teeka, terms)]}
                    t["tippanis"] = [
                        {"id": tp.id, "teeka_id": teeka.id,
                         "tippani_number": tp.tippani_number, "tippani_author": tp.tippani_author,
                         "discourse_role": tp.discourse_role or "",
                         **fields(tp),
                         "related_terms": [x["id"] for x in web.related_dvaita_terms(tp, terms)]}
                        for tp in teeka.tippani_list
                    ]
                    s["teekas"].append(t)
                reader_shlokas.append(s)
            query = "&".join(f"sections={s}" for s in SECTIONS)
            rendered = static_html(render(f"/reader?grantha_id={grantha.id}&level=all&{query}"))
            shell, groups = split_reader_groups(rendered, reader_shlokas)
            group_order = {shloka_id: index for index, shloka_id in enumerate(groups)}
            reader_shlokas.sort(key=lambda shloka: group_order.get(shloka["id"], len(group_order)))
            summaries = []
            for shloka in reader_shlokas:
                url = f"/data/reader/{grantha.id}/shloka_{shloka['id']}.json"
                summaries.append({"id": shloka["id"], "shloka_number": shloka["shloka_number"],
                                  "url": url})
                write_json(stage, url.lstrip("/"), {**shloka, "rendered": groups.pop(shloka["id"], "")})
            if groups:
                raise ValueError(f"Unmatched Reader groups in Grantha {grantha.id}.")
            reader_granthas.append({**g, "shlokas": summaries, "rendered_url": f"/data/reader/{grantha.id}.json"})
            write_json(stage, f"data/reader/{grantha.id}.json",
                       {**g, "shlokas": summaries, "rendered": shell})

        search_shlokas.sort(key=lambda s: (
            next(g["grantha_name"] for g in search_granthas if g["id"] == s["grantha_id"]),
            s["shloka_number"],
        ))
        write_json(stage, "data/search_index.json", {"granthas": search_granthas, "shlokas": search_shlokas})
        write_json(stage, "data/reader_data.json", {"granthas": reader_granthas, "terms": terms})
        write_json(stage, "data/glossary.json", terms)
        write_json(stage, "data/sanskrit_patterns.json", web.load_sanskrit_patterns())
        write_json(stage, "data/dhatu_index.json", {
            "roots": indexes["roots"], "patterns": indexes["patterns"],
        })
        write_json(stage, "data/practice_deck.json", indexes["practice_deck"])
        if (ROOT / "static").is_dir():
            shutil.copytree(ROOT / "static", stage / "static", dirs_exist_ok=True)
        for name, source in (
            ("export-search.js", SEARCH_JS), ("export-reader.js", READER_JS),
            ("export-knowledge.js", KNOWLEDGE_JS),
        ):
            write_text(stage, "static/" + name, source)
        print(f"Rendered {len(granthas)} granthas and {len(search_shlokas)} shlokas.")
    finally:
        db.close()


SEARCH_JS = r"""
(() => {
  const form = document.querySelector('.search-bar').closest('form');
  const input = form.elements.q;
  const select = form.elements.grantha_id;
  select.removeAttribute('onchange');
  const clear = document.createElement('a');
  clear.href = '/';
  clear.className = 'btn btn-sm btn-outline-secondary';
  clear.innerHTML = '<i class="bi bi-x"></i> Clear';
  form.querySelector('.row').append(clear);
  const initial = form.closest('.row').nextElementSibling;
  const results = document.createElement('div');
  results.className = 'row justify-content-center';
  results.innerHTML = '<div class="col-lg-9"></div>';
  initial.after(results);
  const area = results.firstElementChild;
  const esc = value => String(value ?? '').replace(/[&<>"']/g, c =>
    ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const excerpt = (value, n) => {
    const chars = Array.from(value || '');
    return esc(chars.slice(0, n).join('')) + (chars.length > n ? '…' : '');
  };
  let index;
  function show() {
    const params = new URLSearchParams(location.search);
    input.value = params.get('q') || '';
    select.value = params.get('grantha_id') || '';
    const q = input.value.trim().toLocaleLowerCase();
    clear.hidden = !q && !select.value;
    initial.hidden = !!q;
    area.innerHTML = '';
    if (!q || !index) return;
    const granthas = new Map(index.granthas.map(g => [g.id, g]));
    const matches = index.shlokas.filter(s => {
      const g = granthas.get(s.grantha_id);
      const text = [g.grantha_name, g.author, g.description, s.shloka_number,
        s.original_text, s.transliteration, s.kannada_transliteration,
        s.english_translation, s.kannada_anuvada, s.overall_summary,
        JSON.stringify(s.word_meanings || [])].join('\n').toLocaleLowerCase();
      return (!select.value || String(s.grantha_id) === select.value) && text.includes(q);
    });
    const books = index.granthas.filter(g =>
      (!select.value || String(g.id) === select.value) &&
      [g.grantha_name, g.author, g.description].join('\n').toLocaleLowerCase().includes(q));
    if (!matches.length && !books.length) {
      area.innerHTML = `<div class="text-center py-5 text-muted"><i class="bi bi-search fs-1 d-block mb-2"></i>No results found for "<strong>${esc(input.value.trim())}</strong>"</div>`;
      return;
    }
    area.innerHTML = (books.length ? `<p class="text-muted small mb-3"><strong>${books.length}</strong> grantha(s) matching "<strong>${esc(input.value.trim())}</strong>"</p>` +
      books.map(g => `<div class="card mb-3 result-card"><div class="card-body"><span class="badge badge-grantha text-white me-2">${esc(g.grantha_name)}</span>
        <a href="/granthas/${g.id}/shlokas/" class="btn btn-sm btn-outline-primary"><i class="bi bi-list-ul me-1"></i>Shlokas</a>
        ${g.author ? `<p class="text-muted small mt-2 mb-0">${esc(g.author)}</p>` : ''}</div></div>`).join('') : '') +
      `<p class="text-muted small mb-3"><strong>${matches.length}</strong> shloka(s) matching "<strong>${esc(input.value.trim())}</strong>"</p>` +
      matches.map(s => `<div class="card mb-3 result-card"><div class="card-body">
        <div class="d-flex justify-content-between align-items-start mb-2"><div>
        <span class="badge badge-grantha text-white me-2">${esc(granthas.get(s.grantha_id).grantha_name)}</span>
        <span class="badge bg-secondary">Shloka #${esc(s.shloka_number)}</span></div>
        <a href="/shlokas/${s.id}/" class="btn btn-sm btn-outline-primary"><i class="bi bi-eye me-1"></i>View</a></div>
        ${s.transliteration ? `<div class="shloka-text small mb-2">${excerpt(s.transliteration, 200)}</div>` : ''}
        ${s.overall_summary ? `<p class="text-muted small mb-0">${excerpt(s.overall_summary, 180)}</p>` : ''}
        </div></div>`).join('');
  }
  function submit() {
    const params = new URLSearchParams();
    if (input.value.trim()) params.set('q', input.value.trim());
    if (select.value) params.set('grantha_id', select.value);
    history.pushState(null, '', '/' + (params.size ? '?' + params : ''));
    show();
  }
  form.addEventListener('submit', event => { event.preventDefault(); submit(); });
  select.addEventListener('change', submit);
  window.addEventListener('popstate', show);
  fetch('/data/search_index.json').then(r => {
    if (!r.ok) throw new Error(`Search index: HTTP ${r.status}`);
    return r.json();
  }).then(data => { index = data; show(); }).catch(error => {
    area.textContent = 'Unable to load the search index. Please reload the page.';
    area.className = 'col-lg-9 alert alert-danger';
    console.error(error);
  });
})();
"""


READER_JS = r"""
(() => {
  const form = document.querySelector('select[name="grantha_id"]').closest('form');
  const filterCard = form.closest('.card');
  const output = document.createElement('div');
  filterCard.after(output);
  const clear = document.createElement('a');
  clear.href = '/reader/';
  clear.className = 'btn btn-outline-secondary';
  clear.innerHTML = '<i class="bi bi-x-lg me-1"></i>Clear';
  clear.hidden = true;
  form.querySelector('button[type="submit"]').parentElement.append(clear);
  const labels = {
    'Original Text':'original_text', 'Transliteration (IAST)':'transliteration',
    'Kannada Transliteration':'kannada_transliteration',
    'Padaccheda (Sandhi Split)':'padaccheda', 'Anvaya (Prose Order)':'anvaya',
    'Padapāṭha (पदपाठः)':'padaccheda',
    'English Translation':'english_translation', 'Kannada Anuvada':'kannada_anuvada',
    'Word-by-Word Meanings':'word_meanings', 'Overall Summary':'overall_summary',
    'Sanskrit Grammar & Pada Breakdown (व्याकरणम् / ವ್ಯಾಕರಣ)':'grammar'
  };
  const levels = {
    shloka:['shloka'], teeka:['teeka'], shloka_teeka:['shloka','teeka'],
    tippani:['tippani'], all:['shloka','teeka','tippani']
  };
  const cache = {};
  let request = 0;
  function fetchJSON(url) {
    return fetch(url).then(r => {
      if (!r.ok) throw new Error(`Reader data ${url}: HTTP ${r.status}`);
      return r.json();
    });
  }
  function load(gid) {
    cache[gid] ||= fetchJSON('/data/reader/' + encodeURIComponent(gid) + '.json').then(async manifest => {
      const chunks = await Promise.all(manifest.shlokas.map(item => fetchJSON(item.url)));
      return {...manifest, chunks};
    });
    return cache[gid];
  }
  function show() {
    const params = new URLSearchParams(location.search);
    form.elements.grantha_id.value = params.get('grantha_id') || '';
    form.elements.level.value = params.get('level') || 'shloka';
    if (!form.elements.level.value) form.elements.level.value = 'shloka';
    window.syncTippaniAuthors(params.get('tippani_author') || '');
    const author = form.elements.tippani_author.disabled ? '' : form.elements.tippani_author.value;
    let sections = params.getAll('sections');
    if (params.get('grantha_id') && !sections.length) sections = Object.values(labels);
    form.querySelectorAll('input[name="sections"]').forEach(c => {
      c.checked = sections.includes(c.value);
      c.closest('.form-check').style.background = c.checked ? '#fff3cd' : '#fff';
    });
    output.querySelectorAll('.glossary-term').forEach(button => {
      bootstrap.Popover.getInstance(button)?.dispose();
    });
    output.replaceChildren();
    window.initStudyMode?.();
    output.className = '';
    clear.hidden = !params.has('grantha_id');
    const gid = form.elements.grantha_id.value;
    const mine = ++request;
    if (!gid || !sections.length) return;
    output.innerHTML = '<div class="text-center py-5 text-muted" role="status"><div class="spinner-border mb-2" aria-hidden="true"></div><div>Loading Reader content…</div></div>';
    load(gid).then(grantha => {
      if (mine !== request) return;
      output.replaceChildren();
      render(grantha, sections, author);
    }).catch(error => {
      delete cache[gid];
      if (mine !== request) return;
      output.className = 'alert alert-danger';
      output.textContent = 'Unable to load the reader data. Check your connection and press Show again.';
      console.error(error);
    });
  }
  function render(grantha, sections, author) {
    const page = new DOMParser().parseFromString(grantha.rendered, 'text/html');
    const results = page.querySelector('#readerResults');
    if (!results) {
      output.innerHTML = '<div class="text-center py-5 text-muted border rounded">No content found for the selected sections and level.</div>';
      return;
    }
    const glossary = results.querySelector('.glossary-popover-templates');
    grantha.chunks.forEach(chunk => {
      if (!chunk.rendered) return;
      const template = document.createElement('template');
      template.innerHTML = chunk.rendered;
      results.insertBefore(template.content, glossary);
    });
    let count = 0;
    results.querySelectorAll('.reader-card').forEach(card => {
      const kind = card.dataset.kind;
      let visible = false;
      card.querySelectorAll('.reader-body > .section-label').forEach(label => {
        const section = labels[label.textContent.trim()];
        if (!section) throw new Error('Unrecognised reader section: ' + label.textContent);
        const keep = sections.includes(section);
        label.hidden = !keep;
        label.nextElementSibling.hidden = !keep;
        visible ||= keep;
      });
      card.hidden = !visible || !(levels[form.elements.level.value] || []).includes(kind) ||
        (kind === 'tippani' && author && card.dataset.author !== author);
      if (!card.hidden) count++;
    });
    results.querySelectorAll('.reader-group').forEach(group => {
      group.hidden = !Array.from(group.querySelectorAll('.reader-card')).some(c => !c.hidden);
    });
    if (!count) {
      output.innerHTML = '<div class="text-center py-5 text-muted border rounded"><i class="bi bi-inbox fs-1 d-block mb-2"></i>No content found for the selected sections and level.</div>';
      return;
    }
    const controls = page.querySelector('.reader-export-controls');
    const header = controls.previousElementSibling;
    header.querySelector('h5').replaceChildren(
      document.createTextNode(count + ' result(s) — '),
      Object.assign(document.createElement('span'), {className:'fw-normal', textContent:grantha.grantha_name})
    );
    output.append(header, controls, results);
    window.applyPhase4RoleFilter?.();
    window.initGlossaryPopovers(output);
    window.initSanskritScripts?.();
    window.initStudyMode?.();
  }
  function submit() {
    const params = new URLSearchParams(new FormData(form));
    history.pushState(null, '', '/reader/' + (params.size ? '?' + params : ''));
    show();
  }
  form.addEventListener('submit', event => { event.preventDefault(); submit(); });
  window.addEventListener('popstate', show);
  show();
})();
"""


KNOWLEDGE_JS = r"""
(() => {
  const input = document.querySelector('#knowledge-query');
  const form = input.closest('form');
  const clear = document.createElement('a');
  clear.href = '/knowledge-base/';
  clear.className = 'btn btn-outline-secondary';
  clear.textContent = 'Clear';
  form.querySelector('.input-group').append(clear);
  const wrappers = Array.from(document.querySelectorAll('div[id^="term-"]'));
  const count = form.nextElementSibling;
  const empty = document.createElement('div');
  empty.className = 'text-center py-5 text-muted';
  empty.textContent = 'No reference entries found.';
  form.after(empty);
  let terms;
  function searchable(t) {
    const fields = [t.term, t.script, t.kannada, t.category, ...(t.aliases || [])];
    for (const key of ['definition', 'example', 'grammar']) {
      const value = t[key];
      if (typeof value === 'string') fields.push(value);
      else if (value) fields.push(...Object.values(value).filter(v => typeof v === 'string'));
    }
    for (const s of t.sources || []) fields.push([s.title, s.locator, s.note].join(' '));
    return fields.join(' ').toLocaleLowerCase();
  }
  function show() {
    const params = new URLSearchParams(location.search);
    input.value = params.get('q') || '';
    const q = input.value.trim().toLocaleLowerCase();
    const selected = (params.get('term') || '').trim();
    clear.hidden = !q && !selected;
    let visible = 0;
    wrappers.forEach(wrapper => {
      const id = wrapper.id.slice(5);
      const term = terms.get(id);
      const match = term && (!q || searchable(term).includes(q)) && (!selected || id === selected);
      wrapper.hidden = !match;
      const card = wrapper.querySelector('article');
      card.classList.toggle('border', !!selected && id === selected);
      card.classList.toggle('border-2', !!selected && id === selected);
      card.classList.toggle('border-warning', !!selected && id === selected);
      if (match) visible++;
    });
    count.textContent = `${visible} reference entries`;
    empty.hidden = visible !== 0;
  }
  form.addEventListener('submit', event => {
    event.preventDefault();
    const params = new URLSearchParams();
    if (input.value.trim()) params.set('q', input.value.trim());
    history.pushState(null, '', '/knowledge-base/' + (params.size ? '?' + params : ''));
    show();
  });
  window.addEventListener('popstate', show);
  fetch('/data/glossary.json').then(r => {
    if (!r.ok) throw new Error(`Glossary data: HTTP ${r.status}`);
    return r.json();
  }).then(data => { terms = new Map(data.map(t => [t.id, t])); show(); }).catch(error => {
    empty.hidden = false;
    empty.className = 'alert alert-danger';
    empty.textContent = 'Unable to load the glossary. Please reload the page.';
    console.error(error);
  });
})();
"""


def publish(stage):
    generated = {p.relative_to(stage).as_posix() for p in stage.rglob("*") if p.is_file()}
    manifest_text = json.dumps(sorted(generated), indent=2) + "\n"
    if len(manifest_text.encode("utf-8")) >= ASSET_LIMIT:
        raise ValueError("Static export manifest exceeds the under-20 MiB limit.")
    manifest_path = DIST / MANIFEST
    previous = set()
    if manifest_path.exists():
        previous = set(json.loads(manifest_path.read_text(encoding="utf-8")))
        if any(Path(p).is_absolute() or ".." in Path(p).parts for p in previous):
            raise ValueError("Invalid path in previous export manifest.")
    validate_asset_sizes(stage, previous | {MANIFEST})
    for relative in generated:
        target = DIST / relative
        if target.exists() and relative not in previous:
            raise FileExistsError(f"Refusing to overwrite unmanaged file: {target}")
    DIST.mkdir(exist_ok=True)
    for relative in sorted(generated):
        target = DIST / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(stage / relative, target)
    for relative in previous - generated:
        target = DIST / relative
        if target.is_file():
            target.unlink()
    manifest_path.write_text(manifest_text, encoding="utf-8")
    print(f"Exported {len(generated)} files to {DIST}")


def main():
    engine = readonly_engine()
    try:
        # app.py normally calls init_db on import; the exporter must not modify the database.
        with patch("models.init_db", return_value=engine):
            import app as web
        with tempfile.TemporaryDirectory(prefix="granthadb-export-") as directory:
            stage = Path(directory)
            export(stage, web)
            publish(stage)
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
