data => {
  const ins=H5P.instances[0], grid=ins.grid?.wordGrid, words=ins.vocabulary?.words;
  const canvas=ins.grid?.$drawingCanvas?.[0] || document.querySelector('#drawing-canvas');
  if(!grid || !words || !canvas) return {ok:false,reason:'Word grid unavailable'};
  const matrix=grid.map(row=>row.map(cell=>String(cell.letter || cell).toUpperCase()));
  const size=ins.elementSize || canvas.getBoundingClientRect().width/matrix[0].length;
  const directions=[[-1,-1],[-1,0],[-1,1],[0,-1],[0,1],[1,-1],[1,0],[1,1]];
  let found=0;
  for(const entry of words) {
    const word=String(entry.word || entry).replace(/\s/g,'').toUpperCase();
    let path=null;
    for(let y=0;y<matrix.length&&!path;y++) for(let x=0;x<matrix[y].length&&!path;x++) for(const [dy,dx] of directions) {
      if([...word].every((c,k)=>matrix[y+k*dy]?.[x+k*dx]===c)) {path=[x,y,x+(word.length-1)*dx,y+(word.length-1)*dy];break;}
    }
    if(!path) return {ok:false,reason:`Word not found: ${word}`};
    const rect=canvas.getBoundingClientRect();
    const event=(type,x,y)=>canvas.dispatchEvent(new MouseEvent(type,{bubbles:true,clientX:rect.left+(x+.5)*size,clientY:rect.top+(y+.5)*size,buttons:type==='mouseup'?0:1}));
    event('mousedown',path[0],path[1]);event('mousemove',path[2],path[3]);event('mouseup',path[2],path[3]);found++;
  }
  ins.$submitButton?.click?.();
  return {ok:true,found};
}
