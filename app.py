"""
GranthaDB Flask Web UI
======================
Run:  python app.py
Then open http://127.0.0.1:5000
"""

import json
import re
from functools import lru_cache
from pathlib import Path
from flask import Flask, render_template, request, redirect, url_for, flash, jsonify
from markupsafe import Markup, escape
from sqlalchemy import or_, func, Text, cast, Integer
from sqlalchemy.orm import subqueryload
from sqlalchemy.exc import IntegrityError
from config import get_db_url
from models import init_db, get_session, Grantha, Shloka, Teeka, Tippani
from werkzeug.exceptions import BadRequest
from sanskrit_workbench import (
    GRAMMAR_FIELDS, GRAMMAR_LABEL, edited_words, grammar_words,
    script_variants, word_scripts, annotation_scripts,
    load_sanskrit_patterns, pattern_rules, sandhi_notes,
)
from workbench_index import build_workbench_indexes
from workbench_metadata import (
    DISCOURSE_ROLE_CHOICES, DISCOURSE_ROLE_LABELS, DISCOURSE_ROLE_VALUES,
    REGISTER_CHOICES, REGISTER_LABELS, REGISTER_VALUES,
)

app = Flask(__name__)
app.secret_key = "granthadb-secret"
app.jinja_env.filters["script_variants"] = script_variants
app.jinja_env.filters["word_scripts"] = word_scripts
app.jinja_env.filters["annotation_scripts"] = annotation_scripts
app.jinja_env.filters["grammar_words"] = grammar_words
app.jinja_env.globals["GRAMMAR_LABEL"] = GRAMMAR_LABEL
app.jinja_env.globals["REGISTER_LABELS"] = REGISTER_LABELS
app.jinja_env.globals["DISCOURSE_ROLE_LABELS"] = DISCOURSE_ROLE_LABELS
app.jinja_env.globals["REGISTER_CHOICES"] = REGISTER_CHOICES
app.jinja_env.globals["DISCOURSE_ROLE_CHOICES"] = DISCOURSE_ROLE_CHOICES
app.jinja_env.filters["pattern_rules"] = pattern_rules
app.jinja_env.filters["sandhi_notes"] = sandhi_notes


@app.context_processor
def grammar_reference():
    return {"sanskrit_patterns": load_sanskrit_patterns()}


def validated_metadata(field, allowed):
    value = request.form.get(field, "").strip()
    if value and value not in allowed:
        raise BadRequest(f"Unsupported {field.replace('_', ' ')} value.")
    return value


@app.route("/grammar")
def grammar():
    db = get_db()
    try:
        indexes = load_workbench_indexes(db)
        return render_template("grammar.html", sanskrit_patterns=indexes["patterns"])
    finally:
        db.close()


@app.route("/roots")
def roots():
    db = get_db()
    try:
        indexes = load_workbench_indexes(db)
        return render_template(
            "roots.html", roots=indexes["roots"],
            grantha_options=indexes["practice_deck"]["grantha_options"],
        )
    finally:
        db.close()


@app.route("/practice")
def practice():
    db = get_db()
    try:
        return render_template(
            "practice.html",
            grantha_options=[{"id": g.id, "name": g.grantha_name}
                             for g in db.query(Grantha).order_by(Grantha.grantha_name)],
        )
    finally:
        db.close()


@app.route("/data/practice_deck.json")
def practice_deck_data():
    db = get_db()
    try:
        return jsonify(load_workbench_indexes(db)["practice_deck"])
    finally:
        db.close()

engine = init_db(get_db_url())
KNOWLEDGE_BASE_PATH = Path(__file__).resolve().parent / "knowledge_base" / "dvaita_terms.json"
GLOSSARY_WORD_CHARACTERS = r"\w\u0900-\u0963\u0966-\u097F\u0C80-\u0CFF"


def get_db():
    return get_session(engine)


def load_workbench_indexes(db):
    granthas = db.query(Grantha).options(
        subqueryload(Grantha.shlokas).subqueryload(Shloka.teekas)
        .subqueryload(Teeka.tippani_list)
    ).order_by(Grantha.grantha_name).all()
    return build_workbench_indexes(granthas, load_sanskrit_patterns())


