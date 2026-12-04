"""Exercise the presentation entry point and manual file imports in an isolated Brave profile."""
import argparse, base64, json, os, subprocess, sys, tempfile, time
from pathlib import Path
from urllib.request import urlopen
from websockets.sync.client import connect

ROOT = Path(__file__).resolve().parents[1]
DEMO = ROOT/'demo'
q = 'document.querySelector'

def main(preset='kopi'):
    proc = subprocess.Popen([sys.executable, str(ROOT/'app.py'), '--test', '--demo', preset], stdout=subprocess.PIPE, text=True)
    try:
        url = proc.stdout.readline().strip()
        assert url.startswith('http://127.0.0.1:'), 'missing --demo launcher'
        browser_path = Path(os.environ['PROGRAMFILES'])/'BraveSoftware/Brave-Browser/Application/brave.exe'
        scratch = Path(os.environ['LOCALAPPDATA'])/'hermes/cache/scratch'
        scratch.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=scratch) as directory:
            profile = Path(directory)/'brave'
            browser = subprocess.Popen([str(browser_path), '--headless=new','--window-size=1440,900','--remote-debugging-port=0',f'--user-data-dir={profile}','--no-first-run',url], stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
            try:
                until_exit = time.monotonic()+15
                while not (profile/'DevToolsActivePort').is_file():
                    if time.monotonic()>until_exit: raise RuntimeError('Brave start timed out')
                    time.sleep(.05)
                port=(profile/'DevToolsActivePort').read_text().splitlines()[0]
                target=next(t for t in json.load(urlopen(f'http://127.0.0.1:{port}/json/list',timeout=5)) if t['type']=='page')
                with connect(target['webSocketDebuggerUrl'], max_size=12_000_000) as ws:
                    seq=0
                    def call(method, **params):
                        nonlocal seq
                        seq+=1; ws.send(json.dumps(dict(id=seq,method=method,params=params)))
                        while True:
                            r=json.loads(ws.recv(timeout=15))
                            if r.get('id')==seq:
                                assert 'error' not in r,r
                                return r['result']
                    def run(expr):
                        r=call('Runtime.evaluate', expression=expr,awaitPromise=True,returnByValue=True,userGesture=True)
                        assert 'exceptionDetails' not in r, r
                        return r['result'].get('value')
                    def until(expr, timeout=15):
                        limit=time.monotonic()+timeout
                        while not run(expr):
                            if time.monotonic()>limit: raise AssertionError((expr,run(f"{q}('#status')?.textContent")))
                            time.sleep(.05)
                    model_mode=f"{q}('#mode')?.textContent==='OUTPUT MODEL · REPLAY'"
                    until(model_mode)
                    until(f"{q}('#video').readyState>=2")
                    assert run(f"{q}('#wait').value") == '120'
                    info=run("({clip:document.querySelector('#location').innerText,duration:document.querySelector('video').duration,zones:document.querySelector('#zones').textContent})")
                    run("window.changes=[];const queue=document.querySelector('#queue');new MutationObserver(()=>{changes.push({media_s:document.querySelector('video').currentTime,cards:Array.from(queue.children,c=>({kind:c.dataset.kind,text:c.innerText}))})}).observe(queue,{childList:true})")
                    fast="document.querySelector('#speed').value='4';document.querySelector('#speed').dispatchEvent(new Event('change'))"
                    if preset != 'kopi': run(fast)
                    run(f"{q}('#play').click()")
                    until(f"{q}('#video').currentTime>.1 && !{q}('#video').paused")
                    if preset=='kopi':
                        until(f"{q}('#queue article[data-kind=spill]') && {q}('#video').currentTime>=2.2")
                        # Hit the heading with the browser mouse, not a synthetic selection in the renderer.
                        x,y=run("(()=>{let r=document.querySelector('#queue article h3').getBoundingClientRect();return [r.left+r.width/2,r.top+r.height/2]})()")
                        for event in ['mousePressed','mouseReleased']:
                            call('Input.dispatchMouseEvent',type=event,x=x,y=y,button='left',clickCount=1)
                        until("!!document.querySelector('#queue article.selected .focus-incident[aria-pressed=true]')")
                        info['screenshot']=run("({t:document.querySelector('video').currentTime,playing:!document.querySelector('video').paused,card:document.querySelector('#queue').innerText})")
                        assert info['screenshot']['playing'] and all(x in info['screenshot']['card'] for x in ['Tumpahan','Permukaan meja','Bersihkan genangan']), info
                        (DEMO/'verification/operator-kopi.png').write_bytes(base64.b64decode(call('Page.captureScreenshot',format='png')['data']))
                        run(fast)
                    until(f"{q}('#video').ended", info['duration']/4+25)
                    info.update(run("({end_s:document.querySelector('video').currentTime,changes,history:document.querySelector('#history').textContent})"))
                    out=DEMO/f'verification/operator-{preset}.json'
                    out.write_text(json.dumps(info,ensure_ascii=False,indent=2),encoding='utf-8')
                    print(f"Playback: {info['clip']} {info['end_s']} s; {out}",flush=True)
                    if preset!='kopi':
                        stem={'meja-01':'01_meja_terisi','meja-02':'02_tamu_berdiri_cahaya_berubah'}[preset]
                        reference=json.loads((DEMO/'occupied'/f'{stem}.reference.json').read_text(encoding='utf-8'))
                        assert info['clip']==reference['clip']==stem+'.mp4' and reference['zone']['name'] in info['zones'],info
                        clear=[r['media_s'] for r in info['changes'] if any(c['kind']=='clear_table' for c in r['cards'])]
                        assert not clear, f'Kartu Angkat alat makan pada waktu video {clear}; lihat {out}'
                        return
                    assert run(f"{q}('#zones').textContent.includes('Permukaan meja')")
                    # Reload same pair using the file inputs a presenter can use for any MP4.
                    for field, path in [('movie',DEMO/'v1/coffee_cleanup.mp4'),('detections',DEMO/'v1/coffee_cleanup.json')]:
                        doc=call('DOM.getDocument')['root']['nodeId']; node=call('DOM.querySelector',nodeId=doc,selector='#'+field)['nodeId']; call('DOM.setFileInputFiles',nodeId=node,files=[str(path)])
                        if field=='movie':
                            until(f"{q}('#video').readyState>=2 && {q}('#mode').textContent==='MODEL BELUM TERHUBUNG'")
                    until(model_mode)
                    ref=json.loads((DEMO/'verification/coffee_reference.json').read_text()); z=ref['zone']
                    run(f"{q}('#zone-panel').open=true;{q}('#zone-name').value={json.dumps(z['name'])};{q}('#zone-mode').value='floor';{q}('#draw').click();for(const pt of {json.dumps(z['area'])}){{{q}('#coords').value=pt.join(',');{q}('#point').click()}}{q}('#save').click();{q}('#zone-panel').open=false;")
                    data=json.loads((DEMO/'v1/coffee_cleanup.json').read_text()); rows=[]
                    for t in (0.1,2.2,6.1,12.1,24.1,31.5):
                        run(f"{q}('#video').currentTime={t}"); until(f"!{q}('#video').seeking && Math.abs({q}('#video').currentTime-{t})<0.05 && {q}('#clock').textContent.startsWith('00:{int(t):02}')")
                        frame=next(f for f in reversed(data['frames']) if f['t']<=t)
                        row=run(f"({{t:{q}('#video').currentTime,mode:{q}('#mode').textContent,active:{q}('#queue').innerText,history:{q}('#history').innerText,clock:{q}('#clock').innerText}})"); row['json_t']=frame['t'];row['json_boxes']=frame['boxes']; rows.append(row)
                        assert ('Tumpahan' in row['active']) == (2<=t<12), row
                    (DEMO/'verification/operator-import.json').write_text(json.dumps(rows,ensure_ascii=False,indent=2),encoding='utf-8'); print(f"PASS automatic demo + manual MP4/JSON, {len(rows)} timestamps, mode {rows[0]['mode']}")
            finally:
                subprocess.run(['taskkill.exe','/PID',str(browser.pid),'/T','/F'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL); browser.wait(timeout=10)
    finally:
        proc.terminate(); proc.wait(timeout=5)

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('preset',choices=['kopi','meja-01','meja-02'],nargs='?',default='kopi')
    main(parser.parse_args().preset)
