// Pinned HyperFrames dense layout seeks. Only the browser round trips are
// grouped. Every measurement runs in order, after its own exact seek barrier.
import {hf} from './hf.mjs';

const {seekCompositionTimeline,seekInPage,DENSE_GEOMETRY_SEEK_OPTIONS}=await hf('captureCompositionFrame');
const exact={...DENSE_GEOMETRY_SEEK_OPTIONS,exactTime:true};

// Ask the pinned implementation for the functions and arguments it sends to
// Chromium. Never guess the wait options or substitute a cheaper seek.
async function denseSteps(){
 const calls=[];
 const recorder={evaluate(fn,...args){calls.push({fn,args})}};
 try{await seekCompositionTimeline(recorder,0,exact)}catch{return null}
 const [seek,settle]=calls;
 if(calls.length!==2||typeof seekInPage!=='function'||seek.fn!==seekInPage
   ||seek.args[0]!==0||typeof settle.fn!=='function')return null;
 return {settle:settle.fn,args:[seek.args.slice(1),settle.args]};
}

async function inPage({seekInPage,settle,functions,sample},rows,options,[seekArgs,waitArgs]){
 const seek=async time=>{
  await seekInPage(time,...seekArgs);
  await settle(...waitArgs);
 };
 const read=(name,args)=>functions[name](args);
 const out=[];
 for(const row of rows)out.push(await sample(row,options,seek,read));
 return out;
}

export async function measureRows(page,rows,options,sample,functions){
 if(!rows.length)return [];
 const steps=process.env.CLAUDE_EDIT_BATCH_MEASURE==='0'?null:await denseSteps();
 if(!steps){
  const seek=time=>seekCompositionTimeline(page,time,exact);
  const read=(name,args)=>page.evaluate(functions[name],args);
  const out=[];
  for(const row of rows)out.push(await sample(row,options,seek,read));
  return out;
 }
 // Only functions bundled with the editor go into the expression. All
 // project data travels through Puppeteer's argument serialization.
 const code=Object.entries(functions).map(([name,fn])=>JSON.stringify(name)+':'+fn).join(',');
 const handle=await page.evaluateHandle(`({seekInPage:${seekInPage},settle:${steps.settle},sample:${sample},functions:{${code}}})`);
 const out=[];
 try{
  for(let i=0;i<rows.length;i+=24){
   const group=rows.slice(i,i+24);
   const measured=await page.evaluate(inPage,handle,group,options,steps.args);
   if(measured.length!==group.length)throw Error('Incomplete layout measurement');
   out.push(...measured);
  }
 }finally{
  await handle.dispose();
 }
 return out;
}
