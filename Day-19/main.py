import json
import os
import re
import threading
import time
import webbrowser
from datetime import date

import requests
from docx import Document
from flask import Flask, jsonify, request
from pypdf import PdfReader

MODEL = "gemini-3.5-flash"
FOLDER = os.path.dirname(os.path.abspath(__file__))
CV_FILE = "my_cv.txt"
JOBS_FILE = "jobs.json"
KEY_FILE = "api_key.txt"
BROKEN_JOBS_FILE = "jobs_broken.json"
STATUSES = ["Saved", "Applied", "Interview", "Offer", "Rejected"]
PORT = 5050

RULES = """You rewrite a CV so it fits one job ad.
Use ONLY facts that are written in the CV. Never invent jobs, skills, tools, numbers, dates or results.
You may reorder, shorten and reword. Use the job ad's words only when the CV already shows the same thing.
Every line you write needs a "source": text copied exactly from the CV that the line is based on.
If a line is based on more than one part of the CV, put every part in "source", separated by " ||| ".
If a line has no source in the CV, do not write it.
Also write a short cover letter (3 short paragraphs) that uses only facts from the CV.
Return only JSON in exactly this shape, with no other text:
{
  "company": "company name from the job ad, or empty",
  "role": "job title from the job ad",
  "name": {"text": "", "source": ""},
  "summary": {"text": "", "source": ""},
  "skills": [{"text": "", "source": ""}],
  "experience": [{"heading": {"text": "", "source": ""}, "bullets": [{"text": "", "source": ""}]}],
  "education": [{"text": "", "source": ""}],
  "cover_letter": ""
}"""

app = Flask(__name__)


def path(name):
    return os.path.join(FOLDER, name)


def read_text(name):
    if not os.path.exists(path(name)):
        return ""
    with open(path(name), encoding="utf-8") as f:
        return f.read()


def write_text(name, text):
    with open(path(name), "w", encoding="utf-8") as f:
        f.write(text)


def load_jobs():
    text = read_text(JOBS_FILE)
    if not text:
        return []
    try:
        jobs = json.loads(text)
        if isinstance(jobs, list):
            return jobs
    except ValueError:
        pass
    os.replace(path(JOBS_FILE), path(BROKEN_JOBS_FILE))
    return []


def save_jobs(jobs):
    write_text(JOBS_FILE, json.dumps(jobs, indent=2))


def read_upload(file):
    name = file.filename.lower()
    if name.endswith(".pdf"):
        text = "\n".join(page.extract_text() or "" for page in PdfReader(file).pages)
    elif name.endswith(".docx"):
        doc = Document(file)
        cells = [cell.text for table in doc.tables for row in table.rows for cell in row.cells]
        text = "\n".join([p.text for p in doc.paragraphs] + cells)
    elif name.endswith((".txt", ".md")):
        text = file.read().decode("utf-8", errors="ignore")
    else:
        raise RuntimeError("Use a PDF, Word (.docx) or text file.")
    if not text.strip():
        raise RuntimeError("No text found in that file. If it is a scan or a picture, paste the text instead.")
    return text.strip()


def get_key():
    return os.environ.get("GEMINI_API_KEY", "").strip() or read_text(KEY_FILE).strip()


def key_problem():
    key = get_key()
    if not key:
        return "No API key yet. Put your Gemini key in api_key.txt and try again."
    if re.search(r"\s", key):
        return "api_key.txt should contain only the key, on one line. Open it, delete everything, and paste just the key."
    return None


