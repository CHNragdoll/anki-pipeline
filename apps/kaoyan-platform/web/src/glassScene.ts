// Draw the daylight layer and its refracted image on one surface. WebGL cannot
// read DOM pixels. Native backdrop filters handle content scrolling above this.
const fragment = `#version 300 es
precision highp float;
uniform vec2 size;
uniform float dpr;
uniform bool dark;
uniform vec4 nav;
uniform vec4 reader;
uniform vec2 lightPoint;
out vec4 color;

vec3 sky(vec2 p) {
  float u=p.x / size.x;
  float v=p.y;
  vec3 base=dark ? vec3(.067,.071,.082) : vec3(.961,.965,.976);
  vec3 blue=dark ? vec3(.075,.225,.36) : vec3(.55,.78,.98);
  vec3 rose=dark ? vec3(.265,.185,.285) : vec3(1.,.835,.745);
  vec3 mint=dark ? vec3(.06,.29,.31) : vec3(.53,.88,.87);
  float swell=72.+52.*sin(u*6.5-.84);
  vec3 tint=mix(blue,rose,smoothstep(.02,.56,u));
  tint=mix(tint,mint,smoothstep(.48,.99,u));
  float soft=smoothstep(-90.,36.,swell-v);
  float fold=smoothstep(-4.,3.,swell-v);
  float glow=exp(-abs(swell-v)*.085);
  vec3 air=mix(base,tint,.13+.55*soft+.23*fold);
  air+=vec3(.115)*glow;
  return mix(air,base,smoothstep(34.,size.y,v));
}

vec3 lens(vec2 p,vec4 rect,vec3 bg) {
  float r=rect.w*.5;
  vec2 q=p-rect.xy-rect.zw*.5;
  float span=max(0.,rect.z*.5-r);
  q.x-=clamp(q.x,-span,span);
  float depth=r-length(q);
  if(depth < 0. || r < 1.) return bg;
  vec2 n=q/max(length(q),.001);
  float curvature=1.-smoothstep(0.,r*.79,depth);
  // A rounded rim bends incident rays towards the interior. Opposed
  // highlights follow the same surface normal, not the axis of the bar.
  vec3 transmitted=sky(p-n*curvature*r*1.74);
  vec2 delta=lightPoint-p;
  float reach=exp(-length(delta)*.006);
  float light=dot(n,normalize(vec2(-.52,-1.)+reach*delta*.012));
  float shine=pow(abs(light),5.)*exp(-depth*.55);
  vec3 tint=dark ? vec3(.065,.09,.15) : vec3(1.);
  vec3 glass=mix(transmitted,tint,.38-.29*curvature);
  glass+=shine*(dark?.42:.68);
  glass+=reach*(.045+.24*curvature)*max(0.,light);
  glass-=.11*exp(-abs(depth-3.)*.6)*(1.-abs(light));
  return mix(bg,glass,smoothstep(0.,1.,depth));
}

void main() {
  vec2 p=vec2(gl_FragCoord.x/dpr,size.y-gl_FragCoord.y/dpr);
  color=vec4(lens(p,reader,lens(p,nav,sky(p))),1.);
}`

