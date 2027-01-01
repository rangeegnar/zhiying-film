import {createRequire} from 'node:module'
import {isAbsolute,join} from 'node:path'

// Only local draft validation can throw this, before the worker is started.
export class DraftPreflightError extends Error {}

// Only the pinned composer supplies the converter. Never resolve a package in
// a project or load any authored markup. The worker still validates the result.
const require=createRequire(import.meta.url)
function geometry(value,field){
  if(typeof value!=='string'||value.length>4096)
    throw new DraftPreflightError(field+' 需要 4096 字符内的 SVG 路径，可用 symbols 复用图形')
  if(!/^\s*M[MLCZlczHhVvQqAa0-9,\s.+-]+$/.test(value)||/[a-zA-Z,]\s*,|,\s*(?:[a-zA-Z]|$)/.test(value))
    throw new DraftPreflightError(field+' 只接受路径数据，移笔须用大写 M，不含标签或样式')
  const number=/[+-]?(?:[0-9]*\.)?[0-9]+/g
  if(/[.+-]/.test(value.replace(number,''))||value.match(number)?.some(n=>Math.abs(Number(n))>8192))
    throw new DraftPreflightError(field+' 需要有效数字，坐标范围 ±8192')
  if(/^[MLCZ0-9,\s.+-]+$/.test(value))return value
  // Remotion coerces invalid arc flags to false. Reject instead of changing
  // which side of the arc the director selected.
  for(const [,params] of value.matchAll(/[Aa]([^a-zA-Z]*)/g)){
    const args=params.match(number)||[]
    if(args.some((v,i)=>(i%7===3||i%7===4)&&v!=='0'&&v!=='1'))
      throw new DraftPreflightError(field+' 的圆弧标志只能是 0 或 1')
  }
  // The native host splits the pinned installation from the writable studio.
  // In the sandbox the same dependency is mounted read-only under the engine.
  const root=process.env.FILM_NATIVE==='1'?process.env.FILM_MONTAGE:process.env.FILM_ENGINE_ROOT
  if(!root||!isAbsolute(root))throw Error(field+' 需要引擎路径转换器，请使用 M/L/C/Z')
  try{
    const {parsePath,reduceInstructions,serializeInstructions}=require(
      join(root,'remotion-composer/node_modules/@remotion/paths'))
    const parts=reduceInstructions(parsePath(value))
    // Avoid exponent notation for near-zero Bézier coordinates. Both the
    // animatic and its editable seed consume the same integer-pixel artwork.
    for(const part of parts)for(const [key,n] of Object.entries(part)){
      if(key==='type')continue
      if(!Number.isFinite(n)||Math.abs(n)>8192)throw Error()
      part[key]=Number(n.toFixed(5))
    }
    const path=serializeInstructions(parts)
    if(path.length<=4096&&/^[MLCZ0-9,\s.+-]+$/.test(path))return path
  }catch{}
  throw new DraftPreflightError(field+' 不能转换为 4096 字符内的绝对路径，请核对参数或使用 M/L/C/Z')
}

export function draftPaths(args){
  const out={...args}
  // Mirror the worker's cardinality limits before any path expansion.
  if(!Array.isArray(args.shots)||args.shots.length>64)throw Error('分镜上限 64')
  if(args.symbols&&typeof args.symbols==='object'&&!Array.isArray(args.symbols)){
    if(Object.keys(args.symbols).length>64)throw Error('共享图形上限 64')
    out.symbols=Object.fromEntries(Object.entries(args.symbols).map(([k,v],i)=>[k,geometry(v,'symbols['+i+']')]))
  }
  out.shots=args.shots.map((shot,i)=>{
    // Figure-only shots intentionally omit layers. The worker resolves the
    // figure against this project's index, not a path supplied by the caller.
    if(shot&&Object.hasOwn(shot,'figure')&&!Object.hasOwn(shot,'layers'))return shot
    if(!Array.isArray(shot?.layers)||shot.layers.length>32)
      throw new DraftPreflightError(`shots[${i}] 图层上限 32，仅论文图可省略图层`)
    return {...shot,layers:shot.layers.map((layer,j)=>
      Object.hasOwn(layer,'path')?{...layer,path:geometry(layer.path,`shots[${i}].layers[${j}].path`)}:layer)}
  })
  return out
}
