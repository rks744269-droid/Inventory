let images={};
const loadImages=run(async()=>{images=await api('/api/images');});
async function shrink(file){
  const bmp=await createImageBitmap(file).catch(()=>{throw Error('That file is not a readable image')});
  const k=Math.min(1,320/Math.max(bmp.width,bmp.height)),c=document.createElement('canvas');
  c.width=Math.round(bmp.width*k)||1;c.height=Math.round(bmp.height*k)||1;
  const g=c.getContext('2d');g.fillStyle='#fff';g.fillRect(0,0,c.width,c.height);g.drawImage(bmp,0,0,c.width,c.height);
  return c.toDataURL('image/jpeg',.8);
}
$('imageForm').onsubmit=run(async()=>{
  await api(`/api/products/${v('imageProduct')}/image`,{data:await shrink($('imageFile').files[0])});
  $('imageFile').value='';await loadImages();toast('Photo saved');
});
addEventListener('hashchange',loadImages);
