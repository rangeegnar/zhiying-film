"""The same delivery checks must run before either HyperFrames entry point."""
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'plugins/dsh-openmontage'))
from film_artifacts import digest
from film_assemble import assemble

OPEN = '<div data-composition-id="root" data-start="0" data-duration="5" data-width="1920" data-height="1080">'
END = '</div>'


class Delivery(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.p = Path(temp.name).resolve()/'projects/fixture'
        self.src = self.p/'hyperframes'
        self.src.mkdir(parents=True)
        self.index = self.src/'index.html'
        with patch.dict(os.environ, FILM_ENGINE_ROOT=str(self.p.parent)):
            import workflow
        self.w = workflow
        self.enterContext(patch.object(workflow, 'BASE', self.p.parent))
        self.enterContext(patch.object(workflow, 'ROOT', self.p.parent.parent))
        self.probe = self.enterContext(patch.object(workflow, 'probe',
            return_value={'streams':[{'codec_type':'audio'}]}))
        self.run = self.enterContext(patch.object(workflow, 'run', side_effect=self.cli))

    @staticmethod
    def cli(cmd, *args):
        if cmd[1] == 'snapshot':
            (cmd[-1]/'frame-1-at-1s.png').write_bytes(b'fixture')
        if cmd[1] == 'render':
            raise RuntimeError('encoder started')
        return '', ''

    def preview(self, audio=True):
        return self.w.preview(dict(times=[1], needsAudio=audio), self.p)

    def render(self, audio=True):
        return self.w.render(dict(needsAudio=audio), self.p, self.p/'renders/test.mp4')

    def blocked(self, pattern, audio=True):
        self.run.reset_mock()
        for entry in (self.preview, self.render):
            with self.assertRaisesRegex(ValueError, pattern):
                entry(audio)
        self.run.assert_not_called()

    def test_voice_required_before_lint_not_just_a_tag(self):
        for body in ('', '<!-- <audio src="demo.mp3"> -->', '<script>let a="<audio>"</script>',
                     '<audio></audio>', '<audio src=""></audio>'):
            self.index.write_text(OPEN+body+END)
            self.blocked('配音|音轨')
        self.index.write_text(OPEN+END)
        self.preview(False)
        with self.assertRaisesRegex(RuntimeError, 'encoder started'):
            self.render(False)

    def test_silent_video_and_wrong_media_are_not_evidence_of_voice(self):
        (self.src/'cut.mp4').write_bytes(b'video')
        self.probe.return_value = {'streams':[{'codec_type':'video'}]}
        self.index.write_text(OPEN+'<video src="cut.mp4"></video>'+END)
        self.blocked('配音|音轨')
        self.preview(False)
        self.index.write_text(OPEN+'<audio src="cut.mp4"></audio>'+END)
        self.blocked('音轨|音频')
        self.probe.return_value['streams'].append({'codec_type':'audio'})
        self.index.write_text(OPEN+'<video muted src="cut.mp4"></video>'+END)
        self.blocked('配音|音轨')
        self.index.write_text(OPEN+'<video src="cut.mp4"></video>'+END)
        self.preview()

    def test_literal_assets_confined_even_when_silent(self):
        (self.p/'outside.mp3').write_bytes(b'private')
        for path in ('../outside.mp3','%2e%2e%2foutside.mp3','..&#47;outside.mp3',r'..\outside.mp3',
                     '/outside.mp3','file:///outside.mp3','C:/outside.mp3','//host/audio.mp3'):
            with self.subTest(path=path):
                self.index.write_text(OPEN+f'<audio src="{path}"></audio>'+END)
                self.blocked('hyperframes',False)
        self.probe.assert_not_called()
        self.index.write_text(OPEN+'\n<img src="../picture.png">\n<audio src="missing.mp3"></audio>'+END)
        self.blocked('2.*picture.png.*3.*missing.mp3')

    def test_video_uses_the_declared_audio_flag_and_the_actual_stream(self):
        (self.src/'cut.mp4').write_bytes(b'video')
        self.probe.return_value = {'streams':[{'codec_type':'video'},{'codec_type':'audio'}]}
        for flag in ('data-has-audio="false"', 'data-has-audio="TRUE"', 'data-has-audio',
                     'muted data-has-audio="true"'):
            self.index.write_text(OPEN+f'<video data-start="0" {flag} src="cut.mp4"></video>'+END)
            self.blocked('配音|音轨')
        self.preview(False)
        self.index.write_text(OPEN+'<video data-start="0" data-has-audio="true" src="cut.mp4"></video>'+END)
        self.preview()

    def test_voice_block_never_doubles_enabled_video_sound(self):
        (self.src/'cut.mp4').write_bytes(b'video')
        streams = [{'codec_type':'video'},{'codec_type':'audio'}]
        self.probe.return_value = {'streams':streams}
        def add(flag):
            doc = OPEN+f'<video data-start="0" {flag} src="cut.mp4"></video>'
            return assemble(self.p,dict(voiceBlock='voice',blocks=[
                dict(id='video',source=doc),dict(id='voice',source=''),dict(id='end',source=END)]))
        with patch('film_refine.voice_block',return_value=('<audio src="own.mp3"></audio>',{})) as voice:
            for flag in ('', 'data-has-audio="true"'):
                with self.assertRaisesRegex(ValueError,'原声|重复'):
                    add(flag)
                self.assertFalse(self.index.exists())
                voice.assert_not_called()
            streams.pop()
            self.assertTrue(add('')['published'])
            voice.assert_called_once()

    def test_later_video_sound_cannot_double_managed_voice_but_custom_mix_is_explicit(self):
        name = 'cloud-'+'f'*28+'.mp3'
        for file in ('cut.mp4',name,'own.mp3'):
            (self.src/file).write_bytes(b'media')
        self.probe.return_value = {'streams':[{'codec_type':'video'},{'codec_type':'audio'}]}
        args = dict(times=[1],needsAudio=True,voiceHashes={name:digest(b'media')})
        def mix(flag, track):
            self.index.write_text(OPEN+f'<video data-start="0" {flag} src="cut.mp4"></video>'
                                  f'<audio data-start="0" src="{track}"></audio>'+END)
        for flag in ('muted', 'data-has-audio="false"'):
            mix(flag,name)
            self.w.preview(args,self.p)
        mix('',name)
        self.run.reset_mock()
        with self.assertRaisesRegex(ValueError,'视频原声'):
            self.w.preview(args,self.p)
        with self.assertRaisesRegex(ValueError,'视频原声'):
            self.w.render(args,self.p,self.p/'renders/cut.mp4')
        self.run.assert_not_called()
        mix('', 'own.mp3')
        self.w.preview(args,self.p)

    def test_recheck_valid_replacement_and_never_refresh_on_failed_preview(self):
        track = self.src/'my take.mp3'
        track.write_bytes(b'take 1')
        self.index.write_text(OPEN+'<audio src="./my%20take.mp3?v=2"></audio>'+END)
        self.preview()
        track.write_bytes(b'take 2')
        with patch.object(self.w,'run',side_effect=ValueError('lint failed')):
            with self.assertRaisesRegex(ValueError,'lint failed'):
                self.preview()
        self.run.reset_mock()
        with self.assertRaisesRegex(ValueError, '预览'):
            self.render()
        self.run.assert_not_called()
        self.preview()
        with self.assertRaisesRegex(RuntimeError, 'encoder started'):
            self.render()

    def test_voice_slot_preserves_art_and_uses_only_checked_takes(self):
        name = 'cloud-'+'f'*28+'.mp3'
        source = self.p/'assets/audio'/name
        source.parent.mkdir(parents=True)
        source.write_bytes(b'take')
        sections = [dict(id=k, text=k, start_seconds=t, end_seconds=t+1) for k,t in [('a',.56),('b',3)]]
        tracks = {s['id']:dict(file=source.relative_to(self.p.parent.parent).as_posix(),
                  seconds=.8, text=s['text'], sha256=digest(b'take')) for s in sections}
        blocks = [dict(id='art',source=OPEN+'<svg/>'),dict(id='voice',source=''),dict(id='end',source=END)]
        args = dict(blocks=blocks, voiceBlock='voice', tracks=tracks, duration=5, needsAudio=True)
        self.enterContext(patch('film_draft.approved', return_value=(sections,[])))
        source.write_bytes(b'fake')
        with self.assertRaisesRegex(ValueError, '配音|音频'):
            assemble(self.p,args)
        self.assertFalse(self.index.exists())
        source.write_bytes(b'take')
        draft = assemble(self.p,dict(args,draft=True))
        self.assertFalse(self.index.exists())
        self.blocked('草稿')
        published = assemble(self.p,dict(blocks=[],revision=draft['revision']))
        data = self.index.read_text()
        self.assertTrue(data.startswith(OPEN+'<svg/>'))
        self.assertEqual(data.count('<audio '),2)
        self.assertIn('data-start="0.560"', data)
        self.assertIn('data-start="3.000"', data)
        self.assertEqual((self.src/name).read_bytes(),b'take')
        for wrong in ({},{name:digest(b'other')}):
            with self.assertRaisesRegex(ValueError,'本轮已核验'):
                self.w.preview(dict(times=[1], needsAudio=True,voiceHashes=wrong),self.p)
        self.w.preview(dict(times=[1],needsAudio=True,voiceHashes={name:digest(b'take')}),self.p)
        self.probe.assert_not_called()
        self.preview()
        before = (self.p/'.film-drafts/assembly.json').read_bytes()
        with self.assertRaisesRegex(ValueError,'重复|已有'):
            assemble(self.p,dict(args,revision=published['revision'],voiceBlock='more',
                                 blocks=[dict(id='more',source='')],order=['art','voice','more','end']))
        self.assertEqual((self.p/'.film-drafts/assembly.json').read_bytes(),before)
        (self.src/name).write_bytes(b'fake')
        self.blocked('配音')
        self.assertEqual(self.index.read_text(),data)
        self.assertEqual(source.read_bytes(),b'take')
