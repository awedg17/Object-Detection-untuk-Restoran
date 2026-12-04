"""Brave: actual MP4 upload with v1; synthetic temporal rules with media witnesses."""
import base64
import hashlib
import json
import subprocess
import sys
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from test_operator_ui import OperatorUI, ROOT, box

OUT = ROOT/'demo/verification/evidence-v2'

class Evidence(OperatorUI):
    def until(self, expr, timeout=12):
        stop=time.monotonic()+timeout
        while time.monotonic()<stop:
            if self.js(expr): return
            time.sleep(.06)
        self.fail((expr,self.js("$('status').textContent")))

    def load_movie(self,movie,zone):
        self.call('Page.reload');self.until("typeof document.querySelector('#movie')?.onchange==='function'")
        self.js("localStorage.clear();window.$=id=>document.getElementById(id)")
        self.movie=movie;self.file('movie',movie);self.until("$('video').readyState>=2")
        self.js('''(z=>{ $('zone-name').value=z.name;
          for(const [kind,points] of z.floor?[['floor',z.area]]:[['area',z.area],['seat',z.seat]]){
            if(!points?.length)continue;
            $('zone-mode').value=kind;$('draw').click();
            for(const pt of points){$('coords').value=pt.join(',');$('point').click()}
            $('save').click();
          } $('zone-panel').open=false;
        })('''+json.dumps(zone)+')')

    def detections(self, frames):
        path=self.tmp/f'detections-{time.monotonic_ns()}.json'
        path.write_text(json.dumps(dict(version=1,video=self.movie.name,frames=frames)),encoding='utf8')
        self.file('detections',path)
        self.until("$('mode').textContent==='OUTPUT MODEL · REPLAY'")

    def seek(self,t):
        self.js(f"$('video').currentTime={t}")
        self.until(f"!$('video').seeking && Math.abs($('video').currentTime-{t})<.01")
        self.js('new Promise(requestAnimationFrame)')

    def save(self,name,data):
        OUT.mkdir(parents=True,exist_ok=True)
        (OUT/f'{name}.json').write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n',encoding='utf8')

    def screenshot(self,name):
        OUT.mkdir(parents=True,exist_ok=True)
        self.call('Emulation.setDeviceMetricsOverride',width=1440,height=1260 if name.startswith('simulasi-') else 1050,deviceScaleFactor=1,mobile=False)
        self.js('new Promise(requestAnimationFrame)')
        (OUT/f'{name}.png').write_bytes(base64.b64decode(self.call('Page.captureScreenshot',format='png')['data']))

    def shots(self,kind,times,scope='#queue'):
        q=json.dumps(f'{scope} article[data-kind={kind}] img')
        self.until(f"document.querySelectorAll({q}).length==={len(times)} && [...document.querySelectorAll({q})].every(x=>x.complete&&x.naturalWidth)")
        images=self.js(f"[...document.querySelectorAll({q})].map(x=>[+x.dataset.sourceSeconds,x.src])")
        self.assertEqual([t for t,_ in images],times)
        return {str(t):hashlib.sha256(base64.b64decode(src.split(',')[1])).hexdigest() for t,src in images}

    def fast(self,t):
        self.js("$('speed').value=4;$('speed').dispatchEvent(new Event('change'));$('play').click()")
        self.until(f"$('video').currentTime>{t} && $('video').playbackRate===4")
        self.js("$('play').click()")

    def pickup(self):
        self.js("window.confirm=()=>true;[...document.querySelector('[data-kind=left_item]').querySelectorAll('button')].find(x=>x.textContent==='Dikonfirmasi diambil kembali').click()")

    def test_timed(self):
        movie=self.tmp/'timed-rules.mp4'
        subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i','color=gray:s=640x360:r=2:d=323','-vf',
          "drawbox=x=0:y=0:w=100:h=90:c=red:t=fill:enable='eq(t,19)+eq(t,80)+eq(t,140)',drawbox=x=0:y=0:w=100:h=90:c=blue:t=fill:enable='eq(t,2)'",
          '-c:v','libx264','-threads','1','-preset','ultrafast',str(movie)],check=True)
        self.load_movie(movie,dict(name='Meja 02',area=[[.1,.27],[.85,.27],[.85,.69],[.1,.69]],seat=[[.1,.72],[.85,.72],[.85,.96],[.1,.96]],floor=False))
        guest,plate,hp,other,wet=box('person',.18,.74),box('plate',.25,.32),box('phone',.65,.43),box('person',.5,.75),box('liquid_spill',.48,.32)
        def frames(control=False,pickup=True):
            return [dict(t=t,boxes=[plate]+([hp] if (not control or t!=92) and (not pickup or not 180<=t<=181) else [])+([guest] if t<20 or pickup and 178<=t<=180 else [])+([other] if control and t==100 else [])+([wet] if t<=2 else [])) for t in range(323)]
        self.detections(frames(True));self.seek(141)
        control=self.shots('left_item',[19,80]);self.assertIn('Perlu verifikasi',self.js("$('queue').innerText"))
        self.assertFalse(self.js("!!$('queue').querySelector('[data-kind=clear_table]')"));self.screenshot('simulasi-orang-lain-dan-tertutup')
        self.detections(frames());self.seek(141)
        both=self.shots('left_item',[19,80]);table=self.shots('clear_table',[140]);spill=self.shots('spill',[2],'#history')
        self.assertEqual(self.js("$('count').textContent"),'2 aktif')
        self.assertEqual(self.js('''(async()=>{const out={};for(const im of document.querySelectorAll('img[data-source-seconds]')){await im.decode();const c=document.createElement('canvas');c.width=c.height=1;const g=c.getContext('2d');g.drawImage(im,20,20,1,1,0,0,1,1);const [r,,b]=g.getImageData(0,0,1,1).data;out[im.dataset.sourceSeconds]=r>170&&b<70?'red':b>170&&r<70?'blue':'wrong';}return out})()'''),{'2':'blue','19':'red','80':'red','140':'red'})
        self.screenshot('simulasi-0220');self.seek(139);self.fast(142)
        self.assertEqual(self.shots('clear_table',[140]),table);self.assertEqual(self.shots('left_item',[19,80]),both)
        self.seek(180);self.assertIn('Perlu verifikasi',self.js("$('queue').innerText"));self.screenshot('simulasi-0300-sebelum')
        self.js("[...$('queue').querySelector('[data-kind=left_item]').querySelectorAll('button')].find(x=>x.textContent==='Ambil tugas').click()")
        self.pickup();self.js("document.querySelector('aside details').open=true")
        self.assertFalse(self.js("!!document.querySelector('article[data-kind=left_item]')"));self.assertNotIn('left_item',self.js("localStorage.getItem('visi-history-v1')"))
        self.assertEqual(self.shots('clear_table',[140],'#history'),table);self.screenshot('simulasi-0300-sesudah')
        self.seek(141);self.assertFalse(self.js("!!document.querySelector('article[data-kind=left_item]')"))
        self.detections(frames(pickup=False));self.seek(321);self.assertEqual(self.shots('left_item',[19,80]),both)
        self.pickup();self.assertIn('05:20',self.js("$('status').textContent"));self.screenshot('simulasi-lewat-0520')
        self.save('simulasi',dict(type='synthetic boxes and video',leave_s=20,pickup_s=180,late_s=321,sha256=dict(spill=spill,item=both,table=table),after_seek_and_4x='same images; encoded frame color verified',other_person_and_occlusion=control))

    def test_footage(self):
        for name,stem,ref,first in [
            ('kopi','demo/v1/coffee_cleanup','demo/verification/coffee_reference.json',2),
            ('meja-01','demo/occupied/01_meja_terisi','demo/occupied/01_meja_terisi.reference.json',2),
            ('meja-02','demo/occupied/02_tamu_berdiri_cahaya_berubah','demo/occupied/02_tamu_berdiri_cahaya_berubah.reference.json',3.5),
        ]:
            if len(sys.argv)>2 and sys.argv[2] not in ('test_timed','test_footage',name):
                continue
            with self.subTest(clip=name):
                movie=ROOT/f'{stem}.mp4'; self.load_movie(movie,json.loads((ROOT/ref).read_text(encoding='utf8'))['zone'])
                self.assertTrue(self.js("!$('process').disabled && $('detections').files.length===0"))
                start=time.monotonic();self.js("$('process').click()")
                self.until("$('mode').textContent==='OUTPUT MODEL · REPLAY' || ($('mode').textContent==='MODEL BELUM TERHUBUNG' && !$('process').disabled)",timeout=600)
                self.assertTrue(self.js("$('mode').textContent==='OUTPUT MODEL · REPLAY'"),self.js("$('status').textContent"))
                seconds=round(time.monotonic()-start,3);self.seek(first+.2);ss=self.shots('spill',[first]);self.screenshot(name)
                self.seek(.1);self.fast(first+.5);self.assertEqual(self.shots('spill',[first]),ss)
                self.seek(self.js("$('video').duration"))
                events=self.js("[...document.querySelectorAll('article[data-kind]')].map(c=>c.dataset.kind)")
                self.assertNotIn('clear_table',events)
                self.save(name,dict(type='real MP4 + freshly processed v1',video=movie.name,process_wall_s=seconds,source_seconds=first,sha256=ss,after_seek_and_4x='same image',events={k:events.count(k) for k in sorted(set(events))}))

if __name__=='__main__':
    suite=unittest.TestSuite(Evidence(t) for t in ([a for a in sys.argv[1:] if a.startswith('test_')] or ['test_timed','test_footage']))
    raise SystemExit(not unittest.TextTestRunner(verbosity=2).run(suite).wasSuccessful())
