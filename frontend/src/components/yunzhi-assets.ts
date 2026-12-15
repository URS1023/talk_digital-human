const V = '20261215-yunzhi-v3';
const img = (name: string) => `/static/images/yunzhi/${name}.webp?v=${V}`;

export const YUNZHI_ASSETS = {
  modeTopic: img('mode-topic'),
  modeImage2k: img('mode-image2k'),
  modeTextbook: img('mode-textbook'),
  modeDocument: img('mode-document'),
  modePptx: img('mode-pptx'),
  modeVideo: img('mode-video'),
  paramSmart: img('param-smart'),
  paramConcise: img('param-concise'),
  paramVisual: img('param-visual'),
  customPhoto: img('custom-photo'),
  customVideo: img('custom-video'),
  customVoice: img('custom-voice'),
  coverDefaultDeck: img('cover-default-deck'),
} as const;
