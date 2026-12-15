import { theme, type ThemeConfig } from 'antd';

export type Appearance = 'dark' | 'light';
const storageKey = 'landppt-theme';

// static/js/shared/theme-init.js sets the attribute before paint; React keeps it in sync.
export function currentAppearance(): Appearance {
  return document.documentElement.dataset.theme === 'dark' ? 'dark' : 'light';
}

export function applyAppearance(mode: Appearance) {
  document.documentElement.dataset.theme = mode;
  try { localStorage.setItem(storageKey, mode); } catch { /* Keep the in-page choice only. */ }
}

export function storedAppearance(value: string | null): Appearance {
  return value === 'dark' ? 'dark' : 'light';
}

export const appearanceStorageKey = storageKey;

// Resolve the shared Jinja/native palette (design-tokens.css) for the active appearance.
export function buildTheme(mode: Appearance = currentAppearance()): ThemeConfig {
  const palette = getComputedStyle(document.documentElement);
  const color = (name: string) => palette.getPropertyValue(`--lp-${name}`).trim();
  const primary = color('primary') || (mode === 'dark' ? '#818cf8' : '#6265f0');
  const onPrimary = color('on-primary') || (mode === 'dark' ? '#0b1120' : '#ffffff');
  return {
    algorithm: mode === 'light' ? theme.defaultAlgorithm : theme.darkAlgorithm,
    cssVar: { key: 'landppt' },
    token: {
      colorPrimary: primary,
      colorInfo: color('info') || '#4b67ff',
      colorLink: color('info') || '#4b67ff',
      colorSuccess: color('success') || '#16a34a',
      colorWarning: color('accent') || '#d97706',
      colorError: color('danger') || '#d03050',
      colorSuccessBg: color('success-bg'),
      colorWarningBg: color('accent-bg'),
      colorErrorBg: color('danger-bg'),
      colorInfoBg: color('info-bg'),
      colorText: color('text'),
      colorTextSecondary: color('secondary'),
      colorTextTertiary: color('muted'),
      colorTextPlaceholder: color('muted'),
      colorTextDisabled: color('disabled'),
      colorBgLayout: color('bg'),
      colorBgContainer: color('surface'),
      colorBgElevated: color('elevated'),
      colorBorder: color('border'),
      colorBorderSecondary: color('border'),
      colorBgMask: color('mask'),
      colorTextLightSolid: onPrimary,
      fontSize: 14,
      borderRadius: 10,
      borderRadiusLG: 16,
      controlHeight: 34,
      controlHeightSM: 28,
      controlHeightLG: 40,
      motion: false,
      fontFamily: palette.getPropertyValue('--lp-font').trim(),
      boxShadow: '0 2px 8px rgba(0, 35, 255, 0.06)',
      boxShadowSecondary: '0 10px 30px rgba(15, 23, 42, 0.08)',
    },
    components: {
      Button: {
        fontWeight: 600,
        borderRadius: 12,
        contentFontSize: 13,
        paddingInline: 14,
        paddingInlineSM: 10,
        primaryColor: onPrimary,
        primaryShadow: '0 4px 14px rgba(99, 102, 241, 0.28)',
        defaultShadow: 'none',
        defaultHoverBg: color('hover'),
        defaultHoverBorderColor: primary,
        colorPrimary: primary,
        colorPrimaryHover: mode === 'dark' ? '#a5b4fc' : '#4f46e5',
        colorPrimaryActive: mode === 'dark' ? '#7b87eb' : '#4338ca',
      },
      Card: {
        borderRadiusLG: 16,
        headerBg: 'transparent',
        headerHeight: 46,
        headerHeightSM: 38,
        bodyPadding: 18,
        headerPadding: 18,
        headerFontSize: 15,
      },
      Input: {
        colorBgContainer: color('surface'),
        activeShadow: '0 0 0 3px rgba(99, 102, 241, 0.14)',
        activeBorderColor: primary,
        hoverBorderColor: color('border-strong'),
      },
      Select: {
        optionSelectedBg: color('hover'),
        optionSelectedColor: color('text'),
        optionActiveBg: color('hover'),
        controlItemBgActiveHover: color('border'),
        activeBorderColor: primary,
        activeOutlineColor: 'rgba(99, 102, 241, 0.14)',
      },
      Segmented: {
        trackBg: color('hover'),
        itemSelectedBg: color('surface'),
        itemSelectedColor: primary,
      },
      Tabs: {
        horizontalItemGutter: 22,
        horizontalItemPadding: '10px 0',
        titleFontSize: 14,
      },
      Modal: { contentBg: color('surface'), headerBg: color('surface') },
      Drawer: { colorBgElevated: color('surface') },
      Tooltip: { colorBgSpotlight: color('surface'), colorTextLightSolid: color('text') },
    },
  };
}
