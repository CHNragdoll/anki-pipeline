import type {Directive} from 'vue'

// Keep the shared highlight attached to its tab even when fonts or widths change.
const stop=new WeakMap<HTMLElement,()=>void>()
export const vNavLens:Directive<HTMLElement>={
 mounted(el){
  let frame=0
  function measure(){
   const tab=el.querySelector<HTMLElement>(':scope > :is(a.current,a.primary,button[aria-pressed=true])')
   el.classList.toggle('has-lens',!!tab)
   if(!tab)return
   el.style.setProperty('--tab-top',tab.offsetTop+'px')
   el.style.setProperty('--tab-height',tab.offsetHeight+'px')
   el.style.setProperty('--tab-left',tab.offsetLeft+'px')
   el.style.setProperty('--tab-width',tab.offsetWidth+'px')
  }
  function schedule(){
   cancelAnimationFrame(frame)
   frame=requestAnimationFrame(measure)
  }
  const resize=new ResizeObserver(schedule)
  resize.observe(el)
  el.querySelectorAll('a,button').forEach(a=>resize.observe(a))
  const mutation=new MutationObserver(schedule)
  mutation.observe(el,{attributes:true,subtree:true,attributeFilter:['aria-current','aria-pressed','class']})
  measure()
  stop.set(el,()=>{resize.disconnect();mutation.disconnect();cancelAnimationFrame(frame)})
 },
 beforeUnmount(el){stop.get(el)?.();stop.delete(el)}
}
