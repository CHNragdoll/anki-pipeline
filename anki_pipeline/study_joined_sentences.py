"""Check joined original-paper sentences on both vocabulary surfaces."""
import html
import re

from . import study_catalog as catalog


def joined_sources(db, book_id):
    """Read only active occurrences in the same snapshot as project_note."""
    sources = {}
    texts = {}
    for card, occurrence, sid, key in db.execute("""
        SELECT a.source_card_id, a.original_occurrence_id, s.source_sentence_id, s.english_id
        FROM analysis_occurrences a JOIN tokens t ON t.id=a.token_id
        JOIN sentences s ON s.id=t.sentence_id
        WHERE a.book_id=%s AND s.source_sentence_id LIKE 'kaoyan:%%:join:%%'
    """, (book_id,)):
        if key not in texts:
            texts[key] = catalog.get_object(db, key).decode()
        sources.setdefault(card, {})[occurrence] = (sid, texts[key])
    return sources


def _visible(markup):
    return html.unescape(re.sub(r'<[^>]*>', '', markup)).strip()


def check_joined(fields, expected):
    """Never guess new alignment or jump offsets when a source revision is incomplete."""
    if not expected:
        return
    lower = {_visible(row) for row in re.findall(
        r'<span class="example-text">(.*?)</span>\s*<(?:a|button)\b', fields['Examples'], re.S)}
    found = set()
    for article in fields['Definition'].split('data-sf-occurrence-id="')[1:]:
        oid, _, body = article.partition('"')
        if oid not in expected:
            continue
        sid, sentence = expected[oid]
        match = re.search(r'<p class="sf-en">(.*?)</p>', body.partition('</article>')[0], re.S)
        if not match or _visible(match[1]) != sentence or sentence not in lower:
            raise ValueError(f'Joined original differs in Definition or Examples: {sid}. Reproject with amend-sentence.')
        found.add(oid)
    if expected.keys() - found:
        raise ValueError('Missing joined original occurrences: ' + str(sorted(expected.keys() - found)))
