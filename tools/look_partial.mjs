// Contains short excerpts of HyperFrames 0.9.13 (Apache-2.0), changed in memory.
// `hyperframes render` that draws only the frames it is given, with everything else as in a whole render: the same page setup, the
// same capture route on the graphics card, the same workers, checks and encoder. For the pinned HyperFrames 0.9.13 only.
//   CLAUDE_EDIT_FRAMES=<file> node --import <this file> node_modules/hyperframes/bin/hyperframes.mjs render ...
// <file> may appear while the renderer is still starting. It holds {"frames": null} for the whole film, or {"frames": [..]} with
// sorted film frame numbers. The result then has only those frames (each unbroken stretch starts with a key frame) and the whole sound.
// Every change is made in memory, never in node_modules, and only when the files have the exact bytes they were written against.
// Anything out of the ordinary ends with an error and no picture; tools/look_partial.py then draws the whole short the ordinary way.
import fs from 'node:fs';
import path from 'node:path';
import * as modules from 'node:module';
import {createHash} from 'node:crypto';
import {pathToFileURL} from 'node:url';

const pins={
 'chunk-AB6DKVKC.js':'9615a92d1e9db5c8b7337f668c24b04eb2de36781cb41bf9215f57d37f6a2feb',
 'chunk-N43XGFAZ.js':'98d8d27280280db3927f729c2c03b7f47a530b6866d480db56002fcbf5778091',
};
const say=message=>console.error('[look_partial] '+message);

function replace(source,target,change){
 if(!source.includes(target)||source.indexOf(target)!==source.lastIndexOf(target))throw Error('changed renderer: '+target.slice(0,70));
 return source.replace(target,()=>change);
}

function engine(source){
 let out=source;
 // One worker's loop runs over places in the list; the picture asked for is the film frame at that place.
 out=replace(out,'      const time = i * captureOptions.fps.den / captureOptions.fps.num;\n      if (dbg && i < task.startFrame + dbgWin) {',
  '      const editAt = task.editFrames ? task.editFrames[i] : i;\n      const time = editAt * captureOptions.fps.den / captureOptions.fps.num;\n      if (dbg && i < task.startFrame + dbgWin) {');
 out=replace(out,'() => captureFrameToBufferPipelined(session, i - outputOffset, time)','() => captureFrameToBufferPipelined(session, editAt - outputOffset, time)');
 out=replace(out,'  for (let i = task.startFrame; i < task.endFrame; i += stride) {\n    if (signal?.aborted) throw new Error("Parallel worker cancelled");\n    const time =',
  '  if (task.editFrames) throw new Error("look_partial: not the usual capture route");\n  for (let i = task.startFrame; i < task.endFrame; i += stride) {\n    if (signal?.aborted) throw new Error("Parallel worker cancelled");\n    const time =');
 // The renderer checks a few of its own frames against slow screenshots. It must pick them among the frames that are drawn.
 out=replace(out,'async function captureDeVerificationFrames(session, page, logInitPhase) {','async function captureDeVerificationFrames(session, page, logInitPhase) {\n  const editPlan = await globalThis.__lookPartial();');
 out=replace(out,'      while (skip(idx) && guard++ < 6) idx =','      if (editPlan) {\n        idx = editPlan.near(idx, skip);\n        if (idx === null) continue;\n      }\n      while (skip(idx) && guard++ < 6) idx =');
 out=replace(out,'  if (gpuEncoder !== "vaapi") {\n    args.push("-pix_fmt", pixelFormat);\n  }\n  args.push("-avoid_negative_ts", "make_zero");\n  appendRenderProvenanceArgs(args, outputPath);\n  args.push("-y", outputPath);\n  return args;\n}\nasync function spawnStreamingEncoder(',
  '  if (gpuEncoder !== "vaapi") {\n    args.push("-pix_fmt", pixelFormat);\n  }\n  const editKeys = globalThis.__lookPartial.keys?.();\n  if (editKeys) {\n    if (codec !== "h264" || gpuEncoder || useGpu) throw new Error("look_partial: not the usual encoder");\n    args.push("-force_key_frames", editKeys);\n  }\n  args.push("-avoid_negative_ts", "make_zero");\n  appendRenderProvenanceArgs(args, outputPath);\n  args.push("-y", outputPath);\n  return args;\n}\nasync function spawnStreamingEncoder(');
 return out;
}

