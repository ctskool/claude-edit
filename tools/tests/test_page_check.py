"""The layout check dealt out over several browsers: its fallback, its memory, and the joints between the parts. No browser and no GPU here;
the whole check was compared with the plain command on real pages on Windows on 2026-12-23."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time

import pytest

ROOT = Path(__file__).resolve().parents[2]
TOOLS = ROOT / "tools"
sys.path.insert(0, str(TOOLS))
import edit_checks
import page_check

FAKE = """import fs from 'node:fs';
import {fileURLToPath} from 'node:url';
const split=process.execArgv.some(a=>a.startsWith('--import')),log=new URL('../calls.txt',import.meta.url);
fs.appendFileSync(log,(split?'split':'plain')+' '+process.argv.slice(2).join(' ')+'\\n');
if(split&&process.env.FAKE_LEAVE){console.error('[page check] one browser at a time after all: test');process.exit(86)}
if(process.env.FAKE_EDITS)fs.writeFileSync('index.html','edited while it was checked');
if(process.env.FAKE_SAYS)console.error(process.env.FAKE_SAYS);
console.log('\\nLint\\n  ◇ 3 findings, 1 error, one of them on the words "timed out"');
const report={browserSkipped:false,runtime:{findings:[]},audio:{findings:[]},hdr:{inspection:'available'},...JSON.parse(process.env.FAKE_REPORT??'{}')};
fs.writeFileSync(new URL('../../report.json',import.meta.url),JSON.stringify(report));
if(!process.env.FAKE_BREAKS)console.log('Report: '+fileURLToPath(new URL('../../report.json',import.meta.url)));
process.exitCode=Number(process.env.FAKE_EXIT??0);
"""


@pytest.fixture
def lab(tmp_path, monkeypatch):
    kit = tmp_path / "tools"
    kit.mkdir()
    shutil.copy(TOOLS / "page_check.py", kit / "page_check.py")
    (kit / "page_check.mjs").write_text("// stands in for the dealing out: the real one would refuse this HyperFrames")
    package = tmp_path / "node_modules/hyperframes"
    (package / "bin").mkdir(parents=True)
    (package / "bin/hyperframes.mjs").write_text(FAKE, "utf8")
    (package / "dist").mkdir()
    (package / "dist/engine.js").write_text("one")
    page = tmp_path / "work/a/v2/sky"
    (page / "assets/fonts").mkdir(parents=True)
    (page / "index.html").write_text("<p>one</p>")
    (page / "assets/face.mp4").write_bytes(b"0" * 4000)
    (page / "assets/fonts/a.woff2").write_bytes(b"font")
    monkeypatch.setattr(page_check, "HERE", kit)
    fonts = [["arial.ttf", 1, 1]]
    monkeypatch.setattr(page_check, "listing", lambda folder: list(fonts))
    tools = {"node": ["node", 1], "ffmpeg": ["ffmpeg", 1], "ffprobe": ["ffprobe", 1]}
    monkeypatch.setattr(page_check, "program", lambda name: list(tools[name]))
    for name in list(os.environ):
        if name.startswith(("CLAUDE_EDIT", "HYPERFRAMES", "FAKE_")):
            monkeypatch.delenv(name)
    for name in ("CLAUDE_EDIT_PAGE_CHECK", "CLAUDE_EDIT_PAGE_CHECK_MEMORY"):      # their default is off outside Windows
        monkeypatch.setenv(name, "1")

    class Lab:
        def calls(self):
            path = package / "calls.txt"
            return path.read_text().split("\n")[:-1] if path.exists() else []

        def check(self, *options):
            n = len(self.calls())
            code = page_check.check(page, list(options), tmp_path)
            return code, self.calls()[n:]
    one = Lab()
    one.page, one.package, one.kit, one.fonts, one.tools = page, package, kit, fonts, tools
    # the fake writes its own call list inside the package: that is not part of HyperFrames
    whole = page_check.surroundings
    monkeypatch.setattr(page_check, "surroundings", lambda p: {**(w := whole(p)), "hyperframes": [r for r in w["hyperframes"] if r[0] != "calls.txt"]})
    return one


def test_it_says_when_it_goes_the_ordinary_way_and_gives_that_answer(lab, monkeypatch, capfd):
    monkeypatch.setenv("FAKE_LEAVE", "1")
    monkeypatch.setenv("FAKE_EXIT", "1")
    assert lab.check() == (1, ["split check", "plain check"])
    said = capfd.readouterr().out
    assert "one browser at a time after all" in said and "ordinary check runs now" in said and "3 findings" in said


def test_another_hyperframes_is_checked_by_the_plain_command(lab, capfd):
    shutil.copy(TOOLS / "page_check.mjs", lab.kit / "page_check.mjs")
    assert lab.check() == (0, ["plain check"])
    said = capfd.readouterr().out
    assert "one browser at a time after all: this is not the HyperFrames 0.9.13" in said


def test_switched_off_it_is_the_plain_command(lab, monkeypatch):
    monkeypatch.setenv("CLAUDE_EDIT_PAGE_CHECK", "0")
    assert lab.check("--strict") == (0, ["plain check --strict"]) == lab.check("--strict")
    assert not (lab.page / ".hyperframes").exists()


@pytest.mark.parametrize("code", [0, 1])
def test_an_unchanged_page_gives_its_kept_findings_and_code(lab, monkeypatch, capfd, code):
    monkeypatch.setenv("FAKE_EXIT", str(code))
    assert lab.check() == (code, ["split check"])
    first = capfd.readouterr().out
    assert lab.check() == (code, [])
    again = capfd.readouterr().out
    assert first.rstrip() in again.replace("\r", "") or first.replace("\r", "").rstrip() in again.replace("\r", "")
    assert "nothing changed since" in again
    monkeypatch.setenv("CLAUDE_EDIT_PAGE_CHECK_MEMORY", "0")
    assert lab.check() == (code, ["split check"])


def same_size_same_dates(path, data):
    s = path.stat()
    path.write_bytes(data)
    os.utime(path, ns=(s.st_atime_ns, s.st_mtime_ns))


CHANGES = {
    "one letter of the page": lambda l, m: (l.page / "index.html").write_text("<p>two</p>"),
    "the video, same size and dates": lambda l, m: same_size_same_dates(l.page / "assets/face.mp4", b"0" * 3999 + b"1"),
    "a font": lambda l, m: (l.page / "assets/fonts/a.woff2").write_bytes(b"fond"),
    "a new file": lambda l, m: (l.page / "assets/new.png").write_bytes(b"x"),
    "a file gone": lambda l, m: (l.page / "assets/fonts/a.woff2").unlink(),
    "a file renamed": lambda l, m: (l.page / "assets/face.mp4").rename(l.page / "assets/face2.mp4"),
    "the dealing-out code": lambda l, m: (l.kit / "page_check.mjs").open("a").write("\n//"),
    "the wrapper": lambda l, m: (l.kit / "page_check.py").open("a").write("\n#"),
    "HyperFrames": lambda l, m: (l.package / "dist/engine.js").write_text("two"),
    "a HyperFrames file's date": lambda l, m: os.utime(l.package / "dist/engine.js", (1, 1)),
    "the system's fonts": lambda l, m: l.fonts.append(["new.ttf", 2, 2]),
    "node": lambda l, m: l.tools.update(node=["node", 2]),
    "ffmpeg": lambda l, m: l.tools.update(ffmpeg=["ffmpeg", 2]),
    "ffprobe": lambda l, m: l.tools.update(ffprobe=["ffprobe", 2]),
    "a HyperFrames setting": lambda l, m: m.setenv("HYPERFRAMES_X", "1"),
    "a browser setting": lambda l, m: m.setenv("PRODUCER_BROWSER_GPU_MODE", "software"),
    "the number of browsers": lambda l, m: m.setenv("CLAUDE_EDIT_CHECK_BROWSERS", "3"),
}


@pytest.mark.parametrize("what", CHANGES)
def test_any_change_has_the_page_checked_again(lab, monkeypatch, what):
    assert lab.check()[1] == ["split check"] and lab.check()[1] == []
    CHANGES[what](lab, monkeypatch)
    assert lab.check()[1] == ["split check"], what
    assert lab.check()[1] == []


@pytest.mark.parametrize("line", ['<img src="https://x.test/a.png">', "<script src=//x.test/a.js></script>", "<style>a{background:url(http://x.test/a.png)}</style>",
                                  '<img src="../a.png">', '<video src="renders/a.mp4"></video>', "<script>fetch('https://x.test/a.json')</script>"])
def test_a_page_that_takes_something_from_elsewhere_is_never_remembered(lab, line):
    (lab.page / "index.html").write_text(line)
    assert lab.check()[1] == ["split check"] == lab.check()[1]
    assert not (lab.page / ".hyperframes").exists()


def test_other_options_and_a_moved_page_are_other_checks(lab, tmp_path):
    lab.check()
    assert lab.check("--strict")[1] == ["split check --strict"]
    other = tmp_path / "work/b/v2/sky"
    shutil.copytree(lab.page, other)
    n = len(lab.calls())
    page_check.check(other, [], tmp_path)
    assert lab.calls()[n:] == ["split check"]


@pytest.mark.parametrize("trouble", ["FAKE_EDITS", "FAKE_BREAKS"])
def test_an_unfinished_check_or_a_page_edited_meanwhile_is_not_kept(lab, monkeypatch, trouble):
    monkeypatch.setenv(trouble, "1")
    lab.check()
    assert not list((lab.page / ".hyperframes").rglob("*.json"))


def runtime(code, message, **more):
    return {"FAKE_REPORT": json.dumps({"runtime": {"findings": [{"code": code, "severity": "error", "message": message}]}, **more})}


MOMENTS = {
    "a picture that did not load": runtime("request_failed", "Failed to load assets/face.mp4: net::ERR_INSUFFICIENT_RESOURCES"),
    "a file answered with an error": runtime("http_error", "404 loading /assets/lost.png"),
    "an error the page logged": runtime("console_error", "THREE.WebGLRenderer: Context Lost."),
    "the check ran into its limit": runtime("check_runtime_failure", "The check made no progress for 120 s"),
    "render-ready ran out": {"FAKE_SAYS": "\n   ⚠ Runtime did not become render-ready within 45000ms — results may be incomplete"},
    "pictures ran out of time": {"FAKE_SAYS": "   ⚠ Some images did not load within 45000ms: a.png. They may show blank."},
    "no answer about the card": {"FAKE_SAYS": "[hyperframes] browserGpuMode probe → software (probe failed (This operation was aborted))"},
    "a video copy that failed": {"FAKE_SAYS": "[hyperframes] media proxy pre-resolve: 1/2 ready, 1 failed (900ms)"},
    "a browser left out": {"FAKE_SAYS": "[page check] a browser was left out, it did not open the page as the first did: only it logged: x"},
    "sound that could not be read": {"FAKE_REPORT": json.dumps({"audio": {"findings": [{"code": "audio_check_unavailable"}]}})},
    "a report that says too little": {"FAKE_REPORT": json.dumps({"runtime": None})},
}


@pytest.mark.parametrize("code", ["0", "1"])
@pytest.mark.parametrize("what", MOMENTS)
def test_trouble_of_the_moment_is_not_remembered_and_the_next_check_looks_again(lab, monkeypatch, capfd, what, code):
    monkeypatch.setenv("FAKE_EXIT", code)
    for name, value in MOMENTS[what].items():
        monkeypatch.setenv(name, value)
    assert lab.check() == (int(code), ["split check"])
    assert "this result is not kept" in capfd.readouterr().out
    assert not list((lab.page / ".hyperframes").rglob("*.json"))
    for name in MOMENTS[what]:
        monkeypatch.delenv(name)
    assert lab.check() == (int(code), ["split check"]), "the moment has passed: checked again"
    assert lab.check() == (int(code), []), "and that good result is kept"


def test_what_hyperframes_works_out_about_the_page_itself_is_kept(lab, monkeypatch):
    for name, value in runtime("clip_media_fit", "Video is 2 s shorter than its slot").items():
        monkeypatch.setenv(name, value)
    assert lab.check()[1] == ["split check"] and lab.check()[1] == []


def test_a_json_check_is_never_kept_and_costs_no_key(lab, monkeypatch):
    monkeypatch.setattr(page_check, "key_of", lambda *a: pytest.fail("the key of a check that is never kept"))
    assert lab.check("--json")[1] == ["split check --json"] == lab.check("--json")[1]


def test_a_kept_result_can_be_printed_where_the_console_has_no_such_letters(lab):
    lab.check()
    code = (f"import sys;sys.path.insert(0,{str(TOOLS)!r});import page_check;from pathlib import Path;"
            f"[setattr(page_check,k,v) for k,v in dict(key_of=lambda *a:{next((lab.page / '.hyperframes/page-check').glob('*.json')).stem!r}).items()];"
            f"page_check.check({str(lab.page)!r},[],Path({str(lab.page.parents[3])!r}))")
    n = len(lab.calls())
    env = {**os.environ, "PYTHONUTF8": "0", "PYTHONIOENCODING": "cp1252"}
    done = subprocess.run([sys.executable, "-B", "-c", code], capture_output=True, env=env)
    assert "◇ 3 findings" in done.stdout.decode("utf8") and b"nothing changed since" in done.stdout, done.stderr
    assert lab.calls()[n:] == []


def test_a_damaged_memory_is_not_believed(lab):
    lab.check()
    (kept,) = (lab.page / ".hyperframes/page-check").glob("*.json")
    row = json.loads(kept.read_text("utf8"))
    row["output"] = "0 findings\nReport: x"
    kept.write_text(json.dumps(row), "utf8")
    assert lab.check()[1] == ["split check"]
    (kept,) = (lab.page / ".hyperframes/page-check").glob("*.json")
    kept.write_text("{")
    assert lab.check()[1] == ["split check"]


def node(code):
    script = f"import * as p from {json.dumps((TOOLS / 'page_check.mjs').as_uri())};\n" + code
    return subprocess.run(["node", "--input-type=module", "-e", script], capture_output=True, text=True, encoding="utf8", timeout=60)


FRAME = "const f=(t,s,parts=[])=>({time:t,parts,held:[],painted:1,signature:s});"


def test_joined_stretches_are_the_samples_of_one_browser():
    done = node(FRAME + """
