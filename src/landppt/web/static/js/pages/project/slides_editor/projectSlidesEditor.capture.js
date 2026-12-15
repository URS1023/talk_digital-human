// Shared screenshot support. Keep the renderer local and scoped to its document;
// a hidden editor iframe has a 0x0 viewport in continuous/code view.
const html2CanvasLoads = new WeakMap();

function loadHtml2Canvas(targetWindow = window) {
    if (typeof targetWindow.html2canvas === 'function') return Promise.resolve(targetWindow.html2canvas);
    const doc = targetWindow.document;
    if (html2CanvasLoads.has(doc)) return html2CanvasLoads.get(doc);
    const pending = new Promise((resolve, reject) => {
        const script = doc.createElement('script');
        let settled = false;
        const finish = (error) => {
            if (settled) return;
            settled = true;
            clearTimeout(timer);
            script.remove();
            if (error) reject(error);
            else resolve(targetWindow.html2canvas);
        };
        const timer = setTimeout(() => finish(new Error('截图组件加载超时，请重试')), 8000);
        script.src = new URL('/static/js/vendor/html2canvas-1.4.1.min.js', window.location.origin).href;
        script.onload = () => finish(typeof targetWindow.html2canvas === 'function' ? null : new Error('截图组件加载失败，请重试'));
        script.onerror = () => finish(new Error('截图组件加载失败，请重试'));
        (doc.head || doc.documentElement).appendChild(script);
    }).catch(error => { html2CanvasLoads.delete(doc); throw error; });
    html2CanvasLoads.set(doc, pending);
    return pending;
}

function waitForCaptureLoad(frame) {
    return new Promise(resolve => {
        const done = () => { clearTimeout(timer); frame.removeEventListener('load', done); resolve(); };
        const timer = setTimeout(done, 2500);
        frame.addEventListener('load', done, { once: true });
    });
}

async function withSlideCaptureFrame(index, capture, fixedSource) {
    const mainFrame = document.getElementById('slideFrame');
    const continuousFrame = document.querySelector(`.continuous-slide[data-slide-index="${index}"] iframe`);
    // A frame hidden after it was shown keeps its old innerWidth/innerHeight,
    // so also require it to have a layout box.
    const rendered = frame => frame && frame.getClientRects().length > 0
        && frame.contentWindow?.innerWidth > 0 && frame.contentWindow?.innerHeight > 0;
    let frame = rendered(continuousFrame) ? continuousFrame : mainFrame;
    let temporary = false;
    try {
        if (fixedSource || !rendered(frame)) {
            // The hidden main iframe may still contain the previously selected
            // page until its scheduled preview update runs.
            const source = fixedSource || slidesData[index]?.html_content;
            const html = source ? prepareHtmlForPreview(source) : mainFrame?.getAttribute('srcdoc');
            if (!html) throw new Error('当前页尚未就绪，请稍后重试');
            frame = document.createElement('iframe');
            temporary = true;
            frame.dataset.slideCapture = 'true';
            frame.setAttribute('aria-hidden', 'true');
            frame.tabIndex = -1;
            // Offscreen rather than display:none: the browser must perform layout.
            frame.style.cssText = 'position:fixed;left:-10000px;top:0;width:1280px;height:720px;border:0;pointer-events:none;color-scheme:light';
            const loaded = waitForCaptureLoad(frame);
            frame.srcdoc = html;
            document.body.appendChild(frame);
            await loaded;
        } else if (frame.contentDocument?.readyState !== 'complete') {
            await waitForCaptureLoad(frame);
        }
        const doc = frame.contentDocument;
        if (!doc?.body || !rendered(frame)) throw new Error('当前页尚未就绪，请稍后重试');
        const ready = [doc.fonts?.ready, ...Array.from(doc.images).filter(image => !image.complete).map(image => image.decode().catch(() => {}))];
        let timer;
        try {
            await Promise.race([Promise.allSettled(ready), new Promise(resolve => { timer = setTimeout(resolve, 1500); })]);
        } finally { clearTimeout(timer); }
        const renderer = await loadHtml2Canvas(frame.contentWindow);
        if ((!fixedSource && currentSlideIndex !== index) || doc !== frame.contentDocument) throw new Error('页面已切换，请重新尝试截图');
        const result = await capture(renderer, doc);
        if ((!fixedSource && currentSlideIndex !== index) || doc !== frame.contentDocument) throw new Error('页面已切换，请重新尝试截图');
        return result;
    } finally {
        if (temporary) frame?.remove();
    }
}


// Measure the same rendered document sent to the vision model. Look only at
// visible text blocks so decorative backgrounds and nested cards do not collide.
function inspectRenderedPage(doc) {
    const issues = new Set();
    const blocks = [...doc.querySelectorAll('h1,h2,h3,h4,p,li,td,svg text,[data-role="title"],div,span')]
        .filter(el => [...el.childNodes].some(n => n.nodeType === 3 && n.textContent.trim()))
        .map(el => ({ el, rect: el.getBoundingClientRect(), css: doc.defaultView.getComputedStyle(el) }))
        .filter(({rect, css}) => rect.width && rect.height && css.visibility !== 'hidden' && Number(css.opacity) > 0)
        .slice(0, 180);
    for (const [index, {el, rect: r, css}] of blocks.entries()) {
        if (r.right > 1284 || r.bottom > 724 || r.x < -4 || r.y < -4 ||
            (css.overflow === 'hidden' && (el.scrollHeight > el.clientHeight + 3 || el.scrollWidth > el.clientWidth + 3))) issues.add('overflow');
        for (const {el: other, rect: o} of blocks.slice(index + 1)) {
            if (el.contains(other) || other.contains(el)) continue;
            const overlap = Math.max(0, Math.min(r.right, o.right) - Math.max(r.left, o.left))
                * Math.max(0, Math.min(r.bottom, o.bottom) - Math.max(r.top, o.top));
            if (overlap > .28 * Math.min(r.width * r.height, o.width * o.height)) issues.add('overlap');
        }
    }
    if (blocks.length >= 3 && !doc.querySelector('img,svg,video,canvas')) {
        const ys = blocks.flatMap(({rect}) => [rect.top, rect.bottom]);
        if (Math.max(...ys) - Math.min(...ys) < 175) issues.add('whitespace');
    }
    const cards = [...doc.querySelectorAll('.card,[class*="-card"],article')].slice(0, 40);
    for (const el of cards) {
        const sibling = el.nextElementSibling;
        if (!cards.includes(sibling)) continue;
        const a = el.getBoundingClientRect(), b = sibling.getBoundingClientRect();
        if (a.right <= b.left && Math.abs(a.top - b.top) > 6 && Math.abs(a.top - b.top) < 38 &&
            Math.abs(a.width - b.width) < 8 && Math.abs(a.height - b.height) < 8) issues.add('alignment');
    }
    return [...issues];
}
