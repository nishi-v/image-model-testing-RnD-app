"""Browser-only full-resolution viewing and comparison downloads."""
import base64
import json
import io
from PIL import Image, ImageOps

import streamlit as st


def image_viewer(items, height=460, filename='vto-comparison.png'):
    """Items contain (label, original image bytes). Images share one height, titled above, as large as fits."""
    entries = []
    for label, data in items:
        with Image.open(io.BytesIO(data)) as image:
            mime = Image.MIME.get(image.format, 'image/png')
            width, image_height = ImageOps.exif_transpose(image).size
        entries.append({'label': label, 'aspect': width / image_height,
                        'src': f'data:{mime};base64,' + base64.b64encode(data).decode('ascii')})
    payload = json.dumps(entries).replace('<', '\\u003c')
    name = json.dumps(filename).replace('<', '\\u003c')
    st.iframe("""
<style>
body{margin:0;font-family:Inter,system-ui,sans-serif;background:#fff;color:#1f2430}
#viewer{height:100vh;box-sizing:border-box;padding:8px 12px;background:#fff;display:flex;flex-direction:column}
.controls{display:flex;gap:8px;margin-bottom:6px}
button{cursor:pointer;padding:5px 10px;border:1px solid #c9ced8;border-radius:6px;background:#f6f7f9}
#row{flex:1;display:flex;justify-content:center;align-items:flex-start;gap:24px;min-height:0}
.card{display:flex;flex-direction:column;align-items:center}
.title{font-weight:600;font-size:17px;text-align:center;margin:4px 0 10px;overflow-wrap:anywhere}
.card img{display:block}
</style>
<div id="viewer">
<div class="controls">
<button id="full">Zoom / fullscreen</button>
<button id="save" hidden>Save comparison</button>
</div><div id="row"></div></div>
<script>
const items=ITEMS, filename=FILENAME, GAP=24, TITLE=48;
const row=document.getElementById('row'), images=[];
for(const item of items){
 const card=document.createElement('div');card.className='card';
 const title=document.createElement('div');title.className='title';title.textContent=item.label;
 const img=document.createElement('img');img.src=item.src;img.alt=item.label;images.push(img);
 card.append(title,img);row.append(card);
}
// One shared image height: the largest that fits both the available width and height.
function layout(){
 const totalAspect=items.reduce((sum,item)=>sum+item.aspect,0);
 const byWidth=(row.clientWidth-GAP*(items.length-1))/totalAspect;
 const h=Math.max(80,Math.min(byWidth,row.clientHeight-TITLE));
 items.forEach((item,i)=>{const w=h*item.aspect;images[i].style.height=h+'px';images[i].style.width=w+'px';
  images[i].parentElement.style.width=w+'px';});
}
addEventListener('resize',layout);document.addEventListener('fullscreenchange',layout);layout();
document.getElementById('save').hidden=items.length<2;
document.getElementById('full').onclick=async()=>{
 try{if(document.fullscreenElement)await document.exitFullscreen();else await document.getElementById('viewer').requestFullscreen();}
 catch(e){alert('Use the browser fullscreen shortcut if fullscreen is unavailable.')}
};
document.getElementById('save').onclick=async()=>{
 await Promise.all(images.map(img=>img.decode()));
 const h=1600,gap=40,pad=30,titleH=110;
 const widths=items.map(item=>Math.round(h*item.aspect));
 const canvas=document.createElement('canvas');
 canvas.width=widths.reduce((a,b)=>a+b,0)+gap*(items.length-1)+pad*2;canvas.height=titleH+h+pad;
 const ctx=canvas.getContext('2d');ctx.fillStyle='#fff';ctx.fillRect(0,0,canvas.width,canvas.height);
 ctx.fillStyle='#1f2430';ctx.font='600 40px Inter,system-ui,sans-serif';ctx.textAlign='center';
 let x=pad;
 images.forEach((img,i)=>{
  ctx.fillText(items[i].label,x+widths[i]/2,titleH-35,widths[i]);
  ctx.drawImage(img,x,titleH,widths[i],h);x+=widths[i]+gap;
 });
 canvas.toBlob(blob=>{const url=URL.createObjectURL(blob),a=document.createElement('a');
 a.href=url;a.download=filename;a.click();setTimeout(()=>URL.revokeObjectURL(url),10000)},'image/png');
};
</script>
""".replace('ITEMS', payload).replace('FILENAME', name), height=height)