def ask_gemini(prompt):
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{MODEL}:generateContent"
    body = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": 0.3, "responseMimeType": "application/json"},
    }
    for attempt in range(3):
        try:
            reply = requests.post(url, headers={"x-goog-api-key": get_key()}, json=body, timeout=120)
        except requests.RequestException:
            raise RuntimeError("Could not reach Google. Check your internet connection and try again.")
        if reply.status_code not in (500, 503) or attempt == 2:
            break
        time.sleep(4)
    if reply.status_code in (500, 503):
        raise RuntimeError("Google's AI is busy right now. I tried 3 times. Wait a minute and click again.")
    if reply.status_code == 429:
        raise RuntimeError("The free limit was reached. Wait a minute and try again.")
    if reply.status_code == 403 or (reply.status_code == 400 and "API key" in reply.text):
        raise RuntimeError("Google did not accept the key. Check api_key.txt holds a working key.")
    if reply.status_code == 400:
        raise RuntimeError("Gemini could not handle this request. Try a shorter CV or job ad.")
    if reply.status_code == 404:
        raise RuntimeError("Google does not know this model name. Change MODEL at the top of main.py.")
    if reply.status_code != 200:
        raise RuntimeError(f"Something went wrong (Gemini code {reply.status_code}). Try again.")
    try:
        return reply.json()["candidates"][0]["content"]["parts"][0]["text"]
    except (ValueError, KeyError, IndexError):
        raise RuntimeError("Gemini did not send an answer. It may have blocked this job ad. Try again or change the text.")


def parse_json(text):
    try:
        data = json.loads(text[text.find("{"):text.rfind("}") + 1])
    except ValueError:
        data = None
    if not isinstance(data, dict):
        raise RuntimeError("Gemini sent back something unexpected. Click Tailor my CV again.")
    return data


def clean(text):
    return re.sub(r"[^a-z0-9]", "", (text or "").lower())


def numbers_in(text):
    return {n.strip(".,") for n in re.findall(r"\d[\d,.%]*", text or "")}


def check_line(text, source, cv):
    text = (text or "").strip()
    if not text:
        return None
    flag = None
    parts = [clean(p) for p in (source or "").split("|||")]
    if not all(parts) or any(p not in clean(cv) for p in parts):
        flag = "the source line is not in your CV"
    else:
        extra = numbers_in(text) - numbers_in(source)
        if extra:
            flag = "number not in the CV line it is based on: " + ", ".join(sorted(extra))
    return {"text": text, "flag": flag}


def build_cv(data, cv):
    lines = []

    def add(item, bullet=False, heading=False):
        line = check_line(item.get("text"), item.get("source"), cv)
        if line:
            line["bullet"] = bullet
            line["heading"] = heading
            lines.append(line)

    def gap(title):
        lines.append({"text": title, "flag": None, "bullet": False, "heading": True, "title": True})

    add(data.get("name", {}), heading=True)
    if data.get("summary", {}).get("text"):
        gap("SUMMARY")
        add(data["summary"])
    if data.get("skills"):
        gap("SKILLS")
        for skill in data["skills"]:
            add(skill, bullet=True)
    if data.get("experience"):
        gap("EXPERIENCE")
        for job in data["experience"]:
            add(job.get("heading", {}), heading=True)
            for bullet in job.get("bullets", []):
                add(bullet, bullet=True)
    if data.get("education"):
        gap("EDUCATION")
        for item in data["education"]:
            add(item)
    return lines


def tailor(cv, job_ad):
    prompt = f"{RULES}\n\nCV:\n{cv}\n\nJOB AD:\n{job_ad}"
    data = parse_json(ask_gemini(prompt))
    letter = data.get("cover_letter", "")
    letter_extra = numbers_in(letter) - numbers_in(cv)
    return {
        "company": data.get("company", ""),
        "role": data.get("role", ""),
        "lines": build_cv(data, cv),
        "cover_letter": letter,
        "letter_flag": ("number not in your CV: " + ", ".join(sorted(letter_extra))) if letter_extra else None,
    }


@app.route("/")
def home():
    return PAGE


@app.route("/api/state")
def state():
    return jsonify({"cv": read_text(CV_FILE), "jobs": load_jobs(), "statuses": STATUSES, "has_key": bool(get_key())})


@app.route("/api/cv", methods=["POST"])
def save_cv():
    write_text(CV_FILE, request.json.get("cv", ""))
    return jsonify({"ok": True})


