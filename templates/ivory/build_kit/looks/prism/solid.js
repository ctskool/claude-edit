// Small textured stage for folded packaging, paper, light sources and live displays.
// +x right, +y down, +z toward camera. Geometry is sampled at absolute time.
// Include the bottom of full-height shots, including the shadows below the horizon.
const rigW=1160,rigH=1920,eye=2120;
const radd=(a,b)=>[a[0]+b[0],a[1]+b[1],a[2]+b[2]];
const rsub=(a,b)=>[a[0]-b[0],a[1]-b[1],a[2]-b[2]];
const rscale=(a,s)=>[a[0]*s,a[1]*s,a[2]*s];
const rmix=(a,b,k)=>a.map((v,i)=>lerp(v,b[i],k));
function rot3(p,rx,ry,rz){
  const [x,y,z]=p,ax=rad(rx),ay=rad(ry),az=rad(rz);
  const y1=y*Math.cos(ax)-z*Math.sin(ax),z1=y*Math.sin(ax)+z*Math.cos(ax);
  const x2=x*Math.cos(ay)+z1*Math.sin(ay),z2=z1*Math.cos(ay)-x*Math.sin(ay);
  return [x2*Math.cos(az)-y1*Math.sin(az),x2*Math.sin(az)+y1*Math.cos(az),z2];
}
function rig(x=0,y=0,z=0,s=1,rx=0,ry=0,rz=0){
  return (u,v,w=0)=>radd([x,y,z],rscale(rot3([u,v,w],rx,ry,rz),s));
}
function plane3(w,h,fn){
  const corners=[fn(-w/2,-h/2),fn(w/2,-h/2),fn(-w/2,h/2),fn(w/2,h/2)];
  for(let i=0;i<4;i++){
    const p=corners[i];
    if(!p||!Number.isFinite(p[0]+p[1]+p[2]))
      throw Error('Invalid corner '+i+' of '+w+' × '+h+' surface. Return [x,y,z] from '+(fn.name||'the transform')+'.');
  }
  return corners;
}
function shift3(verts,pos){return verts.map(p=>radd(p,pos))}
function turn3(verts,origin,rx,ry,rz){return verts.map(p=>radd(origin,rot3(rsub(p,origin),rx,ry,rz)))}
function project3([x,y,z]){return [x*eye/(eye-z),y*eye/(eye-z)]}
// Dense colored geometry shares the same perspective and depth buffer as the
// screen textures. Build a triangle mesh from neighboring parametric samples.
// sample(u,v) returns [position3, display RGB between 0 and 1].
function surfaceMesh(cols,rows,sample){
  const flat=new Float32Array(48*cols*rows);
  const last=[];let k=0;
  function write(v){
    const [p,rgb]=v;
    flat.set([p[0],p[1],p[2],0,0,rgb[0],rgb[1],rgb[2]],k);
    k+=8;
  }
  for(let y=0;y<=rows;y++){
    let left,diag;
    for(let x=0;x<=cols;x++){
      const v=sample(x/cols,y/rows),up=last[x];
      if(x&&y){
        write(diag);write(up);write(left);
        write(up);write(v);write(left);
      }
      left=v;diag=up;last[x]=v;
    }
  }
  return [null,[],1,0,0,1,flat];
}
let studio3;
function makeStudio(W=rigW,H=rigH){
  const out=document.createElement('canvas');out.width=W;out.height=H;
  const gl=out.getContext('webgl2',{antialias:true,alpha:true,depth:true,premultipliedAlpha:true,preserveDrawingBuffer:true});
  if(!gl)return {fallback:true};
  const prog=gl.createProgram();
  function shader(kind,src){
    const sh=gl.createShader(kind);
    gl.shaderSource(sh,src);gl.compileShader(sh);
    if(!gl.getShaderParameter(sh,gl.COMPILE_STATUS))throw Error(gl.getShaderInfoLog(sh));
    gl.attachShader(prog,sh);
  }
  shader(gl.VERTEX_SHADER,'#version 300 es\n'+[
    'uniform vec3 viewport; in vec3 p; in vec2 uv; in vec3 color; out vec3 tint; out vec2 v;',
    'void main(){ tint=color;v=uv;gl_Position=vec4(p.x/'+(rigW/2)+'.,-p.y/'+(rigH/2)+'.,-p.z/1950.,1.-p.z/'+eye+'.); gl_Position.xy=gl_Position.xy*viewport.z+viewport.xy*gl_Position.w; }'
  ].join('\n'));
  shader(gl.FRAGMENT_SHADER,'#version 300 es\n'+[
    'precision highp float;in vec3 tint;in vec2 v;uniform sampler2D plate;uniform vec4 light;uniform vec3 gloss;out vec4 frag;',
    'void main(){',
    'if(light.z < -99.){frag=vec4(tint,1.);return;}',
    'vec4 a=texture(plate,v); if(a.a<0.012)discard;',
    'float u=dot(v,gloss.xy)+gloss.z-light.y;',
    'float broad=exp(-u*u*10.);float strip=exp(-u*u*135.);',
    'vec3 rgb=a.rgb*light.x+vec3(.95,.965,1.)*(broad*.168+strip*.08)*light.z;',
    'frag=vec4(rgb*a.a*light.w,a.a*light.w);}'
  ].join('\n'));
  gl.linkProgram(prog);
  if(!gl.getProgramParameter(prog,gl.LINK_STATUS))throw Error(gl.getProgramInfoLog(prog));
  gl.useProgram(prog);
  gl.bindBuffer(gl.ARRAY_BUFFER,gl.createBuffer());
  const data=new Float32Array(32);
  gl.bufferData(gl.ARRAY_BUFFER,data.byteLength,gl.DYNAMIC_DRAW);
  const origin=gl.getUniformLocation(prog,'viewport');
  const loc=gl.getUniformLocation(prog,'light'),g=gl.getUniformLocation(prog,'gloss');
  for(const [attr,n,offset] of [['p',3,0],['uv',2,12],['color',3,20]]){
    const slot=gl.getAttribLocation(prog,attr);gl.vertexAttribPointer(slot,n,gl.FLOAT,false,32,offset);gl.enableVertexAttribArray(slot);
  }
  gl.enable(gl.DEPTH_TEST);gl.depthFunc(gl.LEQUAL);
  gl.enable(gl.BLEND);gl.blendFunc(gl.ONE,gl.ONE_MINUS_SRC_ALPHA);
  gl.clearColor(0,0,0,0);gl.clearDepth(1);
  const texs=new Map(),last=new Map();
  return {gl,out,render(faces,dx=0,dy=0,ds=1,left=0,top=0){
    gl.viewport(-left,top+H-rigH,rigW,rigH);
    gl.uniform3f(origin,2*dx/rigW,-2*dy/rigH,ds);
    if(gl.isContextLost())throw Error('The textured stage lost its WebGL2 context');
    gl.clear(gl.COLOR_BUFFER_BIT|gl.DEPTH_BUFFER_BIT);
    let index=0;
    // Keep the sampler complete for standalone colored meshes.
    if(faces.length&&faces[0][6]&&!texs.has('blank')){
      const blank=gl.createTexture();
      gl.bindTexture(gl.TEXTURE_2D,blank);
      gl.texImage2D(gl.TEXTURE_2D,0,gl.RGBA,1,1,0,gl.RGBA,gl.UNSIGNED_BYTE,new Uint8Array(4));
      texs.set('blank',blank);
    }
    for(let f of faces){
      if(f[6] instanceof Float32Array){
        gl.bufferData(gl.ARRAY_BUFFER,f[6],gl.DYNAMIC_DRAW);
        gl.uniform4f(loc,1,0,-100,1);
        gl.drawArrays(gl.TRIANGLES,0,f[6].length/8);
        continue;
      }
      const [img,points,light=1,sweep=-2,spec=0,alpha=1]=f;
      if(alpha<.001)continue;
      if(!texs.has(index))texs.set(index,gl.createTexture());
      const slot=index++,tex=texs.get(slot);
      gl.bindTexture(gl.TEXTURE_2D,tex);
      if(last.get(slot)!==img){
        gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_WRAP_S,gl.CLAMP_TO_EDGE);
        gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_WRAP_T,gl.CLAMP_TO_EDGE);
        gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MIN_FILTER,gl.LINEAR_MIPMAP_LINEAR);
        gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MAG_FILTER,gl.LINEAR);
        gl.texImage2D(gl.TEXTURE_2D,0,gl.RGBA,gl.RGBA,gl.UNSIGNED_BYTE,img);
        gl.generateMipmap(gl.TEXTURE_2D);
        last.set(slot,lockedArt.has(img)?img:null);
      }
      for(let j=0;j<4;j++)data.set([...points[j],j%2,j>>1],j*8);
      gl.bufferSubData(gl.ARRAY_BUFFER,0,data);gl.uniform4f(loc,light,sweep,spec,alpha);
      if(f[7])gl.uniform3f(g,...f[7]);else gl.uniform3f(g,1,.26,0);
      gl.drawArrays(gl.TRIANGLE_STRIP,0,4);
    }
    return out;
  }};
}
// Offline headless builds without WebGL use a self-contained perspective tessellator.
function softQuad(img,points,brightness,sweep,spec,opacity,gloss=[1,.26,0]){
  const [p0,p1,p2,p3]=points;
  const step=10;
  const xy=(u,v)=>project3(rmix(rmix(p0,p1,u),rmix(p2,p3,u),v));
  let plate=img;
  if(spec>0||brightness!==1)plate=buffer(img.width,img.height,()=>{
    c.filter='brightness('+brightness+')';c.drawImage(img,0,0);c.filter='none';
    c.globalCompositeOperation='source-atop';
    if(spec>0)alpha(spec,()=>{
      const [u,v,offset]=gloss,dx=u/img.width,dy=v/img.height;
      const f=1/Math.max(.00000001,dx*dx+dy*dy);
      const left=(sweep-offset-.562)*f,right=(sweep-offset+.562)*f;
      const paint=fade(dx*left,dy*left,dx*right,dy*right,'#fff0','#ffffff14','#ffffff41','#ffffff14','#fff0');
      box(0,0,img.width,img.height,0,paint);
    });
  },'soft-surface');
  alpha(opacity,()=>{
    for(let j=0;j<step;j++)for(let i=0;i<step;i++){
      const a=xy(i/step,j/step),b=xy((i+1)/step,j/step),d=xy(i/step,(j+1)/step);
      const w=img.width/step,h=img.height/step;
      state(()=>{c.transform((b[0]-a[0])/w,(b[1]-a[1])/w,(d[0]-a[0])/h,(d[1]-a[1])/h,a[0],a[1]);
        c.drawImage(plate,i*w,j*h,w,h,0,0,w+1,h+1)});
    }
  });
}
// Compute the footprint before rasterization. Keep the original projection,
// depth range, sample density and viewport, with only an integer translation.
// We can reuse a smaller depth buffer while a prop occupies part of the stage.
const closeStudios=new Map();
function localWindow(faces,dx,dy,ds){
  let l=rigW,r=0,t=rigH,b=0,full=false;
  function point(x,y,z){
    if(!Number.isFinite(x+y+z))throw Error('Invalid x, y or z in Prism geometry.');
    if(z>=eye-1){full=true;return}
    const a=ds*eye/(eye-z),X=rigW/2+dx+a*x,Y=rigH/2+dy+a*y;
    l=Math.min(l,X);r=Math.max(r,X);t=Math.min(t,Y);b=Math.max(b,Y);
  }
  for(const f of faces){
    const m=f[6];
    if(m instanceof Float32Array){
      for(let i=0;i<m.length;i+=8)point(m[i],m[i+1],m[i+2]);
    }else for(const v of f[1])point(v[0],v[1],v[2]);
  }
  if(full||!Number.isFinite(l+r+t+b))return null;
  if(l>rigW+2||t>rigH+2||r< -2||b< -2)return false;
  // Leave a transparent border for filters and align the sampling grid.
  const x0=Math.max(0,16*Math.floor((l-18)/16));
  const y0=Math.max(0,16*Math.floor((t-18)/16));
  const w=Math.min(rigW,r+18)-x0,h=Math.min(rigH,b+18)-y0;
  for(const [W,H] of [[192,192],[576,432],[896,704],[1160,1024]]){
    if(w>W||h>H)continue;
    if(!closeStudios.has(W))closeStudios.set(W,makeStudio(W,H));
    const target=closeStudios.get(W);
    if(target.fallback)return null;
    return [target,Math.min(x0,rigW-W),Math.min(y0,rigH-H)];
  }
  return null;
}
// Keep small props on local film. For a sheet crossing the whole stage,
// put its local camera inside the global target before rasterization. This
// preserves occlusion without clipping the sheet at a folder's viewport.
function solid(faces,x=540,y=960,s=1,stageSpace=false){
  if(!studio3)studio3=makeStudio();
  if(!studio3.fallback){
    const dx=stageSpace?x-540:0,dy=stageSpace?y-960:0,ds=stageSpace?s:1;
    const view=localWindow(faces,dx,dy,ds);
    if(view===false)return;
    const [target,left,top]=view||[studio3,0,0];
    const surface=target.render(faces,dx,dy,ds,left,top);
    if(stageSpace)c.drawImage(surface,540-rigW/2+left,960-rigH/2+top);
    else group(x,y,s,0,()=>c.drawImage(surface,left-rigW/2,top-rigH/2));
  }else group(x,y,s,0,()=>{
    const depth=q=>q[1].reduce((sum,p)=>sum+p[2],0);
    const projected=[];
    for(const f of faces){
      if(!(f[6] instanceof Float32Array)){projected.push(f);continue}
      const data=f[6];
      for(let i=0;i<data.length;i+=24){
        const pts=[0,8,16].map(j=>[data[i+j],data[i+j+1],data[i+j+2]]);
        const rgb=[5,6,7].map(j=>Math.round(255*sat((data[i+j]+data[i+j+8]+data[i+j+16])/3)));
        projected.push([null,pts,'rgb('+rgb.join(',')+')']);
      }
    }
    projected.sort((a,b)=>depth(a)/a[1].length-depth(b)/b[1].length);
    for(const [pic,pts,br=1,u=0,sp=0,op=1,,coat] of projected){
      if(pic)softQuad(pic,pts,br,u,sp,op,coat);
      else{
        c.beginPath();
        for(const p of pts)c.lineTo(...project3(p));
        c.closePath();paint(br,br,.85);
      }
    }
  });
}