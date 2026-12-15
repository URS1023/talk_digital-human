import type { BananaPageItem } from '../../components/banana-slides/types';

export type StageProps = {
  pages: BananaPageItem[];
  busyAction: string;
  refine: (text: string) => Promise<boolean>;
  handleGenerateDescriptions: () => Promise<void>;
  handleStartDeckGeneration: (onlyMissing?: boolean) => Promise<void>;
  handleInlinePagePatch: (page: string, patch: Record<string, unknown>) => Promise<boolean>;
};
