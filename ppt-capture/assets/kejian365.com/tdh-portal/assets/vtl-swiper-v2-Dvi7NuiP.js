import{e8 as Mt,cx as Ft,b9 as Vt,cH as Ot,be as jt,bb as Ut,d as Ce,aO as L,aP as Oe,e9 as Xt,r as B,ea as Zt,c as b,b as Je,as as mt,aM as Wt,bg as m,aN as q,aT as x,b_ as xt,bY as Yt,bV as nt,eb as at,w as wt,v as Ct,bj as Kt,co as qt,bl as Jt,cF as Ht,ec as Gt,V as we,aQ as bt,ed as Qt,aS as en,cC as Ie,Y as lt,ee as ot,x as Ve,cw as tn,cD as De,I as ne,e as ce,f as s,t as Me,aA as nn,_ as yt,o as an,k as de,h as U,aw as Pe,dv as ln,j as on,l as Ye,W as rn,X as sn,ah as it,n as rt,K as un,L as dn}from"./index-B0jsQ-_Q.js";import{d as cn,a as fn}from"./drawBoard-Ly-zGrLB.js";import{p as vn,l as pn}from"./format-0WwdxklL.js";import{a as hn}from"./index-BaBdkyqX.js";import{c as gn}from"./computedUtils-CnAZ1oHO.js";import{c as mn}from"./Upload-C5pdfNQR.js";function xn(e){return Mt(Ft(e).toLowerCase())}var st=mn(function(e,a,n){return a=a.toLowerCase(),e+(n?xn(a):a)});const St=Ut("n-carousel-methods");function wn(e){jt(St,e)}function He(e="unknown",a="component"){const n=Vt(St);return n||Ot(e,`\`${a}\` must be placed inside \`n-carousel\`.`),n}const Cn=L("svg",{xmlns:"http://www.w3.org/2000/svg",viewBox:"0 0 16 16"},L("g",{fill:"none"},L("path",{d:"M10.26 3.2a.75.75 0 0 1 .04 1.06L6.773 8l3.527 3.74a.75.75 0 1 1-1.1 1.02l-4-4.25a.75.75 0 0 1 0-1.02l4-4.25a.75.75 0 0 1 1.06-.04z",fill:"currentColor"}))),bn=L("svg",{xmlns:"http://www.w3.org/2000/svg",viewBox:"0 0 16 16"},L("g",{fill:"none"},L("path",{d:"M5.74 3.2a.75.75 0 0 0-.04 1.06L9.227 8L5.7 11.74a.75.75 0 1 0 1.1 1.02l4-4.25a.75.75 0 0 0 0-1.02l-4-4.25a.75.75 0 0 0-1.06-.04z",fill:"currentColor"}))),yn=Ce({name:"CarouselArrow",setup(e){const{mergedClsPrefixRef:a}=Oe(e),{isVertical:n,isPrevDisabled:o,isNextDisabled:p,prev:y,next:z}=He();return{mergedClsPrefix:a,isVertical:n,isPrevDisabled:o,isNextDisabled:p,prev:y,next:z}},render(){const{mergedClsPrefix:e}=this;return L("div",{class:`${e}-carousel__arrow-group`},L("div",{class:[`${e}-carousel__arrow`,this.isPrevDisabled()&&`${e}-carousel__arrow--disabled`],role:"button",onClick:this.prev},Cn),L("div",{class:[`${e}-carousel__arrow`,this.isNextDisabled()&&`${e}-carousel__arrow--disabled`],role:"button",onClick:this.next},bn))}}),Sn={total:{type:Number,default:0},currentIndex:{type:Number,default:0},dotType:{type:String,default:"dot"},trigger:{type:String,default:"click"},keyboard:Boolean},kn=Ce({name:"CarouselDots",props:Sn,setup(e){const{mergedClsPrefixRef:a}=Oe(e),n=B([]),o=He();function p(c,w){switch(c.key){case"Enter":case" ":c.preventDefault(),o.to(w);return}e.keyboard&&P(c)}function y(c){e.trigger==="hover"&&o.to(c)}function z(c){e.trigger==="click"&&o.to(c)}function P(c){var w;if(c.shiftKey||c.altKey||c.ctrlKey||c.metaKey)return;const D=(w=document.activeElement)===null||w===void 0?void 0:w.nodeName.toLowerCase();if(D==="input"||D==="textarea")return;const{code:d}=c,W=d==="PageUp"||d==="ArrowUp",G=d==="PageDown"||d==="ArrowDown",T=d==="PageUp"||d==="ArrowRight",C=d==="PageDown"||d==="ArrowLeft",V=o.isVertical(),R=V?W:T,Y=V?G:C;!R&&!Y||(c.preventDefault(),R&&!o.isNextDisabled()?(o.next(),N(o.currentIndexRef.value)):Y&&!o.isPrevDisabled()&&(o.prev(),N(o.currentIndexRef.value)))}function N(c){var w;(w=n.value[c])===null||w===void 0||w.focus()}return Zt(()=>n.value.length=0),{mergedClsPrefix:a,dotEls:n,handleKeydown:p,handleMouseenter:y,handleClick:z}},render(){const{mergedClsPrefix:e,dotEls:a}=this;return L("div",{class:[`${e}-carousel__dots`,`${e}-carousel__dots--${this.dotType}`],role:"tablist"},Xt(this.total,n=>{const o=n===this.currentIndex;return L("div",{"aria-selected":o,ref:p=>a.push(p),role:"button",tabindex:"0",class:[`${e}-carousel__dot`,o&&`${e}-carousel__dot--active`],key:n,onClick:()=>{this.handleClick(n)},onMouseenter:()=>{this.handleMouseenter(n)},onKeydown:p=>{this.handleKeydown(p,n)}})}))}}),Fe="CarouselItem";function In(e){var a;return((a=e.type)===null||a===void 0?void 0:a.name)===Fe}const Dn=Ce({name:Fe,setup(e){const{mergedClsPrefixRef:a}=Oe(e),n=He(st(Fe),`n-${st(Fe)}`),o=B(),p=b(()=>{const{value:w}=o;return w?n.getSlideIndex(w):-1}),y=b(()=>n.isPrev(p.value)),z=b(()=>n.isNext(p.value)),P=b(()=>n.isActive(p.value)),N=b(()=>n.getSlideStyle(p.value));Je(()=>{n.addSlide(o.value)}),mt(()=>{n.removeSlide(o.value)});function c(w){const{value:D}=p;D!==void 0&&n?.onCarouselItemClick(D,w)}return{mergedClsPrefix:a,selfElRef:o,isPrev:y,isNext:z,isActive:P,index:p,style:N,handleClick:c}},render(){var e;const{$slots:a,mergedClsPrefix:n,isPrev:o,isNext:p,isActive:y,index:z,style:P}=this,N=[`${n}-carousel__slide`,{[`${n}-carousel__slide--current`]:y,[`${n}-carousel__slide--prev`]:o,[`${n}-carousel__slide--next`]:p}];return L("div",{ref:"selfElRef",class:N,role:"option",tabindex:"-1","data-index":z,"aria-hidden":!y,style:P,onClickCapture:this.handleClick},(e=a.default)===null||e===void 0?void 0:e.call(a,{isPrev:o,isNext:p,isActive:y,index:z}))}}),Pn=Wt("carousel",`
 position: relative;
 width: 100%;
 height: 100%;
 touch-action: pan-y;
 overflow: hidden;
`,[m("slides",`
 display: flex;
 width: 100%;
 height: 100%;
 transition-timing-function: var(--n-bezier);
 transition-property: transform;
 `,[m("slide",`
 flex-shrink: 0;
 position: relative;
 width: 100%;
 height: 100%;
 outline: none;
 overflow: hidden;
 `,[q("> img",`
 display: block;
 `)])]),m("dots",`
 position: absolute;
 display: flex;
 flex-wrap: nowrap;
 `,[x("dot",[m("dot",`
 height: var(--n-dot-size);
 width: var(--n-dot-size);
 background-color: var(--n-dot-color);
 border-radius: 50%;
 cursor: pointer;
 transition:
 box-shadow .3s var(--n-bezier),
 background-color .3s var(--n-bezier);
 outline: none;
 `,[q("&:focus",`
 background-color: var(--n-dot-color-focus);
 `),x("active",`
 background-color: var(--n-dot-color-active);
 `)])]),x("line",[m("dot",`
 border-radius: 9999px;
 width: var(--n-dot-line-width);
 height: 4px;
 background-color: var(--n-dot-color);
 cursor: pointer;
 transition:
 width .3s var(--n-bezier),
 box-shadow .3s var(--n-bezier),
 background-color .3s var(--n-bezier);
 outline: none;
 `,[q("&:focus",`
 background-color: var(--n-dot-color-focus);
 `),x("active",`
 width: var(--n-dot-line-width-active);
 background-color: var(--n-dot-color-active);
 `)])])]),m("arrow",`
 transition: background-color .3s var(--n-bezier);
 cursor: pointer;
 height: 28px;
 width: 28px;
 display: flex;
 align-items: center;
 justify-content: center;
 background-color: rgba(255, 255, 255, .2);
 color: var(--n-arrow-color);
 border-radius: 8px;
 user-select: none;
 -webkit-user-select: none;
 font-size: 18px;
 `,[q("svg",`
 height: 1em;
 width: 1em;
 `),q("&:hover",`
 background-color: rgba(255, 255, 255, .3);
 `)]),x("vertical",`
 touch-action: pan-x;
 `,[m("slides",`
 flex-direction: column;
 `),x("fade",[m("slide",`
 top: 50%;
 left: unset;
 transform: translateY(-50%);
 `)]),x("card",[m("slide",`
 top: 50%;
 left: unset;
 transform: translateY(-50%) translateZ(-400px);
 `,[x("current",`
 transform: translateY(-50%) translateZ(0);
 `),x("prev",`
 transform: translateY(-100%) translateZ(-200px);
 `),x("next",`
 transform: translateY(0%) translateZ(-200px);
 `)])])]),x("usercontrol",[m("slides",[q(">",[q("div",`
 position: absolute;
 top: 50%;
 left: 50%;
 width: 100%;
 height: 100%;
 transform: translate(-50%, -50%);
 `)])])]),x("left",[m("dots",`
 transform: translateY(-50%);
 top: 50%;
 left: 12px;
 flex-direction: column;
 `,[x("line",[m("dot",`
 width: 4px;
 height: var(--n-dot-line-width);
 margin: 4px 0;
 transition:
 height .3s var(--n-bezier),
 box-shadow .3s var(--n-bezier),
 background-color .3s var(--n-bezier);
 outline: none;
 `,[x("active",`
 height: var(--n-dot-line-width-active);
 `)])])]),m("dot",`
 margin: 4px 0;
 `)]),m("arrow-group",`
 position: absolute;
 display: flex;
 flex-wrap: nowrap;
 `),x("vertical",[m("arrow",`
 transform: rotate(90deg);
 `)]),x("show-arrow",[x("bottom",[m("dots",`
 transform: translateX(0);
 bottom: 18px;
 left: 18px;
 `)]),x("top",[m("dots",`
 transform: translateX(0);
 top: 18px;
 left: 18px;
 `)]),x("left",[m("dots",`
 transform: translateX(0);
 top: 18px;
 left: 18px;
 `)]),x("right",[m("dots",`
 transform: translateX(0);
 top: 18px;
 right: 18px;
 `)])]),x("left",[m("arrow-group",`
 bottom: 12px;
 left: 12px;
 flex-direction: column;
 `,[q("> *:first-child",`
 margin-bottom: 12px;
 `)])]),x("right",[m("dots",`
 transform: translateY(-50%);
 top: 50%;
 right: 12px;
 flex-direction: column;
 `,[x("line",[m("dot",`
 width: 4px;
 height: var(--n-dot-line-width);
 margin: 4px 0;
 transition:
 height .3s var(--n-bezier),
 box-shadow .3s var(--n-bezier),
 background-color .3s var(--n-bezier);
 outline: none;
 `,[x("active",`
 height: var(--n-dot-line-width-active);
 `)])])]),m("dot",`
 margin: 4px 0;
 `),m("arrow-group",`
 bottom: 12px;
 right: 12px;
 flex-direction: column;
 `,[q("> *:first-child",`
 margin-bottom: 12px;
 `)])]),x("top",[m("dots",`
 transform: translateX(-50%);
 top: 12px;
 left: 50%;
 `,[x("line",[m("dot",`
 margin: 0 4px;
 `)])]),m("dot",`
 margin: 0 4px;
 `),m("arrow-group",`
 top: 12px;
 right: 12px;
 `,[q("> *:first-child",`
 margin-right: 12px;
 `)])]),x("bottom",[m("dots",`
 transform: translateX(-50%);
 bottom: 12px;
 left: 50%;
 `,[x("line",[m("dot",`
 margin: 0 4px;
 `)])]),m("dot",`
 margin: 0 4px;
 `),m("arrow-group",`
 bottom: 12px;
 right: 12px;
 `,[q("> *:first-child",`
 margin-right: 12px;
 `)])]),x("fade",[m("slide",`
 position: absolute;
 opacity: 0;
 transition-property: opacity;
 pointer-events: none;
 `,[x("current",`
 opacity: 1;
 pointer-events: auto;
 `)])]),x("card",[m("slides",`
 perspective: 1000px;
 `),m("slide",`
 position: absolute;
 left: 50%;
 opacity: 0;
 transform: translateX(-50%) translateZ(-400px);
 transition-property: opacity, transform;
 `,[x("current",`
 opacity: 1;
 transform: translateX(-50%) translateZ(0);
 z-index: 1;
 `),x("prev",`
 opacity: 0.4;
 transform: translateX(-100%) translateZ(-200px);
 `),x("next",`
 opacity: 0.4;
 transform: translateX(0%) translateZ(-200px);
 `)])])]);function En(e){const{length:a}=e;return a>1&&(e.push(ut(e[0],0,"append")),e.unshift(ut(e[a-1],a-1,"prepend"))),e}function ut(e,a,n){return xt(e,{key:`carousel-item-duplicate-${a}-${n}`})}function dt(e,a,n){return a===1?0:n?e===0?a-3:e===a-1?0:e-1:e}function Ke(e,a){return a?e+1:e}function Nn(e,a,n){return e<0?null:e===0?n?a-1:null:e-1}function Ln(e,a,n){return e>a-1?null:e===a-1?n?0:null:e+1}function Bn(e,a){return a&&e>3?e-2:e}function ct(e){return window.TouchEvent&&e instanceof window.TouchEvent}function ft(e,a){let{offsetWidth:n,offsetHeight:o}=e;if(a){const p=getComputedStyle(e);n=n-Number.parseFloat(p.getPropertyValue("padding-left"))-Number.parseFloat(p.getPropertyValue("padding-right")),o=o-Number.parseFloat(p.getPropertyValue("padding-top"))-Number.parseFloat(p.getPropertyValue("padding-bottom"))}return{width:n,height:o}}function $e(e,a,n){return e<a?a:e>n?n:e}function Tn(e){if(e===void 0)return 0;if(typeof e=="number")return e;const a=/^((\d+)?\.?\d+?)(ms|s)?$/,n=e.match(a);if(n){const[,o,,p="ms"]=n;return Number(o)*(p==="ms"?1:1e3)}return 0}const An=["transitionDuration","transitionTimingFunction"],Rn=Object.assign(Object.assign({},bt.props),{defaultIndex:{type:Number,default:0},currentIndex:Number,showArrow:Boolean,dotType:{type:String,default:"dot"},dotPlacement:{type:String,default:"bottom"},slidesPerView:{type:[Number,String],default:1},spaceBetween:{type:Number,default:0},centeredSlides:Boolean,direction:{type:String,default:"horizontal"},autoplay:Boolean,interval:{type:Number,default:5e3},loop:{type:Boolean,default:!0},effect:{type:String,default:"slide"},showDots:{type:Boolean,default:!0},trigger:{type:String,default:"click"},transitionStyle:{type:Object,default:()=>({transitionDuration:"300ms"})},transitionProps:Object,draggable:Boolean,prevSlideStyle:[Object,String],nextSlideStyle:[Object,String],touchable:{type:Boolean,default:!0},mousewheel:Boolean,keyboard:Boolean,"onUpdate:currentIndex":Function,onUpdateCurrentIndex:Function});let qe=!1;const zn=Ce({name:"Carousel",props:Rn,setup(e){const{mergedClsPrefixRef:a,inlineThemeDisabled:n}=Oe(e),o=B(null),p=B(null),y=B([]),z={value:[]},P=b(()=>e.direction==="vertical"),N=b(()=>P.value?"height":"width"),c=b(()=>P.value?"bottom":"right"),w=b(()=>e.effect==="slide"),D=b(()=>e.loop&&e.slidesPerView===1&&w.value),d=b(()=>e.effect==="custom"),W=b(()=>!w.value||e.centeredSlides?1:e.slidesPerView),G=b(()=>d.value?1:e.slidesPerView),T=b(()=>W.value==="auto"||e.slidesPerView==="auto"&&e.centeredSlides),C=B({width:0,height:0}),V=B(0),R=b(()=>{const{value:t}=y;if(!t.length)return[];V.value;const{value:r}=T;if(r)return t.map(E=>ft(E));const{value:u}=G,{value:h}=C,{value:g}=N;let v=h[g];if(u!=="auto"){const{spaceBetween:E}=e,Z=v-(u-1)*E,_e=1/Math.max(1,u);v=Z*_e}const I=Object.assign(Object.assign({},h),{[g]:v});return t.map(()=>I)}),Y=b(()=>{const{value:t}=R;if(!t.length)return[];const{centeredSlides:r,spaceBetween:u}=e,{value:h}=N,{[h]:g}=C.value;let v=0;return t.map(({[h]:I})=>{let E=v;return r&&(E+=(I-g)/2),v+=I+u,E})}),fe=B(!1),le=b(()=>{const{transitionStyle:t}=e;return t?ot(t,An):{}}),J=b(()=>d.value?0:Tn(le.value.transitionDuration)),X=b(()=>{const{value:t}=y;if(!t.length)return[];const r=!(T.value||G.value===1),u=I=>{if(r){const{value:E}=N;return{[E]:`${R.value[I][E]}px`}}};if(d.value)return t.map((I,E)=>u(E));const{effect:h,spaceBetween:g}=e,{value:v}=c;return t.reduce((I,E,Z)=>{const _e=Object.assign(Object.assign({},u(Z)),{[`margin-${v}`]:`${g}px`});return I.push(_e),fe.value&&(h==="fade"||h==="card")&&Object.assign(_e,le.value),I},[])}),$=b(()=>{const{value:t}=W,{length:r}=y.value;if(t!=="auto")return Math.max(r-t,0)+1;{const{value:u}=R,{length:h}=u;if(!h)return r;const{value:g}=Y,{value:v}=N,I=C.value[v];let E=u[u.length-1][v],Z=h;for(;Z>1&&E<I;)Z--,E+=g[Z]-g[Z-1];return $e(Z+1,1,h)}}),oe=b(()=>Bn($.value,D.value)),Ge=Ke(e.defaultIndex,D.value),Ee=B(dt(Ge,$.value,D.value)),O=qt(Jt(e,"currentIndex"),Ee),j=b(()=>Ke(O.value,D.value));function ie(t){var r,u;t=$e(t,0,$.value-1);const h=dt(t,$.value,D.value),{value:g}=O;h!==O.value&&(Ee.value=h,(r=e["onUpdate:currentIndex"])===null||r===void 0||r.call(e,h,g),(u=e.onUpdateCurrentIndex)===null||u===void 0||u.call(e,h,g))}function ve(t=j.value){return Nn(t,$.value,e.loop)}function ye(t=j.value){return Ln(t,$.value,e.loop)}function Ne(t){const r=he(t);return r!==null&&ve()===r}function pe(t){const r=he(t);return r!==null&&ye()===r}function Le(t){return j.value===he(t)}function re(t){return O.value===t}function H(){return ve()===null}function Se(){return ye()===null}let F=0;function K(t){const r=$e(Ke(t,D.value),0,$.value);(t!==O.value||r!==j.value)&&ie(r)}function Q(){const t=ve();t!==null&&(F=-1,ie(t))}function se(){const t=ye();t!==null&&(F=1,ie(t))}let _=!1;function Be(){(!_||!D.value)&&Q()}function je(){(!_||!D.value)&&se()}let ee=0;const ke=B({});function l(t,r=0){ke.value=Object.assign({},le.value,{transform:P.value?`translateY(${-t}px)`:`translateX(${-t}px)`,transitionDuration:`${r}ms`})}function i(t=0){w.value?f(j.value,t):ee!==0&&(!_&&t>0&&(_=!0),l(ee=0,t))}function f(t,r){const u=k(t);u!==ee&&r>0&&(_=!0),ee=k(j.value),l(u,r)}function k(t){let r;return t>=$.value-1?r=S():r=Y.value[t]||0,r}function S(){if(W.value==="auto"){const{value:t}=N,{[t]:r}=C.value,{value:u}=Y,h=u[u.length-1];let g;if(h===void 0)g=r;else{const{value:v}=R;g=h+v[v.length-1][t]}return g-r}else{const{value:t}=Y;return t[$.value-1]||0}}const A={currentIndexRef:O,to:K,prev:Be,next:je,isVertical:()=>P.value,isHorizontal:()=>!P.value,isPrev:Ne,isNext:pe,isActive:Le,isPrevDisabled:H,isNextDisabled:Se,getSlideIndex:he,getSlideStyle:It,addSlide:ue,removeSlide:kt,onCarouselItemClick:Dt};wn(A);function ue(t){t&&y.value.push(t)}function kt(t){if(!t)return;const r=he(t);r!==-1&&y.value.splice(r,1)}function he(t){return typeof t=="number"?t:t?y.value.indexOf(t):-1}function It(t){const r=he(t);if(r!==-1){const u=[X.value[r]],h=A.isPrev(r),g=A.isNext(r);return h&&u.push(e.prevSlideStyle||""),g&&u.push(e.nextSlideStyle||""),Ve(u)}}let Ue=0,Xe=0,te=0,Ze=0,Te=!1,We=!1;function Dt(t,r){let u=!_&&!Te&&!We;e.effect==="card"&&u&&!Le(t)&&(K(t),u=!1),u||(r.preventDefault(),r.stopPropagation())}let Ae=null;function Re(){Ae&&(clearInterval(Ae),Ae=null)}function ge(){Re(),!e.autoplay||oe.value<2||(Ae=window.setInterval(se,e.interval))}function Qe(t){var r;if(qe||!(!((r=p.value)===null||r===void 0)&&r.contains(tn(t))))return;qe=!0,Te=!0,We=!1,Ze=Date.now(),Re(),t.type!=="touchstart"&&!t.target.isContentEditable&&t.preventDefault();const u=ct(t)?t.touches[0]:t;P.value?Xe=u.clientY:Ue=u.clientX,e.touchable&&(De("touchmove",document,ze),De("touchend",document,me),De("touchcancel",document,me)),e.draggable&&(De("mousemove",document,ze),De("mouseup",document,me))}function ze(t){const{value:r}=P,{value:u}=N,h=ct(t)?t.touches[0]:t,g=r?h.clientY-Xe:h.clientX-Ue,v=C.value[u];te=$e(g,-v,v),t.cancelable&&t.preventDefault(),w.value&&l(ee-te,0)}function me(){const{value:t}=j;let r=t;if(!_&&te!==0&&w.value){const u=ee-te,h=[...Y.value.slice(0,$.value-1),S()];let g=null;for(let v=0;v<h.length;v++){const I=Math.abs(h[v]-u);if(g!==null&&g<I)break;g=I,r=v}}if(r===t){const u=Date.now()-Ze,{value:h}=N,g=C.value[h];te>g/2||te/u>.4?Q():(te<-g/2||te/u<-.4)&&se()}r!==null&&r!==t?(We=!0,ie(r),lt(()=>{(!D.value||Ee.value!==O.value)&&i(J.value)})):i(J.value),et(),ge()}function et(){Te&&(qe=!1),Te=!1,Ue=0,Xe=0,te=0,Ze=0,Ie("touchmove",document,ze),Ie("touchend",document,me),Ie("touchcancel",document,me),Ie("mousemove",document,ze),Ie("mouseup",document,me)}function Pt(){if(w.value&&_){const{value:t}=j;f(t,0)}else ge();w.value&&(ke.value.transitionDuration="0ms"),_=!1}function Et(t){if(t.preventDefault(),_)return;let{deltaX:r,deltaY:u}=t;t.shiftKey&&!r&&(r=u);const h=-1,g=1,v=(r||u)>0?g:h;let I=0,E=0;P.value?E=v:I=v;const Z=10;(E*u>=Z||I*r>=Z)&&(v===g&&!Se()?se():v===h&&!H()&&Q())}function Nt(){C.value=ft(o.value,!0),ge()}function Lt(){T.value&&V.value++}function Bt(){e.autoplay&&Re()}function Tt(){e.autoplay&&ge()}Je(()=>{Ht(ge),requestAnimationFrame(()=>fe.value=!0)}),mt(()=>{et(),Re()}),Gt(()=>{const{value:t}=y,{value:r}=z,u=new Map,h=v=>u.has(v)?u.get(v):-1;let g=!1;for(let v=0;v<t.length;v++){const I=r.findIndex(E=>E.el===t[v]);I!==v&&(g=!0),u.set(t[v],I)}g&&t.sort((v,I)=>h(v)-h(I))}),we(j,(t,r)=>{if(t===r){F=0;return}if(ge(),w.value){if(D.value){const{value:u}=$;F===-1&&r===1&&t===u-2?t=0:F===1&&r===u-2&&t===1&&(t=u-1)}f(t,J.value)}else i();F=0},{immediate:!0}),we([D,W],()=>void lt(()=>{ie(j.value)})),we(Y,()=>{w.value&&i()},{deep:!0}),we(w,t=>{t?i():(_=!1,l(ee=0))});const At=b(()=>({onTouchstartPassive:e.touchable?Qe:void 0,onMousedown:e.draggable?Qe:void 0,onWheel:e.mousewheel?Et:void 0})),Rt=b(()=>Object.assign(Object.assign({},ot(A,["to","prev","next","isPrevDisabled","isNextDisabled"])),{total:oe.value,currentIndex:O.value})),zt=b(()=>({total:oe.value,currentIndex:O.value,to:A.to})),_t={getCurrentIndex:()=>O.value,to:K,prev:Q,next:se},$t=bt("Carousel","-carousel",Pn,Qt,e,a),tt=b(()=>{const{common:{cubicBezierEaseInOut:t},self:{dotSize:r,dotColor:u,dotColorActive:h,dotColorFocus:g,dotLineWidth:v,dotLineWidthActive:I,arrowColor:E}}=$t.value;return{"--n-bezier":t,"--n-dot-color":u,"--n-dot-color-focus":g,"--n-dot-color-active":h,"--n-dot-size":r,"--n-dot-line-width":v,"--n-dot-line-width-active":I,"--n-arrow-color":E}}),xe=n?en("carousel",void 0,tt,e):void 0;return Object.assign(Object.assign({mergedClsPrefix:a,selfElRef:o,slidesElRef:p,slideVNodes:z,duplicatedable:D,userWantsControl:d,autoSlideSize:T,realIndex:j,slideStyles:X,translateStyle:ke,slidesControlListeners:At,handleTransitionEnd:Pt,handleResize:Nt,handleSlideResize:Lt,handleMouseenter:Bt,handleMouseleave:Tt,isActive:re,arrowSlotProps:Rt,dotSlotProps:zt},_t),{cssVars:n?void 0:tt,themeClass:xe?.themeClass,onRender:xe?.onRender})},render(){var e;const{mergedClsPrefix:a,showArrow:n,userWantsControl:o,slideStyles:p,dotType:y,dotPlacement:z,slidesControlListeners:P,transitionProps:N={},arrowSlotProps:c,dotSlotProps:w,$slots:{default:D,dots:d,arrow:W}}=this,G=D&&Yt(D())||[];let T=_n(G);return T.length||(T=G.map(C=>L(Dn,null,{default:()=>xt(C)}))),this.duplicatedable&&(T=En(T)),this.slideVNodes.value=T,this.autoSlideSize&&(T=T.map(C=>L(nt,{onResize:this.handleSlideResize},{default:()=>C}))),(e=this.onRender)===null||e===void 0||e.call(this),L("div",Object.assign({ref:"selfElRef",class:[this.themeClass,`${a}-carousel`,this.direction==="vertical"&&`${a}-carousel--vertical`,this.showArrow&&`${a}-carousel--show-arrow`,`${a}-carousel--${z}`,`${a}-carousel--${this.direction}`,`${a}-carousel--${this.effect}`,o&&`${a}-carousel--usercontrol`],style:this.cssVars},P,{onMouseenter:this.handleMouseenter,onMouseleave:this.handleMouseleave}),L(nt,{onResize:this.handleResize},{default:()=>L("div",{ref:"slidesElRef",class:`${a}-carousel__slides`,role:"listbox",style:this.translateStyle,onTransitionend:this.handleTransitionEnd},o?T.map((C,V)=>L("div",{style:p[V],key:V},wt(L(Kt,Object.assign({},N),{default:()=>C}),[[Ct,this.isActive(V)]]))):T)}),this.showDots&&w.total>1&&at(d,w,()=>[L(kn,{key:y+z,total:w.total,currentIndex:w.currentIndex,dotType:y,trigger:this.trigger,keyboard:this.keyboard})]),n&&at(W,c,()=>[L(yn,null)]))}});function _n(e){return e.reduce((a,n)=>(In(n)&&a.push(n),a),[])}const vt={width:24,height:24,body:'<path fill="currentColor" d="m11.828 12l2.829 2.829l-1.414 1.414L9 12.001l4.243-4.243l1.414 1.414l-2.829 2.829Z"/>'},pt={width:24,height:24,body:'<path fill="currentColor" d="M12.172 12L9.343 9.173l1.415-1.414L15 12l-4.242 4.242l-1.415-1.414L12.172 12Z"/>'},ht=[["requestFullscreen","exitFullscreen","fullscreenElement","fullscreenEnabled","fullscreenchange","fullscreenerror"],["webkitRequestFullscreen","webkitExitFullscreen","webkitFullscreenElement","webkitFullscreenEnabled","webkitfullscreenchange","webkitfullscreenerror"],["webkitRequestFullScreen","webkitCancelFullScreen","webkitCurrentFullScreenElement","webkitCancelFullScreen","webkitfullscreenchange","webkitfullscreenerror"],["mozRequestFullScreen","mozCancelFullScreen","mozFullScreenElement","mozFullScreenEnabled","mozfullscreenchange","mozfullscreenerror"],["msRequestFullscreen","msExitFullscreen","msFullscreenElement","msFullscreenEnabled","MSFullscreenChange","MSFullscreenError"]],ae=(()=>{if(typeof document>"u")return!1;const e=ht[0],a={};for(const n of ht)if(n?.[1]in document){for(const[p,y]of n.entries())a[e[p]]=y;return a}return!1})(),gt={change:ae.fullscreenchange,error:ae.fullscreenerror};let M={request(e=document.documentElement,a){return new Promise((n,o)=>{const p=()=>{M.off("change",p),n()};M.on("change",p);const y=e[ae.requestFullscreen](a);y instanceof Promise&&y.then(p).catch(o)})},exit(){return new Promise((e,a)=>{if(!M.isFullscreen){e();return}const n=()=>{M.off("change",n),e()};M.on("change",n);const o=document[ae.exitFullscreen]();o instanceof Promise&&o.then(n).catch(a)})},toggle(e,a){return M.isFullscreen?M.exit():M.request(e,a)},onchange(e){M.on("change",e)},onerror(e){M.on("error",e)},on(e,a){const n=gt[e];n&&document.addEventListener(n,a,!1)},off(e,a){const n=gt[e];n&&document.removeEventListener(n,a,!1)},raw:ae};Object.defineProperties(M,{isFullscreen:{get:()=>!!document[ae.fullscreenElement]},element:{enumerable:!0,get:()=>document[ae.fullscreenElement]??void 0},isEnabled:{enumerable:!0,get:()=>!!document[ae.fullscreenEnabled]}});ae||(M={isEnabled:!1});const $n=nn('<div class="outlineContent-spin" data-v-3f738f10><div class="outlineContent-spin-box" data-v-3f738f10><div class="outlineContent-spin-box-dots" data-v-3f738f10><div class="outlineContent-spin-box-dot" data-v-3f738f10></div><div class="outlineContent-spin-box-dot" data-v-3f738f10></div><div class="outlineContent-spin-box-dot" data-v-3f738f10></div><div class="outlineContent-spin-box-dot" data-v-3f738f10></div><div class="outlineContent-spin-box-dot" data-v-3f738f10></div></div></div></div>',1),Mn={class:"pptclass-loading-text"},Fn=Ce({__name:"ppt-loading",props:{width:{type:Number,default:640},height:{type:Number,default:357},pptLoading:{type:Boolean,default:!1},pptViewLoadingText:{type:String,default:""}},setup(e){const a=e;return(n,o)=>wt((ne(),ce("div",{class:"pptclass-loading",style:Ve({width:`${a.width}px`,height:`${a.height}px`})},[$n,s("div",Mn,Me(e.pptViewLoadingText),1)],4)),[[Ct,e.pptLoading]])}}),Vn=yt(Fn,[["__scopeId","data-v-3f738f10"]]),be=e=>(un("data-v-791a72cc"),e=e(),dn(),e),On={key:0,class:"ppt-preview-close"},jn={class:"ppt-op-box-wrap"},Un={class:"ppt-op-total"},Xn=be(()=>s("div",{class:"ppt-op-line"},null,-1)),Zn=be(()=>s("div",{class:"ppt-op-icon ppt-op-icon-noactive"},[s("svg",{width:"32px",height:"32px",viewBox:"0 0 32 32",version:"1.1",xmlns:"http://www.w3.org/2000/svg","xmlns:xlink":"http://www.w3.org/1999/xlink"},[s("title",null,"自动播放"),s("defs",null,[s("polygon",{id:"path-1",points:"0 0 17.8928788 0 17.8928788 7.52873699 0 7.52873699"})]),s("g",{id:"-协作页面",stroke:"none","stroke-width":"1",fill:"none","fill-rule":"evenodd"},[s("g",{id:"按钮点击状态",transform:"translate(-479.000000, -50.000000)"},[s("g",{id:"编组-38",transform:"translate(218.000000, 43.000000)"},[s("g",{id:"结束播放备份-6",transform:"translate(261.000000, 7.000000)"},[s("g",{id:"编组备份",transform:"translate(6.000000, 7.000000)"},[s("path",{id:"Fill-1",d:"M10,19 C5.6976574,19 1.94568679,16.1538427 0.800204971,12.0518708 C0.768234044,11.9371236 0.839256707,11.8185337 0.955231779,11.7892865 L2.20306348,11.4742921 C2.31678556,11.4456854 2.43104408,11.513573 2.46290772,11.6259719 C3.41270172,14.9727472 6.48201795,17.2921348 10,17.2921348 C13.056442,17.2921348 15.8533617,15.5047472 17.1256544,12.7384326 L18.6865436,13.449118 C17.1356319,16.821191 13.7260076,19 10,19",fill:"#D9DADB"}),s("path",{id:"Fill-3",d:"M15.37221,12.9004343 L18.4312268,9.76522079 C18.5462363,9.64737809 18.7465374,9.69754663 18.7915971,9.8556309 L19.9915797,14.0589006 C20.0367467,14.2169848 19.8929848,14.3643949 19.7328083,14.3242601 L15.4737016,13.2560972 C15.3135251,13.2159624 15.2570932,13.018277 15.37221,12.9004343",fill:"#D9DADB"}),s("g",{id:"编组",transform:"translate(1.313456, 0.000000)"},[s("mask",{id:"mask-2",fill:"white"},[s("use",{"xlink:href":"#path-1"})]),s("g",{id:"Clip-6"}),s("path",{id:"Fill-5",d:"M16.4825146,7.52215337 C16.3687925,7.55086685 16.254534,7.48297921 16.2226704,7.37068708 C15.2718035,4.02583315 12.2029164,1.70783315 8.68654365,1.70783315 C5.63010161,1.70783315 2.83318197,3.49532753 1.56088929,6.26153539 L0,5.55085 C1.55091179,2.17888371 4.960536,-3.20224719e-05 8.68654365,-3.20224719e-05 C12.9868478,-3.20224719e-05 16.7383893,2.84441742 17.8851585,6.94393427 C17.9172368,7.05868146 17.8462141,7.17737809 17.730239,7.20662528 L16.4825146,7.52215337 Z",fill:"#D9DADB",mask:"url(#mask-2)"})]),s("path",{id:"Fill-7",d:"M4.62779004,6.09956573 L1.56877317,9.23477921 C1.45376366,9.35262191 1.25346259,9.30245337 1.20840289,9.1443691 L0.00842030037,4.94109944 C-0.0367466797,4.78301517 0.107015205,4.63560506 0.267191692,4.67573989 L4.52629844,5.74390281 C4.68647493,5.78403764 4.74290683,5.98172303 4.62779004,6.09956573",fill:"#D9DADB"}),s("path",{id:"Fill-9",d:"M8.28344019,11.4566584 L8.28344019,7.54329888 C8.28344019,7.24100674 8.60862099,7.05303483 8.86685595,7.20610225 L12.1689806,9.16278202 C12.423997,9.31392809 12.423997,9.68613596 12.1689806,9.83728202 L8.86685595,11.7939618 C8.60862099,11.9469225 8.28344019,11.7589506 8.28344019,11.4566584",fill:"#D9DADB"})])])])])])])],-1)),Wn=be(()=>s("div",{class:"ppt-op-icon ppt-op-icon-active"},[s("svg",{width:"32px",height:"32px",viewBox:"0 0 32 32",version:"1.1",xmlns:"http://www.w3.org/2000/svg","xmlns:xlink":"http://www.w3.org/1999/xlink"},[s("title",null,"暂停播放"),s("defs",null,[s("polygon",{id:"path-1",points:"0 0 17.8928788 0 17.8928788 7.52873699 0 7.52873699"})]),s("g",{id:"演示优化▶️▶️▶️",stroke:"none","stroke-width":"1",fill:"none","fill-rule":"evenodd"},[s("g",{id:"点击自动播放变暂停播放",transform:"translate(-478.000000, -151.000000)"},[s("g",{id:"结束播放备份-5",transform:"translate(478.000000, 151.000000)"},[s("g",{id:"编组备份",transform:"translate(6.000000, 7.000000)"},[s("path",{id:"Fill-1",d:"M10,19 C5.6976574,19 1.94568679,16.1538427 0.800204971,12.0518708 C0.768234044,11.9371236 0.839256707,11.8185337 0.955231779,11.7892865 L2.20306348,11.4742921 C2.31678556,11.4456854 2.43104408,11.513573 2.46290772,11.6259719 C3.41270172,14.9727472 6.48201795,17.2921348 10,17.2921348 C13.056442,17.2921348 15.8533617,15.5047472 17.1256544,12.7384326 L18.6865436,13.449118 C17.1356319,16.821191 13.7260076,19 10,19",fill:"#D9DADB"}),s("path",{id:"Fill-3",d:"M15.37221,12.9004343 L18.4312268,9.76522079 C18.5462363,9.64737809 18.7465374,9.69754663 18.7915971,9.8556309 L19.9915797,14.0589006 C20.0367467,14.2169848 19.8929848,14.3643949 19.7328083,14.3242601 L15.4737016,13.2560972 C15.3135251,13.2159624 15.2570932,13.018277 15.37221,12.9004343",fill:"#D9DADB"}),s("g",{id:"编组",transform:"translate(1.313456, 0.000000)"},[s("mask",{id:"mask-2",fill:"white"},[s("use",{"xlink:href":"#path-1"})]),s("g",{id:"Clip-6"}),s("path",{id:"Fill-5",d:"M16.4825146,7.52215337 C16.3687925,7.55086685 16.254534,7.48297921 16.2226704,7.37068708 C15.2718035,4.02583315 12.2029164,1.70783315 8.68654365,1.70783315 C5.63010161,1.70783315 2.83318197,3.49532753 1.56088929,6.26153539 L0,5.55085 C1.55091179,2.17888371 4.960536,-3.20224719e-05 8.68654365,-3.20224719e-05 C12.9868478,-3.20224719e-05 16.7383893,2.84441742 17.8851585,6.94393427 C17.9172368,7.05868146 17.8462141,7.17737809 17.730239,7.20662528 L16.4825146,7.52215337 Z",fill:"#D9DADB",mask:"url(#mask-2)"})]),s("path",{id:"Fill-7",d:"M4.62779004,6.09956573 L1.56877317,9.23477921 C1.45376366,9.35262191 1.25346259,9.30245337 1.20840289,9.1443691 L0.00842030037,4.94109944 C-0.0367466797,4.78301517 0.107015205,4.63560506 0.267191692,4.67573989 L4.52629844,5.74390281 C4.68647493,5.78403764 4.74290683,5.98172303 4.62779004,6.09956573",fill:"#D9DADB"}),s("g",{id:"编组-2",transform:"translate(7.200000, 6.700000)",fill:"#D9DADB"},[s("path",{id:"Fill-3",d:"M0.207407407,5.6 C0.0929185185,5.6 0,5.50708148 0,5.39259259 L0,0.207407407 C0,0.0929185185 0.0929185185,0 0.207407407,0 L1.45185185,0 C1.56634074,0 1.65925926,0.0929185185 1.65925926,0.207407407 L1.65925926,5.39259259 C1.65925926,5.50708148 1.56634074,5.6 1.45185185,5.6 L0.207407407,5.6 Z"}),s("path",{id:"Fill-5",d:"M4.14814815,5.6 C4.03365926,5.6 3.94074074,5.50708148 3.94074074,5.39259259 L3.94074074,0.207407407 C3.94074074,0.0929185185 4.03365926,0 4.14814815,0 L5.39259259,0 C5.50708148,0 5.6,0.0929185185 5.6,0.207407407 L5.6,5.39259259 C5.6,5.50708148 5.50708148,5.6 5.39259259,5.6 L4.14814815,5.6 Z"})])])])])])])],-1)),Yn={class:"ppt-op-btn-text"},Kn=be(()=>s("div",{class:"ppt-op-line"},null,-1)),qn=be(()=>s("div",{class:"ppt-op-icon"},[s("svg",{width:"32px",height:"32px",viewBox:"0 0 32 32",version:"1.1",xmlns:"http://www.w3.org/2000/svg","xmlns:xlink":"http://www.w3.org/1999/xlink"},[s("g",{id:"-协作页面",stroke:"none","stroke-width":"1",fill:"none","fill-rule":"evenodd"},[s("g",{id:"全屏演示",transform:"translate(-1107.000000, -39.000000)",fill:"#EC5B59"},[s("g",{id:"编组-38",transform:"translate(704.000000, 32.000000)"},[s("g",{id:"结束播放备份-4",transform:"translate(403.000000, 7.000000)"},[s("g",{id:"编组",transform:"translate(6.999938, 6.000000)"},[s("path",{id:"形状结合",d:"M4.55721232,2.7598732 C4.70706232,2.67226513 4.89381232,2.78431124 4.89381232,2.96102594 L4.89381232,2.96102594 L4.89381232,4.5458098 C4.89381232,4.65693372 4.84071232,4.75998847 4.75318732,4.82557925 C2.96398732,6.16771182 1.80006232,8.3365879 1.80006232,10.7780865 C1.80006232,15.0443689 5.35236232,18.4762997 9.58539982,18.1317464 C13.1267873,17.8434467 15.9586373,14.892438 16.1849873,11.2597003 C16.3461998,8.67330259 15.1982498,6.34523343 13.3543748,4.90776945 C13.2697748,4.84183285 13.2188123,4.74062248 13.2188123,4.63168876 L13.2188123,4.63168876 L13.2188123,3.02880692 C13.2188123,2.85024784 13.4088248,2.7387781 13.5588998,2.82949856 C16.2141248,4.43445533 18.0000623,7.39664553 18.0000623,10.7780865 C18.0000623,16.0291527 13.6940123,20.2696138 8.51023732,19.9866167 C4.03543732,19.7422363 0.149574825,15.6712277 0.00478732453,11.0819481 C-0.107262675,7.52552161 1.75753732,4.39514697 4.55721232,2.7598732 Z M9.67506232,0 C9.79926232,0 9.90006232,0.103285303 9.90006232,0.23054755 L9.90006232,8.53025937 C9.90006232,8.65752161 9.79926232,8.76080692 9.67506232,8.76080692 L8.32506232,8.76080692 C8.20086232,8.76080692 8.10006232,8.65752161 8.10006232,8.53025937 L8.10006232,0.23054755 C8.10006232,0.103285303 8.20086232,0 8.32506232,0 L9.67506232,0 Z"})])])])])])])],-1)),Jn=be(()=>s("div",{class:"ppt-op-btn-text"}," 退出播放 ",-1)),Hn=[qn,Jn],Gn={key:1,class:"ppt-op-box-inner-box"},Qn={class:"ppt-op-total"},ea=Ce({__name:"vtl-swiper-v2",props:{width:{type:Number,default:640},height:{type:Number,default:357},previewData:{type:Array,default(){return[]}},type:{type:String,default:"innerWindow"},activeNodeKey:{type:String,default:""},direction:{type:String,default:"horizontal"},slidesPerView:{type:Number,default:1},spaceBetween:{type:Number,default:0},keyControl:{type:Boolean,default:!1},pptLoading:{type:Boolean,default:!1},pptViewLoadingText:{type:String,default:""},showClose:{type:Boolean,default:!1},showArrow:{type:Boolean,default:!0},origin:{type:String,default:"default"}},emits:["handleChangeIndex","handleExceedCallback","handleTableSizeCallback","handleClickPage","handleExitScreenfull","handleCloseScreenfull","navButtonMouseEnter","navButtonMouseLeave"],setup(e,{expose:a,emit:n}){const o=e;let p;const y=B(!0),z=B(0),P=B(!1),N=B(!1),c=B(!0),w=B(!0),D=B(),d=B();let W=!1;const G=(l,i)=>{window.console.log(l,i,"liang")},T=l=>{d.value&&d.value.to(l),z.value=l};let C=null;const V={},R=b(()=>{const l=[];return o.previewData.forEach((i,f)=>{if(l.push({pointeType:"page",pointerIds:[f],pageIndex:f}),V[f]=!1,i.aniEleSets&&i.aniEleSets.length!==0){const k=[];let S=[];for(let A=0;A<i.aniEleSets.length;A++){const ue=i.aniEleSets[A];A===0?S=[ue.eleId]:ue.animateDirection==="1"?S.push(ue.eleId):ue.animateDirection==="2"&&(k.push(JSON.parse(JSON.stringify(S))),S=[],S.push(ue.eleId))}S.length!==0&&k.push(JSON.parse(JSON.stringify(S))),k.forEach(A=>{l.push({pointeType:"element",pointerIds:A,pageIndex:f})})}}),l}),Y=()=>{if(o.direction!=="vertical"){if(N.value){const l=d.value.getCurrentIndex();(!o.previewData[l].aniEleSets||o.previewData[l].aniEleSets.length===0)&&(c.value=!0),c.value===!0?(n("handleClickPage"),K()):c.value=!0;return}if(w.value)if(C?C++:C=1,C&&R.value[C].pointeType==="page")n("handleClickPage");else if(V[R.value[C-1].pageIndex]===!0){const l=R.value[C-1].pageIndex+1;C=R.value.findIndex(i=>i.pageIndex===l),n("handleClickPage")}else{const l=R.value[C].pointerIds,i=d.value.getCurrentIndex(),f=o.previewData[i].elements;for(let k=0;k<f.length;k++){const S=f[k];l.includes(S.id)&&ye(S,S.animation,i)}(C===R.value.length-1||R.value[C+1].pointeType==="page")&&(V[i]=!0)}else n("handleClickPage")}},fe=()=>{if(N.value)if(c.value===!0){d.value&&d.value.prev();const l=d.value.getCurrentIndex();n("handleChangeIndex",l),K()}else c.value=!0;else{d.value&&d.value.prev();const l=d.value.getCurrentIndex();n("handleChangeIndex",l),C=R.value.findIndex(i=>i.pointeType==="page"&&i.pointerIds.includes(l))}},le=()=>{if(N.value)if(c.value===!0){d.value&&d.value.next();const l=d.value.getCurrentIndex();n("handleChangeIndex",l),K()}else c.value=!0;else{d.value&&d.value.next();const l=d.value.getCurrentIndex();n("handleChangeIndex",l),C=R.value.findIndex(i=>i.pointeType==="page"&&i.pointerIds.includes(l))}},J=B("innerBoxNoAnimate"),X=b(()=>o.type==="innerBoxNoAnimate"?J.value:o.type),$=()=>{o.type==="innerBoxNoAnimate"&&(J.value="innerBoxAnimate");const l=d.value.getCurrentIndex();(!o.previewData[l].aniEleSets||o.previewData[l].aniEleSets.length===0)&&(c.value=!0);let i=-1;if(d.value&&(i=d.value.getCurrentIndex()),!(i===-1||i===0))if(c.value===!0){d.value&&d.value.prev();const f=d.value.getCurrentIndex();n("handleChangeIndex",f),K(void 0,()=>{o.type==="innerBoxNoAnimate"&&(J.value="innerBoxNoAnimate"),c.value=!0})}else c.value=!0},oe=()=>{o.type==="innerBoxNoAnimate"&&(J.value="innerBoxAnimate");const l=d.value.getCurrentIndex();if(se(l),(!o.previewData[l].aniEleSets||o.previewData[l].aniEleSets.length===0)&&(c.value=!0),c.value===!0){let i=-1;if(d.value&&(i=d.value.getCurrentIndex()),i===-1||i===o.previewData.length-1)return;d.value&&d.value.next();const f=d.value.getCurrentIndex();n("handleChangeIndex",f),K(void 0,()=>{o.type==="innerBoxNoAnimate"&&(J.value="innerBoxNoAnimate"),c.value=!0})}else c.value=!0};a({goto:T,handleScreenfull:()=>{M.request(D.value),W=!0},getCurrentIndex:()=>d.value.getCurrentIndex()});const O="16:9",j="1080p",ie=(l,i,f)=>{n("handleExceedCallback",l,i,f)};M.on("change",()=>{!M.isFullscreen&&W&&n("handleExitScreenfull")});const ve=()=>l=>{(!document.activeElement||document.activeElement.tagName.toLowerCase()==="body")&&(l.code==="ArrowUp"||l.code==="ArrowDown"||l.code==="ArrowLeft"||l.code==="ArrowRight")&&l.preventDefault(),o.keyControl&&(o.type!=="innerWindow"?l.code==="ArrowUp"?$():l.code==="ArrowDown"?oe():l.code==="ArrowLeft"?$():l.code==="ArrowRight"&&oe():l.code==="ArrowUp"?fe():l.code==="ArrowDown"?le():l.code==="ArrowLeft"?fe():l.code==="ArrowRight"&&le())},ye=(l,i,f)=>{!l||!i||hn.emit(l.id,{pageIndex:f,name:i.name,duration:i.duration})},Ne=()=>{n("handleCloseScreenfull")};let pe;const Le=async()=>{if(P.value=!P.value,!w.value)P.value?pe=window.setInterval(()=>{if(d.value.getCurrentIndex()===o.previewData.length-1){window.clearInterval(pe);return}d.value&&d.value.next()},1500):window.clearInterval(pe);else if(P.value){const l=d.value.getCurrentIndex();for(let i=l;i<F.value.length;i++){const f=F.value[i];await Se(f)}}else window.clearInterval(re),H&&window.clearInterval(H)};let re,H;const Se=(l,i="autoPlay",f="ing",k)=>new Promise(S=>{c.value=!1,l.canvasStatus="playing",l.currentTime=0;let A=0;l.aniEleSets&&(A=gn(l.aniEleSets),window.clearInterval(re),re=window.setInterval(()=>{c.value===!0?l.currentTime=A:l.currentTime+=.1,l.currentTime>=A?(window.clearInterval(re),k&&k(),c.value=!0,l.currentTime=A,l.canvasStatus="normal"):c.value=!1},100)),i==="autoPlay"&&(H&&window.clearInterval(H),H=setTimeout(()=>{d.value.next(),S(!0)},A*1e3+1500))}),F=B([]),K=async(l="ing",i)=>{if(!d.value)return;N.value=!0;const f=d.value.getCurrentIndex(),k=F.value[f];k&&await Se(k,"handlePlay",l,i)};let Q=!1;const se=l=>{if(o.origin!=="modal")return;const i=JSON.parse(JSON.stringify(o.previewData)),f=l+1;F.value=i.map((k,S)=>S<=f?{...k,canvasStatus:"normal",currentTime:0}:{...k,bgElement:{type:"image",url:k.bgElement.url,id:k.bgElement.id},elements:[],canvasStatus:"normal",currentTime:0})},_=()=>{const l=JSON.parse(JSON.stringify(o.previewData));o.origin==="modal"?F.value=l.map((i,f)=>f===0?{...i,canvasStatus:"normal",currentTime:0}:{myId:i.myId}):F.value=l.map((i,f)=>({...i,canvasStatus:"normal",currentTime:0}))};we([()=>X.value],()=>{o.previewData.length!==0&&((X.value==="innerBoxAnimate"||X.value==="innerWindow")&&Q===!1?(Q=!0,_(),K(void 0,()=>{c.value=!0})):X.value==="innerBoxNoAnimate"&&_())},{immediate:!0});const Be={},je=()=>{if(o.previewData){for(const l of o.previewData)if(l?.elements)for(let i=0;i<l.elements.length;i++){const f=l.elements[i];f.type==="font"&&!Be[f.font]&&pn(f.font).then(()=>{Be[f.font]=!0})}}};we([()=>o.previewData],()=>{o.previewData.length!==0&&((X.value==="innerBoxAnimate"||X.value==="innerWindow")&&Q===!1?(Q=!0,_(),K(void 0,()=>{c.value=!0})):X.value==="innerBoxNoAnimate"?_():X.value==="innerBoxAnimate"&&(J.value="innerBoxNoAnimate"),je())},{immediate:!0});const ee=()=>{X.value==="innerWindow"&&(p=setTimeout(()=>{y.value=!1},3e3))};Je(()=>{document.addEventListener("keydown",ve()),ee()}),an(()=>{document.removeEventListener("keydown",ve()),window.clearInterval(pe),window.clearInterval(re),p&&window.clearTimeout(p),H&&window.clearInterval(H)});const ke=b(()=>"default");return(l,i)=>(ne(),ce("div",{id:"m2p_r_pptshow",ref_key:"pptBodyRef",ref:D,class:"m2p_r_pptshow"},[e.showClose?(ne(),ce("div",On,[de(U(Pe),{icon:U(ln),onClick:Ne},null,8,["icon"])])):on("",!0),s("div",{class:"m2p_ppts_horizontal_result",style:Ve({width:`${o.width}px`,minHeight:`${o.height}px`})},[de(U(zn),{ref_key:"NCarouselRef",ref:d,direction:e.direction,"slides-per-view":e.slidesPerView,"space-between":e.spaceBetween,"next-slide-style":{background:"#fff"},"prev-slide-style":{background:"#fff"},"show-arrow":e.showArrow,"show-dots":!1,autoplay:!1,loop:!1,onOnUpdate:G},{arrow:Ye(({total:f,currentIndex:k})=>[e.type==="innerWindow"?(ne(),ce("div",{key:0,class:rt(["ppt-op-box",y.value?"active":""])},[s("div",jn,[s("div",{class:"ppt-op-pre ppt-op-btn",onClick:i[0]||(i[0]=S=>fe())},[de(U(Pe),{icon:U(vt)},null,8,["icon"])]),s("div",Un,Me(`${k+1}/${f}`),1),s("div",{class:"ppt-op-next ppt-op-btn",onClick:i[1]||(i[1]=S=>le())},[de(U(Pe),{icon:U(pt)},null,8,["icon"])]),Xn,s("div",{class:rt(["ppt-op-btn2",P.value?"active":""]),onClick:Le},[Zn,Wn,s("div",Yn,Me(P.value?"暂停播放":"自动播放"),1)],2),Kn,s("div",{class:"ppt-op-btn2",onClick:Ne},Hn)])],2)):(ne(),ce("div",Gn,[s("div",{class:"ppt-op-pre ppt-op-btn",onClick:i[2]||(i[2]=S=>$()),onMouseenter:i[3]||(i[3]=S=>n("navButtonMouseEnter")),onMouseleave:i[4]||(i[4]=S=>n("navButtonMouseLeave"))},[de(U(Pe),{icon:U(vt)},null,8,["icon"])],32),s("div",Qn,Me(`${k+1}/${f}`),1),s("div",{class:"ppt-op-next ppt-op-btn",onClick:i[5]||(i[5]=S=>oe()),onMouseenter:i[6]||(i[6]=S=>n("navButtonMouseEnter")),onMouseleave:i[7]||(i[7]=S=>n("navButtonMouseLeave"))},[de(U(Pe),{icon:U(pt)},null,8,["icon"])],32)]))]),default:Ye(()=>[(ne(!0),ce(rn,null,sn(F.value,(f,k)=>(ne(),ce("div",{key:f.myId,class:"pptclass",style:Ve({width:`${o.width}px`,height:`${o.height}px`}),onClick:Y},[(ne(),it(cn,{key:f.myId,size:O,resolution:j,"design-viewport":U(vn)[O]},{default:Ye(({viewportConfig:S})=>[(ne(),it(fn,{key:f.myId,class:"preview-draw-board","curr-page-index":k,"exceed-callback":ie,"viewport-config":S,"slide-data":f,"canvas-status":f.canvasStatus||"normal","canvas-time":f.currentTime,"animate-mode":U(ke),"is-preview":!0},null,8,["curr-page-index","viewport-config","slide-data","canvas-status","canvas-time","animate-mode"]))]),_:2},1032,["design-viewport"]))],4))),128))]),_:1},8,["direction","slides-per-view","space-between","show-arrow"]),de(Vn,{"ppt-loading":e.pptLoading,width:e.width,height:e.height,"ppt-view-loading-text":e.pptViewLoadingText},null,8,["ppt-loading","width","height","ppt-view-loading-text"])],4)],512))}}),ra=yt(ea,[["__scopeId","data-v-791a72cc"]]);export{zn as N,pt as a,Dn as b,Vn as c,vt as d,M as s,ra as v};