def words_to_text(word_meanings: list) -> str:
    """Convert JSON word list → bullet text for textarea."""
    lines = []
    for w in word_meanings:
        word = w.get("word", "")
        script = w.get("script_word", "")
        meaning = w.get("meaning", "")
        sc = f" ({script})" if script else ""
        lines.append(f"• {word}{sc}: {meaning}")
    return "\n".join(lines)


def text_to_words(text: str) -> list:
    """Parse bullet textarea back to JSON list."""
    import re
    results = []
    pattern = re.compile(
        r'^[\s•\-*]*(?P<word>[^\(]+?)\s*\((?P<script>[^)]+)\)\s*[:：]\s*(?P<meaning>.+)$'
    )
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        m = pattern.match(line)
        if m:
            results.append({"word": m.group("word").strip(),
                             "script_word": m.group("script").strip(),
                             "meaning": m.group("meaning").strip()})
        elif ":" in line:
            w, _, mn = line.lstrip("•-* ").partition(":")
            results.append({"word": w.strip(), "script_word": "", "meaning": mn.strip()})
    return results


def load_dvaita_terms() -> list:
    """Load curated, source-cited Dvaita glossary entries."""
    with KNOWLEDGE_BASE_PATH.open(encoding="utf-8") as source:
        terms = json.load(source)
    if not isinstance(terms, list):
        raise ValueError("The Dvaita knowledge base must contain a JSON list.")
    return terms


def form_words(existing=None) -> list:
    try:
        return edited_words(request.form, existing or [], text_to_words)
    except ValueError as error:
        raise BadRequest(str(error)) from error


def form_sanskrit(field: str, existing=None) -> str:
    text = request.form.get(field, existing or "").strip()
    try:
        script_variants(text)
    except ValueError as error:
        raise BadRequest(f"{field}: {error}") from error
    return text


@lru_cache(maxsize=None)
def _alias_regex(alias: str) -> re.Pattern:
    """Compiled whole-word matcher for one casefolded alias (cached across requests)."""
    return re.compile(
        rf"(?<![{GLOSSARY_WORD_CHARACTERS}]){re.escape(alias)}"
        rf"(?![{GLOSSARY_WORD_CHARACTERS}])"
    )


@lru_cache(maxsize=4096)
def _highlight_regex(aliases: tuple) -> re.Pattern:
    """Compiled longest-first alternation of aliases (cached per alias set)."""
    return re.compile(
        rf"(?<![{GLOSSARY_WORD_CHARACTERS}])(?:"
        + "|".join(re.escape(alias) for alias in aliases)
        + rf")(?![{GLOSSARY_WORD_CHARACTERS}])",
        re.IGNORECASE,
    )


def related_dvaita_terms(record, terms: list) -> list:
    """Find glossary entries whose curated aliases occur in a record."""
    fields = (
        "original_text", "transliteration", "kannada_transliteration",
        "padaccheda", "anvaya", "english_translation", "kannada_anuvada", "overall_summary",
    )
    text_parts = [getattr(record, field, "") or "" for field in fields]
    word_meanings = getattr(record, "word_meanings", None) or []
    text_parts.extend(
        value
        for word in word_meanings
        for value in (word.get("word", ""), word.get("script_word", ""),
                      word.get("meaning", ""))
    )
    text_parts.extend(word.get(field, "") for word in word_meanings for field in GRAMMAR_FIELDS)
    text_parts.extend(note["text"] for note in sandhi_notes(word_meanings))
    searchable = "\n".join(text_parts).casefold()
    related = []
    for term in terms:
        for alias in term.get("aliases", []):
            alias = alias.casefold()
            # Cheap literal pre-check; the regex only adds word-boundary rules.
            if alias in searchable and _alias_regex(alias).search(searchable):
                related.append(term)
                break
    return related