const out=p.join([[f(0,'a'),f(1,'a'),f(2,'b')],[f(2,'x'),f(3,'x'),f(4,'y')],[f(4,'q'),f(5,'q')]]);
console.log(JSON.stringify(out.map(o=>[o.time,o.signature])))""")
    assert json.loads(done.stdout) == [[0, "a"], [1, "a"], [2, "b"], [3, "b"], [4, "y"], [5, "y"]], done.stderr


def test_browsers_that_disagree_about_a_moment_send_it_the_ordinary_way():
    done = node(FRAME + "p.join([[f(0,'a'),f(1,'a',[{text:'one'}])],[f(1,'a',[{text:'two'}]),f(2,'a')]])")
    assert done.returncode == 86 and "differently" in done.stderr


# Browsers without a browser: a page answers the four questions the check asks it. helper(name, logged while opening, how its page differs).
TEAM = """
const same={'its start':'done','picture 1 a.png':'300x70','font 1 Hanken 700':'loaded','media 1 face.mp4':null};
const page=(state=same,rows='[["DIV","",-1]]')=>({evaluate:async f=>f.name==='elements'?rows:f.name==='look'?(typeof state==='function'?state():state):f.name==='drawnBy'?'card':/typeof/.test(String(f))});
const failed=(file,code='request_failed',message='Failed to load '+file+': net::ERR_INSUFFICIENT_RESOURCES')=>({code,message,url:'http://x/'+file,time:0});
const helper=async(name,log=[],state=same,patience=100)=>{const one=page(state);return {page:one,driver:name,sampleLog:{drafts:log},met:p.meet?await p.meet(one,log,undefined,patience):undefined}};
const none=Promise.reject(Error('no such helper'));none.catch(()=>{});
const run=async(first,...openings)=>{
 const main=page(first.state);
 const team=p.team('main',main,first.log??[],openings,()=>{});
 const by=new Set();
 const out=await p.deal(team,[...Array(60).keys()],async(d,j)=>{await new Promise(r=>setTimeout(r,40));by.add(d);return j});
 await team.settled();
 console.log(JSON.stringify({jobs:out.length,by:[...by].sort()}));process.exit(0);
};
"""


def test_healthy_browsers_all_get_samples():
    done = node(TEAM + "await run({log:[failed('gone.png')]},helper('own',[failed('gone.png')]),helper('extra',[failed('gone.png')]))")
    assert json.loads(done.stdout) == {"jobs": 60, "by": ["extra", "main", "own"]}, done.stderr


UNLIKE = {
    "a file that did not load": "helper('bad',[failed('pushes.png')])",
    "an error while it opened": "helper('bad',[failed('x','page_error','x is not defined')])",
    "a picture that is empty, without a word": "helper('bad',[],{...same,'picture 1 a.png':'empty'})",
    "a picture that never came": "helper('bad',[],{...same,'picture 1 a.png':null})",
    "a font that failed": "helper('bad',[],{...same,'font 1 Hanken 700':'error'})",
    "a video that failed": "helper('bad',[],{...same,'media 1 face.mp4':'error 4'})",
    "a page that never started": "helper('bad',[],{...same,'its start':null})",
}


@pytest.mark.parametrize("what", UNLIKE)
def test_a_browser_in_which_something_failed_before_it_joined_gets_no_samples(what):
    done = node(TEAM + f"await run({{}},helper('own'),{UNLIKE[what]},helper('extra'))")
    assert done.returncode == 0 and json.loads(done.stdout) == {"jobs": 60, "by": ["extra", "main", "own"]}, done.stderr
    assert "a browser was left out" in done.stderr


@pytest.mark.parametrize("what", UNLIKE)
def test_hyperframes_own_helper_with_such_a_fault_counts_as_not_opened(what):
    # HyperFrames waits for this same promise before it hands the helper any of its nine layout samples, and does without one that failed
    done = node(TEAM + f"const own={UNLIKE[what]};own.catch(()=>console.log('not opened'));await run({{}},own,helper('extra'))")
    said = done.stdout.split("\n")
    assert said[0] == "not opened" and json.loads(said[1]) == {"jobs": 60, "by": ["extra", "main"]}, done.stderr
    assert "a browser was left out" in done.stderr


def test_a_fault_of_the_first_browser_alone_leaves_it_alone_with_the_page():
    done = node(TEAM + "await run({log:[failed('pushes.png')]},helper('own'),helper('extra'))")
    assert json.loads(done.stdout) == {"jobs": 60, "by": ["main"]} and done.stderr.count("only the first browser logged") == 2, done.stderr


def test_a_helper_that_logs_between_being_compared_and_joining_sends_it_the_ordinary_way():
    done = node(TEAM + "const log=[],own=helper('own',log);void own.then(()=>log.push(failed('late.png')));await run({},own,helper('extra'))")
    assert done.returncode == 86 and "logged something while it was sampled" in done.stderr, done.stdout


def test_a_picture_that_is_only_late_is_waited_for():
    done = node(TEAM + "let n=0;await run({},helper('own'),helper('slow',[],()=>++n<3?{...same,'picture 1 a.png':null}:same,20000))")
    assert json.loads(done.stdout)["by"] == ["main", "own", "slow"] and "left out" not in done.stderr, done.stderr


def test_a_helper_that_waits_for_the_first_browser_goes_when_the_check_stops():
    done = node("""const c=new AbortController();setTimeout(()=>c.abort(Error('stopped')),50);
