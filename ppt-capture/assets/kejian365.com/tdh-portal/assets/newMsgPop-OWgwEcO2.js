import{d as B,r as u,c as I,V as z,bl as L,aO as b,Y,aN as g,bf as se,aM as R,fR as le,aT as V,bg as oe,c1 as ie,d8 as re,bq as ue,cg as J,bj as de,fS as ce,bt as me,fT as fe,aP as ve,aQ as ae,fU as pe,b as D,bu as he,aS as be,f2 as ge,aV as ye,fV as we,o as W,I as N,ah as F,l as te,f as s,t as M,h as d,cU as _,k as T,aw as X,fk as q,j as G,n as U,y as ne,fW as xe,_ as j,e as A,W as K,X as Q,p as ke,m as $e,aG as Ce,fM as _e,fN as Me,cX as Ne}from"./index-B0jsQ-_Q.js";import{u as Se}from"./index-CCi1uOqk.js";import{f as Pe}from"./virtualHumanManagement-CRCOOedf.js";import{q as Ve}from"./importFileGenerate-D8oUDgxV.js";import{r as Re}from"./format-0WwdxklL.js";import{v as Ie}from"./videoModal-DwDjVuUz.js";import{M as Te}from"./myPptModal-DuJqQbCR.js";import{s as Ae}from"./shareModal-CtwLh-fU.js";import{s as Oe}from"./shareModal-Z-iYicB6.js";const ee=B({name:"SlotMachineNumber",props:{clsPrefix:{type:String,required:!0},value:{type:[Number,String],required:!0},oldOriginalNumber:{type:Number,default:void 0},newOriginalNumber:{type:Number,default:void 0}},setup(e){const l=u(null),o=u(e.value),m=u(e.value),n=u("up"),a=u(!1),x=I(()=>a.value?`${e.clsPrefix}-base-slot-machine-current-number--${n.value}-scroll`:null),C=I(()=>a.value?`${e.clsPrefix}-base-slot-machine-old-number--${n.value}-scroll`:null);z(L(e,"value"),(t,c)=>{o.value=c,m.value=t,Y(k)});function k(){const t=e.newOriginalNumber,c=e.oldOriginalNumber;c===void 0||t===void 0||(t>c?f("up"):c>t&&f("down"))}function f(t){n.value=t,a.value=!1,Y(()=>{var c;(c=l.value)===null||c===void 0||c.offsetWidth,a.value=!0})}return()=>{const{clsPrefix:t}=e;return b("span",{ref:l,class:`${t}-base-slot-machine-number`},o.value!==null?b("span",{class:[`${t}-base-slot-machine-old-number ${t}-base-slot-machine-old-number--top`,C.value]},o.value):null,b("span",{class:[`${t}-base-slot-machine-current-number`,x.value]},b("span",{ref:"numberWrapper",class:[`${t}-base-slot-machine-current-number__inner`,typeof e.value!="number"&&`${t}-base-slot-machine-current-number__inner--not-number`]},m.value)),o.value!==null?b("span",{class:[`${t}-base-slot-machine-old-number ${t}-base-slot-machine-old-number--bottom`,C.value]},o.value):null)}}}),{cubicBezierEaseOut:O}=se;function Be({duration:e=".2s"}={}){return[g("&.fade-up-width-expand-transition-leave-active",{transition:`
 opacity ${e} ${O},
 max-width ${e} ${O},
 transform ${e} ${O}
 `}),g("&.fade-up-width-expand-transition-enter-active",{transition:`
 opacity ${e} ${O},
 max-width ${e} ${O},
 transform ${e} ${O}
 `}),g("&.fade-up-width-expand-transition-enter-to",{opacity:1,transform:"translateX(0) translateY(0)"}),g("&.fade-up-width-expand-transition-enter-from",{maxWidth:"0 !important",opacity:0,transform:"translateY(60%)"}),g("&.fade-up-width-expand-transition-leave-from",{opacity:1,transform:"translateY(0)"}),g("&.fade-up-width-expand-transition-leave-to",{maxWidth:"0 !important",opacity:0,transform:"translateY(60%)"})]}const Ee=g([g("@keyframes n-base-slot-machine-fade-up-in",`
 from {
 transform: translateY(60%);
 opacity: 0;
 }
 to {
 transform: translateY(0);
 opacity: 1;
 }
 `),g("@keyframes n-base-slot-machine-fade-down-in",`
 from {
 transform: translateY(-60%);
 opacity: 0;
 }
 to {
 transform: translateY(0);
 opacity: 1;
 }
 `),g("@keyframes n-base-slot-machine-fade-up-out",`
 from {
 transform: translateY(0%);
 opacity: 1;
 }
 to {
 transform: translateY(-60%);
 opacity: 0;
 }
 `),g("@keyframes n-base-slot-machine-fade-down-out",`
 from {
 transform: translateY(0%);
 opacity: 1;
 }
 to {
 transform: translateY(60%);
 opacity: 0;
 }
 `),R("base-slot-machine",`
 overflow: hidden;
 white-space: nowrap;
 display: inline-block;
 height: 18px;
 line-height: 18px;
 `,[R("base-slot-machine-number",`
 display: inline-block;
 position: relative;
 height: 18px;
 width: .6em;
 max-width: .6em;
 `,[Be({duration:".2s"}),le({duration:".2s",delay:"0s"}),R("base-slot-machine-old-number",`
 display: inline-block;
 opacity: 0;
 position: absolute;
 left: 0;
 right: 0;
 `,[V("top",{transform:"translateY(-100%)"}),V("bottom",{transform:"translateY(100%)"}),V("down-scroll",{animation:"n-base-slot-machine-fade-down-out .2s cubic-bezier(0, 0, .2, 1)",animationIterationCount:1}),V("up-scroll",{animation:"n-base-slot-machine-fade-up-out .2s cubic-bezier(0, 0, .2, 1)",animationIterationCount:1})]),R("base-slot-machine-current-number",`
 display: inline-block;
 position: absolute;
 left: 0;
 top: 0;
 bottom: 0;
 right: 0;
 opacity: 1;
 transform: translateY(0);
 width: .6em;
 `,[V("down-scroll",{animation:"n-base-slot-machine-fade-down-in .2s cubic-bezier(0, 0, .2, 1)",animationIterationCount:1}),V("up-scroll",{animation:"n-base-slot-machine-fade-up-in .2s cubic-bezier(0, 0, .2, 1)",animationIterationCount:1}),oe("inner",`
 display: inline-block;
 position: absolute;
 right: 0;
 top: 0;
 width: .6em;
 `,[V("not-number",`
 right: unset;
 left: 0;
 `)])])])])]),Ue=B({name:"BaseSlotMachine",props:{clsPrefix:{type:String,required:!0},value:{type:[Number,String],default:0},max:{type:Number,default:void 0},appeared:{type:Boolean,required:!0}},setup(e){ie("-base-slot-machine",Ee,L(e,"clsPrefix"));const l=u(),o=u(),m=I(()=>{if(typeof e.value=="string")return[];if(e.value<1)return[0];const n=[];let a=e.value;for(e.max!==void 0&&(a=Math.min(e.max,a));a>=1;)n.push(a%10),a/=10,a=Math.floor(a);return n.reverse(),n});return z(L(e,"value"),(n,a)=>{typeof n=="string"?(o.value=void 0,l.value=void 0):typeof a=="string"?(o.value=n,l.value=void 0):(o.value=n,l.value=a)}),()=>{const{value:n,clsPrefix:a}=e;return typeof n=="number"?b("span",{class:`${a}-base-slot-machine`},b(re,{name:"fade-up-width-expand-transition",tag:"span"},{default:()=>m.value.map((x,C)=>b(ee,{clsPrefix:a,key:m.value.length-C-1,oldOriginalNumber:l.value,newOriginalNumber:o.value,value:x}))}),b(ue,{key:"+",width:!0},{default:()=>e.max!==void 0&&e.max<n?b(ee,{clsPrefix:a,value:"+"}):null})):b("span",{class:`${a}-base-slot-machine`},n)}}}),ze=g([g("@keyframes badge-wave-spread",{from:{boxShadow:"0 0 0.5px 0px var(--n-ripple-color)",opacity:.6},to:{boxShadow:"0 0 0.5px 4.5px var(--n-ripple-color)",opacity:0}}),R("badge",`
 display: inline-flex;
 position: relative;
 vertical-align: middle;
 font-family: var(--n-font-family);
 `,[V("as-is",[R("badge-sup",{position:"static",transform:"translateX(0)"},[J({transformOrigin:"left bottom",originalTransform:"translateX(0)"})])]),V("dot",[R("badge-sup",`
 height: 8px;
 width: 8px;
 padding: 0;
 min-width: 8px;
 left: 100%;
 bottom: calc(100% - 4px);
 `,[g("::before","border-radius: 4px;")])]),R("badge-sup",`
 background: var(--n-color);
 transition:
 background-color .3s var(--n-bezier),
 color .3s var(--n-bezier);
 color: #FFF;
 position: absolute;
 height: 18px;
 line-height: 18px;
 border-radius: 9px;
 padding: 0 6px;
 text-align: center;
 font-size: var(--n-font-size);
 transform: translateX(-50%);
 left: 100%;
 bottom: calc(100% - 9px);
 font-variant-numeric: tabular-nums;
 z-index: 2;
 display: flex;
 align-items: center;
 `,[J({transformOrigin:"left bottom",originalTransform:"translateX(-50%)"}),R("base-wave",{zIndex:1,animationDuration:"2s",animationIterationCount:"infinite",animationDelay:"1s",animationTimingFunction:"var(--n-ripple-bezier)",animationName:"badge-wave-spread"}),g("&::before",`
 opacity: 0;
 transform: scale(1);
 border-radius: 9px;
 content: "";
 position: absolute;
 left: 0;
 right: 0;
 top: 0;
 bottom: 0;
 `)])])]),De=Object.assign(Object.assign({},ae.props),{value:[String,Number],max:Number,dot:Boolean,type:{type:String,default:"default"},show:{type:Boolean,default:!0},showZero:Boolean,processing:Boolean,color:String,offset:Array}),Ma=B({name:"Badge",props:De,setup(e,{slots:l}){const{mergedClsPrefixRef:o,inlineThemeDisabled:m,mergedRtlRef:n}=ve(e),a=ae("Badge","-badge",ze,pe,e,o),x=u(!1),C=()=>{x.value=!0},k=()=>{x.value=!1},f=I(()=>e.show&&(e.dot||e.value!==void 0&&!(!e.showZero&&Number(e.value)<=0)||!ge(l.value)));D(()=>{f.value&&(x.value=!0)});const t=he("Badge",n,o),c=I(()=>{const{type:y,color:$}=e,{common:{cubicBezierEaseInOut:w,cubicBezierEaseOut:P},self:{[ye("color",y)]:i,fontFamily:p,fontSize:r}}=a.value;return{"--n-font-size":r,"--n-font-family":p,"--n-color":$||i,"--n-ripple-color":$||i,"--n-bezier":w,"--n-ripple-bezier":P}}),v=m?be("badge",I(()=>{let y="";const{type:$,color:w}=e;return $&&(y+=$[0]),w&&(y+=we(w)),y}),c,e):void 0,E=I(()=>{const{offset:y}=e;if(!y)return;const[$,w]=y,P=typeof $=="number"?`${$}px`:$,i=typeof w=="number"?`${w}px`:w;return{transform:`translate(calc(${t?.value?"50%":"-50%"} + ${P}), ${i})`}});return{rtlEnabled:t,mergedClsPrefix:o,appeared:x,showBadge:f,handleAfterEnter:C,handleAfterLeave:k,cssVars:m?void 0:c,themeClass:v?.themeClass,onRender:v?.onRender,offsetStyle:E}},render(){var e;const{mergedClsPrefix:l,onRender:o,themeClass:m,$slots:n}=this;o?.();const a=(e=n.default)===null||e===void 0?void 0:e.call(n);return b("div",{class:[`${l}-badge`,this.rtlEnabled&&`${l}-badge--rtl`,m,{[`${l}-badge--dot`]:this.dot,[`${l}-badge--as-is`]:!a}],style:this.cssVars},a,b(de,{name:"fade-in-scale-up-transition",onAfterEnter:this.handleAfterEnter,onAfterLeave:this.handleAfterLeave},{default:()=>this.showBadge?b("sup",{class:`${l}-badge-sup`,title:ce(this.value),style:this.offsetStyle},me(n.value,()=>[this.dot?null:b(Ue,{clsPrefix:l,appeared:this.appeared,max:this.max,value:this.value})]),this.processing?b(fe,{clsPrefix:l}):null):null}))}}),H={width:24,height:24,body:'<path fill="currentColor" d="M12 22C6.477 22 2 17.523 2 12S6.477 2 12 2s10 4.477 10 10s-4.477 10-10 10Zm0-11.414L9.172 7.757L7.757 9.172L10.586 12l-2.829 2.828l1.415 1.415L12 13.414l2.828 2.829l1.415-1.415L13.414 12l2.829-2.828l-1.415-1.415L12 10.586Z"/>'},Le={class:"header"},Ye={class:"header-title"},Fe={class:"message-title"},We={class:"message-date"},Xe=["innerHTML"],qe={class:"btn-box"},Ge=B({__name:"msgDetailModal",props:{modelValue:{type:Boolean,default:!1},currentMessage:{type:Object,default:()=>{}}},emits:["close"],setup(e,{emit:l}){const o=e,m=Se(),n=u(document.documentElement.getAttribute("data-theme")==="dark"||document.documentElement.classList.contains("dark")),a=u(null),x=()=>{xe({msgId:o.currentMessage.msgId}).then(i=>{i.rspCode==="0000"&&(a.value=i.data)}).catch(i=>{window.console.log(i)})};z(()=>o.modelValue,i=>{i&&x()});const C=()=>{a.value=null,l("close")},k=u(!1),f=u(!1),t=u(),c=u(),v=u([]),E=async()=>{if(!(a.value?.tpCode==="MSG_AIVIDEO_EXPORT_NOTICE"||a.value?.tpCode==="MSG_AIVIDEO_FINISH_NOTICE"))if(a.value?.params?.taskId){k.value=!0;const i=await Pe({taskId:a.value?.params?.taskId});t.value=i.data}else a.value?.params?.pptId&&(c.value={},f.value=!0,await Ve({pptId:a.value?.params?.pptId}).then(async i=>{const p=JSON.parse(i.data.creationContent);!p.pptData||p.pptData.length===0||(c.value=i.data,v.value=await Re(p.pptData,i.data.pptType),m.setPptData(v.value),sessionStorage.setItem("PPT_PREVIEW",JSON.stringify(v.value)),sessionStorage.setItem("PPT_CONFIG",JSON.stringify(p.themeConfig)))}))},y=u(!1),$=i=>{f.value=!1,y.value=i},w=u(!1),P=i=>{k.value=!1,w.value=i};return D(()=>{}),W(()=>{}),(i,p)=>(N(),F(d(ne),{show:e.modelValue,"mask-closable":!1,style:{width:"760px",height:"465px"}},{default:te(()=>[s("div",{class:U(["app-container",{"dark-theme":n.value}])},[s("div",Le,[s("div",Ye,M(d(_)("userAvatar.messageCenter",{defaultValue:"消息中心"})),1),s("div",{class:"user-avatar",onClick:C},[T(d(X),{width:"21",icon:n.value?d(q):d(H)},null,8,["icon"])])]),s("div",{class:"content",onClick:E},[s("div",Fe,M(e.currentMessage.title),1),s("div",We,M(e.currentMessage.msgTime),1),s("div",{class:"message-content",innerHTML:a.value?.content},null,8,Xe)]),s("div",qe,[s("div",{class:"back-btn",onClick:C},M(d(_)("userAvatar.back",{defaultValue:"返回"})),1)]),T(Ie,{"model-value":k.value,"curren-video-data":t.value,"parent-component":"msg","onUpdate:modelValue":p[0]||(p[0]=r=>k.value=!1),"onUpdate:shareModalValue":P},null,8,["model-value","curren-video-data"]),f.value?(N(),F(Te,{key:0,"preview-data":v.value,"curren-ppt-data":c.value,"parent-component":"msg",onClose:p[1]||(p[1]=r=>f.value=!1),"onUpdate:shareModalValue":$},null,8,["preview-data","curren-ppt-data"])):G("",!0),T(Ae,{modelValue:y.value,"onUpdate:modelValue":p[2]||(p[2]=r=>y.value=r),"current-data":c.value},null,8,["modelValue","current-data"]),T(Oe,{"model-value":w.value,"curren-video-data":t.value,"onUpdate:modelValue":p[3]||(p[3]=r=>w.value=!1)},null,8,["model-value","curren-video-data"])],2)]),_:1},8,["show"]))}}),je=j(Ge,[["__scopeId","data-v-d60868d6"]]),He={class:"header"},Ze={class:"header-title"},Je={class:"content"},Ke={class:"tab-box"},Qe={class:"type-btn"},ea=["onClick"],aa={class:"select-box"},ta={class:"notification-list"},na={key:0,class:"empty-state"},sa={key:1},la=["onClick"],oa={class:"notification-content"},ia={class:"notification-title-line"},ra={key:0,class:"dot-icon"},ua={class:"notification-date"},da={class:"pagination-wrapper"},ca=B({__name:"msgListModal",props:{modelValue:{type:Boolean,default:!1}},emits:["close","refreshUnRead"],setup(e,{emit:l}){const o=e,m=u(!1);let n=null;const a=()=>{const r=document.documentElement;m.value=r.getAttribute("data-theme")==="dark"||r.classList.contains("dark")},x=I(()=>[{label:_("userAvatar.all",{defaultValue:"全部"}),value:"-1"},{label:_("userAvatar.systemNotifications",{defaultValue:"系统通知"}),value:"1"},{label:_("userAvatar.eventNotifications",{defaultValue:"活动通知"}),value:"2"},{label:_("userAvatar.taskNotifications",{defaultValue:"任务完成通知"}),value:"3"}]),C=I(()=>[{label:_("userAvatar.allMessages",{defaultValue:"全部消息"}),value:"-1"},{label:_("userAvatar.unread",{defaultValue:"未读"}),value:"0"},{label:_("userAvatar.read",{defaultValue:"已读"}),value:"1"}]),k=u("-1"),f=u("-1"),t=u({page:1,pageSize:10,itemCount:0}),c=u([]),v=r=>{r&&(f.value=r),_e({page:t.value.page,limit:t.value.pageSize,msgType:f.value==="-1"?null:Number(f.value),isRead:k.value==="-1"?null:Number(k.value)}).then(S=>{S.rspCode==="0000"&&(t.value.itemCount=S.count,c.value=S.rows)}).catch(S=>{window.console.log(S)})},E=r=>{t.value.page=r,v(f.value)},y=r=>{k.value=r,v(f.value)};z(()=>o.modelValue,r=>{r&&v()});const $=()=>{l("close")},w=()=>{Me({}).then(r=>{r.rspCode==="0000"&&(v(f.value),l("refreshUnRead"))}).catch(r=>{window.console.log(r)})},P=u(!1),i=u(),p=r=>{i.value=r,P.value=!0,Y(()=>{v(f.value),l("refreshUnRead")})};return D(()=>{a(),n=new MutationObserver(a),n.observe(document.documentElement,{attributes:!0,attributeFilter:["data-theme","class"]})}),W(()=>{n&&(n.disconnect(),n=null)}),(r,S)=>(N(),F(d(ne),{show:e.modelValue,"mask-closable":!1,style:{"min-width":"760px",height:"465px"}},{default:te(()=>[s("div",{class:U(["app-container",{"dark-overseas":m.value}])},[s("div",He,[s("div",Ze,M(d(_)("userAvatar.messageCenter",{defaultValue:"消息中心"})),1),s("div",{class:"user-avatar",onClick:$},[T(d(X),{width:"21",icon:m.value?d(q):d(H)},null,8,["icon"])])]),s("div",Je,[s("div",Ke,[s("div",Qe,[(N(!0),A(K,null,Q(d(x),h=>(N(),A("div",{key:h.value,class:U(["nav-item",{"active-nav-item":f.value===h.value}]),onClick:Z=>v(h.value)},M(h.label),11,ea))),128))]),s("div",aa,[T(d(ke),{value:k.value,options:d(C),to:!1,"onUpdate:value":y},null,8,["value","options"])])]),s("div",ta,[c.value.length===0?(N(),A("div",na,M(d(_)("appGlobal.noMessages",{defaultValue:"暂无消息"})),1)):(N(),A("div",sa,[(N(!0),A(K,null,Q(c.value,(h,Z)=>(N(),A("div",{key:Z,class:U(["notification-item",[h.isRead===1?"read":"unread"]]),onClick:ha=>p(h)},[s("div",oa,[s("div",ia,[$e(M(h?.title&&h.title.length>30?`${h?.title.slice(0,30)}...`:h?.title)+" ",1),h.isRead===0?(N(),A("div",ra)):G("",!0)]),s("div",ua,M(h.msgTime),1)])],10,la))),128))]))])]),s("div",da,[s("div",{class:"read-btn",onClick:w},M(d(_)("userAvatar.markAllAsRead",{defaultValue:"全部已读"})),1),T(d(Ce),{page:t.value.page,"onUpdate:page":S[0]||(S[0]=h=>t.value.page=h),"page-size":t.value.pageSize,"item-count":t.value.itemCount,onUpdatePage:E},null,8,["page","page-size","item-count"])]),T(je,{"model-value":P.value,"current-message":i.value,onClose:S[1]||(S[1]=h=>P.value=!1)},null,8,["model-value","current-message"])],2)]),_:1},8,["show"]))}}),Na=j(ca,[["__scopeId","data-v-bcec4236"]]),ma={key:0,class:"survey-content"},fa={class:"survey-title"},va={class:"content-preview collapsed"},pa=B({__name:"newMsgPop",props:{modelValue:{type:Boolean,default:!1},lastUnPopMsg:{type:Object,default:()=>{}}},emits:["close","msgInfo"],setup(e,{emit:l}){const o=e,m=Ne(),n=()=>{l("close")},a=()=>{l("msgInfo",o.lastUnPopMsg)};return D(()=>{}),W(()=>{}),(x,C)=>e.modelValue?(N(),A("div",ma,[s("div",{class:U(["user-avatar",{"dark-overseas-avatar":d(m)}]),onClick:n},[T(d(X),{width:d(m)?16:21,icon:d(m)?d(q):d(H)},null,8,["width","icon"])],2),s("div",fa,M(e.lastUnPopMsg.title.length>18?`${e.lastUnPopMsg.title.slice(0,18)}...`:e.lastUnPopMsg.title),1),s("div",va,M(e.lastUnPopMsg.content&&e.lastUnPopMsg.content.length>22?`${e.lastUnPopMsg.content.slice(0,18)}...`:e.lastUnPopMsg.content),1),s("div",{class:"expand-btn-box"},[s("div",{class:"expand-btn",onClick:a}," 展开 ")])])):G("",!0)}}),Sa=j(pa,[["__scopeId","data-v-458de016"]]);export{Ma as N,Na as a,H as d,je as m,Sa as n};