@app.template_filter("highlight_glossary_terms")
def highlight_glossary_terms(text: str, terms: list) -> Markup:
    """Render exact glossary aliases as accessible Reader popover buttons."""
    if not text or not terms:
        return Markup(escape(text or ""))

    aliases = {}
    for term in terms:
        for alias in term.get("aliases", []):
            if alias:
                aliases.setdefault(alias.casefold(), term)
    if not aliases:
        return Markup(escape(text))

    alias_pattern = _highlight_regex(tuple(sorted(aliases, key=len, reverse=True)))
    parts = []
    last_end = 0
    seen = set()
    for match in alias_pattern.finditer(text):
        term = aliases[match.group().casefold()]
        if term.get("id") in seen:
            continue
        seen.add(term.get("id"))
        parts.append(escape(text[last_end:match.start()]))
        parts.append(
            Markup(
                '<button type="button" class="glossary-term" '
                'data-glossary-term="{}" aria-label="Show explanation for {}">'
            ).format(escape(term.get("id", "")), escape(term.get("term", "")))
        )
        parts.append(escape(match.group()))
        parts.append(Markup("</button>"))
        last_end = match.end()
    parts.append(escape(text[last_end:]))
    return Markup("").join(parts)


def _next_int(max_val) -> int:
    """Return max_val + 1, treating None or non-integer as 0."""
    try:
        return int(max_val) + 1
    except (TypeError, ValueError):
        return 1


def _max_shloka_number(db, grantha_id) -> int:
    """Return the highest integer shloka_number for a grantha (text column → cast)."""
    rows = db.query(Shloka.shloka_number).filter_by(grantha_id=grantha_id).all()
    nums = []
    for (v,) in rows:
        try: nums.append(int(v))
        except (TypeError, ValueError): pass
    return max(nums) if nums else 0


def _max_teeka_number(db, shloka_id) -> int:
    """Return the highest integer teeka_number for a shloka."""
    rows = db.query(Teeka.teeka_number).filter_by(shloka_id=shloka_id).all()
    nums = []
    for (v,) in rows:
        try: nums.append(int(v))
        except (TypeError, ValueError): pass
    return max(nums) if nums else 0


def _max_tippani_number(db, teeka_id) -> int:
    """Return the highest integer tippani_number for a teeka."""
    rows = db.query(Tippani.tippani_number).filter_by(teeka_id=teeka_id).all()
    nums = []
    for (v,) in rows:
        try: nums.append(int(v))
        except (TypeError, ValueError): pass
    return max(nums) if nums else 0


# ─────────────────────────────────────────────────────────────────────────────
# SEARCH  (home)
# ─────────────────────────────────────────────────────────────────────────────

@app.route("/")
def search():
    db = get_db()
    keyword = request.args.get("q", "").strip()
    grantha_id = request.args.get("grantha_id", "").strip()
    granthas = db.query(Grantha).order_by(Grantha.grantha_name).all()
    results = []

    if keyword:
        kw = f"%{keyword}%"
        from sqlalchemy import Text
        q = db.query(Shloka).join(Grantha)
        if grantha_id:
            q = q.filter(Grantha.id == int(grantha_id))
        q = q.filter(or_(
            Shloka.transliteration.ilike(kw),
            Shloka.english_translation.ilike(kw),
            Shloka.overall_summary.ilike(kw),
            func.cast(Shloka.word_meanings, Text).ilike(kw),
        ))
        results = q.order_by(Grantha.grantha_name, Shloka.shloka_number).all()

    result = render_template("search.html", keyword=keyword, results=results,
                           granthas=granthas, selected_grantha=grantha_id)
    db.close()
    return result


# ─────────────────────────────────────────────────────────────────────────────
# GRANTHA
# ─────────────────────────────────────────────────────────────────────────────

@app.route("/granthas")
def grantha_list():
    db = get_db()
    granthas = db.query(Grantha).options(subqueryload(Grantha.shlokas))\
                 .order_by(Grantha.grantha_name).all()
    result = render_template("grantha_list.html", granthas=granthas)
    db.close()
    return result


@app.route("/granthas/new", methods=["GET", "POST"])
def grantha_new():
    db = get_db()
    if request.method == "POST":
        g = Grantha(
            grantha_name=request.form["grantha_name"].strip(),
            author=request.form.get("author", "").strip(),
            description=request.form.get("description", "").strip(),
            register=validated_metadata("register", REGISTER_VALUES),
        )
        db.add(g)
        db.commit()
        flash(f"Grantha '{g.grantha_name}' created.", "success")
        db.close()
        return redirect(url_for("grantha_list"))
    authors = [r[0] for r in db.query(Grantha.author).filter(Grantha.author != "", Grantha.author.isnot(None)).distinct().order_by(Grantha.author).all()]
    result = render_template("grantha_form.html", grantha=None, action="New", authors=authors)
    db.close()
    return result


