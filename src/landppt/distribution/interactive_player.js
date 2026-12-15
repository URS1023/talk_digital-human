(() => {
  'use strict';
  const slides = DATA.slides || [];
  const element = id => document.getElementById(id);
  const stage = element('stage'), mount = element('slideMount'), overlay = element('wmOverlay');
  const pointer = element('pointerNode'), caption = element('captionBar'), counter = element('pageCounter');
  const prev = element('btnPrev'), next = element('btnNext'), play = element('btnPlay');
  const status = element('audioStatus'), progress = element('progress'), directory = element('thumbList');
  const supportsSpeech = 'speechSynthesis' in window && 'SpeechSynthesisUtterance' in window;
  let current = 0, generation = 0, playing = false, finished = false;
  let track = null, utterance = null, frame = null, progressRatio = 0, clauses = [];

  function drawShape() {
    const shape = DATA.pointer_shape;
    const geometry = {
      hand: '<path d="M5 2 L14 19 L10 21 L4 22 L11 28 L20 28 L26 23 L29 15 L23 4 L20 5 L23 11 L18 5 L15 6 L18 12 L12 6 L9 7 L14 15 L7 2 Z"/>',
      arrow: '<polygon points="3,3 28,13 17,18 11,29"/>',
      dot: '<circle cx="16" cy="16" r="10" fill="#e5445e" stroke="white"/>',
      diamond: '<polygon points="16,2 29,16 16,30 3,16"/>',
      pin: '<path d="M16 30Q5 17 5 12A11 11 0 0 1 27 12Q27 17 16 30Z"/><circle cx="16" cy="12" r="4" fill="#4857b0"/>',
      crosshair: '<path d="M13 2H19V13H30V19H19V30H13V19H2V13H13Z"/>',
    };
    pointer.innerHTML = '<svg width="38" height="38" viewBox="0 0 32 32" fill="white" stroke="#17243e" stroke-width="2" stroke-linejoin="round">' +
      (geometry[shape] || geometry.hand) + '</svg>';
    pointer.dataset.shape = shape || 'hand';
    pointer.style.marginLeft = ['arrow', 'hand'].includes(shape) ? '-4px' : '-19px';
    pointer.style.marginTop = shape === 'pin' ? '-34px' : ['arrow', 'hand'].includes(shape) ? '-4px' : '-19px';
  }

  function sync(ratio, seconds = 0) {
    const slide = slides[current];
    progressRatio = Math.max(0, Math.min(1, ratio || 0));
    progress.value = progressRatio;
    const cues = slide.cues || [];
    const exact = cues.find(cue => cue.start_ms <= seconds * 1000 && seconds * 1000 < cue.end_ms);
    const clause = clauses.find(part => part.end > progressRatio) || clauses[clauses.length - 1];
    caption.textContent = exact?.text || clause?.text || slide.title || '本页没有讲稿';
    const actions = slide.actions || [];
    const action = actions.find(a => a.end > progressRatio) || actions[actions.length - 1];
    pointer.hidden = !DATA.pointer_enabled || !action;
    if (!pointer.hidden) {
      pointer.style.transform = 'translate(' + stage.clientWidth * action.x + 'px,' + stage.clientHeight * action.y + 'px)';
    }
  }

  function stop() {
    generation++;
    playing = false;
    finished = false;
    cancelAnimationFrame(frame);
    if (track) {
      track.onended = track.onerror = track.ontimeupdate = null;
      track.pause();
      track.removeAttribute('src');
      track.load();
      track.remove();
      track = null;
    }
    if (utterance) {
      window.speechSynthesis.cancel();
      utterance = null;
    }
  }

  function complete(id) {
    if (id !== generation || !playing) return;
    if (current < slides.length - 1) return go(current + 1, true);
    stop();
    sync(1);
    finished = true;
    play.textContent = '重新播放';
    status.textContent = '讲解已结束';
  }

  function failed(id) {
    if (id !== generation) return;
    stop();
    status.textContent = '无法播放本页讲解，请重试或手动翻页。';
    play.textContent = '重试播放';
    caption.textContent = slides[current].script || slides[current].title;
  }

  function start() {
    const slide = slides[current];
    const id = generation;
    playing = true;
    play.textContent = '暂停';
    if (slide.audio_url) {
      status.textContent = '原始配音';
      if (!track) {
        track = document.createElement('audio');
        track.preload = 'metadata';
        track.src = slide.audio_url;
        element('playback').appendChild(track);
        track.onended = () => complete(id);
        track.onerror = () => failed(id);
        track.ontimeupdate = () => {
          if (id === generation && playing && track.duration > 0) sync(track.currentTime / track.duration, track.currentTime);
        };
      }
      track.play().catch(() => { if (playing) failed(id); });
    } else if (slide.script && supportsSpeech) {
      status.textContent = '设备朗读 · 无录音';
      if (utterance) return window.speechSynthesis.resume();
      utterance = new SpeechSynthesisUtterance(slide.script);
      utterance.lang = slide.language === 'en' ? 'en-US' : 'zh-CN';
      utterance.onboundary = e => {
        if (id === generation && playing) sync(e.charIndex / Math.max(1, slide.script.length));
      };
      utterance.onend = () => complete(id);
      utterance.onerror = () => failed(id);
      window.speechSynthesis.speak(utterance);
    } else {
      status.textContent = '仅翻页 · 本页没有可用语音';
      const started = performance.now() - progressRatio * 6000;
      const tick = now => {
        if (!playing || id !== generation) return;
        sync((now - started) / 6000);
        if (progressRatio >= 1) return complete(id);
        frame = requestAnimationFrame(tick);
      };
      frame = requestAnimationFrame(tick);
    }
  }

  function resize() {
    const iframe = mount.querySelector('iframe');
    if (iframe) iframe.style.transform = 'scale(' + stage.clientWidth / 1280 + ')';
    sync(progressRatio, track?.currentTime || 0);
  }

  function go(index, auto = false) {
    if (!slides[index]) return;
    stop();
    current = index;
    const slide = slides[current];
    const script = slide.script || '';
    let offset = 0;
    clauses = (script.match(/[^。！？；.!?\n]+[。！？；.!?\n]*/gu) || []).map(text => {
      offset += text.length;
      return { end: offset / script.length, text };
    });
    counter.textContent = (index + 1) + ' / ' + slides.length;
    prev.disabled = index === 0;
    next.disabled = index === slides.length - 1;
    mount.replaceChildren();
    overlay.hidden = !!slide.image_url;
    if (slide.image_url) {
      const img = document.createElement('img');
      img.className = 'slide-img';
      img.alt = slide.title || '';
      img.src = slide.image_url;
      mount.appendChild(img);
    } else {
      const iframe = document.createElement('iframe');
      iframe.className = 'slide-frame';
      iframe.title = slide.title || '课件页';
      iframe.setAttribute('sandbox', '');
      iframe.setAttribute('referrerpolicy', 'no-referrer');
      iframe.srcdoc = slide.html || '<p>暂无页面内容</p>';
      mount.appendChild(iframe);
    }
    Array.from(directory.children).forEach((button, i) => {
      button.classList.toggle('active', i === current);
      button.setAttribute('aria-current', i === current ? 'page' : 'false');
    });
    const active = directory.children[index];
    if (active.offsetTop < directory.scrollTop || active.offsetTop + active.offsetHeight > directory.scrollTop + directory.clientHeight) {
      directory.scrollTop = active.offsetTop;
    }
    status.textContent = slide.audio_url ? '原始配音' : script && supportsSpeech ? '设备朗读 · 无录音' : '仅翻页 · 本页没有可用语音';
    play.textContent = slide.audio_url ? '播放讲解' : script && supportsSpeech ? '设备朗读' : '自动翻页';
    progressRatio = 0;
    resize();
    if (auto) start();
  }

  play.onclick = () => {
    if (finished) return go(0, true);
    if (!playing) return start();
    playing = false;
    if (track) track.pause();
    if (utterance) window.speechSynthesis.pause();
    cancelAnimationFrame(frame);
    play.textContent = '继续播放';
  };
  prev.onclick = () => go(current - 1);
  next.onclick = () => go(current + 1);
  window.addEventListener('keydown', e => {
    if (e.key === 'ArrowRight' || e.key === 'PageDown') { e.preventDefault(); go(current + 1); }
    if (e.key === 'ArrowLeft' || e.key === 'PageUp') { e.preventDefault(); go(current - 1); }
  });
  window.addEventListener('resize', resize);
  window.addEventListener('pagehide', stop);
  if (DATA.watermark?.enabled && DATA.watermark.preview_url) {
    overlay.style.backgroundImage = 'url("' + DATA.watermark.preview_url + '")';
    overlay.style.backgroundSize = '100% 100%';
  }
  slides.forEach((slide, i) => {
    const button = document.createElement('button');
    button.className = 'thumb';
    const index = document.createElement('span');
    index.className = 'thumb-idx';
    index.textContent = String(i + 1);
    const name = document.createElement('span');
    name.className = 'thumb-title';
    name.textContent = slide.title || '第 ' + (i + 1) + ' 页';
    button.append(index, name);
    button.onclick = () => go(i);
    directory.appendChild(button);
  });
  drawShape();
  if (slides.length) go(0);
  else { play.disabled = true; caption.textContent = '没有可查看的课件页。'; }
})();
