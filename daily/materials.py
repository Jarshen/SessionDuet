"""Resolve only paths mentioned in a letter. No recursive search or implicit root grants."""
import os
from pathlib import Path
import re

MEDIA = {'.png','.jpg','.jpeg','.mp4','.webm','.webp','.gif'}
TEXT = {'.md','.txt','.json'}
EXT = r'\.(?:' + '|'.join(sorted(e[1:] for e in MEDIA | TEXT)) + r')(?![\w.])'
WORD = r'[\w+.\-]+'
TOKEN = re.compile(
    r'(?P<url>(?:\w+://|//)[^\s，。、；]+)'
    r'|["“\x60\'](?P<quoted>[^"\n”\x60\']+?' + EXT + r'|[^"\n”\x60\']+/)["”\x60\']'
    r'|(?P<absolute>[A-Za-z]:/(?:[\w+.\- ]+/)*(?:[\w+.\- ]+?' + EXT + r')?)'
    r'|(?<![\w.:/])(?P<relative>(?:' + WORD + r'/)*(?:' + WORD + EXT + r')|(?:' + WORD + r'/)+(?=[\s的下内中（，、]|$))',
    re.I)
LOCAL = re.compile(r'^[a-zA-Z]:[\\/]')


def local_roots(values):
    roots = []
    for value in values:
        if not value or not LOCAL.match(str(value)):
            continue
        path = Path(value)
        try:
            if path.parent != path and path.resolve() == path and path not in roots:
                roots.append(path)
        except OSError:
            continue
    return roots


def allowed(path, roots):
    for root in roots:
        if path.is_relative_to(root):
            parts = path.relative_to(root).parts
            if not any(part.startswith('.') for part in parts):
                return True
            if (len(parts) >= 2 and parts[-2].lower() == '.agent'
                    and parts[-1].lower() == 'work_order.md'
                    and not any(part.startswith('.') for part in parts[:-2])):
                return True
    return False


def locate(name, roots):
    """Check lexical containment before touching disk, then check the final target."""
    if not isinstance(name,str) or not name or len(name)>4096 or '\0' in name:
        return [], '路径无效'
    raw = Path(name)
    if ((raw.anchor and not LOCAL.match(name)) or raw.suffix.lower() not in TEXT | MEDIA
            or any(':' in s or os.path.isreserved(s) for s in raw.parts[bool(raw.anchor):])):
        return [], '仅支持本地文档、图片和视频'
    hits = []
    reason = '不在本组材料目录内'
    for base in roots:
        path = Path(os.path.normpath(base / raw))
        if not allowed(path, roots):
            continue
        try:
            target = path.resolve()
            if not allowed(target, roots):
                continue
            if target.is_file() and target.suffix.lower() in TEXT | MEDIA:
                if target not in hits:
                    hits.append(target)
            else:
                reason = '未找到文件，可能已移动或改名'
        except OSError:
            reason = '文件不可访问'
        if raw.is_absolute():
            break
    return hits, reason


def references(roots, text):
    """Use directory context for abbreviated lists, including a single trailing directory."""
    tokens = [m.group(m.lastgroup).strip() for m in TOKEN.finditer(text.replace('\\','/'))
              if m.lastgroup != 'url']
    dirs = list(dict.fromkeys(t for t in tokens if t.endswith('/')))
    prefix = ''
    files, missing = [], {}
    for token in tokens:
        if token.endswith('/'):
            prefix = token
            continue
        if '/' in token:
            prefix = token.rsplit('/',1)[0] + '/'
            name = token
        else:
            name = (dirs[0] if len(dirs)==1 else prefix) + token
        paths, reason = locate(name, roots)
        if len(paths) == 1:
            path = paths[0].as_posix()
            if path not in files:
                files.append(path)
        else:
            missing[name] = dict(reason='多个同名文件，请核对路径' if paths else reason,
                                 paths=[p.as_posix() for p in paths])
    return files, missing
