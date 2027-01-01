"""Isolated storyboard and voice-fit checks; no cloud calls or project writes."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'plugins/dsh-openmontage'))
import film_draft as draft


def design():
    sections=[dict(id='speech', text='怎么会听到两次？', start_seconds=0, end_seconds=5)]
    scenes=[dict(id='one',start_seconds=0,end_seconds=5)]
    layers=[dict(color='#39F301',move=[0,25,260,25],use='marker')]
    args=dict(duration=5,format='1920×1080',needsAudio=False,
              symbols={'marker':'M0 0 L10 10 0 20 Z'},
              shots=[dict(id='one',exact=True,background='#001122',layers=layers)])
    return sections, scenes, args


class Draft(unittest.TestCase):
    def test_all_sizes_and_plain_text(self):
        sections,scenes,a=design()
        for size in draft.SIZES:
            a['format']=size
            a['shots'][0]['layers'].append(dict(label=r'{\move(1,2,3,4)}', color='#ffffff',move=[10]*4))
            text,audio=draft.instructions(sections,scenes,a)
            self.assertNotIn(r'{\move(1,2,3,4)}',text)
            self.assertIn('怎么会听到两次',text)
            self.assertIn('0:00:05.00',text)
            self.assertIn(r'\move(0,25,260,25)',text)
            self.assertFalse(audio)

    def test_paper_values_stay_together_in_draft_and_editable_captions(self):
        from film_refine import build
        sections,scenes,args=design()
        for fmt,(w,_) in draft.SIZES.items():
            args['format']=fmt
            limit=int(w*1.65/(66 if w>=1800 else 52))
            for value in ('98.75%', '12,345.67', '−1.23e-4', '+0.25‰', '42％', '2,000.5 %'):
                with self.subTest(fmt=fmt,value=value):
                    prefix='图'*(limit//2-1)
                    sections[0]['text']=prefix+value+'仍需核对。'
                    art,_=draft.instructions(sections,scenes,args)
                    parts=[s.split(',',9)[9] for s in art.splitlines() if s.startswith('Dialogue: 64,')]
                    self.assertEqual(parts,[prefix,value+'仍需核对。'])
                    seed,_=build(sections,scenes,args)
                    self.assertIn('>'+parts[1]+'</div>',seed['captions'])

    def test_numeric_breaks_respect_time_limits_and_real_punctuation(self):
        line='论文中的分类准确率达到98.75%。'
        self.assertEqual(list(draft.captions(line,100,600,34)),[(100,600,line)])
        parts=list(draft.captions('图'*14+'98.75%。',0,100,34))
        self.assertEqual([s for _,_,s in parts],['图'*14,'98.75%。'])
        parts=list(draft.captions('0.123456%。',0,100,9))
        self.assertEqual(parts[0][2],'0.123456%')
        parts=list(draft.captions('准确率达到98.75%，需要复核。',0,150,24))
        self.assertEqual([s for _,_,s in parts],['准确率达到98.75%，','需要复核。'])
        # A single oversized number or a tightly timed passage still needs
        # bounded, contiguous cues, not a wider line or new approval timing.
        for text,limit in [('1'*37,12),('甲乙丙丁戊1.25%己庚辛丁',12)]:
            end=120 if len(text)>30 else 60
            parts=list(draft.captions(text,0,end,limit))
            self.assertEqual(''.join(s for a,b,s in parts),text)
            self.assertTrue(all(b-a>=30 and s and len(s)<=limit for a,b,s in parts))
            self.assertTrue(all(x[1]==y[0] for x,y in zip(parts,parts[1:])))
            self.assertEqual((parts[0][0],parts[-1][1]),(0,end))
        with self.assertRaisesRegex(ValueError,'字幕过密'):
            list(draft.captions('1'*37,0,119,12))

    def test_figure_layout_reserves_captions_and_keeps_aspect(self):
        sections,scenes,args=design()
        shot=args['shots'][0]
        shot.update(figure='f1-0123456789abcdef-01', layers=[])
        for size,(w,h) in draft.SIZES.items():
            args['format']=size
            art,_=draft.instructions(sections,scenes,args)
            self.assertIn('怎么会听到两次',art)
            for dims in ((640,480),(480,640)):
                x,y,cw,ch,dy=draft.figure_layout(shot,dims,w,h)
                self.assertTrue(0<=x and x+cw<=w and 0<=y<=y+dy and y+dy+ch<=h*.85)
                self.assertAlmostEqual(cw/ch,dims[0]/dims[1],delta=.012)
        shot['layers']=[dict(label='A',move=[45,40,45,40],color='#445566')]
        self.assertIn('}A',draft.instructions(sections,scenes,args)[0])
        for box in ([0,0,10], [1,1,False,80], [-1,0,30,90], [0,100,400,1900]):
            with self.assertRaises(ValueError):
                draft.figure_layout(dict(shot,figureBox=box),(120,120),1920,1080)
        shot.pop('figure')
        with self.assertRaises(ValueError):
            draft.instructions(sections,scenes,args)

    def test_figure_crop_uses_source_pixels_not_destination_pixels(self):
        from film_refine import build
        sections,scenes,args=design()
        shot=args['shots'][0]
        key='f1-0123456789abcdef-01'
        shot.update(figure=key,layers=[],figureCrop=[525,15,510,360])
        dims=(1560,390)
        for fmt,(w,h) in draft.SIZES.items():
            args['format']=fmt
            x,y,fw,fh,dy=draft.figure_layout(shot,dims,w,h)
            self.assertAlmostEqual(fw/fh,510/360,delta=.01)
            self.assertTrue(0<=x and x+fw<=w and y+dy+fh<=.85*h)
            parts,_=build(sections,scenes,args,figures={key:({},None,dims)})
            self.assertIn('viewBox="525 15 510 360"',parts['scene1'])
            self.assertIn(key+'.png',parts['scene1'])
            replaced,_=build(sections,scenes,args,rebuild={1})
            self.assertNotIn(key+'.png',replaced['scene1'])
        shot.update(figureBox=[200,100,300,300],layers=[dict(label='a',color='#ffaa00',move=[2]*4)])
        self.assertEqual(draft.figure_layout(shot,dims,1080,1920),(200,145,300,210,0))
        for bad in ([1,2],None,[True,0,40,40],[-1,0,80,80],[0,0,0,80],[0,0,80.5,80],
                    [1051,15,510,360],[525,31,510,360],['filter',0,80,80]):
            with self.subTest(crop=bad), self.assertRaisesRegex(ValueError,'figureCrop'):
                draft.figure_layout(dict(shot,figureCrop=bad),dims,1920,1080)
        _,_,other=design()
        other['shots'][0]['figureCrop']=[0,0,50,50]
        with self.assertRaisesRegex(ValueError,'figureCrop'):
            draft.instructions(sections,scenes,other)

    def test_fit_preserves_relative_motion(self):
        sections,scenes,a=design()
        a['shots'][0].pop('exact')
        art,_=draft.instructions(sections,scenes,a)
        self.assertNotIn(r'\move(0,25,260,25)',art)
        self.assertIn('0:00:05.00',art)

    def test_reject_incomplete_or_static_scenes(self):
        sections,scenes,a=design()
        invalid=(dict(scenes=[dict(id='one',start_seconds=0,end_seconds=4.5)]),
                 dict(scenes=[dict(id='one',start_seconds=0.1,end_seconds=5)]),
                 dict(sections=[]),dict(shots=[]),dict(symbols={}))
        for bad in invalid:
            with self.assertRaises(ValueError):
                draft.instructions(bad.get('sections',sections),bad.get('scenes',scenes),dict(a,**bad))
        a['shots'][0]['layers'][0]['move']=[1,1,1,1]
        with self.assertRaises(ValueError):
            draft.instructions(sections,scenes,a)

    def test_motion_retry_checks_the_approved_board_again_before_encoding(self):
        import os, tempfile
        from unittest.mock import patch
        from film_refine import fingerprint
        sections,scenes,args=design()
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ,FILM_ENGINE_ROOT=tmp):
            import workflow
            p=Path(tmp).resolve()/'projects/demo'
            with patch.object(workflow,'BASE',p.parent), patch.object(workflow,'run') as run, \
                    patch.object(draft,'approved',return_value=(sections,scenes)) as approved:
                args['shots'][0]['layers'][0]['move']=[10]*4
                with self.assertRaises(draft.MissingMotion) as error:
                    workflow.draft(args,p)
                args['motionApproval']=error.exception.motion_approval
                self.assertEqual(args['motionApproval'],fingerprint(sections,scenes))
                sections[0]['text']='changed'
                with self.assertRaisesRegex(ValueError,'脚本或分镜已变化'):
                    workflow.draft(args,p)
                approved.side_effect=ValueError('未确认')
                with self.assertRaisesRegex(ValueError,'未确认'):
                    workflow.draft(args,p)
                self.assertEqual(approved.call_count,3)
                run.assert_not_called()

    def test_bad_shot_designs_can_be_replaced_together_but_global_errors_cannot(self):
        import os, tempfile
        from unittest.mock import patch
        from film_refine import fingerprint
        sections,_,args = design()
        scenes = [dict(id=f's{i}',start_seconds=i,end_seconds=i+1) for i in range(5)]
        base = args['shots'][0]
        layer = base['layers'][0]
        good = [dict(base,id=s['id']) for s in reversed(scenes)]
        broken = [dict(good[0],background='#aaa'),
                  dict(good[1],layers=[dict(layer,move=[0,0,0])]),
                  dict(good[2],layers=[dict(layer,move=[0]*4)]),
                  good[3],dict(good[4],layers=[dict(layer,use='typo')])]
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ,FILM_ENGINE_ROOT=tmp):
            import workflow
            p = Path(tmp).resolve()/'projects/demo'
            with patch.object(workflow,'BASE',p.parent), patch.object(workflow,'run') as run, \
                    patch.object(draft,'approved',return_value=(sections,scenes)):
                with self.assertRaises(ValueError) as caught:
                    workflow.draft(dict(args,shots=broken),p)
                e = caught.exception
                self.assertEqual(getattr(e,'motion_approval',None),fingerprint(sections,scenes))
                self.assertRegex(str(e),'共享图形.*缺少图形运动.*move.*颜色')
                self.assertRegex(str(e),'s0.*s2.*s3.*s4')
                self.assertNotIn('s1',str(e))
                for bad in (dict(shots=broken[:-1]),dict(shots=broken[:-1]+[good[1]]),
                            dict(shots=broken,symbols={'marker':'M0'}),
                            dict(shots=good,needsAudio=True,tracks={})):
                    with self.assertRaises(ValueError) as refused:
                        workflow.draft(dict(args,**bad),p)
                    self.assertFalse(hasattr(refused.exception,'motion_approval'))
                run.assert_not_called()

    def test_all_motion_violations_are_reported_together_in_timeline_order(self):
        sections,_,args=design()
        base=args['shots'][0]
        moving=base['layers'][0]
        still=dict(moving,move=[10,20,10,20])
        label=dict(label='label',color='#ffffff',move=[0,0,60,0])
        rows=[('alpha',[still,label]),('good',[moving]),('beta',[dict(moving,color=base['background'])]),
              ('gamma',[still]),('only_labels',[label])]
        scenes=[dict(id=name,start_seconds=i,end_seconds=i+1) for i,(name,_) in enumerate(rows)]
        scenes[-1]['end_seconds']=5
        args['shots']=[dict(base,id=name,layers=layers) for name,layers in reversed(rows)]
        with self.assertRaises(ValueError) as caught:
            draft.instructions(sections,scenes,args)
        message=str(caught.exception)
        self.assertRegex(message,'alpha.*beta.*gamma.*only_labels')
        self.assertIn('1、3、4、5',message)
        self.assertNotIn('good',message)
        self.assertIn('标注',message)
        for shot in args['shots']:
            shot['layers']=[moving]
        self.assertTrue(draft.instructions(sections,scenes,args)[0])

    def test_equivalent_hex_colors_do_not_count_as_motion(self):
        sections,scenes,args=design()
        shot=args['shots'][0]
        shot['background']='#abcdef'
        layer=shot['layers'][0]
        for color in ('#abcdef','#AbCdEf','#ABCDEF'):
            layer['color']=color
            with self.subTest(color=color),self.assertRaisesRegex(ValueError,'第 1 镜'):
                draft.instructions(sections,scenes,args)
            self.assertEqual(layer['color'],color)
        layer['color']='#ABCdEe'
        art,_=draft.instructions(sections,scenes,args)
        self.assertIn(draft.rgb(layer['color']),art)
        # Multiple shots, out of input order; the paper shot is still exempt.
        shots=[dict(shot,id=str(i),layers=[dict(layer,color=color)]) for i,color in
               enumerate(('#ABCDEF','#ABCdEe','#AbCdEf','#abcdef','#abcdef'),1)]
        shots[3]['figure']='f1-0123456789abcdef-01'
        shots[4]['background']='#ABCDEF'
        args['shots']=shots[::-1]
        scenes=[dict(id=str(i),start_seconds=i-1,end_seconds=i) for i in range(1,6)]
        with self.assertRaisesRegex(ValueError,'第 1、3、5 镜'):
            draft.instructions(sections,scenes,args)

    def test_motion_errors_exempt_only_the_figure_in_a_mixed_draft(self):
        sections,_,args=design()
        scenes=[dict(id='paper',start_seconds=0,end_seconds=2),dict(id='draw',start_seconds=2,end_seconds=5)]
        label=dict(label='A',move=[10,20,12,20],color='#ffffff')
        shot=args['shots'][0]
        args['shots']=[dict(shot,id='paper',figure='f1-0123456789abcdef-01',layers=[label]),
                       dict(shot,id='draw',layers=[label])]
        with self.assertRaises(ValueError) as caught:
            draft.instructions(sections,scenes,args)
        message=str(caught.exception)
        self.assertIn('draw',message)
        self.assertNotIn('paper',message)
        args['shots'][1]['layers']=shot['layers']
        self.assertTrue(draft.instructions(sections,scenes,args)[0])

    def test_long_ids_cannot_truncate_motion_diagnostics(self):
        sections,_,args=design()
        args['duration']=64
        scenes=[dict(id='long_scene_name_'+str(i),start_seconds=i,end_seconds=i+1) for i in range(64)]
        base=args['shots'][0]
        base['layers'][0]['move']=[0,0,0,0]
        args['shots']=[dict(base,id=s['id']) for s in scenes]
        with self.assertRaises(ValueError) as caught:
            draft.instructions(sections,scenes,args)
        message=str(caught.exception)
        self.assertIn('、'.join(map(str,range(1,65))),message)
        self.assertLess(len(message),1100)

    def test_path_limits_and_inert_captions(self):
        self.assertEqual(draft.path_data('M0 0 L 3 6,7 2 Z'),'m 0 0 l 3 6 7 2')
        for path in ['<script>', 'M0 0 L100000 0 6 7','m 3 1 L5 0',r'M0 0 {\p0}']:
            with self.assertRaises(ValueError):
                draft.path_data(path)
        parts=list(draft.captions('测试时序，避免字幕越界。'*4,100,900,16))
        self.assertEqual((parts[0][0],parts[-1][1]),(100,900))
        self.assertTrue(all(x[1]==y[0] for x,y in zip(parts,parts[1:])))

    def test_closepath_restarts_at_subpath_origin_in_ass_and_editable_svg(self):
        from film_refine import build
        start='M100 100 L200 100 200 200 Z'
        self.assertEqual(draft.path_data(start),'m 100 100 l 200 100 200 200')
        for tail in ('L0 100 0 0 Z','C90 130 70 120 0 100 L0 0 Z'):
            implicit=start+' '+tail
            explicit=start+' M100 100 '+tail
            expected=draft.path_data(explicit)
            for field in ('path','symbols'):
                with self.subTest(tail=tail,field=field):
                    sections,scenes,args=design()
                    if field=='path':
                        layer=args['shots'][0]['layers'][0]
                        del layer['use']
                        layer['path']=implicit
                    else:
                        args['symbols']['marker']=implicit
                    art,_=draft.instructions(sections,scenes,args)
                    self.assertIn(expected,art)
                    parts,_=build(sections,scenes,args)
                    seed=expected.translate(str.maketrans('mlb','MLC'))
                    self.assertIn('<path d="'+seed+'"/>',parts['scene1'])
        self.assertEqual(draft.path_data('M2 3 L8 9 M4 5 6 7 Z Z L9 8 Z'),
                         'm 2 3 l 8 9 m 4 5 l 6 7 m 4 5 l 9 8')

    def test_editable_base_inherits_geometry_captions_and_timing(self):
        from film_refine import build
        sections,scenes,args=design()
        sections[0]['text']='A < B & C'
        blocks,clips=build(sections,scenes,args)
        self.assertIn('A &lt; B &amp; C',blocks['captions'])
        self.assertIn('data-move="0 25 260 25"',blocks['scene1'])
        self.assertIn('data-duration="5.0000"',blocks['scene1'])
        self.assertIn('src="gsap.min.js"',blocks['player'])
        self.assertEqual(blocks['detail1'],'')
        self.assertFalse(clips)

    def test_rebuild_replaces_only_the_chosen_visuals(self):
        from film_refine import build
        sections, scenes, args = design()
        scenes[0]['end_seconds'] = 2
        scenes.append(dict(id='two', start_seconds=2, end_seconds=5))
        args['shots'].append(dict(args['shots'][0], id='two'))
        args.update(needsAudio=True, tracks={
            'speech':dict(text=sections[0]['text'],seconds=4.7,file='clip.mp3')})
        base,_ = build(sections, scenes, args)
        mixed,_ = build(sections, scenes, args, rebuild={2})
        fresh,_ = build(sections, scenes, args, rebuild={1,2})
        self.assertEqual(mixed['scene1'],base['scene1'])
        self.assertIn('detail1', mixed)
        self.assertIn('rebuild2', mixed)
        self.assertNotIn('detail2', mixed)
        self.assertIn('data-start="2"',mixed['scene2'])
        self.assertNotIn('data-move',mixed['scene2'])
        self.assertNotIn('<path', ''.join(fresh.values()))
        for key in ('captions','voice','timeline'):
            self.assertTrue(base[key])
            self.assertEqual(base[key],mixed[key])
            self.assertEqual(base[key],fresh[key])

    def test_rough_rows_use_the_revision_expander_and_reject_invalid_input(self):
        import json
        import tempfile
        from film_artifacts import digest
        from film_refine import fingerprint, install
        from film_assemble import assemble, expand
        sections, scenes, args = design()
        scenes[0]['end_seconds'] = 2
        scenes.append(dict(id='two',start_seconds=2,end_seconds=5))
        args['shots'].append(dict(args['shots'][0],id='two'))
        args['approvalKey'] = fingerprint(sections,scenes)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        p = Path(tmp.name).resolve()
        # Stub the packaged GSAP file, never invoke a browser or the engine.
        cli = p/'runtime/hyperframes/bin'
        html = p/'hyperframes/index.html'
        state = p/'.film-drafts/assembly.json'
        for folder in (cli.parent/'dist/vendor/npm/gsap@fixture/dist',html.parent):
            folder.mkdir(parents=True)
            (folder/'gsap.min.js').write_bytes(b'// fixture')
        def seed(blocks):
            return install(p,dict(fromRough='rough-v1.mp4',blocks=blocks),args,sections,scenes,cli)
        detail = dict(id='detail1',source='<text>{{0}}</text>',rows=[['{{0}}'],['second']])
        rebuild = dict(id='rebuild2',source='<g id="probe{{0}}"/>',rows=[['Alpha'],['Beta']])
        invalid = [dict(rebuild, rows=rows) for rows in ([], None, [[None]], [['x','y']], [['x']]*2049)]
        invalid += [dict(detail, source=None), dict(detail, source='no slots'),
                    dict(rebuild, source='{{0}}', rows=[[' ']]),
                    dict(rebuild, source='{{0}}'*10, rows=[['x'*4096]]*60)]
        for block in invalid:
            with self.assertRaises(ValueError):
                seed([block])
            self.assertFalse(html.exists() or state.exists())
        first = seed([detail,rebuild])
        before = html.read_text(encoding='utf-8')
        self.assertIn(expand(detail,1000), before)
        self.assertIn(expand(rebuild,1000), before)
        self.assertNotIn('probe{{0}}',before)
        self.assertEqual(json.loads(state.read_bytes())['blocks']['rebuild2'],rebuild)
        for block in invalid:
            with self.assertRaises(ValueError):
                assemble(p,dict(revision=first['revision'],blocks=[block]))
            self.assertEqual(digest(state.read_bytes()),first['revision'])
            self.assertEqual(html.read_text(encoding='utf-8'),before)
        updated = [dict(b,rows=[['Gamma'],['Delta']]) for b in (detail,rebuild)]
        assemble(p,dict(revision=first['revision'],blocks=updated))
        for old,new in zip((detail,rebuild),updated):
            before = before.replace(expand(old,1000),expand(new,1000))
        self.assertEqual(html.read_text(encoding='utf-8'),before)

    def seeded(self, count, blocks, *, staged=False, audio=None):
        import tempfile
        from film_refine import fingerprint, install
        sections,_,args = design()
        args['duration'] = count
        scenes = [dict(id=str(i),start_seconds=i,end_seconds=i+1) for i in range(count)]
        args['shots'] = [dict(args['shots'][0],id=s['id']) for s in scenes]
        args['approvalKey'] = fingerprint(sections,scenes)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        project = Path(tmp.name).resolve()
        cli = project/'runtime/hyperframes/bin'
        for folder in (cli.parent/'dist/vendor/npm/gsap@fixture/dist',project/'hyperframes'):
            folder.mkdir(parents=True)
            (folder/'gsap.min.js').write_bytes(b'// fixture')
        if audio:
            from film_artifacts import digest
            name,data = audio
            (project/'assets/audio').mkdir(parents=True)
            (project/'assets/audio'/name).write_bytes(data)
            (project/'hyperframes'/name).write_bytes(data)
            args.update(needsAudio=True, audioHashes={name:digest(data)},
                        tracks={'speech':dict(file=name,seconds=2,text=sections[0]['text'])})
        first = install(project,dict(fromRough='rough-v1.mp4',blocks=blocks,draft=staged),
                        args,sections,scenes,cli)
        return project,first

    def test_inherited_voice_survives_revisions_and_allows_intentional_replacement(self):
        from film_assemble import assemble, pending
        name,data = 'cloud-'+'f'*28+'.mp3',b'take A'
        look = dict(id='look',source='.clip{}')
        project,first = self.seeded(5,[look],audio=(name,data))
        clip = project/'hyperframes'/name
        book = project/'.film-drafts/assembly.json'
        index = project/'hyperframes/index.html'
        edit = dict(revision=first['revision'],blocks=[dict(id='detail1',source='<g/>')])
        before = book.read_bytes(),index.read_bytes()
        for replacement in (b'take B',None):
            if replacement is None:
                clip.unlink()
            else:
                clip.write_bytes(replacement)
            with self.assertRaisesRegex(ValueError,'配音'):
                pending(project,verify=True)
            with self.assertRaisesRegex(ValueError,'配音'):
                assemble(project,edit)
            self.assertEqual((book.read_bytes(),index.read_bytes()),before)
        clip.write_bytes(data)
        second = assemble(project,edit)
        self.assertFalse(pending(project,verify=True))
        clip.write_bytes(b'take B')
        custom = dict(id='voice',source='<audio src="own.mp3"></audio>')
        third = assemble(project,dict(revision=second['revision'],blocks=[custom]))
        self.assertFalse(pending(project,verify=True))
        # Reusing the original filename must not silently adopt the other take.
        old = dict(id='voice',source='<audio src="./{{0}}"></audio>',rows=[[name]])
        staged = assemble(project,dict(revision=third['revision'],blocks=[old],draft=True))
        self.assertTrue(pending(project,verify=True))
        with self.assertRaisesRegex(ValueError,'配音'):
            assemble(project,dict(revision=staged['revision'],blocks=[]))
        self.assertEqual(clip.read_bytes(),b'take B')
        self.assertEqual((project/'assets/audio'/name).read_bytes(),data)

    def test_deferred_rebuild_matches_one_pass_even_at_64_shots(self):
        from film_assemble import assemble, pending
        for count in (6,64):
            with self.subTest(count=count):
                changes = [dict(id=f'rebuild{i}',source='<g id="slot{{0}}"/>',rows=[[str(i)]])
                           for i in range(1,count+1)]
                control,_ = self.seeded(count,changes)
                project,first = self.seeded(count,changes[:1],staged=True)
                html = project/'hyperframes/index.html'
                self.assertTrue(pending(project))
                self.assertFalse(html.exists())
                update = assemble(project,dict(revision=first['revision'],blocks=changes[::-1]))
                self.assertEqual(update['blocks'],first['blocks'])
                self.assertFalse(pending(project))
                self.assertEqual(html.read_bytes(),(control/'hyperframes/index.html').read_bytes())
                self.assertTrue(html.read_bytes().endswith(b'</html>'))
                last = assemble(project,dict(revision=update['revision'],
                    blocks=[dict(id='rebuild2',source='<g id="replacement"/>')]))
                self.assertEqual(last['blocks'],first['blocks'])
                self.assertIn(b'replacement',html.read_bytes())
                self.assertNotIn(b'slot2"',html.read_bytes())

    def test_seed_conflicts_never_lose_authored_blocks_or_publish_orphans(self):
        from film_assemble import assemble
        project,first = self.seeded(6,[dict(id='detail1',source='<g/>'),
                                        dict(id='rebuild2',source='<rect/>')])
        state = project/'.film-drafts/assembly.json'
        html = project/'hyperframes/index.html'
        def block(key):
            return dict(id=key,source='<g id="change"/>')
        previous = assemble(project,dict(revision=first['revision'],blocks=[block('scene3')]))
        before = (state.read_bytes(),html.read_bytes())
        self.assertTrue(assemble(project,dict(revision=first['revision'],
                                              blocks=[block('rebuild4')]))['conflict'])
        for ids in [('rebuild1',),('detail2',),('rebuild3',),('rebuild7',),('detail0',),
                    ('rebuild4','detail4'),('scene4','rebuild4'),('rebuild5','end5')]:
            with self.subTest(ids=ids), self.assertRaises(ValueError):
                assemble(project,dict(revision=previous['revision'],blocks=list(map(block,ids))))
            self.assertEqual((state.read_bytes(),html.read_bytes()),before)
        # Free compositions do not reserve shot names.
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            p = Path(d).resolve()
            base = assemble(p,dict(blocks=[block('detail1')]))
            self.assertEqual(assemble(p,dict(revision=base['revision'],blocks=[block('rebuild1')]))['blocks'],2)

    def test_deferred_rebuild_rejects_detached_order_and_restores_no_old_art(self):
        from film_assemble import assemble, pending
        project,first = self.seeded(6,[dict(id='detail1',source='<g id="earlier"/>')])
        html = project/'hyperframes/index.html'
        original = html.read_bytes()
        clear = assemble(project,dict(revision=first['revision'],draft=True,
                                      blocks=[dict(id='detail1',source='')]))
        self.assertTrue(pending(project))
        rebuild = dict(id='rebuild1',source='<rect id="new"/>')
        order = [key for key in first['editable'] if key!='detail1']+['rebuild1']
        for change in [dict(blocks=[rebuild],order=order),dict(blocks=[dict(rebuild,source=' ')]),
                       dict(blocks=[dict(rebuild,rows=[['bad']])])]:
            with self.assertRaises(ValueError):
                assemble(project,dict(revision=clear['revision'],**change))
            self.assertEqual(html.read_bytes(),original)
            self.assertTrue(pending(project))
        published = assemble(project,dict(revision=clear['revision'],blocks=[rebuild]))
        self.assertFalse(pending(project))
        self.assertEqual(published['blocks'],first['blocks'])
        self.assertNotIn(b'earlier',html.read_bytes())
        self.assertIn(b'<rect id="new"/></svg>',html.read_bytes())

    def test_seed_order_cannot_nest_shots_or_guess_unmarked_frames(self):
        import json
        from film_artifacts import digest, encode
        from film_assemble import assemble
        project,first = self.seeded(6,[dict(id='look',source='.clip{}')])
        html = project/'hyperframes/index.html'
        state = project/'.film-drafts/assembly.json'
        original = html.read_bytes()
        order = list(first['editable'])
        order.remove('end1')
        order.insert(order.index('end2')+1,'end1')
        with self.assertRaises(ValueError):
            assemble(project,dict(revision=first['revision'],blocks=[],order=order))
        self.assertEqual(digest(state.read_bytes()),first['revision'])
        # Old seeds lack the trusted boundary. Refuse a new orphan slot, but
        # keep edits to existing blocks available without migrating the book.
        book = json.loads(state.read_bytes())
        del book['roughFrames']
        state.write_bytes(encode(book))
        rev = digest(state.read_bytes())
        with self.assertRaises(ValueError):
            assemble(project,dict(revision=rev,blocks=[dict(id='rebuild2',source='<g/>')]))
        self.assertEqual(html.read_bytes(),original)
        self.assertEqual(digest(state.read_bytes()),rev)
        assemble(project,dict(revision=rev,blocks=[dict(id='detail2',source='<g id="test"/>')]))
        self.assertIn(b'<g id="test"/></svg>',html.read_bytes())

    def test_legacy_split_book_cannot_validate_or_revise_a_stray_or_duplicate_slot(self):
        import json
        from film_artifacts import digest, encode
        from film_assemble import assemble, pending
        replacement = dict(id='rebuild2',source='<rect id="updated"/>')
        for stray,duplicate in [(True,True),(True,False),(False,True),(False,False)]:
            with self.subTest(stray=stray, duplicate=duplicate):
                project,_ = self.seeded(6,[dict(id='rebuild2',source='<g/>')])
                state = project/'.film-drafts/assembly.json'
                html = project/'hyperframes/index.html'
                book = json.loads(state.read_bytes())
                del book['roughFrames']
                blocks = book['blocks']
                order = list(blocks)
                if stray:
                    order.append(order.pop(order.index('rebuild2')))
                if duplicate:
                    blocks['detail2'] = dict(id='detail2',source='')
                    order.insert(order.index('end2'),'detail2')
                book['blocks'] = {k:blocks[k] for k in order}
                content = ''.join(blocks[k]['source'] for k in order).encode()
                book['published'] = digest(content)
                html.write_bytes(content)
                state.write_bytes(encode(book))
                before = (state.read_bytes(),content)
                args = dict(revision=digest(before[0]),blocks=[replacement])
                if stray or duplicate:
                    with self.assertRaises(ValueError):
                        pending(project,verify=True)
                    with self.assertRaises(ValueError):
                        assemble(project,args)
                    self.assertEqual((state.read_bytes(),html.read_bytes()),before)
                else:
                    assemble(project,args)
                    self.assertFalse(pending(project,verify=True))
                    self.assertIn(b'<rect id="updated"/></svg>',html.read_bytes())

    def test_rebuild_does_not_mix_new_art_with_custom_blocks_in_the_same_shot(self):
        from film_assemble import assemble, pending
        extra = dict(id='authorExtra',source='<text>note</text>')
        replace = dict(id='rebuild2',source='<rect/>')
        for anchor in ('detail2','end2'):
            with self.subTest(anchor=anchor):
                project,first = self.seeded(6,[dict(id='rebuild1',source='<g/>')])
                state = project/'.film-drafts/assembly.json'
                html = project/'hyperframes/index.html'
                order = list(first['editable'])
                order.insert(order.index(anchor),extra['id'])
                combined = ['rebuild2' if k=='detail2' else k for k in order]
                with self.assertRaises(ValueError):
                    assemble(project,dict(revision=first['revision'],blocks=[extra,replace],order=combined))
                edited = assemble(project,dict(revision=first['revision'],blocks=[extra],order=order))
                before = (state.read_bytes(),html.read_bytes())
                self.assertFalse(pending(project,verify=True))
                with self.assertRaises(ValueError):
                    assemble(project,dict(revision=edited['revision'],blocks=[replace]))
                combined.remove(extra['id'])
                combined.insert(combined.index('scene2'),extra['id'])
                with self.assertRaises(ValueError):
                    assemble(project,dict(revision=edited['revision'],blocks=[replace],order=combined))
                self.assertEqual((state.read_bytes(),html.read_bytes()),before)
                # Another shot may still be rebuilt without losing the custom content.
                assemble(project,dict(revision=edited['revision'],blocks=[dict(replace,id='rebuild3')]))
                self.assertIn(extra['source'].encode(),html.read_bytes())

    def test_voice_must_match_and_fit(self):
        sections,scenes,args=design()
        args.update(needsAudio=True)
        for cue in [None,dict(text='different',seconds=2),dict(text=sections[0]['text'],seconds=5.01)]:
            args['tracks']={'speech':cue}
            with self.assertRaises(ValueError):
                draft.instructions(sections,scenes,args)
        args['tracks']['speech']=dict(text=sections[0]['text'],seconds=3.2,file='verified.mp3')
        text,audio=draft.instructions(sections,scenes,args)
        self.assertEqual(audio,[(0,'verified.mp3')])
        self.assertIn('0:00:03.20,Subs',text)

    def test_exact_centisecond_voice_fit_is_shared_with_refinement(self):
        from film_refine import build
        sections,scenes,args=design()
        sections[0]['start_seconds']=0.56
        track=dict(text=sections[0]['text'],file='verified.mp3')
        args.update(needsAudio=True,tracks={'speech':track})
        for plan in (draft.instructions,build):
            with self.subTest(plan=plan.__name__):
                track['seconds']=4.44
                self.assertEqual(plan(sections,scenes,args)[1],[(56,'verified.mp3')])
                track['seconds']=4.441
                with self.assertRaisesRegex(ValueError,'配音超出'):
                    plan(sections,scenes,args)

    def test_mix_clocks_the_final_samples_after_delays_and_padding(self):
        import tempfile
        from unittest.mock import Mock
        sections,scenes,args=design()
        sections[0]['start_seconds']=.23
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp).resolve()
            project=root/'projects/demo'
            clip=project/'assets/audio'/('cloud-'+'1'*28+'.mp3')
            clip.parent.mkdir(parents=True)
            clip.touch()
            args.update(needsAudio=True, tracks={'speech':dict(text=sections[0]['text'], seconds=1.0,
                         file=clip.relative_to(root).as_posix())})
            run=Mock()
            draft.produce(project,sections,scenes,args,'ffmpeg',run,root/'out.mp4')
            cmd=run.call_args.args[0]
        graph=cmd[cmd.index('-filter_complex')+1]
        self.assertIn('adelay=230:all=1',graph)
        self.assertTrue(graph.endswith('apad=whole_dur=5,asettb=1/sr,asetpts=N[vo]'))
        self.assertIn('-xerror',cmd)
        self.assertNotIn('-shortest',cmd)


if __name__=='__main__':
    unittest.main()