@app.route("/granthas/<int:gid>/edit", methods=["GET", "POST"])
def grantha_edit(gid):
    db = get_db()
    g = db.get(Grantha, gid)
    if not g:
        flash("Grantha not found.", "danger")
        return redirect(url_for("grantha_list"))
    if request.method == "POST":
        g.grantha_name = request.form["grantha_name"].strip()
        g.author = request.form.get("author", "").strip()
        g.description = request.form.get("description", "").strip()
        g.register = validated_metadata("register", REGISTER_VALUES)
        db.commit()
        flash(f"Grantha '{g.grantha_name}' updated.", "success")
        db.close()
        return redirect(url_for("grantha_list"))
    authors = [r[0] for r in db.query(Grantha.author).filter(Grantha.author != "", Grantha.author.isnot(None)).distinct().order_by(Grantha.author).all()]
    result = render_template("grantha_form.html", grantha=g, action="Edit", authors=authors)
    db.close()
    return result


@app.route("/granthas/<int:gid>/delete", methods=["POST"])
def grantha_delete(gid):
    db = get_db()
    g = db.get(Grantha, gid)
    if g:
        db.delete(g)
        db.commit()
        flash(f"Grantha '{g.grantha_name}' deleted.", "success")
    db.close()
    return redirect(url_for("grantha_list"))


# ─────────────────────────────────────────────────────────────────────────────
# SHLOKA
# ─────────────────────────────────────────────────────────────────────────────

@app.route("/granthas/<int:gid>/shlokas")
def shloka_list(gid):
    db = get_db()
    g = db.get(Grantha, gid)
    if not g:
        flash("Grantha not found.", "danger")
        return redirect(url_for("grantha_list"))
    shlokas = db.query(Shloka).filter_by(grantha_id=gid)\
                .order_by(cast(Shloka.shloka_number, Integer)).all()
    result = render_template("shloka_list.html", grantha=g, shlokas=shlokas)
    db.close()
    return result


@app.route("/granthas/<int:gid>/shlokas/new", methods=["GET", "POST"])
def shloka_new(gid):
    db = get_db()
    g = db.get(Grantha, gid)
    if not g:
        flash("Grantha not found.", "danger")
        return redirect(url_for("grantha_list"))
    if request.method == "POST":
        s = Shloka(
            grantha_id=gid,
            padaccheda=form_sanskrit("padaccheda"),
            anvaya=form_sanskrit("anvaya"),
            shloka_number=request.form["shloka_number"].strip(),
            original_text=request.form.get("original_text", "").strip(),
            transliteration=request.form.get("transliteration", "").strip(),
            kannada_transliteration=request.form.get("kannada_transliteration", "").strip(),
            english_translation=request.form.get("english_translation", "").strip(),
            kannada_anuvada=request.form.get("kannada_anuvada", "").strip(),
            word_meanings=form_words(),
            overall_summary=request.form.get("overall_summary", "").strip(),
        )
        db.add(s)
        try:
            db.commit()
            flash(f"Shloka #{s.shloka_number} added.", "success")
            sid = s.id
            db.close()
            return redirect(url_for("shloka_view", sid=sid))
        except IntegrityError:
            db.rollback()
            flash(f"Shloka #{s.shloka_number} already exists in this Grantha.", "danger")
            words_text = request.form.get("word_meanings_text", "")
            result = render_template("shloka_form.html", grantha=g, shloka=None,
                                     words_text=words_text, action="New",
                                     next_number=_next_int(_max_shloka_number(db, gid)))
            db.close()
            return result
    result = render_template("shloka_form.html", grantha=g, shloka=None,
                             words_text="", action="New",
                             next_number=_next_int(_max_shloka_number(db, gid)))
    db.close()
    return result


