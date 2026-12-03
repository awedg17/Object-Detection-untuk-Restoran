"""Run with a Python environment that already contains websockets."""
import base64, json, os, subprocess, sys, tempfile, time, zipfile
from pathlib import Path
from urllib.request import urlopen
from websockets.sync.client import connect

root = Path(__file__).resolve().parent
scratch = Path(os.environ['LOCALAPPDATA']) / 'hermes' / 'cache' / 'scratch'
scratch.mkdir(parents=True, exist_ok=True)
with tempfile.TemporaryDirectory(dir=scratch) as directory:
    tmp = Path(directory)
    with zipfile.ZipFile(root / 'Paket-Visi-Ruang-Makan.zip') as z:
        movie = tmp / 'coffee_cleanup.mp4'
        movie.write_bytes(z.read('data/events/spill/coffee_cleanup.mp4'))
    p = subprocess.Popen([sys.executable, str(root/'app.py'), '--test'], stdout=subprocess.PIPE, text=True)
    browser = None
    try:
        url = p.stdout.readline().strip()
        assert url.startswith('http://127.0.0.1:')
        brave = Path(os.environ['PROGRAMFILES']) / 'BraveSoftware/Brave-Browser/Application/brave.exe'
        browser = subprocess.Popen([str(brave), '--headless=new', '--window-size=1440,900', '--remote-debugging-port=0', f'--user-data-dir={tmp/"profile"}', '--no-first-run', '--disable-component-update', url], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        port_file = tmp/'profile'/'DevToolsActivePort'
        for _ in range(100):
            if port_file.is_file(): break
            time.sleep(.1)
        port = port_file.read_text().splitlines()[0]
        tabs = json.load(urlopen(f'http://127.0.0.1:{port}/json/list'))
        target = next(t for t in tabs if t['type']=='page')
        with connect(target['webSocketDebuggerUrl'], max_size=10_000_000) as ws:
            seq = 0
            def call(method, **params):
                global seq
                seq += 1
                ws.send(json.dumps(dict(id=seq, method=method, params=params)))
                while True:
                    msg = json.loads(ws.recv(timeout=10))
                    if msg.get('id') == seq:
                        assert 'error' not in msg, msg
                        return msg['result']
            def run(expr):
                result = call('Runtime.evaluate', expression=expr, awaitPromise=True, returnByValue=True, userGesture=True)
                assert 'exceptionDetails' not in result, result
                return result['result'].get('value')
            def until(expr):
                for _ in range(100):
                    if run(expr): return
                    time.sleep(.1)
                raise AssertionError((expr, run("[document.querySelector('#status')?.textContent,document.querySelector('video')?.error?.message,document.querySelector('video')?.videoWidth,document.querySelector('#movie')?.files?.length]")))
            def set_file(id, path):
                doc = call('DOM.getDocument')['root']['nodeId']
                field = call('DOM.querySelector', nodeId=doc, selector='#'+id)['nodeId']
                call('DOM.setFileInputFiles', nodeId=field, files=[str(path)])
            call('Page.navigate', url=url)
            until("typeof document.querySelector('#movie')?.onchange === 'function'")
            set_file('movie', movie)
            until("document.querySelector('video').videoWidth === 512")
            run("document.querySelector('#play').click()")
            until("document.querySelector('video').currentTime > 0.1")
            run("document.querySelector('#simulation').click()")
            until("document.querySelector('#count').textContent === '3 aktif'")
            assert run("Array.from(document.querySelectorAll('#queue article')).map(x=>x.dataset.kind).join(',')") == 'spill,clear_table,left_item'
            screenshot = root/'evidence'/'dashboard.png'
            screenshot.parent.mkdir(exist_ok=True)
            screenshot.write_bytes(base64.b64decode(call('Page.captureScreenshot', format='png')['data']))
            run("Array.from(document.querySelectorAll('#queue article[data-kind=clear_table] button')).find(x=>x.textContent==='Selesai').click()")
            until("document.querySelector('#count').textContent === '2 aktif'")
            call('Page.reload')
            until("document.querySelector('#history')?.textContent.includes('Selesai')")
            assert run("document.querySelector('#count').textContent") == '0 aktif'
            set_file('movie', movie)
            until("document.querySelector('video').videoWidth === 512")
            run("document.querySelector('#zone-panel').open=true;document.querySelector('#zone-name').value='Lantai A';document.querySelector('#zone-mode').value='floor';document.querySelector('#draw').click(); for (const val of ['0,0','1,0','1,1','0,1']){document.querySelector('#coords').value=val;document.querySelector('#point').click()};document.querySelector('#save').click()")
            payload=tmp/'detections.json'
            payload.write_text(json.dumps({'version':1,'video':movie.name,'frames':[{'t':t,'boxes':[{'label':'liquid_spill','box':[.2,.2,.4,.4]}]} for t in range(5)]}))
            set_file('detections', payload)
            until("document.querySelector('#mode').textContent === 'OUTPUT MODEL · REPLAY'")
            run("document.querySelector('video').currentTime=2.2")
            until("document.querySelector('#queue article[data-kind=spill]') !== null")
            print('PASS: Brave dekode MP4 ZIP, 3 kartu simulasi, selesai + reload, zona + replay JSON uji; tidak memakai inference')
    finally:
        if browser:
            subprocess.run(['taskkill.exe','/PID',str(browser.pid),'/T','/F'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            browser.wait(timeout=10)
        p.terminate()
        p.wait(timeout=5)