@app.route("/api/import", methods=["POST"])
def import_file():
    try:
        return jsonify({"text": read_upload(request.files["file"])})
    except Exception as error:
        return jsonify({"error": str(error)})


@app.route("/api/tailor", methods=["POST"])
def tailor_route():
    cv = request.json.get("cv", "").strip()
    job_ad = request.json.get("job_ad", "").strip()
    if not cv or not job_ad:
        return jsonify({"error": "Paste your CV and the job ad first."})
    if key_problem():
        return jsonify({"error": key_problem()})
    try:
        return jsonify(tailor(cv, job_ad))
    except Exception as error:
        return jsonify({"error": str(error)})


@app.route("/api/jobs", methods=["POST"])
def add_job():
    jobs = load_jobs()
    job = request.json
    jobs.append({
        "id": max([j["id"] for j in jobs], default=0) + 1,
        "company": job.get("company", ""),
        "role": job.get("role", ""),
        "link": job.get("link", ""),
        "status": job.get("status", "Saved"),
        "notes": "",
        "result": job.get("result"),
        "date": date.today().isoformat(),
    })
    save_jobs(jobs)
    return jsonify(jobs)


@app.route("/api/jobs/<int:job_id>", methods=["POST", "DELETE"])
def change_job(job_id):
    jobs = load_jobs()
    if request.method == "DELETE":
        jobs = [j for j in jobs if j["id"] != job_id]
    else:
        for job in jobs:
            if job["id"] == job_id:
                job.update({k: v for k, v in request.json.items() if k in ("status", "notes")})
    save_jobs(jobs)
    return jsonify(jobs)


