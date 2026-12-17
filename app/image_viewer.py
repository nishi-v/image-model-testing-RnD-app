"""Browser-only full-resolution viewing and comparison downloads."""
import base64
import json
import io
from PIL import Image

import streamlit as st


def image_viewer(items, height=460, filename='vto-comparison.png'):
    """Items contain (label, original image bytes). Zoom/download never rerun Python."""
    entries = []
    for label, data in items:
        with Image.open(io.BytesIO(data)) as image:
            mime = Image.MIME.get(image.format, 'image/png')
        entries.append({'label': label, 'src': f'data:{mime};base64,' +
                        base64.b64encode(data).decode('ascii')})
    payload = json.dumps(entries).replace('<', '\\u003c')
    name = json.dumps(filename).replace('<', '\\u003c')
    st.iframe("""
<style>
body{margin:0;font:13px sans-serif;color:#eee;background:#151922}
#viewer{padding:8px;background:#151922}
#viewer:fullscreen{overflow:auto;box-sizing:border-box}
.controls{display:flex;gap:10px;align-items:center;flex-wrap:wrap;margin-bottom:8px}
button{cursor:pointer;padding:6px}
#grid{display:grid;gap:10px;grid-template-columns:repeat(auto-fit,minmax(170px,1fr))}
.frame{height:300px;overflow:hidden;position:relative;background:#222936}
img{width:100%;height:100%;object-fit:contain;transform-origin:center}
.caption{font-size:12px;padding:6px;overflow-wrap:anywhere}
#viewer:fullscreen .frame{height:calc(100vh - 120px)}
</style>
<div id="viewer">
<div class="controls">
<button id="full">Zoom / fullscreen</button>
<button id="save" hidden>Save comparison</button>
</div><div id="grid"></div></div>
<script>
const items=ITEMS, filename=FILENAME;
const grid=document.getElementById('grid'), images=[];
for(const item of items){
 const card=document.createElement('div'),frame=document.createElement('div');
 frame.className='frame';const img=document.createElement('img');
 img.src=item.src;img.alt=item.label;frame.append(img);images.push(img);
 const caption=document.createElement('div');caption.className='caption';caption.textContent=item.label;
 card.append(frame,caption);grid.append(card);
}
document.getElementById('save').hidden=items.length<2;
document.getElementById('full').onclick=async()=>{
 try{if(document.fullscreenElement)await document.exitFullscreen();else await document.getElementById('viewer').requestFullscreen();}
 catch(e){alert('Use the browser fullscreen shortcut if fullscreen is unavailable.')}
};
document.getElementById('save').onclick=async()=>{
 await Promise.all(images.map(img=>img.decode()));
 const cols=Math.min(4,images.length),rows=Math.ceil(images.length/cols),w=800,h=800,labelH=90;
 const canvas=document.createElement('canvas');canvas.width=cols*w;canvas.height=rows*(h+labelH);
 const ctx=canvas.getContext('2d');ctx.fillStyle='#222936';ctx.fillRect(0,0,canvas.width,canvas.height);
 images.forEach((img,i)=>{
 const ox=i%cols*w,oy=Math.floor(i/cols)*(h+labelH);
 const scale=Math.min(w/img.naturalWidth,h/img.naturalHeight);
 const dw=img.naturalWidth*scale,dh=img.naturalHeight*scale;
 ctx.drawImage(img,ox+(w-dw)/2,oy+(h-dh)/2,dw,dh);
 ctx.fillStyle='#eee';ctx.font='16px sans-serif';
 const label=items[i].label;
 for(let line=0;line<3;line++)ctx.fillText(label.slice(line*75,(line+1)*75),ox+10,oy+h+22+line*21,w-20);
 });
 canvas.toBlob(blob=>{const url=URL.createObjectURL(blob),a=document.createElement('a');
 a.href=url;a.download=filename;a.click();setTimeout(()=>URL.revokeObjectURL(url),10000)},'image/png');
};
</script>
""".replace('ITEMS', payload).replace('FILENAME', name), height=height)