@app.route("/shlokas/<int:sid>")
def shloka_view(sid):
    db = get_db()
    dvaita_terms = load_dvaita_terms()
    s = db.query(Shloka).options(
        subqueryload(Shloka.teekas).subqueryload(Teeka.tippani_list)
    ).filter(Shloka.id == sid).first()
    if not s:
        flash("Shloka not found.", "danger")
        return redirect(url_for("grantha_list"))
    related_terms = {
        "shloka": related_dvaita_terms(s, dvaita_terms),
        "teekas": {
            teeka.id: related_dvaita_terms(teeka, dvaita_terms)
            for teeka in s.teekas
        },
        "tippanis": {
            tippani.id: related_dvaita_terms(tippani, dvaita_terms)
            for teeka in s.teekas
            for tippani in teeka.tippani_list
        },
    }
    result = render_template("shloka_view.html", shloka=s,
                             related_terms=related_terms,
                             glossary_terms=list({
                                 term["id"]: term
                                 for group in (
                                     [related_terms["shloka"]]
                                     + list(related_terms["teekas"].values())
                                     + list(related_terms["tippanis"].values())
                                 )
                                 for term in group
                             }.values()))
    db.close()
    return result


@app.route("/shlokas/<int:sid>/edit", methods=["GET", "POST"])
def shloka_edit(sid):
    db = get_db()
    s = db.get(Shloka, sid)
    if not s:
        flash("Shloka not found.", "danger")
        return redirect(url_for("grantha_list"))
    if request.method == "POST":
        s.shloka_number = request.form["shloka_number"].strip()
        s.padaccheda = form_sanskrit("padaccheda", s.padaccheda)
        s.anvaya = form_sanskrit("anvaya", s.anvaya)
        s.original_text = request.form.get("original_text", "").strip()
        s.transliteration = request.form.get("transliteration", "").strip()
        s.kannada_transliteration = request.form.get("kannada_transliteration", "").strip()
        s.english_translation = request.form.get("english_translation", "").strip()
        s.kannada_anuvada = request.form.get("kannada_anuvada", "").strip()
        s.word_meanings = form_words(s.word_meanings)
        s.overall_summary = request.form.get("overall_summary", "").strip()
        db.commit()
        flash(f"Shloka #{s.shloka_number} updated.", "success")
        db.close()
        return redirect(url_for("shloka_view", sid=sid))
    words_text = words_to_text(s.word_meanings or [])
    result = render_template("shloka_form.html", grantha=s.grantha, shloka=s,
                             words_text=words_text, action="Edit")
    db.close()
    return result


@app.route("/shlokas/<int:sid>/delete", methods=["POST"])
def shloka_delete(sid):
    db = get_db()
    s = db.get(Shloka, sid)
    if s:
        gid = s.grantha_id
        db.delete(s)
        db.commit()
        flash(f"Shloka #{s.shloka_number} deleted.", "success")
        db.close()
        return redirect(url_for("shloka_list", gid=gid))
    db.close()
    return redirect(url_for("grantha_list"))


# ─────────────────────────────────────────────────────────────────────────────
# TEEKA
# ─────────────────────────────────────────────────────────────────────────────

@app.route("/shlokas/<int:sid>/teekas/new", methods=["GET", "POST"])
def teeka_new(sid):
    db = get_db()
    s = db.get(Shloka, sid)
    if not s:
        flash("Shloka not found.", "danger")
        return redirect(url_for("grantha_list"))
    if request.method == "POST":
        t = Teeka(
            shloka_id=sid,
            padaccheda=form_sanskrit("padaccheda"),
            anvaya=form_sanskrit("anvaya"),
            teeka_number=request.form["teeka_number"].strip(),
            teeka_author=request.form.get("teeka_author", "").strip(),
            discourse_role=validated_metadata("discourse_role", DISCOURSE_ROLE_VALUES),
            original_text=request.form.get("original_text", "").strip(),
            transliteration=request.form.get("transliteration", "").strip(),
            kannada_transliteration=request.form.get("kannada_transliteration", "").strip(),
            english_translation=request.form.get("english_translation", "").strip(),
            kannada_anuvada=request.form.get("kannada_anuvada", "").strip(),
            word_meanings=form_words(),
            overall_summary=request.form.get("overall_summary", "").strip(),
        )
        db.add(t)
        try:
            db.commit()
            flash(f"Teeka #{t.teeka_number} added.", "success")
            db.close()
            return redirect(url_for("shloka_view", sid=sid))
        except IntegrityError:
            db.rollback()
            flash(f"Teeka #{t.teeka_number} already exists for this shloka. Please use a different number.", "danger")
    authors = [r[0] for r in db.query(Teeka.teeka_author).filter(Teeka.teeka_author != "", Teeka.teeka_author.isnot(None)).distinct().order_by(Teeka.teeka_author).all()]
    result = render_template("teeka_form.html", shloka=s, teeka=None,
                             words_text=request.form.get("word_meanings_text", ""), action="New", authors=authors,
                             next_number=_next_int(_max_teeka_number(db, sid)))
    db.close()
    return result


