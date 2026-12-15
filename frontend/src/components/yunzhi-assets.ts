import { createElement } from 'react';

const V = '20261215-yunzhi-v4';
const base = (name: string) => `/static/images/yunzhi/${name}.webp?v=${V}`;
const icon = (name: string) => `/static/images/yunzhi/icons/${name}.webp?v=${V}`;
const bg = (name: string) => `/static/images/yunzhi/bg/${name}.webp?v=${V}`;

/** 13 Nano Banana 3D glassmorphic square covers & deck backdrop */
export const YUNZHI_ASSETS = {
  modeTopic: base('mode-topic'),
  modeImage2k: base('mode-image2k'),
  modeTextbook: base('mode-textbook'),
  modeDocument: base('mode-document'),
  modePptx: base('mode-pptx'),
  modeVideo: base('mode-video'),
  paramSmart: base('param-smart'),
  paramConcise: base('param-concise'),
  paramVisual: base('param-visual'),
  customPhoto: base('custom-photo'),
  customVideo: base('custom-video'),
  customVoice: base('custom-voice'),
  coverDefaultDeck: base('cover-default-deck'),
} as const;

/** 64 transparent RGBA vector-glass icons split from 4x (4x4) 2K gpt-image-2.6 sheets */
export const YUNZHI_ICONS = {
  // Navigation & Core (16)
  navWorkspace: icon('nav-workspace'),
  navCreate: icon('nav-create'),
  navVideo: icon('nav-video'),
  navAvatars: icon('nav-avatars'),
  navVoices: icon('nav-voices'),
  navTemplates: icon('nav-templates'),
  navDecks: icon('nav-decks'),
  navVideos: icon('nav-videos'),
  navCustom: icon('nav-custom'),
  navTextbooks: icon('nav-textbooks'),
  navShare: icon('nav-share'),
  navCredits: icon('nav-credits'),
  navSettings: icon('nav-settings'),
  navSearch: icon('nav-search'),
  navNotify: icon('nav-notify'),
  navAdmin: icon('nav-admin'),

  // Wizard, Parameters & Styles (16)
  wizSmart: icon('wiz-smart'),
  wizConcise: icon('wiz-concise'),
  wizDetailed: icon('wiz-detailed'),
  wizKeynote: icon('wiz-keynote'),
  wizEditorial: icon('wiz-editorial'),
  wizDiagram: icon('wiz-diagram'),
  wizCustomStyle: icon('wiz-custom-style'),
  wizFreeform: icon('wiz-freeform'),
  wizPackage: icon('wiz-package'),
  wizResearch: icon('wiz-research'),
  wizOutline: icon('wiz-outline'),
  wizTemplate: icon('wiz-template'),
  wizUpload: icon('wiz-upload'),
  wizUrl: icon('wiz-url'),
  wizAiChat: icon('wiz-ai-chat'),
  wizUnattended: icon('wiz-unattended'),

  // Modules & Tools (16)
  modTextbookFast: icon('mod-textbook-fast'),
  modTextbookMineru: icon('mod-textbook-mineru'),
  modChapterSplit: icon('mod-chapter-split'),
  modRecover: icon('mod-recover'),
  modImageGallery: icon('mod-image-gallery'),
  modProjectSources: icon('mod-project-sources'),
  modExports: icon('mod-exports'),
  mod2kRedraw: icon('mod-2k-redraw'),
  modPointer: icon('mod-pointer'),
  modWatermark: icon('mod-watermark'),
  modGreenscreen: icon('mod-greenscreen'),
  modAudition: icon('mod-audition'),
  modFavorite: icon('mod-favorite'),
  modFolder: icon('mod-folder'),
  modPptVideo: icon('mod-ppt-video'),
  modInteractive: icon('mod-interactive'),

  // Industry Scenes & Actions (16)
  sceneEducation: icon('scene-education'),
  sceneBusiness: icon('scene-business'),
  sceneTech: icon('scene-tech'),
  sceneMedical: icon('scene-medical'),
  sceneFinance: icon('scene-finance'),
  sceneMarketing: icon('scene-marketing'),
  sceneReport: icon('scene-report'),
  sceneTraining: icon('scene-training'),
  actAiMagic: icon('act-ai-magic'),
  actPreview: icon('act-preview'),
  actEdit: icon('act-edit'),
  actExportPptx: icon('act-export-pptx'),
  actExportPdf: icon('act-export-pdf'),
  actExportVideo: icon('act-export-video'),
  actCopyLink: icon('act-copy-link'),
  actRefresh: icon('act-refresh'),
} as const;

/** 11 bespoke 2K widescreen module hero & atmospheric backgrounds via gpt-image-2.6 */
export const YUNZHI_BG = {
  wizardAmbient: bg('bg-wizard-ambient'),
  modulePpt: bg('bg-module-ppt'),
  moduleVideo: bg('bg-module-video'),
  moduleAvatar: bg('bg-module-avatar'),
  moduleTextbook: bg('bg-module-textbook'),
  moduleImage2k: bg('bg-module-image2k'),
  moduleShare: bg('bg-module-share'),
  moduleTemplates: bg('bg-module-templates'),
  moduleCustom: bg('bg-module-custom'),
  moduleVoices: bg('bg-module-voices'),
  emptyStudio: bg('bg-empty-studio'),
} as const;

export function YunzhiIcon({
  src,
  size = 22,
  className = '',
}: {
  src: string;
  size?: number;
  className?: string;
}) {
  return createElement('img', {
    src,
    alt: '',
    'aria-hidden': true,
    width: size,
    height: size,
    loading: 'lazy',
    decoding: 'async',
    className: `ac-vec-icon${className ? ' ' + className : ''}`,
    style: { width: size, height: size },
  });
}
