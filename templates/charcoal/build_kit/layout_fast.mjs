// Local, single-command adapter for the pinned HyperFrames check CLI.
// Install all three in-memory changes together, or leave the CLI untouched.
// No files under node_modules, project sources or browser artifacts are edited.
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import * as modules from 'node:module';
import {createHash} from 'node:crypto';
import {execFileSync} from 'node:child_process';
import {fileURLToPath,pathToFileURL} from 'node:url';

const pins={
 'chunk-N2SXD5EG.js':'f523acc251a1c27907b0be28a69da14d69b8e6e44a0f35948ffd9d1bc4017348',
 'chunk-C5VZTKW2.js':'6950718197701b0fa0381526fadf99f60ecb565919cf3c70e9f99b54ff9af27c',
 'chunk-YMP5FTA3.js':'3d7682c41582f2bdeb3df5aebecc01fc30468880fa97e87325da9bd00cf77319',
 'chunk-AB6DKVKC.js':'9615a92d1e9db5c8b7337f668c24b04eb2de36781cb41bf9215f57d37f6a2feb',
 'chunk-BYWQQMTB.js':'768b95f7c466808a935533640467836fd100091aa3dd850c255049a6ac151e0c',
};
const python=fileURLToPath(new URL('./layout_color.py',import.meta.url));
const trace=message=>{if(process.env.CLAUDE_EDIT_LAYOUT_TRACE==='1')console.error('[layout] '+message)};

function local(file,root){
 if(/^data:image\/(?:png|webp);base64,/.test(file))return true;
 if(!path.isAbsolute(file))return false;
 const rel=path.relative(root,fs.realpathSync(file));
 return !path.isAbsolute(rel)&&rel!=='..'&&!rel.startsWith('..'+path.sep)&&fs.statSync(file).isFile();
}

export function colors(folder,sources){
 const map=new Map();
 try{
  const root=fs.realpathSync(folder);
  const files=[...new Set(sources)].filter(file=>{try{return local(file,root)}catch{return false}});
  if(!files.length||!process.env.CLAUDE_EDIT_LAYOUT_PYTHON)return map;
  const input=JSON.stringify(files);
  if(Buffer.byteLength(input)>128*1024*1024)return map;
  const tags=JSON.parse(execFileSync(process.env.CLAUDE_EDIT_LAYOUT_PYTHON,['-B',python],{
   input,encoding:'utf8',timeout:90000,windowsHide:true,maxBuffer:8*1024*1024,stdio:['pipe','pipe','pipe']
  }));
  if(!Array.isArray(tags)||tags.length!==files.length)return map;
  for(const [i,tag] of tags.entries()){
   if(tag===null||['colorSpace','colorPrimaries','colorTransfer'].every(k=>typeof tag?.[k]==='string')){
    map.set(files[i],tag);
   }
  }
  trace('color reads '+map.size+' of '+files.length+' unique files, '+sources.length+' references');
 }catch(error){trace('using standard media inspection: '+error.message.slice(0,180))}
 return map;
}

// The CLI has special handling for PNG cICP tags. When its regular media
// reader needs embedded bytes, give it a real temporary file, never a URL.
export async function embedded(src,extract){
 const match=/^data:image\/(png|webp);base64,([A-Za-z0-9+/=]+)$/.exec(src);
 if(!match)throw Error('unsupported embedded image');
 const dir=fs.mkdtempSync(path.join(os.tmpdir(),'layout-image-'));
 const file=path.join(dir,'image.'+match[1]);
 try{
  fs.writeFileSync(file,Buffer.from(match[2],'base64'),{flag:'wx'});
  return (await extract(file)).colorSpace;
 }finally{
  fs.rmSync(file,{force:true});
  fs.rmdirSync(dir);
 }
}

function replace(source,target,change){
 if(!source.includes(target)||source.indexOf(target)!==source.lastIndexOf(target))throw Error('changed check implementation');
 return source.replace(target,()=>change);
}

function bundle(source){
 // Reuse only the default compilation of this isolated copy. onRead,
 // entryFile and any other custom options always go through the original.
 const entry='function bundleToSingleHtml(projectDir, options) {';
 return replace(source,entry,`
const editBundles=new Map();
function bundleToSingleHtml(projectDir,options){
 if(options!==undefined)return editCompile(projectDir,options);
 if(!editBundles.has(projectDir))editBundles.set(projectDir,editCompile(projectDir));
 return editBundles.get(projectDir);
}
function editCompile(projectDir,options){`);
}

