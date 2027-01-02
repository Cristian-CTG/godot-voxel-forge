#!/usr/bin/env python3
"""A page to move the points of a part by hand, and keep what was moved.

    python3 studio/edit.py                 # serves http://127.0.0.1:8765, until it is stopped
    python3 studio/edit.py --html edit.html  # writes the page too, to open it as a file while this runs

The page shows a part of soft.parts (torso, leg, lower), both halves; a point moved on one side moves on the other.
Saving writes soft/tweaks/PART.json: {"moves": {"waist:3": [x, y, z]}}, how far each point is from where the code puts it, in shares of the height.
soft.parts adds those moves at the last step of the part, so every piece that uses it has them. Delete the file to go back.
It listens only on this computer, and answers only to its own page: the page carries a key (kept in the folder of the moves, .edit-key),
so another page that is open in the browser cannot read or write through it."""
import argparse, hmac, json, math, os, pathlib, secrets, sys, time, urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from soft import parts
from soft.person import Person

PARTS = ("lower", "torso", "leg")


def key():
    """What the page has to show to be answered: made once, and read only by this user"""
    file = parts.tweaks("x").parent / ".edit-key"
    if not file.exists():
        file.parent.mkdir(parents=True, exist_ok=True); file.touch(mode=0o600); file.write_text(secrets.token_urlsafe(24))
    return file.read_text().strip()


def build(part, plain=False):
    """The part, with what was moved by hand or (plain) as the code has it"""
    if plain: parts.SKIP.add(part)
    try: return getattr(parts, part)(Person())
    finally: parts.SKIP.discard(part)


def data(part):
    if part not in PARTS: raise ValueError(f"there is no part {part}. There are: {', '.join(PARTS)}")
    T = Person().T; m, R = build(part); names = parts.keys(R)
    return {"part": part, "parts": PARTS, "tall": T, "v": [[round(x / T, 6) for x in p] for p in m.v], "f": [q for _, q in m.faces()],
            "rows": {k: r for k, r in R.items() if isinstance(r, list) and r and all(isinstance(i, int) for i in r)}, "names": {str(i): k for i, k in names.items()},
            "moved": len(json.loads(parts.tweaks(part).read_text()).get("moves", {})) if parts.tweaks(part).exists() else 0}