PAGE = """<!doctype html>
<html><head><meta charset="utf-8"><title>CV Tailor</title>
<style>
*{box-sizing:border-box}
body{margin:0;background:#f6f5f1;color:#111;font:16px/1.5 -apple-system,"DM Sans",Arial,sans-serif}
.wrap{max-width:1100px;margin:0 auto;padding:28px 24px 60px}
h1{font-size:38px;margin:0 0 4px;letter-spacing:-.02em}
h1 span{background:#ffd60a;padding:0 10px}
h2{font-size:20px;margin:30px 0 10px}
.sub{color:#555;margin:0 0 20px}
.grid{display:grid;grid-template-columns:1fr 1fr;gap:18px}
label{font-weight:700;font-size:14px;display:block;margin-bottom:6px}
textarea,input,select{width:100%;font:inherit;padding:10px 12px;border:2px solid #111;border-radius:10px;background:#fff}
textarea{height:260px;resize:vertical}
button{font:inherit;font-weight:800;border:2px solid #111;border-radius:10px;padding:10px 18px;background:#fff;cursor:pointer}
button.main{background:#111;color:#ffd60a;font-size:18px;padding:12px 26px}
button.yellow{background:#ffd60a}
button:disabled{opacity:.5;cursor:wait}
.row{display:flex;gap:10px;align-items:center;margin-top:10px;flex-wrap:wrap}
.banner{background:#ffe3e3;border:2px solid #c00;border-radius:10px;padding:10px 14px;margin-bottom:16px;display:none}
.card{background:#fff;border:2px solid #111;border-radius:14px;padding:18px 20px;margin-top:16px}
#msg{margin-top:14px}
#msg .note{border-radius:10px;padding:10px 14px;display:inline-block;font-weight:600}
#msg .err{background:#ffe3e3;border:2px solid #c00}
#msg .wait{background:#fff6c9;border:2px solid #c99700}
@keyframes spin{to{transform:rotate(360deg)}}
@keyframes slide{0%{left:-40%}100%{left:100%}}
@keyframes shimmer{0%{background-position:200% 0}100%{background-position:-200% 0}}
.spin{display:inline-block;width:18px;height:18px;border:3px solid #111;border-top-color:transparent;border-radius:50%;animation:spin .8s linear infinite;vertical-align:-3px;margin-right:10px}
.bar{position:relative;height:6px;background:#eee;border-radius:3px;overflow:hidden;margin-top:10px;width:100%}
.bar i{position:absolute;top:0;height:6px;width:40%;background:#111;border-radius:3px;animation:slide 1.2s ease-in-out infinite}
.skel div{height:14px;border-radius:6px;margin:12px 0;background:linear-gradient(90deg,#eee 25%,#f8f8f8 50%,#eee 75%);background-size:200% 100%;animation:shimmer 1.4s linear infinite}
.tabs button{margin-right:8px}
.tabs button.on{background:#111;color:#ffd60a}
.line{padding:2px 8px;margin:2px 0;border-radius:6px}
.line.h{font-weight:800;margin-top:8px}
.line.t{font-weight:800;color:#555;margin-top:16px;letter-spacing:.08em;font-size:13px}
.line.b{padding-left:22px}
.line.b:before{content:"\\2022  "}
.line.bad{background:#ffe3e3;border-left:5px solid #c00}
.line small{display:block;color:#c00;font-size:13px}
.ok{background:#e4f8e4;border:2px solid #2a8a2a;border-radius:10px;padding:8px 12px;margin-bottom:10px}
.warn{background:#fff3c4;border:2px solid #c99700;border-radius:10px;padding:8px 12px;margin-bottom:10px}
#letter{white-space:pre-wrap}
table{width:100%;border-collapse:collapse;background:#fff;border:2px solid #111}
th,td{padding:8px 10px;border-bottom:1px solid #ddd;text-align:left;font-size:15px}
th{background:#111;color:#ffd60a}
td input,td select{padding:5px 8px;border-width:1px}
a{color:#111}
.open{cursor:pointer}
tr:hover td.open{background:#fff6c9}
.viewing{background:#ffd60a;border:2px solid #111;border-radius:10px;padding:8px 12px;margin-bottom:12px;display:flex;justify-content:space-between;align-items:center;gap:10px}
.x{border:none;background:none;font-size:20px;padding:0 6px}
</style></head><body><div class="wrap">
<h1><span>CV Tailor</span></h1>
<p class="sub">Paste your CV once. Paste a job ad. Get a CV and cover letter for that job, and track where you applied.</p>
<div class="banner" id="nokey">No API key yet. Put your Gemini key in a file called api_key.txt next to main.py, then click Tailor my CV.</div>
<div class="grid">
  <div><label>1. Your CV (plain text)</label><textarea id="cv" placeholder="Paste your CV here"></textarea>
  <div class="row"><button onclick="$('file').click()">Import CV (PDF, Word, text)</button><input type="file" id="file" accept=".pdf,.docx,.txt,.md" style="display:none" onchange="importCv(this)"><button onclick="saveCv()">Save my CV</button><span id="saved"></span></div></div>
  <div><label>2. The job ad</label><textarea id="ad" placeholder="Paste the job ad here"></textarea></div>
</div>
<div class="row"><button class="main" id="go" onclick="tailor()">Tailor my CV</button></div>
<div id="msg"></div>
<div id="skel" class="card skel" style="display:none"><div style="width:40%;height:20px"></div><div style="width:90%"></div><div style="width:80%"></div><div style="width:85%"></div><div style="width:30%;height:20px;margin-top:26px"></div><div style="width:88%"></div><div style="width:75%"></div><div style="width:92%"></div></div>

<div id="result" style="display:none" class="card">
  <div class="tabs row" style="margin-top:0"><button id="tabcv" class="on" onclick="tab('cv')">Tailored CV</button><button id="tabletter" onclick="tab('letter')">Cover letter</button><button id="tabad" onclick="tab('ad')">Job ad</button><button onclick="copyIt()">Copy</button></div>
  <div id="viewing"></div>
  <div id="check" style="margin-top:14px"></div>
  <div id="cvbox"></div>
  <div id="letterbox" style="display:none"><div id="letterflag"></div><div id="letter"></div></div>
  <div id="adbox" style="display:none;white-space:pre-wrap"></div>
  <div class="row" id="addrow" style="margin-top:18px"><input id="company" placeholder="Company" style="max-width:220px"><input id="role" placeholder="Role" style="max-width:260px"><input id="link" placeholder="Job link (optional)" style="max-width:300px"><button class="yellow" onclick="addJob()">Add to tracker</button></div>
</div>

<h2>Job tracker <small style="font-weight:400;font-size:14px;color:#555">click a job to open its tailored CV and cover letter</small></h2>
<table><thead><tr><th>Company</th><th>Role</th><th>Date</th><th>Status</th><th>Link</th><th>Notes</th><th></th></tr></thead><tbody id="jobs"></tbody></table>
</div>
<script>
let statuses=[],last=null,showing='cv',jobsList=[];
const $=id=>document.getElementById(id);
const esc=s=>String(s||'').replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
const OFFLINE='Could not reach the app. Check main.py is still running, then reload the page.';
async function api(url,method='GET',body){
  try{
    const r=await fetch(url,{method,headers:{'Content-Type':'application/json'},body:body?JSON.stringify(body):undefined});
    return await r.json();
  }catch(e){return {error:OFFLINE}}
}
function showError(text){$('msg').innerHTML='<div class="note err">'+esc(text)+'</div>'}
async function load(){
  const s=await api('/api/state');
  if(s.error){showError(s.error);return}
  statuses=s.statuses;$('cv').value=s.cv;
  if(!s.has_key)$('nokey').style.display='block';
  drawJobs(s.jobs);
}
async function importCv(input){
  if(!input.files.length)return;
  const form=new FormData();form.append('file',input.files[0]);
  let r;
  try{r=await (await fetch('/api/import',{method:'POST',body:form})).json()}catch(e){r={error:OFFLINE}}
  input.value='';
  if(r.error){$('saved').textContent=r.error;return}
  $('cv').value=r.text;await saveCv();
  $('saved').textContent='Imported and saved. Check the text looks right.';
}
async function saveCv(){
  const r=await api('/api/cv','POST',{cv:$('cv').value});
  if(r.error){showError(r.error);return}
  $('saved').textContent='Saved';setTimeout(()=>$('saved').textContent='',2000);
}
let waitTimer=null;
function waitText(sec){
  if(sec<2)return 'Saving your CV...';
  if(sec<5)return 'Sending your CV and the job ad to Gemini...';
  if(sec<25)return 'Gemini is writing your tailored CV and cover letter...';
  if(sec<50)return 'Still working. Gemini can be slow when it is busy...';
  return 'Taking longer than normal. It will stop by itself after 2 minutes if Google does not answer.';
}
function startWait(){
  const t0=Date.now();
  $('result').style.display='none';$('skel').style.display='block';
  const draw=()=>{const sec=Math.floor((Date.now()-t0)/1000);
    $('msg').innerHTML='<div class="note wait" style="display:block"><span class="spin"></span>'+waitText(sec)+' ('+sec+'s)<div class="bar"><i></i></div></div>'};
  draw();waitTimer=setInterval(draw,1000);
}
function stopWait(){clearInterval(waitTimer);$('skel').style.display='none';$('msg').innerHTML=''}
async function tailor(){
  $('go').disabled=true;startWait();
  await api('/api/cv','POST',{cv:$('cv').value});
  const r=await api('/api/tailor','POST',{cv:$('cv').value,job_ad:$('ad').value});
  $('go').disabled=false;stopWait();
  if(r.error){showError(r.error);return}
  $('nokey').style.display='none';last=r;last.job_ad=$('ad').value;showResult(false);
}
function showResult(saved){
  $('result').style.display='block';
  $('addrow').style.display=saved?'none':'flex';
  if(!saved)$('viewing').innerHTML='';
  const bad=last.lines.filter(l=>l.flag).length+(last.letter_flag?1:0);
  $('check').innerHTML=bad
    ?'<div class="warn"><b>'+bad+' thing(s) need checking.</b> Red lines point to something that is not in your real CV'+(last.letter_flag?', and the cover letter has one too':'')+'. Fix or delete them before you send.</div>'
    :'<div class="ok"><b>Every line points back to your real CV.</b></div>';
  $('cvbox').innerHTML=last.lines.map(l=>{
    const cls=(l.title?'t ':'')+(l.heading&&!l.title?'h ':'')+(l.bullet?'b ':'')+(l.flag?'bad':'');
    return '<div class="line '+cls+'">'+esc(l.text)+(l.flag?'<small>'+esc(l.flag)+'</small>':'')+'</div>';
  }).join('');
  $('letter').textContent=last.cover_letter;
  $('letterflag').innerHTML=last.letter_flag?'<div class="warn">'+esc(last.letter_flag)+'</div>':'';
  $('adbox').textContent=last.job_ad||'No job ad was saved for this one.';
  $('company').value=last.company;$('role').value=last.role;
  tab('cv');
}
function tab(name){
  showing=name;
  $('cvbox').style.display=name=='cv'?'block':'none';
  $('letterbox').style.display=name=='letter'?'block':'none';
  $('adbox').style.display=name=='ad'?'block':'none';
  $('tabcv').className=name=='cv'?'on':'';$('tabletter').className=name=='letter'?'on':'';$('tabad').className=name=='ad'?'on':'';
}
function copyIt(){
  const text=showing=='cv'?last.lines.map(l=>(l.bullet?'- ':'')+l.text).join('\\n'):showing=='ad'?(last.job_ad||''):last.cover_letter;
  navigator.clipboard.writeText(text);
}
async function addJob(){
  const jobs=await api('/api/jobs','POST',{company:$('company').value,role:$('role').value,link:$('link').value,status:'Saved',result:last});
  drawJobs(jobs);$('link').value='';
}
function openJob(id){
  const j=jobsList.find(x=>x.id==id);
  if(!j)return;
  if(!j.result){alert('No tailored CV was saved for this job.');return}
  last=j.result;showResult(true);
  $('viewing').innerHTML='<div class="viewing"><span><b>Saved for:</b> '+esc(j.company)+' - '+esc(j.role)+' ('+esc(j.date)+')</span><button onclick="closeJob()">Close</button></div>';
  $('result').scrollIntoView({behavior:'smooth'});
}
function closeJob(){$('result').style.display='none';$('viewing').innerHTML=''}
function drawJobs(jobs){
  if(jobs.error){showError(jobs.error);return}
  jobsList=jobs;
  $('jobs').innerHTML=jobs.map(j=>'<tr><td class="open" onclick="openJob('+j.id+')"><b>'+esc(j.company)+'</b></td><td class="open" onclick="openJob('+j.id+')">'+esc(j.role)+'</td><td class="open" onclick="openJob('+j.id+')">'+esc(j.date)+'</td><td><select onchange="update('+j.id+',{status:this.value})">'
    +statuses.map(s=>'<option'+(s==j.status?' selected':'')+'>'+s+'</option>').join('')+'</select></td><td>'
    +(j.link?'<a href="'+esc(j.link)+'" target="_blank">open</a>':'')+'</td><td><input value="'+esc(j.notes)+'" onchange="update('+j.id+',{notes:this.value})"></td><td><button class="x" onclick="del('+j.id+')">&times;</button></td></tr>').join('')
    ||'<tr><td colspan="7" style="color:#777">No jobs yet.</td></tr>';
}
async function update(id,change){const r=await api('/api/jobs/'+id,'POST',change);if(r.error)showError(r.error)}
async function del(id){drawJobs(await api('/api/jobs/'+id,'DELETE'))}
load();
</script></body></html>"""

if __name__ == "__main__":
    threading.Timer(1, lambda: webbrowser.open(f"http://127.0.0.1:{PORT}")).start()
    app.run(port=PORT)
