"""Browser-only full-resolution viewing and comparison downloads."""
import base64
import json
import io
from PIL import Image, ImageOps

import streamlit as st

MAX_PER_ROW = 4


def image_viewer(items, height=460, filename='vto-comparison.png'):
    """Items contain (label, original image bytes). Up to four per row; images in a row share one height
    and titles are bottom-aligned so the images line up. height='content' sizes the frame to fit."""
    entries = []
    for label, data in items:
        with Image.open(io.BytesIO(data)) as image:
            mime = Image.MIME.get(image.format, 'image/png')
            width, image_height = ImageOps.exif_transpose(image).size
        entries.append({'label': label, 'aspect': width / image_height,
                        'src': f'data:{mime};base64,' + base64.b64encode(data).decode('ascii')})
    payload = json.dumps(entries).replace('<', '\\u003c')
    name = json.dumps(filename).replace('<', '\\u003c')
    max_image_height = height - 110 if isinstance(height, int) else 620
    st.iframe("""
<style>
body{margin:0;font-family:Inter,system-ui,sans-serif;background:#fff;color:#1f2430}
#viewer{box-sizing:border-box;padding:8px 12px 16px;background:#fff}
#viewer:fullscreen{overflow:auto}
.controls{display:flex;gap:8px;margin-bottom:8px}
button{cursor:pointer;padding:5px 10px;border:1px solid #c9ced8;border-radius:6px;background:#f6f7f9}
.row{display:grid;justify-content:center;column-gap:24px;row-gap:8px;margin-bottom:22px}
.title{align-self:end;font-weight:600;font-size:16px;line-height:1.3;text-align:center;overflow-wrap:anywhere}
.row img{display:block}
</style>
<div id="viewer">
<div class="controls">
<button id="full">Zoom / fullscreen</button>
<button id="save" hidden>Save comparison</button>
</div><div id="rows"></div></div>
<script>
const items=ITEMS, filename=FILENAME, MAX_H=MAX_HEIGHT, PER_ROW=PER_ROW_LIMIT, GAP=24;
// Balanced rows: 5 -> 3+2, 6 -> 3+3, 8 -> 4+4.
const perRow=Math.ceil(items.length/Math.ceil(items.length/PER_ROW));
const groups=[];for(let i=0;i<items.length;i+=perRow)groups.push(items.slice(i,i+perRow));
const rowsEl=document.getElementById('rows'), images=[], rowEls=[];
for(const group of groups){
 const row=document.createElement('div');row.className='row';
 const imgs=group.map(item=>{const img=document.createElement('img');img.src=item.src;img.alt=item.label;images.push(img);return img;});
 group.forEach(item=>{const t=document.createElement('div');t.className='title';t.textContent=item.label;row.append(t);});
 imgs.forEach(img=>row.append(img));
 rowsEl.append(row);rowEls.push({row,group,imgs});
}
function layout(){
 const full=!!document.fullscreenElement, avail=rowsEl.clientWidth;
 const maxH=full?(innerHeight-60)/groups.length-70:MAX_H;
 // Same image height in every row so all images are the same size.
 const h=Math.max(120,Math.min(maxH,...rowEls.map(({group})=>
  (avail-GAP*(group.length-1))/group.reduce((s,item)=>s+item.aspect,0))));
 for(const {row,group,imgs} of rowEls){
  const widths=group.map(item=>Math.floor(h*item.aspect));
  row.style.gridTemplateColumns=widths.map(w=>w+'px').join(' ');
  imgs.forEach((img,i)=>{img.style.width=widths[i]+'px';img.style.height=h+'px';});
 }
}
addEventListener('resize',layout);document.addEventListener('fullscreenchange',layout);layout();
document.getElementById('save').hidden=items.length<2;
document.getElementById('full').onclick=async()=>{
 try{if(document.fullscreenElement)await document.exitFullscreen();else await document.getElementById('viewer').requestFullscreen();}
 catch(e){alert('Use the browser fullscreen shortcut if fullscreen is unavailable.')}
};
function wrap(ctx,text,width){
 const lines=[];let line='';
 for(const ch of text){if(ctx.measureText(line+ch).width>width&&line){
  const cut=Math.max(line.lastIndexOf(' '),line.lastIndexOf('-'));
  if(cut>0){lines.push(line.slice(0,cut+1));line=line.slice(cut+1)+ch;}else{lines.push(line);line=ch;}
 }else line+=ch;}
 if(line)lines.push(line);return lines.map(l=>l.trim());
}
document.getElementById('save').onclick=async()=>{
 await Promise.all(images.map(img=>img.decode()));
 const h=1400,gap=40,pad=30,lineH=50,font='600 40px Inter,system-ui,sans-serif';
 const ctx0=document.createElement('canvas').getContext('2d');ctx0.font=font;
 const layoutRows=groups.map(group=>{
  const widths=group.map(item=>Math.round(h*item.aspect));
  const titles=group.map((item,i)=>wrap(ctx0,item.label,widths[i]));
  return {widths,titles,titleH:Math.max(...titles.map(t=>t.length))*lineH+30,
   width:widths.reduce((a,b)=>a+b,0)+gap*(group.length-1)};
 });
 const canvas=document.createElement('canvas');
 canvas.width=Math.max(...layoutRows.map(r=>r.width))+pad*2;
 canvas.height=layoutRows.reduce((s,r)=>s+r.titleH+h+pad,pad);
 const ctx=canvas.getContext('2d');ctx.fillStyle='#fff';ctx.fillRect(0,0,canvas.width,canvas.height);
 ctx.fillStyle='#1f2430';ctx.font=font;ctx.textAlign='center';
 let y=pad,index=0;
 for(const r of layoutRows){
  let x=(canvas.width-r.width)/2;
  r.widths.forEach((w,i)=>{
   const lines=r.titles[i];
   lines.forEach((line,j)=>ctx.fillText(line,x+w/2,y+r.titleH-20-(lines.length-1-j)*lineH));
   ctx.drawImage(images[index++],x,y+r.titleH,w,h);x+=w+gap;
  });
  y+=r.titleH+h+pad;
 }
 canvas.toBlob(blob=>{const url=URL.createObjectURL(blob),a=document.createElement('a');
 a.href=url;a.download=filename;a.click();setTimeout(()=>URL.revokeObjectURL(url),10000)},'image/png');
};
</script>
""".replace('FILENAME', name).replace('MAX_HEIGHT', str(max_image_height))
   .replace('PER_ROW_LIMIT', str(MAX_PER_ROW)).replace('ITEMS', payload), height=height)
