from pathlib import Path
from zipfile import ZipFile, BadZipFile
from getpass import getpass
from hashlib import sha256
import json, uvicorn, mysql.connector as sql
from fastapi import FastAPI, Request, HTTPException
from fastapi.responses import HTMLResponse

def find_v2():
    for root in [Path.home()/'Downloads', Path.home()/'Desktop']:
        for p in root.rglob('AmendReplay*'):
            try:
                if p.suffix.lower()=='.html' and p.stat().st_size==1300992:
                    b = p.read_bytes()
                elif p.suffix.lower()=='.zip' and p.stat().st_size==209930:
                    with ZipFile(p) as z:
                        b = z.read('AmendReplay-Live-v2.html')
                else:
                    continue
                if sha256(b).hexdigest() == 'a5bad6b071d19507013778b7bb1ba1b5255dce4e9351ef0f90715d93f366c2bd':
                    return b.decode()
            except (OSError, KeyError, BadZipFile):
                pass
    raise SystemExit('Original V2 not found in Downloads or Desktop')

bundled = Path(__file__).with_name('AmendReplay-Live-v2.html')
if bundled.is_file():
    raw = bundled.read_bytes()
    if sha256(raw).hexdigest() != 'ed8298492c24b9aba0a92bde93ee3b35458f0b1f0c823d0975126f6d2dfb37e7':
        raise SystemExit('Bundled live HTML integrity mismatch')
    page = raw.decode('utf-8')
else:
    page = find_v2().replace("ruk|ruko|roko|stop|", "ruk|ruko|roko|rok (?:lo|do|dena|dein|dijiye)|stop|", 1)
locales = json.loads(page.split('id="model-data">')[1].split('</script>')[0])['locales']

if not bundled.is_file():
    page = page.replace("connect-src 'none'", "connect-src 'self'")
    page = page.replace('The page does not store or send your message.', 'Save feedback writes to local MySQL.')

    page = page.replace('<p id="notice">', '''<div class="row" style="flex-wrap:wrap">
    <select id="meaning" aria-label="Actual intent">
    <option value="">Your label</option>
    <option>Change</option>
    <option>Withdraw</option>
    <option>Confirm</option>
    <option>Unsure</option>
    </select>
    <button class="outline" id="saveFB">Save feedback</button>
    <button class="outline" id="editFB">Edit correction</button>
    <button class="outline" id="verifyFB">Verify label</button>
    </div>
    <small role="status" id="msgFB"></small>
    <p id="notice">''')

    page = page.replace('function render(){', '''
    const choice=el("meaning"), button=el("saveFB");
    let revision=0;

    choice.onchange=()=>{
     revision++;
     write("msgFB","");
    };

    button.onclick=()=>sendFB("save");
    el("editFB").onclick=()=>sendFB("edit");
    el("verifyFB").onclick=()=>sendFB("verify");
    const sendFB=async(mode)=>{
     const id=revision, text=input.value.trim();

     if(!text || !choice.value)
     return write("msgFB","Enter a message and choose a label.");

     const body=JSON.stringify([
     lang.value,text,choice.value,
     el("after0").textContent,
     el("after1").textContent
     ]);

     if(button.disabled)return;
     if(mode==="verify" && choice.value==="Unsure")
     return write("msgFB","Choose a definite label first.");

     const action=mode==="edit"?
     "Edit correction and return a changed label to review":
     "Verify this label";

     if(mode!=="save" && !confirm(action+"? "+choice.value+" | "+lang.value+" | "+text))return;
     button.disabled=true;

     try {
       const r=await fetch("/feedback?mode="+mode,{
         method:"POST",
         headers:{"Content-Type":"application/json"},
         body
       });

       const result=await r.json();

       if(id===revision)
       write("msgFB",r.ok?result:"Could not save. Check terminal.");

     } catch {
       if(id===revision)
       write("msgFB","Check the local server.");
     }
     finally {button.disabled=false}
    };

    function render(){
     choice.value="";
     choice.onchange();
    ''')

password = getpass('MySQL password: ')

def query(stmt, args=()):
    with sql.connect(
        host='127.0.0.1',
        user='root',
        password=password,
        database='amendreplay_db',
        charset='utf8mb4'
    ) as db:
        with db.cursor() as cur:
            cur.execute(stmt,args)
            n=cur.rowcount
            db.commit()
            return n

query("""CREATE TABLE IF NOT EXISTS v2_feedback(
 locale VARCHAR(24),
 phrase VARCHAR(500),
 human_label VARCHAR(10),
 standard_label VARCHAR(10),
 candidate_label VARCHAR(10),
 verified BOOLEAN NOT NULL DEFAULT FALSE,
 created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
 PRIMARY KEY(locale,phrase)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin""")

app=FastAPI(openapi_url=None)

@app.get('/')
def home():
    return HTMLResponse(page)

@app.post('/feedback')
def save(req:Request, row:tuple[str,str,str,str,str]):

    if req.headers.get('origin')!='http://127.0.0.1:8010':
        raise HTTPException(403)

    loc,text,h,a,b=row
    labels=('Change','Withdraw','Confirm')

    if loc not in locales or not text.strip() or len(text)>500 or h not in labels+('Unsure',):
        raise HTTPException(400)

    if not {a,b} <= set(labels+('Review',)):
        raise HTTPException(400)

    mode=req.query_params.get("mode","save")
    key=(loc,text.strip(),h.lower())

    if mode=="edit":
        n=query("UPDATE v2_feedback SET human_label=%s, verified=0 WHERE locale=%s AND phrase=%s AND human_label<>%s",(h.lower(),*key))

        return "Edited. Pending review." if n else "Unchanged. Same label or no saved message."

    if mode=="verify":
        if h=="Unsure":
            raise HTTPException(400)

        n=query("UPDATE v2_feedback SET verified=1 WHERE locale=%s AND phrase=%s AND human_label=%s AND verified=0",key)

        return "Label verified." if n else "No matching pending label. Check the saved message."

    if mode!="save":
        raise HTTPException(400)

    try:
        query("""
        INSERT INTO v2_feedback
        (locale,phrase,human_label,standard_label,candidate_label)
        VALUES(%s,%s,%s,%s,%s)
        """,(loc,text.strip(),h.lower(),a.lower(),b.lower()))

    except sql.IntegrityError as e:
        if e.errno==1062:
            return 'Already saved. Use Edit correction to change the label.'
        raise

    return 'Saved for review'

uvicorn.run(app,host='127.0.0.1',port=8010,access_log=False)
