const f=async(a,s=!1)=>{const r=()=>a.viewBox?`<defs>
            <filter id="shadow-${a.id}" shadowPadding="${a.shadowPadding}" x="${-(a.shadowVague||0)*2}" y="${-(a.shadowVague||0)*2}" width="${a.viewBox[0]+(a.shadowPadding||0)*2}" height="${a.viewBox[1]+(a.shadowPadding||0)*2}">
              <feGaussianBlur in="SourceAlpha" stdDeviation="${a.shadowVague}" result="blur" />
              <feOffset dx="${a.shadowRow}" dy="${a.shadowColumn}" result="offset-blur" />
              <feFlood flood-color="${a.shadowColor}" flood-opacity="${a.shadowAlpha}" result="color" />
              <feComposite in="color" in2="offset-blur" operator="in" result="colored-blur" />
              <feMerge>
                <feMergeNode in="colored-blur" />
                <feMergeNode in="SourceGraphic" />
              </feMerge>
            </filter>
          </defs>`:"",d=()=>`<defs>
            <linearGradient id="shapeImgId" x1="0%" y1="0%" x2="0%" y2="100%" gradientTransform="rotate(${a.gradientRotate||0}, 0.5, 0.5)">
              <stop offset="0%" stop-opacity="${a.gradientOpacity?a.gradientOpacity[0]:1}" stop-color="${a.gradientColor[0]}" />
              <stop offset="100%" stop-opacity="${a.gradientOpacity?a.gradientOpacity[1]:1}" stop-color="${a.gradientColor[1]}" />
            </linearGradient>
          </defs>`,t=()=>`<defs>
            <radialGradient id="shapeImgId" cx="50%" cy="50%" r="100%" fx="50%" fy="50%">
              <stop offset="0%" stop-opacity="${a.gradientOpacity?a.gradientOpacity[0]:1}" stop-color="${a.gradientColor[0]}" />
              <stop offset="100%" stop-opacity="${a.gradientOpacity?a.gradientOpacity[1]:1}" stop-color="${a.gradientColor[1]}" />
            </radialGradient>
          </defs>`,i=o=>o==="image"||o==="gradient"?"url(#shapeImgId)":a.fillColor;if(!s&&!a.fillImgUrl)return a.viewBox?`<svg class="shape-svg" xmlns="http://www.w3.org/2000/svg" preserveAspectRatio="none" viewBox="0 0 ${a.viewBox[0]+(a.shadowPadding||0)*2} ${a.viewBox[1]+(a.shadowPadding||0)*2}">
          ${a.isShadow?r():""}
          ${a.fillType==="gradient"&&a.gradientType==="linear"?d():""}
          ${a.fillType==="gradient"&&a.gradientType==="radial"?t():""}
          <g transform="translate(${(a.shadowVague||0)*2}, ${(a.shadowVague||0)*2})">
          <path
            class="shape-path"
            vector-effect="non-scaling-stroke"
            stroke-linecap="butt"
            stroke-miterlimit="8"
            d="${a.path}"
            fill="${i(a.fillType)}"
            ${a.transform?`transform="${a.transform}"`:""}
            ${a.isShadow?`filter="url(#shadow-${a.id})"`:""}
          />
          </g>
        </svg>`:"";{const o=async()=>`<defs>
            <pattern id="shapeImgId" x="0" y="0" width="100%" height="100%">
              <image x="0" y="0" width="100%" height="100%" preserveAspectRatio="xMidYMid slice" href="${a.fillImgUrl}" />
            </pattern>
          </defs>`;return a.viewBox?`<svg class="shape-svg" xmlns="http://www.w3.org/2000/svg" preserveAspectRatio="none" viewBox="0 0 ${a.viewBox[0]+(a.shadowPadding||0)*2} ${a.viewBox[1]+(a.shadowPadding||0)*2}">
          ${a.isShadow?r():""}
          ${a.fillType==="image"?await o():""}
          <g transform="translate(${(a.shadowVague||0)*2}, ${(a.shadowVague||0)*2})">
          <path
            class="shape-path"
            vector-effect="non-scaling-stroke"
            stroke-linecap="butt"
            stroke-miterlimit="8"
            d="${a.path}"
            fill="${i(a.fillType)}"
            ${a.transform?`transform="${a.transform}"`:""}
            ${a.isShadow?`filter="url(#shadow-${a.id})"`:""}
          />
          </g>
        </svg>`:""}};export{f as g};