def save(body):
    """Keeps the points that were moved. Returns how many moves the part has now"""
    part = body.get("part")
    if part not in PARTS: raise ValueError(f"there is no part {part}")
    file = parts.tweaks(part); old = json.loads(file.read_text()) if file.exists() else {}; moves, notes = dict(old.get("moves", {})), list(old.get("notes", []))
    if body.get("clear"): moves = {}
    points = body.get("points") or {}
    if not isinstance(points, dict) or len(points) > 5000: raise ValueError("points is {number: [x, y, z]}")
    T = Person().T; m, R = build(part, plain=True); names = parts.keys(R)
    for i, p in points.items():
        i = int(i)
        if not (0 <= i < len(m.v)) or len(p) != 3 or not all(isinstance(x, (int, float)) and math.isfinite(x) and abs(x) < 3 for x in p): raise ValueError(f"point {i}: not three numbers of a body")
        d = [round(p[k] - m.v[i][k] / T, 5) for k in range(3)]; key = names.get(i, f"#{i}")
        if any(abs(x) > 2e-5 for x in d): moves[key] = d
        else: moves.pop(key, None)
    note = str(body.get("notes") or "").strip()[:2000]
    if note: notes.append({"when": time.strftime("%Y-%m-%d %H:%M"), "text": note})
    file.parent.mkdir(parents=True, exist_ok=True); file.write_text(json.dumps({"part": part, "saved": time.strftime("%Y-%m-%d %H:%M:%S"), "notes": notes, "moves": dict(sorted(moves.items()))}, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    return {"ok": True, "moves": len(moves), "file": str(file)}


def page(address, part="lower"): return PAGE.replace("__SERVER__", json.dumps(address)).replace("__KEY__", json.dumps(key())).replace("__DATA__", json.dumps(data(part)))


class Handler(BaseHTTPRequestHandler):
    def ours(s):
        """The name this server was asked by, and the page that asks: only this computer, and only its own page or a file"""
        port = s.server.server_address[1]; s.origin = s.headers.get("Origin")
        return s.headers.get("Host") in (f"127.0.0.1:{port}", f"localhost:{port}") and s.origin in (None, "null", f"http://127.0.0.1:{port}", f"http://localhost:{port}")

    def answer(s, code, body, kind="application/json", share=True):
        raw = body.encode("utf-8") if isinstance(body, str) else json.dumps(body).encode("utf-8")
        s.send_response(code); s.send_header("Content-Type", kind + "; charset=utf-8"); s.send_header("Content-Length", str(len(raw)))
        if share and getattr(s, "origin", None): s.send_header("Access-Control-Allow-Origin", s.origin); s.send_header("Vary", "Origin")      # the page opened as a file is another origin
        s.send_header("Cache-Control", "no-store"); s.end_headers(); s.wfile.write(raw)

    def known(s, shown):
        if not hmac.compare_digest(str(shown or ""), key()): raise PermissionError("this page does not have the key. Open the page again from this server, or write it again with --html")

    def do_GET(s):
        if not s.ours(): s.origin = None; return s.answer(403, {"ok": False, "error": "only this computer, and only the page of the editor"})
        url = urllib.parse.urlparse(s.path); ask = urllib.parse.parse_qs(url.query)
        try:
            if url.path == "/": s.answer(200, page(s.server.address), "text/html", share=False)      # it has the key: no other page may read it
            elif url.path == "/data": s.known(ask.get("key", [""])[0]); s.answer(200, data(ask.get("part", ["lower"])[0]))
            else: s.answer(404, {"ok": False, "error": "there is only /, /data and /save"})
        except PermissionError as e: s.answer(403, {"ok": False, "error": str(e)})
        except Exception as e: s.answer(400, {"ok": False, "error": str(e)})

    def do_POST(s):
        if not s.ours(): s.origin = None; return s.answer(403, {"ok": False, "error": "only this computer, and only the page of the editor"})
        try:
            size = int(s.headers.get("Content-Length") or 0)
            if s.path != "/save" or not 0 < size < 1_000_000: raise ValueError("only /save, with less than a megabyte")
            body = json.loads(s.rfile.read(size)); s.known(body.get("key") if isinstance(body, dict) else ""); s.answer(200, save(body))
        except PermissionError as e: s.answer(403, {"ok": False, "error": str(e)})
        except Exception as e: s.answer(400, {"ok": False, "error": str(e)})

    def log_message(s, *a): pass


def serve(port=8765):
    """The server, not yet running. Port 0: any free one"""
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler); server.address = f"http://127.0.0.1:{server.server_address[1]}"; return server


PAGE = r"""<!doctype html>
<html lang="es"><meta charset="utf-8"><title>Ajustar geometría</title>
<style>
html,body{margin:0;height:100%;background:#2b2d31;color:#e6e6e6;font:13px system-ui,sans-serif;overflow:hidden;user-select:none}
#side{position:absolute;left:0;top:0;bottom:0;width:256px;overflow:auto;padding:10px;box-sizing:border-box;background:#1f2023;border-right:1px solid #3a3c41}
canvas{position:absolute;left:256px;top:0;touch-action:none}
h3{margin:12px 0 5px;font-size:12px;color:#9aa0a8;text-transform:uppercase;letter-spacing:.04em}
button,select,textarea,input[type=file]{font:inherit;color:#e6e6e6;background:#33353a;border:1px solid #4a4d54;border-radius:5px;padding:4px 7px;margin:2px 2px 2px 0;cursor:pointer}
button:hover{background:#41444a} button.main{background:#c9742b;border-color:#c9742b;color:#fff;font-weight:600;width:100%;padding:7px}
textarea{width:100%;box-sizing:border-box;height:58px;cursor:text;user-select:text} #rows button{font-size:12px;padding:2px 6px}
#state{margin-top:6px;min-height:18px;color:#9fd18b} #state.bad{color:#f08a7a} small{color:#9aa0a8;line-height:1.45;display:block}
input[type=range]{width:100%} #out{display:none;height:120px;font:11px monospace}
</style>
<div id="side">
  <b>Ajustar geometría</b>
  <h3>Parte</h3><select id="part"></select> <span id="moved"></span>
  <h3>Vista</h3>
  <button data-v="0,5">Frente</button><button data-v="180,5">Detrás</button><button data-v="90,0">Perfil</button><button data-v="-90,0">Otro perfil</button><button data-v="35,12">3/4</button><button data-v="150,12">3/4 detrás</button><button data-v="0,89">Arriba</button><button data-v="0,-89">Abajo</button>
  <h3>Selección</h3>
  <div id="info">Nada seleccionado</div>
  <button id="wider">Ensanchar</button><button id="narrow">Estrechar</button><button id="none">Soltar</button><br>
  <button id="undo">Deshacer</button><button id="reset">Volver a como estaba</button>
  <h3>Filas (clic para seleccionar)</h3><div id="rows"></div>
  <h3>Imagen de referencia</h3>
  <input type="file" id="img" accept="image/*" style="width:100%;box-sizing:border-box">
  <small>Opacidad</small><input type="range" id="ia" min="0" max="100" value="50">
  <small>Tamaño</small><input type="range" id="is" min="20" max="400" value="100">
  <small>Mover: Alt + arrastrar</small>
  <h3>Guardar</h3>
  <textarea id="notes" placeholder="Nota opcional: qué cambiaste y por qué"></textarea>
  <button class="main" id="save">Guardar cambios</button>
  <button id="clear" style="width:100%">Quitar todos mis ajustes de esta parte</button>
  <div id="state"></div><textarea id="out" readonly></textarea>
  <h3>Cómo se usa</h3>
  <small>Arrastra un punto para moverlo en el plano de la vista; el otro lado se mueve igual.<br>Mayús + clic: añadir puntos. Mayús + arrastrar en vacío: recuadro.<br>Arrastrar en vacío: girar. Botón derecho: desplazar. Rueda: acercar.<br>Flechas: mover fino (Mayús: más). Ctrl+Z: deshacer.<br>Los puntos del centro no se salen del centro.</small>
</div>
<canvas id="c"></canvas>
<script>
const SERVER=__SERVER__, KEY=__KEY__; let D=__DATA__;
const NAMES={waist:"cintura",hip:"cadera",pelvis:"pelvis",edge:"borde de la cadera",groin:"corte ingle/glúteo",leg_top:"boca de la pierna",armpit:"axilas",shoulder:"hombros",neck:"base del cuello",throat:"cuello",under:"bajo el pecho",cap:"tapa del hombro",arm:"hueco del brazo",leg:"hueco de la pierna",middle:"entrepierna",top:"boca de la pierna",knee:"rodilla",calf:"pantorrilla",ankle:"tobillo",mid:"medio muslo",over:"sobre la rodilla",under_back:"bajo la corva",over_back:"sobre la corva",join:"unión",leg_knee:"rodilla",leg_calf:"pantorrilla",leg_ankle:"tobillo",leg_mid:"medio muslo",leg_over:"sobre la rodilla",leg_under:"bajo la rodilla",leg_over_back:"sobre la corva",leg_under_back:"bajo la corva",leg_join:"unión de la pierna"};
const $=id=>document.getElementById(id), cv=$("c"), g=cv.getContext("2d");
let V,L,sel=new Set(),undo=[],yaw=0,pitch=.09,zoom=1,panX=0,panY=0,W=0,H=0,dots=[],img=null,imgX=0,imgY=0,cz=0,span=1,used=[];
function load(d){D=d;V=d.v.map(p=>p.slice());L=d.v.map(p=>p.slice());sel.clear();undo=[];used=[...new Set(d.f.flat())];
  const z=used.map(i=>V[i][2]);cz=(Math.max(...z)+Math.min(...z))/2;span=Math.max(...z)-Math.min(...z);
  $("part").innerHTML=d.parts.map(p=>`<option ${p==d.part?"selected":""} value="${p}">${({lower:"tronco + piernas",torso:"tronco",leg:"pierna"})[p]||p}</option>`).join("");
  $("moved").textContent=d.moved?d.moved+" puntos ya ajustados":"";
  $("rows").innerHTML=Object.keys(d.rows).map(k=>`<button data-r="${k}">${NAMES[k]||k}</button>`).join("");draw()}
function size(){W=innerWidth-256;H=innerHeight;const r=devicePixelRatio||1;cv.width=W*r;cv.height=H*r;cv.style.width=W+"px";cv.style.height=H+"px";g.setTransform(r,0,0,r,0,0);draw()}
function cam(){return [Math.cos(yaw),Math.sin(yaw),Math.cos(pitch),Math.sin(pitch),zoom*H/(span*1.12)]}
function draw(){if(!V)return;const [ca,sa,cb,sb,S]=cam();g.fillStyle="#2b2d31";g.fillRect(0,0,W,H);
  if(img){const k=$("is").value/100*H/img.height;g.globalAlpha=$("ia").value/100;g.drawImage(img,W/2+imgX-img.width*k/2,H/2+imgY-img.height*k/2,img.width*k,img.height*k);g.globalAlpha=1}
  const pr=(p,s)=>{const x=p[0]*s,y=p[1],z=p[2]-cz,x1=x*ca-y*sa,y1=x*sa+y*ca,u=-y1*sb+z*cb;return [W/2+panX+x1*S,H/2+panY-u*S,y1*cb+z*sb,x1,u]};
  const P=[V.map(p=>pr(p,1)),V.map(p=>pr(p,-1))],seen=[new Set(),new Set()],F=[];
  for(const s of [0,1])for(const q of D.f){const o=s?q.slice().reverse():q,c=o.map(i=>[P[s][i][3],P[s][i][2],P[s][i][4]]),n=[0,0,0];
    for(let i=0;i<c.length;i++){const a=c[i],b=c[(i+1)%c.length];for(let k=0;k<3;k++)n[k]+=(a[(k+1)%3]-b[(k+1)%3])*(a[(k+2)%3]+b[(k+2)%3])}
    const l=Math.hypot(...n)||1,front=n[1]>0;if(front)o.forEach(i=>seen[s].add(i));
    F.push([c.reduce((t,p)=>t+p[1],0)/c.length,o.map(i=>P[s][i]),front,.3+.7*Math.max(0,(n[0]*.35+n[1]*.68+n[2]*.62)/l)])}
  F.sort((a,b)=>a[0]-b[0]);g.lineWidth=1.2;g.lineJoin="round";
  for(const [,pts,front,lit] of F){g.beginPath();pts.forEach((p,i)=>i?g.lineTo(p[0],p[1]):g.moveTo(p[0],p[1]));g.closePath();const v=Math.round(Math.min(1,lit)*205);
    g.fillStyle=front?`rgba(${v},${Math.round(v*1.03)},${Math.round(v*1.06)},${img?.55:1})`:`rgba(70,52,48,${img?.35:1})`;g.fill();g.strokeStyle="#12161c";g.stroke()}
  dots=[];for(const s of [0,1])for(const i of used){if(s&&Math.abs(V[i][0])<1e-7)continue;if(!seen[s].has(i))continue;const p=P[s][i];dots.push({i,s:s?-1:1,x:p[0],y:p[1],d:p[2]})}
  for(const o of dots){const on=sel.has(o.i),moved=L[o.i].some((x,k)=>Math.abs(x-V[o.i][k])>1e-7);g.beginPath();g.arc(o.x,o.y,on?5.5:3,0,7);g.fillStyle=on?"#ff9a2e":moved?"#6fd3ff":"#f4f4f4";g.fill();g.strokeStyle="#12161c";g.stroke()}
  if(box){g.strokeStyle="#ff9a2e";g.setLineDash([4,3]);g.strokeRect(box[0],box[1],box[2]-box[0],box[3]-box[1]);g.setLineDash([])}
  const a=[...sel];$("info").innerHTML=!a.length?"Nada seleccionado":a.length==1?`<b>${label(a[0])}</b><br>x ${(V[a[0]][0]*D.tall*100).toFixed(1)} · fondo ${(V[a[0]][1]*D.tall*100).toFixed(1)} · alto ${(V[a[0]][2]*D.tall*100).toFixed(1)} cm`:a.length+" puntos"}
function label(i){const k=D.names[i];if(!k)return "punto "+i;const [r,n]=k.split(":");return (NAMES[r]||r)+" · "+n}
function pick(x,y){let best=null;for(const o of dots){const d=Math.hypot(o.x-x,o.y-y);if(d<10&&(!best||d<best.r-2||Math.abs(d-best.r)<=2&&o.d>best.d))best={...o,r:d}}return best}
function keep(){undo.push(V.map(p=>p.slice()));if(undo.length>200)undo.shift()}
function shift(dx,dy,side){const [ca,sa,cb,sb,S]=cam(),a=dx/S,b=-dy/S,w=[a*ca-b*sa*sb,-a*sa-b*ca*sb,b*cb];
  for(const i of sel){const p=V[i];if(Math.abs(L[i][0])>1e-7)p[0]=Math.max(1e-4,p[0]+w[0]*side);p[1]+=w[1];p[2]+=w[2]}}
let drag=null,box=null;
cv.addEventListener("contextmenu",e=>e.preventDefault());
cv.addEventListener("pointerdown",e=>{try{cv.setPointerCapture(e.pointerId)}catch(_){}const x=e.offsetX,y=e.offsetY;
  if(e.altKey){drag={k:"img",x,y};return}
  if(e.button){drag={k:"pan",x,y};return}
  const h=pick(x,y);
  if(h){if(e.shiftKey){sel.has(h.i)?sel.delete(h.i):sel.add(h.i)}else if(!sel.has(h.i)){sel.clear();sel.add(h.i)}drag={k:"move",x,y,s:h.s,kept:false}}
  else if(e.shiftKey){drag={k:"box",x,y};box=[x,y,x,y]}else drag={k:"orbit",x,y,still:true};draw()});
cv.addEventListener("pointermove",e=>{if(!drag)return;const x=e.offsetX,y=e.offsetY,dx=x-drag.x,dy=y-drag.y;
  if(drag.k=="move"){if(!drag.kept&&Math.hypot(dx,dy)>1){keep();drag.kept=true}if(drag.kept){shift(dx,dy,drag.s);drag.x=x;drag.y=y}}
  else if(drag.k=="orbit"){if(Math.hypot(dx,dy)>2)drag.still=false;yaw+=dx*.01;pitch=Math.max(-1.55,Math.min(1.55,pitch+dy*.01));drag.x=x;drag.y=y}
  else if(drag.k=="pan"){panX+=dx;panY+=dy;drag.x=x;drag.y=y}else if(drag.k=="img"){imgX+=dx;imgY+=dy;drag.x=x;drag.y=y}
  else if(drag.k=="box"){box[2]=x;box[3]=y}draw()});
cv.addEventListener("pointerup",e=>{if(drag&&drag.k=="orbit"&&drag.still)sel.clear();
  if(drag&&drag.k=="box"){const [a,b,c,d]=[Math.min(box[0],box[2]),Math.min(box[1],box[3]),Math.max(box[0],box[2]),Math.max(box[1],box[3])];for(const o of dots)if(o.x>=a&&o.x<=c&&o.y>=b&&o.y<=d)sel.add(o.i);box=null}drag=null;draw()});
cv.addEventListener("wheel",e=>{e.preventDefault();zoom=Math.max(.4,Math.min(12,zoom*Math.exp(-e.deltaY*.0012)));draw()},{passive:false});
addEventListener("keydown",e=>{if(e.target.tagName=="TEXTAREA")return;
  if((e.ctrlKey||e.metaKey)&&e.key=="z"){back();e.preventDefault();return}
  const m={ArrowLeft:[-1,0],ArrowRight:[1,0],ArrowUp:[0,-1],ArrowDown:[0,1]}[e.key];
  if(m&&sel.size){keep();const k=(e.shiftKey?5:1)*.001*cam()[4];shift(m[0]*k,m[1]*k,1);draw();e.preventDefault()}});
function back(){if(undo.length){V=undo.pop();draw()}}
function scale(k){if(!sel.size)return;keep();const a=[...sel],c=[0,1].map(n=>a.reduce((t,i)=>t+V[i][n],0)/a.length);
  for(const i of a){if(Math.abs(L[i][0])>1e-7)V[i][0]=Math.max(1e-4,V[i][0]*k);V[i][1]=c[1]+(V[i][1]-c[1])*k}draw()}
$("wider").onclick=()=>scale(1.03);$("narrow").onclick=()=>scale(1/1.03);$("none").onclick=()=>{sel.clear();draw()};$("undo").onclick=back;
$("reset").onclick=()=>{keep();V=L.map(p=>p.slice());draw()};
document.querySelectorAll("[data-v]").forEach(b=>b.onclick=()=>{const [a,c]=b.dataset.v.split(",").map(Number);yaw=a*Math.PI/180;pitch=c*Math.PI/180;draw()});
$("rows").onclick=e=>{const r=e.target.dataset.r;if(!r)return;if(!e.shiftKey)sel.clear();D.rows[r].forEach(i=>sel.add(i));draw()};
$("img").onchange=e=>{const f=e.target.files[0];if(!f)return;const im=new Image();im.onload=()=>{img=im;draw()};im.src=URL.createObjectURL(f)};
$("ia").oninput=$("is").oninput=draw;
function say(t,bad){$("state").textContent=t;$("state").className=bad?"bad":""}
async function send(body){try{const r=await fetch(SERVER+"/save",{method:"POST",headers:{"Content-Type":"text/plain"},body:JSON.stringify(Object.assign({key:KEY},body))}),j=await r.json();if(!j.ok)throw Error(j.error);return j}
  catch(err){$("out").style.display="block";$("out").value=JSON.stringify(body);say("No pude guardar ("+err.message+"). Copia el texto de abajo y pégalo en el chat.",true);return null}}
$("save").onclick=async()=>{const points={};V.forEach((p,i)=>{if(L[i].some((x,k)=>Math.abs(x-p[k])>1e-7))points[i]=p});
  if(!Object.keys(points).length&&!$("notes").value.trim()){say("No has movido ningún punto.",true);return}
  const j=await send({part:D.part,notes:$("notes").value,points});if(j){L=V.map(p=>p.slice());undo=[];$("notes").value="";$("out").style.display="none";$("moved").textContent=j.moves+" puntos ya ajustados";say("Guardado: "+Object.keys(points).length+" puntos movidos ahora, "+j.moves+" en total. Avisa en el chat.");draw()}};
$("clear").onclick=async()=>{if(!confirm("¿Quitar todos los ajustes hechos a mano en esta parte?"))return;const j=await send({part:D.part,clear:true});if(j){say("Ajustes quitados.");fetchPart(D.part)}};
async function fetchPart(p){try{const r=await fetch(SERVER+"/data?part="+p+"&key="+encodeURIComponent(KEY));load(await r.json())}catch(err){say("El servidor del editor no responde; trabajo con la copia de esta página.",true);load(D)}}
$("part").onchange=e=>fetchPart(e.target.value);addEventListener("resize",size);load(D);size();fetchPart(D.part);
</script></html>
"""


def main():
    a = argparse.ArgumentParser(description=__doc__.split("\n")[0]); a.add_argument("--port", type=int, default=8765); a.add_argument("--html", help="write the page here too"); a.add_argument("--part", default="lower", choices=PARTS)
    a = a.parse_args(); server = serve(a.port)
    if a.html: pathlib.Path(a.html).write_text(page(server.address, a.part), encoding="utf-8")
    print(f"edit: {server.address}, moves are kept in {parts.tweaks('PART')}", flush=True)
    try: server.serve_forever()
    except KeyboardInterrupt: pass


if __name__ == "__main__":
    main()
