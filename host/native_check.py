"""Only for the temporary, credential-free native smoke session."""
import os
from pathlib import Path
import sys

if __name__ == '__main__':
    if os.environ.get('FILM_NATIVE_SMOKE')!='1':
        raise SystemExit('Use --smoke')
    sys.path.insert(0,str(Path(os.environ['FILM_PLUGINS'])/'dsh-openmontage'))
    import workflow as w
    project='film-000000000001'
    src=w.pidpath(project)/'renders'/'signal.mp4'
    w.run([w.BIN/'ffmpeg','-nostdin','-v','error','-f','lavfi','-i','testsrc2=size=320x180:rate=30',
           '-t','1','-an','-c:v','libx264','-pix_fmt','yuv420p','-n',src])
    args=dict(project=project,mp4=src.name,format='320×180',duration=1,needsAudio=False)
    result=w.main('review',args)
    assert result['protected'] and result['technical_pass'] and result['decode_ok'],result.get('issues')
    assert (w.ROOT/result['review_sheet']).is_file()
    movie=w.ROOT/result['file']
    assert movie.is_relative_to(w.LIBRARY) and w.digest(movie)==w.digest(src)
    try:
        with movie.open('r+b'):
            raise AssertionError('Archive is writable')
    except PermissionError:
        pass
    assert w.main('review',args)['reused'] is True
    w.run([w.BIN/'hyperframes','--version'],seconds=30)
    w.run([Path(os.environ['HYPERFRAMES_BROWSER_PATH']),'--version'],seconds=15)
    if os.getenv('FILM_BROWSER_PROBE')=='1':
        # A version query alone cannot detect a failed browser sandbox launch.
        composition=w.pidpath(project)/'hyperframes'
        composition.mkdir(exist_ok=True)
        vendors=Path(os.environ['FILM_HYPERFRAMES']).parents[1]/'dist/vendor/npm'
        bundled=sorted(vendors.glob('gsap@*/dist/gsap.min.js'))[-1]
        (composition/'gsap.min.js').write_bytes(bundled.read_bytes())
        (composition/'index.html').write_text(
            '<!doctype html><html><head><title>QA</title><script src="gsap.min.js"></script></head><body>'
            '<div id="main" data-composition-id="main" data-start="0" data-duration="1" '
            'data-width="320" data-height="180" style="width:320px;height:180px"></div>'
            '<script>window.__timelines={main:gsap.timeline({paused:true}).to({}, {duration:1})}'
            '</script></body></html>',encoding='utf8')
        directory=composition.parent/'artifacts/browser'
        directory.mkdir(parents=True)
        cli=w.BIN/'hyperframes'
        w.run([cli,'snapshot','.','--at','0','--no-end','-o',directory],100,composition)
        assert (directory/'frame-00-at-0s.png').read_bytes().startswith(b'\x89PNG')
        video=directory/'blank.mp4'
        w.run([cli,'render','.','--fps','30','--quality','high','--output',video],160,composition)
        assert float(w.probe(video)['format']['duration'])>0