function stage(source){
 let out=source;
 out=replace(out,'async function runCaptureStreamingStage(input) {\n  const {\n    fileServer,\n    workDir,\n    framesDir,\n    videoOnlyPath,\n    job,\n    totalFrames,',
  'async function runCaptureStreamingStage(input) {\n  const editPlan = await globalThis.__lookPartial();\n  const totalFrames = editPlan ? editPlan.begin(input.totalFrames, input.streamingEncoderOptions) : input.totalFrames;\n  const {\n    fileServer,\n    workDir,\n    framesDir,\n    videoOnlyPath,\n    job,');
 out=replace(out,'      let parallelGuardRan = false;\n','      let parallelGuardRan = false;\n      if (editPlan && !deParallelStream) throw new Error("look_partial: not the usual capture route");\n');
 out=replace(out,'        let parallelDrainError = null;\n        const onFrameBuffer','        if (editPlan) for (const task of tasks) task.editFrames = editPlan.frames;\n        let parallelDrainError = null;\n        const onFrameBuffer');
 out=replace(out,'              buffer = await parallelGuard(workerSession, frameIndex, buffer);\n            }','              buffer = await parallelGuard(workerSession, editPlan ? editPlan.frames[frameIndex] : frameIndex, buffer);\n            } else if (editPlan) throw new Error("look_partial: not the usual capture route");');
 out=replace(out,'          if (stalled && abortSignal?.aborted !== true && writtenFrames > resumeFrom','          if (!editPlan && stalled && abortSignal?.aborted !== true && writtenFrames > resumeFrom');
 out=replace(out,'      const resume = { from: 0, written: 0 };\n      let resumes = 0;\n      for (; ; ) {\n        const videoInjector','      if (editPlan) throw new Error("look_partial: not the usual capture route");\n      const resume = { from: 0, written: 0 };\n      let resumes = 0;\n      for (; ; ) {\n        const videoInjector');
 for(const name of ['runCaptureStage','runCaptureSegmentedStage','runCaptureHdrStage'])out=replace(out,`async function ${name}(input) {`,`async function ${name}(input) {\n  if (await globalThis.__lookPartial()) throw new Error("look_partial: not the usual capture route");`);
 // The sound is made for the whole film, and is cut to its length, not to the length of the frames drawn. look_partial.py checks it.
 out=replace(out,'  const targetDurationSeconds = videoInfo.frameCount * videoInfo.fpsDen / videoInfo.fpsNum;','  const targetDurationSeconds = (globalThis.__lookPartial.film?.() ?? videoInfo.frameCount) * videoInfo.fpsDen / videoInfo.fpsNum;');
 out=replace(out,'        durationSeconds: job.duration,\n        fps: fpsToNumber(job.config.fps),\n        expectedFrames: captureTotalFrames,','        durationSeconds: globalThis.__lookPartial.count?.() ? globalThis.__lookPartial.count() / fpsToNumber(job.config.fps) : job.duration,\n        fps: fpsToNumber(job.config.fps),\n        expectedFrames: captureTotalFrames,');
 out=replace(out,'        expectedFrames: captureTotalFrames,','        expectedFrames: globalThis.__lookPartial.count?.() ?? captureTotalFrames,');
 return out;
}

export function qualified(root){
 root=fs.realpathSync.native(root);
 if(JSON.parse(fs.readFileSync(path.join(root,'package.json'),'utf8')).version!=='0.9.13')return null;
 const edit={'chunk-AB6DKVKC.js':engine,'chunk-N43XGFAZ.js':stage},changes=new Map();
 for(const [name,sha] of Object.entries(pins)){
  const file=path.join(root,'dist',name),bytes=fs.readFileSync(file);
  if(createHash('sha256').update(bytes).digest('hex')!==sha)return null;
  changes.set(pathToFileURL(file).href,edit[name](bytes.toString('utf8')));
 }
 return changes;
}

// The frames asked for, once the file is there. The process that asked is watched: nobody waits for an answer that cannot come.
export function planner(file,parent,wait=ms=>new Promise(r=>setTimeout(r,ms))){
 let plan,loading,begun=false;
 async function load(){
  while(!fs.existsSync(file)){try{if(parent)process.kill(parent,0)}catch{say('the process that started this is gone');process.exit(87)}await wait(40)}
  const {frames,keys=[]}=JSON.parse(fs.readFileSync(file,'utf8'));
  if(frames===null){say('drawing the whole film');return plan=null}
  if(!Array.isArray(frames)||!frames.length||frames.some((f,i)=>!Number.isInteger(f)||f<0||(i&&f<=frames[i-1])))throw Error('look_partial: a bad list of frames');
  if(!Array.isArray(keys)||keys.some(k=>!frames.includes(k)))throw Error('look_partial: a bad list of key frames');
  // A stretch to be joined starts with a key frame, also when the frame before it is drawn too.
  const starts=frames.flatMap((f,i)=>i&&f===frames[i-1]+1&&!keys.includes(f)?[]:[i]);
  return plan={frames,starts,
   near(at,skip){let best=null;for(const f of frames)if(!skip(f)&&(best===null||Math.abs(f-at)<Math.abs(best-at)))best=f;return best},
   // A second try would be the renderer's fallback to another capture route: not the picture the kept frames were drawn with.
   begin(film,options){if(begun||frames.at(-1)>=film||options.lockGopForChunkConcat)throw Error('look_partial: not the usual capture route');begun=film;say(`drawing ${frames.length} of ${film} frames`);return frames.length}};
 }
 const get=()=>loading??=load();
 get.keys=()=>begun?'expr:'+plan.starts.map(n=>`eq(n,${n})`).join('+'):null;
 get.count=()=>begun?plan.frames.length:null;
 get.film=()=>begun||null;
 return get;
}

function install(){
 if(process.argv[2]!=='render'||!process.env.CLAUDE_EDIT_FRAMES)return;
 const root=fs.realpathSync.native(path.resolve(path.dirname(process.argv[1]),'..')),  // Node loads by the real path, also through a linked node_modules
  changes=modules.registerHooks&&qualified(root);
 if(!changes){say('not the HyperFrames this was written against');process.exit(85)}
 globalThis.__lookPartial=planner(process.env.CLAUDE_EDIT_FRAMES,process.ppid);
 modules.registerHooks({load(url,context,next){return changes.has(url)?{format:'module',source:changes.get(url),shortCircuit:true}:next(url,context)}});
}
if(process.env.CLAUDE_EDIT_FRAMES&&process.argv[2]==='render')try{install()}catch(error){say(error.message);process.exit(85)}
