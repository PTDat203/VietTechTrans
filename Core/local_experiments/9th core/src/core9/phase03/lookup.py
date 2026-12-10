"""Literal Unicode phrase lookup on B. Returns offsets, never rewrites translation."""
import unicodedata

from .workspace import need


def folded_spans(text):
    """NFC/casefold by combining cluster, whitespace runs to one space, retain offsets."""
    chars, spans = [], []
    index = 0
    while index < len(text):
        end = index + 1
        while end < len(text) and unicodedata.combining(text[end]):
            end += 1
        value = unicodedata.normalize('NFC', text[index:end]).casefold()
        if value.isspace():
            value = ' '
            if chars and chars[-1] == ' ':
                spans[-1] = (spans[-1][0], end)
                index = end
                continue
        for char in value:
            chars.append(char); spans.append((index,end))
        index = end
    return ''.join(chars), spans


def lookup(text, language, entries):
    need(isinstance(text,str) and language in ('en','vi'), 'Cần B và ngôn ngữ đích')
    folded, offsets = folded_spans(text)
    matches = []
    word = lambda c: c.isalnum() or c == '_'
    for entry in entries:
        if entry['language'] != language: continue
        term, _ = folded_spans(entry['term'])
        need(bool(term.strip()), 'Term rỗng')
        start = 0
        while (start := folded.find(term, start)) >= 0:
            end = start + len(term)
            left = start > 0 and (word(folded[start-1]) or folded[start-1] in '+#')
            right = end < len(folded) and (word(folded[end]) or folded[end] in '+#')
            if not left and not right:
                matches.append({'start':offsets[start][0], 'end':offsets[end-1][1],
                                'entry':entry})
            start += 1
    # Longest phrase first, stable tie order, then expose in reading order.
    kept = []
    for m in sorted(matches,key=lambda x:(-(x['end']-x['start']),x['start'],x['entry']['term'])):
        if not any(m['start'] < k['end'] and k['start'] < m['end'] for k in kept): kept.append(m)
    return {'text':text,'language':language,'matches':sorted(kept,key=lambda x:x['start'])}
