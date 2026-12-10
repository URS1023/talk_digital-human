import{bb as g,aM as y,aT as R,d as O,aO as c,c6 as P,r as v,aP as j,aQ as m,fP as z,be as L,fQ as E,c as S,aS as I}from"./index-B0jsQ-_Q.js";const V=g("n-layout-sider"),$={type:String,default:"static"},w=y("layout",`
 color: var(--n-text-color);
 background-color: var(--n-color);
 box-sizing: border-box;
 position: relative;
 z-index: auto;
 flex: auto;
 overflow: hidden;
 transition:
 box-shadow .3s var(--n-bezier),
 background-color .3s var(--n-bezier),
 color .3s var(--n-bezier);
`,[y("layout-scroll-container",`
 overflow-x: hidden;
 box-sizing: border-box;
 height: 100%;
 `),R("absolute-positioned",`
 position: absolute;
 left: 0;
 right: 0;
 top: 0;
 bottom: 0;
 `)]),B={embedded:Boolean,position:$,nativeScrollbar:{type:Boolean,default:!0},scrollbarProps:Object,onScroll:Function,contentClass:String,contentStyle:{type:[String,Object],default:""},hasSider:Boolean,siderPlacement:{type:String,default:"left"}},N=g("n-layout");function K(d){return O({name:d?"LayoutContent":"Layout",props:Object.assign(Object.assign({},m.props),B),setup(e){const s=v(null),r=v(null),{mergedClsPrefixRef:a,inlineThemeDisabled:i}=j(e),u=m("Layout","-layout",w,z,e,a);function x(o,t){if(e.nativeScrollbar){const{value:l}=s;l&&(t===void 0?l.scrollTo(o):l.scrollTo(o,t))}else{const{value:l}=r;l&&l.scrollTo(o,t)}}L(N,e);let h=0,b=0;const C=o=>{var t;const l=o.target;h=l.scrollLeft,b=l.scrollTop,(t=e.onScroll)===null||t===void 0||t.call(e,o)};E(()=>{if(e.nativeScrollbar){const o=s.value;o&&(o.scrollTop=b,o.scrollLeft=h)}});const p={display:"flex",flexWrap:"nowrap",width:"100%",flexDirection:"row"},T={scrollTo:x},f=S(()=>{const{common:{cubicBezierEaseInOut:o},self:t}=u.value;return{"--n-bezier":o,"--n-color":e.embedded?t.colorEmbedded:t.color,"--n-text-color":t.textColor}}),n=i?I("layout",S(()=>e.embedded?"e":""),f,e):void 0;return Object.assign({mergedClsPrefix:a,scrollableElRef:s,scrollbarInstRef:r,hasSiderStyle:p,mergedTheme:u,handleNativeElScroll:C,cssVars:i?void 0:f,themeClass:n?.themeClass,onRender:n?.onRender},T)},render(){var e;const{mergedClsPrefix:s,hasSider:r}=this;(e=this.onRender)===null||e===void 0||e.call(this);const a=r?this.hasSiderStyle:void 0,i=[this.themeClass,d&&`${s}-layout-content`,`${s}-layout`,`${s}-layout--${this.position}-positioned`];return c("div",{class:i,style:this.cssVars},this.nativeScrollbar?c("div",{ref:"scrollableElRef",class:[`${s}-layout-scroll-container`,this.contentClass],style:[this.contentStyle,a],onScroll:this.handleNativeElScroll},this.$slots):c(P,Object.assign({},this.scrollbarProps,{onScroll:this.onScroll,ref:"scrollbarInstRef",theme:this.mergedTheme.peers.Scrollbar,themeOverrides:this.mergedTheme.peerOverrides.Scrollbar,contentClass:this.contentClass,contentStyle:[this.contentStyle,a]}),this.$slots))}})}const k=K(!1);export{k as N,N as a,K as c,V as l,$ as p};
