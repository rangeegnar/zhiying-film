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