@app.route("/teekas/<int:tid>/edit", methods=["GET", "POST"])
def teeka_edit(tid):
    db = get_db()
    t = db.get(Teeka, tid)
    if not t:
        flash("Teeka not found.", "danger")
        return redirect(url_for("grantha_list"))
    if request.method == "POST":
        t.teeka_number = request.form["teeka_number"].strip()
        t.padaccheda = form_sanskrit("padaccheda", t.padaccheda)
        t.anvaya = form_sanskrit("anvaya", t.anvaya)
        t.teeka_author = request.form.get("teeka_author", "").strip()
        t.discourse_role = validated_metadata("discourse_role", DISCOURSE_ROLE_VALUES)
        t.original_text = request.form.get("original_text", "").strip()
        t.transliteration = request.form.get("transliteration", "").strip()
        t.kannada_transliteration = request.form.get("kannada_transliteration", "").strip()
        t.english_translation = request.form.get("english_translation", "").strip()
        t.kannada_anuvada = request.form.get("kannada_anuvada", "").strip()
        t.word_meanings = form_words(t.word_meanings)
        t.overall_summary = request.form.get("overall_summary", "").strip()
        try:
            db.commit()
            flash(f"Teeka #{t.teeka_number} updated.", "success")
            sid = t.shloka_id
            db.close()
            return redirect(url_for("shloka_view", sid=sid))
        except IntegrityError:
            db.rollback()
            flash(f"Teeka #{t.teeka_number} already exists for this shloka. Please use a different number.", "danger")
    authors = [r[0] for r in db.query(Teeka.teeka_author).filter(Teeka.teeka_author != "", Teeka.teeka_author.isnot(None)).distinct().order_by(Teeka.teeka_author).all()]
    words_text = words_to_text(t.word_meanings or [])
    result = render_template("teeka_form.html", shloka=t.shloka, teeka=t,
                             words_text=words_text, action="Edit", authors=authors)
    db.close()
    return result


@app.route("/teekas/<int:tid>/delete", methods=["POST"])
def teeka_delete(tid):
    db = get_db()
    t = db.get(Teeka, tid)
    if t:
        sid = t.shloka_id
        db.delete(t)
        db.commit()
        flash(f"Teeka #{t.teeka_number} deleted.", "success")
        db.close()
        return redirect(url_for("shloka_view", sid=sid))
    db.close()
    return redirect(url_for("grantha_list"))


# ─────────────────────────────────────────────────────────────────────────────
# TIPPANI
# ─────────────────────────────────────────────────────────────────────────────

@app.route("/teekas/<int:tid>/tippani/new", methods=["GET", "POST"])
def tippani_new(tid):
    db = get_db()
    t = db.get(Teeka, tid)
    if not t:
        flash("Teeka not found.", "danger")
        return redirect(url_for("grantha_list"))
    if request.method == "POST":
        tp = Tippani(
            teeka_id=tid,
            padaccheda=form_sanskrit("padaccheda"),
            anvaya=form_sanskrit("anvaya"),
            tippani_number=request.form["tippani_number"].strip(),
            tippani_author=request.form.get("tippani_author", "").strip(),
            discourse_role=validated_metadata("discourse_role", DISCOURSE_ROLE_VALUES),
            original_text=request.form.get("original_text", "").strip(),
            transliteration=request.form.get("transliteration", "").strip(),
            kannada_transliteration=request.form.get("kannada_transliteration", "").strip(),
            english_translation=request.form.get("english_translation", "").strip(),
            kannada_anuvada=request.form.get("kannada_anuvada", "").strip(),
            word_meanings=form_words(),
            overall_summary=request.form.get("overall_summary", "").strip(),
        )
        db.add(tp)
        try:
            db.commit()
            flash(f"Tippani #{tp.tippani_number} added.", "success")
            sid = t.shloka_id
            db.close()
            return redirect(url_for("shloka_view", sid=sid))
        except IntegrityError:
            db.rollback()
            flash(f"Tippani #{tp.tippani_number} already exists for this teeka. Please use a different number.", "danger")
    tp_authors = [r[0] for r in db.query(Tippani.tippani_author).filter(Tippani.tippani_author != "", Tippani.tippani_author.isnot(None)).distinct().order_by(Tippani.tippani_author).all()]
    result = render_template("tippani_form.html", teeka=t, tippani=None,
                             words_text=request.form.get("word_meanings_text", ""), action="New", authors=tp_authors,
                             next_number=_next_int(_max_tippani_number(db, tid)))
    db.close()
    return result