function createRenderer(canvas:HTMLCanvasElement){
 const gl=canvas.getContext('webgl2',{alpha:false,antialias:false,depth:false,stencil:false})
 if(!gl)return
 const program=gl.createProgram()
 if(!program)return
 for(const [kind,source] of [
  [gl.VERTEX_SHADER,`#version 300 es
   void main(){
    vec2 vertex=vec2(gl_VertexID==1?3.:-1.,gl_VertexID==2?3.:-1.);
    gl_Position=vec4(vertex,0.,1.);
   }`],
  [gl.FRAGMENT_SHADER,fragment]
 ] as const){
  const shader=gl.createShader(kind)
  if(!shader)return
  gl.shaderSource(shader,source)
  gl.compileShader(shader)
  gl.attachShader(program,shader)
  gl.deleteShader(shader)
 }
 gl.linkProgram(program)
 if(!gl.getProgramParameter(program,gl.LINK_STATUS))return
 gl.useProgram(program)
 const uniform=(name:string)=>gl.getUniformLocation(program,name)
 const nav=uniform('nav'),reader=uniform('reader'),size=uniform('size'),scale=uniform('dpr'),dark=uniform('dark')
 const lightPoint=uniform('lightPoint')
 return (study:HTMLElement,lightX:number,lightY:number)=>{
  const area=canvas.getBoundingClientRect()
  const dpr=Math.min(window.devicePixelRatio,2,gl.getParameter(gl.MAX_VIEWPORT_DIMS)[0]/area.width)
  const w=Math.ceil(area.width*dpr),h=Math.ceil(area.height*dpr)
  if(canvas.width!==w)canvas.width=w
  if(canvas.height!==h)canvas.height=h
  gl.uniform2f(lightPoint,lightX-area.left,lightY-area.top)
  gl.viewport(0,0,canvas.width,canvas.height)
  gl.uniform2f(size,area.width,area.height)
  gl.uniform1f(scale,dpr)
  gl.uniform1i(dark,study.closest('.dark')?1:0)
  for(const [key,selector] of [[nav,'.bar'],[reader,'.bookbar']] as const){
   const rect=study.querySelector(selector)?.getBoundingClientRect()
   if(rect)gl.uniform4f(key,rect.left-area.left,rect.top-area.top,rect.width,rect.height)
   else gl.uniform4f(key,0,0,0,0)
  }
  gl.drawArrays(gl.TRIANGLES,0,3)
 }
}

export function installGlassScene(){
 const canvas=document.createElement('canvas')
 canvas.className='glass-daylight'
 canvas.setAttribute('aria-hidden','true')
 const reduced=matchMedia('(prefers-reduced-transparency: reduce)')
 const colors=matchMedia('(forced-colors: active)')
 let paint:ReturnType<typeof createRenderer>,tried=false,frame=0
 let current:HTMLElement|null=null
 const still=matchMedia('(prefers-reduced-motion: reduce)')
 let lightX=-2000,lightY=-2000
 document.addEventListener('pointermove',e=>{
  if(!canvas.isConnected||still.matches||e.pointerType!=='mouse')return
  if(e.clientY>260 && lightY>260)return
  lightX=e.clientX
  lightY=e.clientY
  queue()
 },{passive:true})
 const resize=new ResizeObserver(queue)
 const app=document.querySelector('.app')
 const route=new MutationObserver(queue)
 function queue(){
  if(!frame)frame=requestAnimationFrame(update)
 }
 function update(){
  frame=0
  const study=document.querySelector<HTMLElement>('.study')
  if(study!==current){
   route.disconnect()
   resize.disconnect()
   current=study
   if(study){
    route.observe(study,{childList:true,attributes:true,attributeFilter:['class']})
    resize.observe(study)
    const bar=study.querySelector('.bar')
    if(bar)resize.observe(bar)
   }
  }
  if(!study||document.documentElement.dataset.skin!=='glass'||reduced.matches||colors.matches){
   canvas.remove()
   return
  }
  if(!tried){tried=true;paint=createRenderer(canvas)}
  if(!paint)return
  if(canvas.parentNode!==study)study.append(canvas)
  paint(study,lightX,lightY)
 }
 canvas.addEventListener('webglcontextlost',e=>{e.preventDefault();paint=undefined;canvas.remove()})
 canvas.addEventListener('webglcontextrestored',()=>{tried=false;queue()})
 const changes=new MutationObserver(queue)
 changes.observe(document.documentElement,{attributes:true,attributeFilter:['data-skin']})
 if(app)changes.observe(app,{attributes:true,attributeFilter:['class'],childList:true})
 reduced.addEventListener('change',queue)
 colors.addEventListener('change',queue)
 window.addEventListener('resize',queue,{passive:true})
 queue()
}
