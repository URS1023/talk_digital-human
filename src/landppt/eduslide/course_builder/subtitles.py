"""Sentence-sized TTS cues, timed against actual PCM audio instead of estimates."""
import re
from pathlib import Path


def segments(text: str, limit: int = 44) -> list[str]:
    parts = re.findall(r'[^。！？!?；;\n]+[。！？!?；;\n]*', text)
    result = []
    for part in parts:
        part = part.strip()
        while len(part) > limit:
            # Prefer a clause boundary; otherwise split a long clause cleanly.
            candidates = [m.end() for m in re.finditer(r'[，,、：:\s]', part[:limit]) if m.end() >= limit // 2]
            cut = candidates[-1] if candidates else limit
            if not candidates and re.match(r'[A-Za-z]',part[cut-1:cut+1]):
                space=part.rfind(' ',0,cut)
                if space>0:cut=space+1
            result.append(part[:cut].strip());part=part[cut:].strip()
        if part: result.append(part)
    return result


def timestamp(seconds, ass=False):
    factor = 100 if ass else 1000
    ticks = round(seconds * factor)
    hours, ticks = divmod(ticks, 3600 * factor)
    minutes, ticks = divmod(ticks, 60 * factor)
    secs, fraction = divmod(ticks, factor)
    return f'{hours}:{minutes:02}:{secs:02}.{fraction:02}' if ass else f'{hours:02}:{minutes:02}:{secs:02},{fraction:03}'


def display_lines(text):
    if len(text) <= 22: return text
    middle = len(text) // 2
    candidates = [m.end() for m in re.finditer(r'[，,、：:\s]', text) if 12 <= m.end() <= 30]
    cut = min(candidates, key=lambda n: abs(n-middle)) if candidates else middle
    return text[:cut].strip() + '\n' + text[cut:].strip()


def write_subtitles(cues, srt: Path, ass: Path):
    srt.write_text('\n\n'.join(f'{i}\n{timestamp(c["start"])} --> {timestamp(c["end"])}\n{display_lines(c["text"])}' for i,c in enumerate(cues,1))+'\n', encoding='utf-8-sig')
    header = '''[Script Info]
ScriptType: v4.00+
PlayResX: 1280
PlayResY: 720
WrapStyle: 2
[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,Microsoft YaHei,29,&H00FFFFFF,&H00FFFFFF,&H00132232,&H00132232,0,0,0,0,100,100,0,0,3,9,0,2,70,70,18,1
[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
'''
    rows=[]
    for cue in cues:
        # Treat model output as literal text, never ASS control sequences.
        text=display_lines(cue['text']).replace('\\','＼').replace('{','｛').replace('}','｝').replace('\n',r'\N')
        rows.append(f'Dialogue: 0,{timestamp(cue["start"],True)},{timestamp(cue["end"],True)},Default,,0,0,0,,{text}')
    ass.write_text(header+'\n'.join(rows)+'\n',encoding='utf-8-sig')