@app.route("/tippani/<int:tpid>/edit", methods=["GET", "POST"])
def tippani_edit(tpid):
    db = get_db()
    tp = db.get(Tippani, tpid)
    if not tp:
        flash("Tippani not found.", "danger")
        return redirect(url_for("grantha_list"))
    if request.method == "POST":
        tp.tippani_number = request.form["tippani_number"].strip()
        tp.padaccheda = form_sanskrit("padaccheda", tp.padaccheda)
        tp.anvaya = form_sanskrit("anvaya", tp.anvaya)
        tp.tippani_author = request.form.get("tippani_author", "").strip()
        tp.discourse_role = validated_metadata("discourse_role", DISCOURSE_ROLE_VALUES)
        tp.original_text = request.form.get("original_text", "").strip()
        tp.transliteration = request.form.get("transliteration", "").strip()
        tp.kannada_transliteration = request.form.get("kannada_transliteration", "").strip()
        tp.english_translation = request.form.get("english_translation", "").strip()
        tp.kannada_anuvada = request.form.get("kannada_anuvada", "").strip()
        tp.word_meanings = form_words(tp.word_meanings)
        tp.overall_summary = request.form.get("overall_summary", "").strip()
        try:
            db.commit()
            flash(f"Tippani #{tp.tippani_number} updated.", "success")
            sid = tp.teeka.shloka_id
            db.close()
            return redirect(url_for("shloka_view", sid=sid))
        except IntegrityError:
            db.rollback()
            flash(f"Tippani #{tp.tippani_number} already exists for this teeka. Please use a different number.", "danger")
    tp_authors = [r[0] for r in db.query(Tippani.tippani_author).filter(Tippani.tippani_author != "", Tippani.tippani_author.isnot(None)).distinct().order_by(Tippani.tippani_author).all()]
    words_text = words_to_text(tp.word_meanings or [])
    result = render_template("tippani_form.html", teeka=tp.teeka, tippani=tp,
                             words_text=words_text, action="Edit", authors=tp_authors)
    db.close()
    return result


@app.route("/tippani/<int:tpid>/delete", methods=["POST"])
def tippani_delete(tpid):
    db = get_db()
    tp = db.get(Tippani, tpid)
    if tp:
        sid = tp.teeka.shloka_id
        db.delete(tp)
        db.commit()
        flash(f"Tippani #{tp.tippani_number} deleted.", "success")
        db.close()
        return redirect(url_for("shloka_view", sid=sid))
    db.close()
    return redirect(url_for("grantha_list"))


# ─────────────────────────────────────────────────────────────────────────────
# READER
# ─────────────────────────────────────────────────────────────────────────────

@app.route("/knowledge-base")
def knowledge_base():
    terms = load_dvaita_terms()
    query = request.args.get("q", "").strip().casefold()
    selected_id = request.args.get("term", "").strip()
    if query:
        def searchable_text(term):
            fields = [
                term.get("term", ""), term.get("script", ""),
                term.get("kannada", ""), term.get("category", ""),
                *term.get("aliases", []),
            ]
            for section in ("definition", "example", "grammar"):
                value = term.get(section, {})
                if isinstance(value, dict):
                    fields.extend(item for item in value.values()
                                  if isinstance(item, str))
                elif isinstance(value, str):
                    fields.append(value)
            fields.extend(
                " ".join(str(source.get(key, "")) for key in ("title", "locator", "note"))
                for source in term.get("sources", [])
            )
            return " ".join(fields).casefold()

        terms = [term for term in terms if query in searchable_text(term)]
    selected_term = next(
        (term for term in terms if term.get("id") == selected_id), None
    )
    return render_template(
        "knowledge_base.html", terms=terms, query=request.args.get("q", ""),
        selected_term=selected_term,
    )