await p.meet({evaluate:async()=>({})},[],c.signal).catch(e=>console.log(e.message));
const alone=p.meet({evaluate:async()=>({})},[]);p.alone();console.log(await alone);""")
    assert done.stdout.split() == ["stopped", "0"], done.stderr


def test_every_job_is_done_once_also_when_a_helper_dies_or_never_opens():
    done = node("""
const wait=ms=>new Promise(r=>setTimeout(r,ms));let n=0;
const helpers=[Promise.resolve('good'),Promise.resolve('dies'),Promise.resolve(null)];
const team={main:'main',tick(){},helpers:()=>helpers};
const out=await p.deal(team,[...Array(40).keys()],async(d,j)=>{await wait(2);if(d==='dies'&&++n>2)throw Error('gone');return j*2});
console.log(JSON.stringify(out));
await p.deal({...team,helpers:()=>[]},[1],async()=>{throw Error('main gone')}).catch(e=>console.log(e.message));""")
    lines = done.stdout.split("\n")
    assert json.loads(lines[0]) == [2 * i for i in range(40)] and lines[1] == "main gone", done.stderr


def test_the_next_check_takes_away_the_profiles_the_last_one_could_not_and_nothing_else(tmp_path):
    mine, other, elsewhere = tmp_path / "puppeteer_dev_chrome_profile-A", tmp_path / "puppeteer_dev_chrome_profile-B", tmp_path / "keep"
    for folder in (mine, other, elsewhere):
        folder.mkdir()
        (folder / "x").write_text("x")
    note = tmp_path / "page-check-left-1.json"
    note.write_text(json.dumps([str(mine), str(elsewhere)]))
    done = node(f"await p.sweep({json.dumps(str(tmp_path))})")
    assert not mine.exists() and other.exists() and elsewhere.exists() and not note.exists(), done.stderr


def test_only_a_name_windows_cannot_have_skips_its_colour_question(tmp_path):
    real = tmp_path / "a.png"
    real.write_bytes(b"x")
    names = [r"C:\page\data:image\jpeg;base64,AAAA", r"C:\page\assets\a.png", str(real), "https://x.test/a.png", "data:image/png;base64,AA"]
    done = node(f"console.log(JSON.stringify({json.dumps(names)}.map(p.noFile)))")
    assert json.loads(done.stdout) == [True, False, False, False, False], done.stderr


@pytest.mark.skipif(not (ROOT / "node_modules/hyperframes/package.json").is_file(), reason="needs the installed HyperFrames")
def test_the_changes_fit_the_installed_hyperframes_and_nothing_else(tmp_path):
    root = (ROOT / "node_modules/hyperframes").as_posix()
    fits = node(f"const c=p.qualified({json.dumps(root)},4);console.log(c.size)")
    assert fits.stdout.strip() == "6", fits.stderr
    copy = tmp_path / "hyperframes"
    (copy / "dist/commands").mkdir(parents=True)
    shutil.copy(Path(root) / "package.json", copy / "package.json")
    pins = json.loads(node("console.log(JSON.stringify(Object.keys(p.pins)))").stdout)
    for name in pins:
        shutil.copy(Path(root) / "dist" / name, copy / "dist" / name)
    say = f"console.log(p.qualified({json.dumps(copy.as_posix())},4)?.size??null)"
    assert node(say).stdout.strip() == "6"
    for name in pins:
        path = copy / "dist" / name
        was = path.read_bytes()
        path.write_bytes(was + b" ")
        assert node(say).stdout.strip() == "null", name
        path.write_bytes(was)


def test_the_checks_run_on_the_fast_cores_and_let_go(tmp_path, monkeypatch):
    seen = []
    monkeypatch.setattr(edit_checks.qos_watch, "start", lambda: seen.append("on") or (lambda: seen.append("off")))
    job = edit_checks.Check("one", [sys.executable, "-c", "print(1)"], tmp_path)
    assert edit_checks.run([job], tmp_path)["checks"]["one"]["exit"] == 0 and seen == ["on", "off"]
    monkeypatch.setenv("CLAUDE_EDIT_CHECK_FAST_CORES", "0")
    edit_checks.run([job], tmp_path)
    assert seen == ["on", "off"]


@pytest.mark.skipif(os.name != "nt", reason="Windows job objects")
def test_a_stopped_check_leaves_nothing_running(tmp_path):
    root = tmp_path
    (root / "node_modules/hyperframes/bin").mkdir(parents=True)
    pid = root / "pid.txt"
    (root / "node_modules/hyperframes/bin/hyperframes.mjs").write_text(
        f"import fs from 'node:fs';fs.writeFileSync({json.dumps(str(pid))},String(process.pid));setInterval(()=>{{}},1000)")
    (root / "page").mkdir()
    code = f"import sys;sys.path.insert(0,{str(TOOLS)!r});import page_check;page_check.check({str(root / 'page')!r},[],__import__('pathlib').Path({str(root)!r}))"
    process = subprocess.Popen([sys.executable, "-B", "-c", code], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(300):
        if pid.exists() and pid.read_text():
            break
        time.sleep(.1)
    child = int(pid.read_text())
    process.kill()
    process.wait()
    from edit_files import process_alive
    for _ in range(50):
        if process_alive(child) is False:
            return
        time.sleep(.1)
    pytest.fail("the check outlived its parent")