function media(source){
 const start='if (gradingKeepsSdr("auto", media)) return null;';
 const single='colorSpace: (await extractMetadata(mediaPath(src, project.dir))).colorSpace';
 const body=replace(source,start,start+`
  const fileOf = src => src.startsWith("data:") ? src : mediaPath(src,project.dir);
  const files = [...media.videos,...media.images].flatMap(({src})=>{
    // The CLI handles failures per reference. Keep one bad path isolated.
    try{return [fileOf(src)]}catch{return []}
  });
  const lookup = editColors(project.dir,files);
  async function readColor(src){
    const key=fileOf(src);
    if(lookup.has(key))return lookup.get(key);
    if(/^data:image\\/(png|webp);base64,/.test(src))return editEmbedded(src,extractMetadata);
    return (await extractMetadata(mediaPath(src,project.dir))).colorSpace;
  }`);
 return 'import {colors as editColors,embedded as editEmbedded} from '+JSON.stringify(import.meta.url)+';\n'
       +replace(body,single,'colorSpace: await readColor(src)');
}

function sampling(source){
 // HyperFrames already orders the work, retries failed helper samples on
 // the primary page and tracks the sample range for each helper. Offer one
 // additional driver to that scheduler and merge only its sampled events.
 const begin=source.indexOf('  const helperSession = samplingBrowserCount(options)');
 const end=source.indexOf('  try {\n    const launchSettleStart',begin);
 if(begin<0||end<begin)throw Error('no helper setup');
 let out=source.slice(0,begin)+`
  const numExtra = samplingBrowserCount(options)>1 ? 2 : 0;
  const sessions = Array.from({length:numExtra},()=>startHelperSession(html,server.url,options,deadline));
  const helperOpen = Promise.all(sessions.map(s=>s.opened.catch(()=>null))).then(xs=>xs.filter(Boolean));
  const helpers = helperOpen.then(xs=>xs.map(x=>x.driver));
`+source.slice(end);
 out=out.replaceAll('helperSession?.stop();','for(const session of sessions)session.stop();');
 out=replace(out,'[chromeBrowser, helperSession?.browser()]','[chromeBrowser,...sessions.map(s=>s.browser())]');
 return replace(out,'const merged = helper ? mergeHelperDrafts(sampleLog, helper.sampleLog) : drafts;',`
    const extra = (helper || []).flatMap(({sampleLog:log})=>log.drafts.slice(log.start,log.end));
    const merged = extra.length ? mergeHelperDrafts(sampleLog,{drafts:extra,start:0,end:extra.length}) : drafts;`);
}

export function qualified(root,extra){
 const changes=new Map();
 if(JSON.parse(fs.readFileSync(path.join(root,'package.json'),'utf8')).version!=='0.9.13')return null;
 const edit={'chunk-N2SXD5EG.js':bundle,'chunk-C5VZTKW2.js':media};
 if(extra)edit['chunk-YMP5FTA3.js']=sampling;
 for(const [name,sha] of Object.entries(pins)){
  const file=path.join(root,'dist',name);
  const bytes=fs.readFileSync(file);
  if(createHash('sha256').update(bytes).digest('hex')!==sha)return null;
  if(edit[name])changes.set(pathToFileURL(file).href,edit[name](bytes.toString('utf8')));
 }
 return changes;
}

function install(){
 if(!modules.registerHooks||process.argv[2]!=='check'||!process.env.CLAUDE_EDIT_LAYOUT_PYTHON)return;
 const root=fileURLToPath(new URL('../../../node_modules/hyperframes/',import.meta.url));
 if(path.resolve(process.argv[1])!==path.join(root,'bin','hyperframes.mjs'))return;
 const extra=os.availableParallelism()>=8&&Math.min(os.freemem(),process.availableMemory?.()??0)>=8*1024**3;
 const changes=qualified(root,extra);
 if(!changes){trace('unqualified package, using ordinary CLI');return}
 modules.registerHooks({load(url,context,next){
  if(!changes.has(url))return next(url,context);
  return {format:'module',source:changes.get(url),shortCircuit:true};
 }});
 trace('pinned checker, up to '+(extra?3:2)+' browser workers');
}
try{install()}catch(error){trace('ordinary CLI: '+error.message)}