@app.route("/reader")
def reader():
    db = get_db()
    dvaita_terms = load_dvaita_terms()
    granthas = db.query(Grantha).order_by(Grantha.grantha_name).all()
    tippani_authors_by_grantha = {}
    for grantha_id, author in (
        db.query(Shloka.grantha_id, Tippani.tippani_author)
        .join(Teeka, Teeka.shloka_id == Shloka.id)
        .join(Tippani, Tippani.teeka_id == Teeka.id)
        .filter(Tippani.tippani_author.isnot(None), Tippani.tippani_author != "")
        .distinct().order_by(Shloka.grantha_id, Tippani.tippani_author).all()
    ):
        tippani_authors_by_grantha.setdefault(str(grantha_id), []).append(author)
    gid       = request.args.get("grantha_id", "")
    sections  = request.args.getlist("sections")
    level     = request.args.get("level", "shloka")
    tippani_authors = tippani_authors_by_grantha.get(gid, [])
    tippani_author = request.args.get("tippani_author", "")
    if level not in ("tippani", "all") or tippani_author not in tippani_authors:
        tippani_author = ""

    SECTION_LABELS = {
        "original_text":           "Original Text",
        "transliteration":         "Transliteration (IAST)",
        "kannada_transliteration":  "Kannada Transliteration",
        "padaccheda":              "Padaccheda (Sandhi Split)",
        "anvaya":                  "Anvaya (Prose Order)",
        "english_translation":     "English Translation",
        "kannada_anuvada":         "Kannada Anuvada",
        "word_meanings":           "Word-by-Word Meanings",
        "grammar":                 GRAMMAR_LABEL,
        "overall_summary":         "Overall Summary",
    }
    if gid and not sections:
        sections = list(SECTION_LABELS)

    rows = []
    selected_grantha = None
    if gid and sections:
        try:
            g = db.get(Grantha, int(gid))
        except (ValueError, TypeError):
            g = None
        selected_grantha = g
        if g:
            shlokas = (db.query(Shloka)
                       .filter_by(grantha_id=int(gid))
                       .options(subqueryload(Shloka.teekas)
                                .subqueryload(Teeka.tippani_list))
                       .order_by(cast(Shloka.shloka_number, Integer))
                       .all())
            for s in shlokas:
                items = []
                if level in ("shloka", "shloka_teeka", "all"):
                    items.append(("Shloka", s.shloka_number, None, None, s))
                if level in ("teeka", "shloka_teeka", "all"):
                    for t in s.teekas:
                        items.append(("Teeka", s.shloka_number,
                                      t.teeka_number, t.teeka_author, t))
                if level in ("tippani", "all"):
                    for t in s.teekas:
                        for tp in t.tippani_list:
                            if tippani_author and tp.tippani_author != tippani_author:
                                continue
                            items.append(("Tippani", s.shloka_number,
                                          tp.tippani_number, tp.tippani_author, tp))
                for kind, snum, sub_num, author, obj in items:
                    data = {}
                    for sec in sections:
                        val = (
                            grammar_words(obj.word_meanings or [])
                            if sec == "grammar" else getattr(obj, sec, None)
                        )
                        if val:
                            data[sec] = val
                    if data:
                        rows.append({"kind": kind, "id": obj.id, "shloka_number": snum,
                                     "sub_number": sub_num, "author": author,
                                     "discourse_role": getattr(obj, "discourse_role", ""),
                                     "original_text": obj.original_text or "",
                                     "data": data,
                                     "anvaya": obj.anvaya or "",
                                     "raw": {
                                         field: getattr(obj, field) or ""
                                         for field in ("original_text", "transliteration")
                                         if field not in data
                                     },
                                     "related_terms": related_dvaita_terms(
                                         obj, dvaita_terms)})

    db.close()
    return render_template("reader.html",
                           granthas=granthas,
                           selected_grantha=selected_grantha,
                           selected_register=(selected_grantha.register or "")
                           if selected_grantha else "",
                           selected_gid=gid,
                           tippani_authors=tippani_authors,
                           tippani_authors_by_grantha=tippani_authors_by_grantha,
                           tippani_author=tippani_author,
                           sections=sections,
                           level=level,
                           rows=rows,
                           dvaita_terms=dvaita_terms,
                           SECTION_LABELS=SECTION_LABELS)


if __name__ == "__main__":
    app.run(debug=True, port=5000)
