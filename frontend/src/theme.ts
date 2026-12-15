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
      fontSize: 15,
      borderRadius: 12,
      borderRadiusLG: 18,
      controlHeight: 40,
      controlHeightSM: 32,
      controlHeightLG: 46,
      motion: false,
      fontFamily: palette.getPropertyValue('--lp-font').trim(),
      boxShadow: '0 2px 8px rgba(0, 35, 255, 0.06)',
      boxShadowSecondary: '0 10px 30px rgba(15, 23, 42, 0.08)',
    },
    components: {
      Button: {
        fontWeight: 600,
        borderRadius: 12,
        contentFontSize: 14.5,
        paddingInline: 18,
        paddingInlineSM: 12,
        primaryColor: onPrimary,
        primaryShadow: '0 6px 18px rgba(99, 102, 241, 0.3)',
        defaultShadow: 'none',
        defaultHoverBg: color('hover'),
        defaultHoverBorderColor: primary,
        colorPrimary: primary,
        colorPrimaryHover: mode === 'dark' ? '#a5b4fc' : '#4f46e5',
        colorPrimaryActive: mode === 'dark' ? '#7b87eb' : '#4338ca',
      },
      Card: {
        borderRadiusLG: 20,
        headerBg: 'transparent',
        headerHeight: 50,
        headerHeightSM: 42,
        bodyPadding: 22,
        headerPadding: 22,
        headerFontSize: 16,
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
        horizontalItemGutter: 26,
        horizontalItemPadding: '12px 0',
        titleFontSize: 15.5,
      },
      Modal: { contentBg: color('surface'), headerBg: color('surface') },
      Drawer: { colorBgElevated: color('surface') },
      Tooltip: { colorBgSpotlight: color('surface'), colorTextLightSolid: color('text') },
    },
  };
}
