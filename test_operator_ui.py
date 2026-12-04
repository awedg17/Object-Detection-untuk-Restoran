"""Focused UI checks: synthetic grey video + normalized boxes, not detector or field QA.
Run: python -B -m unittest -v test_operator_ui  (Brave, websockets, ffmpeg on PATH).
"""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from urllib.request import urlopen

from websockets.sync.client import connect

ROOT = Path(__file__).resolve().parent
SCRATCH = Path(os.environ['LOCALAPPDATA']) / 'hermes/cache/scratch'
BRAVE = Path(os.environ['PROGRAMFILES']) / 'BraveSoftware/Brave-Browser/Application/brave.exe'
TABLE = dict(name='Meja A', area=[[.05,.12],[.9,.12],[.9,.67],[.05,.67]],
             seat=[[.05,.7],[.9,.7],[.9,.98],[.05,.98]], floor=False)


def box(label, x, y, size=.08, score=.85):
    return dict(label=label, box=[x,y,x+size,y+size], score=score)


class OperatorUI(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        SCRATCH.mkdir(parents=True, exist_ok=True)
        tmp = tempfile.TemporaryDirectory(dir=SCRATCH)
        cls.addClassCleanup(tmp.cleanup)
        cls.tmp = Path(tmp.name)
        cls.movie = cls.tmp/'fixture.mp4'
        subprocess.run(['ffmpeg','-loglevel','error','-f','lavfi','-i',
                        'color=c=gray:s=720x960:r=1','-t','140','-c:v','libx264',
                        '-threads','1','-preset','ultrafast',str(cls.movie)], check=True)
        server = subprocess.Popen([sys.executable,'-B',str(ROOT/'app.py'),'--test'],
                                  stdout=subprocess.PIPE, text=True)
        def stop_server():
            server.terminate(); server.wait(timeout=5); server.stdout.close()
        cls.addClassCleanup(stop_server)
        cls.url = server.stdout.readline().strip().split('#')[0]
        assert cls.url.startswith('http://127.0.0.1:')
        profile = cls.tmp/'profile'
        browser = subprocess.Popen([str(BRAVE),'--headless=new','--no-first-run',
                                    '--disable-component-update','--remote-debugging-port=0',
                                    f'--user-data-dir={profile}','about:blank'],
                                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        def stop_browser():
            subprocess.run(['taskkill.exe','/PID',str(browser.pid),'/T','/F'],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            browser.wait(timeout=10)
        cls.addClassCleanup(stop_browser)
        port_file = profile/'DevToolsActivePort'
        for _ in range(150):
            if port_file.is_file(): break
            time.sleep(.05)
        port = port_file.read_text().splitlines()[0]
        for _ in range(100):
            with urlopen(f'http://127.0.0.1:{port}/json/list', timeout=5) as response:
                tab = next((t for t in json.load(response) if t['type']=='page'),None)
            if tab: break
            time.sleep(.05)
        else: raise AssertionError('Brave page target did not start')
        cls.ws = connect(tab['webSocketDebuggerUrl']); cls.addClassCleanup(cls.ws.close)

    def call(self, method, **params):
        self.seq += 1
        self.ws.send(json.dumps(dict(id=self.seq, method=method, params=params)))
        while True:
            response = json.loads(self.ws.recv(timeout=10))
            if response.get('id') == self.seq:
                self.assertNotIn('error', response)
                return response['result']

    def js(self, expr):
        r = self.call('Runtime.evaluate', expression=expr, awaitPromise=True,
                      returnByValue=True, userGesture=True)
        self.assertNotIn('exceptionDetails', r)
        return r['result'].get('value')

    def until(self, expr):
        for _ in range(100):
            if self.js(expr): return
            time.sleep(.04)
        self.fail(f'{expr}: {self.js("document.querySelector(\"#status\")?.textContent")}')

    def file(self, field, path):
        root = self.call('DOM.getDocument')['root']['nodeId']
        node = self.call('DOM.querySelector', nodeId=root, selector='#'+field)['nodeId']
        self.call('DOM.setFileInputFiles', nodeId=node, files=[str(path)])

    def setUp(self):
        self.seq = 0
        self.call('Emulation.setDeviceMetricsOverride',width=1080,height=800,
                  deviceScaleFactor=2,mobile=False)
        self.call('Page.navigate', url=self.url)
        self.until("typeof document.querySelector('#movie')?.onchange==='function'")
        self.js("localStorage.clear(); window.$=id=>document.getElementById(id)")
        self.file('movie', self.movie)
        self.until("$('video').readyState>=2")
        self.js('''(z=>{ $('zone-panel').open=true; $('zone-name').value=z.name;
          for(const [type,points] of [['area',z.area],['seat',z.seat]]){
            $('zone-mode').value=type; $('draw').click();
            for(const pt of points){$('coords').value=pt.join(',');$('point').click()}
            $('save').click();
          } $('zone-panel').open=false;
        })('''+json.dumps(TABLE)+')')
        # Inspect actual canvas calls in displayed CSS pixels, including contain bars & DPR.
        self.js('''window.paint=()=>new Promise(resolve=>{
          const c=$('overlay'), ctx=c.getContext('2d'), r=c.getBoundingClientRect();
          const text=[], rects=[], fills=[], originals={};
          for(const m of ['fillText','strokeRect','fillRect']){
            originals[m]=ctx[m]; ctx[m]=function(...args){
              const s=Math.min(r.width/c.width,r.height/c.height), tr=ctx.getTransform();
              const [x,y,w,h]=m==='fillText'?args.slice(1):args;
              const p=tr.transformPoint({x,y}), px=(r.width-c.width*s)/2+p.x*s,
                    py=(r.height-c.height*s)/2+p.y*s;
              if(m==='fillText')text.push({value:args[0],x:px,y:py,
                size:Number(/([\\d.]+)px/.exec(ctx.font)[1])*tr.d*s,
                width:ctx.measureText(args[0]).width*tr.a*s,color:ctx.fillStyle});
              else (m==='fillRect'?fills:rects).push({x:px,y:py,w:w*tr.a*s,h:h*tr.d*s,
                color:m==='fillRect'?ctx.fillStyle:ctx.strokeStyle});
              return originals[m].apply(this,args);
            };
          }
          requestAnimationFrame(()=>{Object.assign(ctx,originals);
            const v=$('video'),s=Math.min(r.width/v.videoWidth,r.height/v.videoHeight);
            const w=v.videoWidth*s,h=v.videoHeight*s;
            resolve({text,rects,fills,w,h,left:(r.width-w)/2,top:(r.height-h)/2});
          });
        })''')

    def detections(self, frames):
        path = self.tmp/'detections.json'
        path.write_text(json.dumps(dict(version=1,video=self.movie.name,frames=frames)))
        self.file('detections', path)
        self.until("$('mode').textContent==='OUTPUT MODEL · REPLAY'")

    def seek(self, t):
        self.js(f"$('video').currentTime={t}")
        self.until(f"!$('video').seeking && Math.abs($('video').currentTime-{t})<.02 && "
                   f"$('clock').textContent.startsWith('{int(t)//60:02}:{int(t)%60:02}')")
        # Clock updates before the UI's seeking guard; wait for its first settled paint.
        self.js('new Promise(requestAnimationFrame)')

    def test_select_during_playback_and_handle_separately(self):
        self.detections([dict(t=t,boxes=[box('liquid_spill',.32,.41)]) for t in range(15)])
        self.seek(2.2)
        self.js("window.card=()=>document.querySelector('#queue article[data-kind=spill]'); $('play').click()")
        self.until("!$('video').paused && $('video').currentTime>2.25")
        self.js('card().click()')
        self.assertTrue(self.js("card().matches('.selected') && !!card().querySelector('button[aria-pressed=true]')"),
                        'click on article background selects live incident')
        self.assertFalse(self.js("$('video').paused")); self.assertIn('Fokus',str(self.js('paint()')['text']))
        self.assertTrue(self.js("card().querySelector('img').src.startsWith('data:image/jpeg;')"))
        self.js("card().querySelector('[aria-pressed]').focus()")
        for key, code, num in [(' ', 'Space',32),('Enter','Enter',13)]:
            for phase in ('keyDown','keyUp'):
                self.call('Input.dispatchKeyEvent',type=phase,key=key,code=code,windowsVirtualKeyCode=num,
                          **({'text':'\r' if key=='Enter' else ' '} if phase=='keyDown' else {}))
            self.assertEqual(self.js("card().matches('.selected')"),key=='Enter')
            self.assertTrue(self.js("document.activeElement.matches('#queue button[aria-pressed]')"))
        self.js("window.act=s=>[...card().querySelectorAll('button')].find(b=>b.textContent===s).click(); act('Ambil tugas')")
        self.assertIn('Diambil',self.js('card().innerText')); self.assertTrue(self.js("card().matches('.selected')"))
        self.js("act('Selesai')")
        self.assertEqual(self.js("$('count').textContent"),'0 aktif')
        self.assertFalse(self.js('paint()')['rects']); self.assertIn('Selesai',self.js("$('history').textContent"))
        self.call('Page.reload'); self.until("document.querySelector('#history')?.textContent.includes('Selesai')")
        self.assertEqual(self.js("document.querySelector('#count').textContent"),'0 aktif')

    def two_cards(self, item, noun):
        guest=box('person',.18,.73)
        ware=box('plate',.25,.28)
        left=box(item,.64,.8)                 # Seat only, not on tabletop.
        other=box('bag' if item=='phone' else 'phone',.42,.45)
        self.detections([dict(t=t,boxes=([guest] if t<7 else [other])+[left]+
                              ([ware] if t!=100 else [])) for t in range(140)])
        self.assertEqual(self.js("$('wait').value"),'120')
        self.seek(66.2); self.assertEqual(self.js("$('count').textContent"),'0 aktif')
        self.seek(67.2); self.assertEqual(self.js("$('count').textContent"),'1 aktif')
        self.seek(126.2); self.assertFalse(self.js("!!$('queue').querySelector('[data-kind=clear_table]')"))
        self.seek(127.2)
        self.assertEqual(self.js("$('count').textContent"),'2 aktif')
        cards=self.js("Object.fromEntries([...$('queue').children].map(c=>[c.dataset.kind,c.innerText]))")
        self.assertEqual(set(cards),{'left_item','clear_table'})
        for kind in cards:
            for text in ('Jenis','Zona','Meja A','Tindakan','Ambil tugas','Selesai','Alarm salah'):
                self.assertIn(text,cards[kind])
        self.assertIn(noun,cards['left_item']); self.assertIn('amankan',cards['left_item'].lower())
        self.assertIn('alat makan',cards['clear_table'].lower())
        p=self.js('paint()')
        self.assertEqual({round((r['x']-p['left'])/p['w'],2) for r in p['rects']},{.25,.64})
        names=[t['value'] for t in p['text']]
        for value in ['Piring',noun]: self.assertTrue(any(value in t for t in names),names)
        self.assertNotIn('sampah',' '.join(names+list(cards.values())).lower())

    def test_plate_and_phone_cards(self): self.two_cards('phone','HP')

    def test_plate_and_bag_cards(self): self.two_cards('bag','Tas')

    def test_spill_without_raw_boxes_and_no_handoff(self):
        # Higher-scoring false candidate outside table first; replacement inside during grace.
        other = box('liquid_spill',.91,.88,score=.99)
        spill = lambda t: box('liquid_spill',.32+t*.001,.41,score=.66)
        self.detections([dict(t=t,boxes=[other,spill(t) if t<4 else
                                          box('liquid_spill',.7,.5)]) for t in range(8)])
        self.seek(2.2)
        self.assertEqual(self.js("$('count').textContent"),'1 aktif')
        card = self.js("$('queue').innerText")
        for text in ['Tumpahan','Meja A','Bersihkan genangan']: self.assertIn(text,card)
        self.js("$('boxes').checked=false")
        p = self.js('paint()')
        def check_target(p, x):
            self.assertTrue(p['rects'],'active incident disappeared with raw boxes off')
            for r in p['rects']:
                self.assertAlmostEqual((r['x']-p['left'])/p['w'],x,delta=.002)
                self.assertAlmostEqual((r['y']-p['top'])/p['h'],.41,delta=.002)
            self.assertTrue(any('genangan' in t['value'].lower() for t in p['text']))
        check_target(p,.322)
        self.seek(3.2); check_target(self.js('paint()'),.323)
        self.seek(4.2)
        self.assertEqual(self.js("$('count').textContent"),'1 aktif','loss-confirmation grace')
        p=self.js('paint()')
        self.assertFalse(p['rects'],'must not hand the card to another spill in the same zone')
        self.assertTrue(any('zona' in t['value'].lower() for t in p['text']))
        self.assertFalse(self.js("$('boxes').defaultChecked"),'raw layer should be opt-in')

    def test_badges_in_display_pixels_inside_video(self):
        self.detections([dict(t=0,boxes=[box('plate',.89,0)])])
        self.js("$('boxes').checked=true; $('boxes').dispatchEvent(new Event('change'))")
        for width in [1080, 420]:
            with self.subTest(width=width):
                self.call('Emulation.setDeviceMetricsOverride',width=width,height=800,
                          deviceScaleFactor=2,mobile=False)
                self.js('new Promise(requestAnimationFrame)')
                p = self.js('paint()')
                self.assertGreater(p['left'],30, 'fixture must be pillarboxed')
                area = next(t for t in p['text'] if 'Meja A' in t['value'])
                self.assertGreaterEqual(area['size'],15.9,'zone font in displayed CSS px')
                plate = next((t for t in p['text'] if 'Piring' in t['value']),None)
                self.assertIsNotNone(plate, 'raw box label should name actual class in Indonesian')
                for label in (area,plate):
                    self.assertGreaterEqual(label['size'],15.9)
                    self.assertGreaterEqual(label['x'],p['left']-.5)
                    self.assertLessEqual(label['x']+label['width'],p['left']+p['w']+.5)
                    bg = next((f for f in p['fills'] if f['x']<=label['x'] and
                               f['y']<=label['y']<=f['y']+f['h'] and
                               f['x']+f['w']>=label['x']+label['width']-.5),None)
                    self.assertIsNotNone(bg,'opaque backing must cover the entire label')
                    def lum(hex_color):
                        self.assertRegex(hex_color,r'^#[0-9a-f]{6}$')
                        rgb=[int(hex_color[i:i+2],16)/255 for i in (1,3,5)]
                        return sum(k*(v/12.92 if v<=.04045 else ((v+.055)/1.055)**2.4)
                                   for v,k in zip(rgb,(.2126,.7152,.0722)))
                    lo,hi=sorted([lum(label['color']),lum(bg['color'])])
                    self.assertGreaterEqual((hi+.05)/(lo+.05),4.5)


if __name__=='__main__':
    unittest.main()
