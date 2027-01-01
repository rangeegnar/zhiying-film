"""Static inputs shared by preview and render. Never run or infer authored JS."""
from html.parser import HTMLParser
import os
from pathlib import PurePosixPath
import re
from urllib.parse import unquote, urlsplit

from film_artifacts import checked, digest, read


def sound_enabled(tag, attrs):
    # HyperFrames uses an exact string match. An AAC stream alone does
    # not make a muted or explicitly silent video part of the mix.
    return ('muted' not in attrs and
            (tag != 'video' or attrs.get('data-has-audio','true') == 'true') and
            not re.fullmatch(r'0+(?:\.0*)?', attrs.get('data-volume') or ''))


VIDEO_MIX = '视频原声会与配音重复播放。请保留原声，或先给该视频加 muted 或 data-has-audio="false"'


class Inputs(HTMLParser):
    def __init__(self, html):
        super().__init__()
        self.refs = []
        self.players = []
        self.player = None
        self.feed(html)
        self.close()

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        line = self.getpos()[0]
        if tag in ('audio','video'):
            self.player = (tag, attrs, line)
            self.players.append(self.player)
        if tag in ('audio','video','source','img','script','track','iframe','embed'):
            if 'src' in attrs:
                self.refs.append((line, attrs['src'], self.player if tag in ('audio','video','source') else None))
        if tag in ('image','use') or (tag == 'link' and attrs.get('rel') == 'stylesheet'):
            for key in ('href','xlink:href'):
                if key in attrs:
                    self.refs.append((line, attrs[key], None))
        for key in ('poster','data-composition-src'):
            if key in attrs:
                self.refs.append((line, attrs[key], None))

    def handle_endtag(self, tag):
        if tag in ('audio','video'):
            self.player = None

    def check_voice_slot(self, src, probe):
        if any(tag == 'audio' for tag,_,_ in self.players):
            raise ValueError('已有音轨，请勿重复加入配音。请保留现有音轨或先明确移除它')
        checked_videos = set()
        for line, value, player in self.refs:
            if not player or player[0] != 'video' or not sound_enabled(*player[:2]):
                continue
            path = checked(src/relative(value))
            if path.is_file() and path not in checked_videos:
                if any(s['codec_type']=='audio' for s in probe(path)['streams']):
                    raise ValueError(f'第{line}行 {path.name}：'+VIDEO_MIX)
                checked_videos.add(path)


def relative(value):
    """Only resolve literal local URLs; never open an absolute or parent path."""
    url = urlsplit((value or '').strip())
    path = PurePosixPath(unquote(url.path, errors='strict'))
    if (url.scheme or url.netloc or path.is_absolute() or not path.parts or
            '..' in path.parts or any(c in str(path) for c in '\\:\0')):
        raise ValueError('路径越界或无效')
    name = path.as_posix()
    if os.environ.get('FILM_NATIVE'):
        from native_render import safe_name
        if not safe_name(name):
            raise ValueError('原生渲染不支持此路径')
    return name


def inputs(src, args, probe, file_digest):
    """Return content fingerprints, not a reusable authorization."""
    raw = read(src/'index.html')
    if not raw or not raw.strip():
        raise ValueError('请先完成 hyperframes/index.html；零碎块请用 draft=true 暂存')
    doc = Inputs(raw.decode('utf-8-sig'))
    hashes = {'index.html': digest(raw)}
    takes = args.get('voiceHashes')
    streams, issues = {}, []
    audible = False
    managed_voice = False
    video_sound = None
    for line, value, player in doc.refs:
        if value and value.lstrip().lower().startswith(('#','data:')):
            continue  # inline data and SVG fragments are not filesystem references
        try:
            name = relative(value)
            path = checked(src/name)
            if name not in hashes:
                if not path.is_file() or not path.stat().st_size:
                    raise ValueError('文件缺失或为空')
                hashes[name] = file_digest(path)
            if player:
                tag, attrs, _ = player
                if takes is not None and re.fullmatch(r'cloud-[a-f0-9]{28}\.mp3',path.name):
                    if takes.get(path.name) != hashes[name]:
                        raise ValueError('不是本轮已核验的配音，请核对所选版本')
                    # The live turn already probed this exact MP3. Custom
                    # tracks and videos still need their own stream check.
                    streams[name] = {'audio'}
                if name not in streams:
                    streams[name] = {s['codec_type'] for s in probe(path)['streams']}
                if tag not in streams[name]:
                    raise ValueError('文件没有对应的音频流' if tag == 'audio' else '文件没有视频流')
                if 'audio' in streams[name] and sound_enabled(tag,attrs):
                    audible = True
                    if tag == 'video':
                        video_sound = f'第{line}行 {name}：'
                    elif takes and path.name in takes:
                        managed_voice = True
        except (OSError, ValueError) as exc:
            issues.append(f'第{line}行 {(value or "空 src")[:92]}：{str(exc)[:90]}')
            if len(issues) >= 5:
                break
    # A later batch or a replacement video can introduce sound after staging.
    if managed_voice and video_sound:
        issues.append(video_sound+VIDEO_MIX)
    if args.get('needsAudio',True) and not audible:
        issues.append('本次需要配音，未检测到可用音轨。可用 openmontage_assemble 的 voiceBlock 接入本轮配音，或显式接入有声素材')
    if issues:
        raise ValueError('请修正 hyperframes/index.html，素材应放在 hyperframes/ 内并用相对路径引用：'+'；'.join(issues))
    return hashes
