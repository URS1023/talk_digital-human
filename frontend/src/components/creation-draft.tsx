import { createContext, useContext, useRef, useState, type MutableRefObject, type ReactNode, type Dispatch, type SetStateAction } from 'react';
import type { ApiData } from '../api';
import type { ChatTurn } from './creation-assistant';

// The two requests can finish while the user is on the previous wizard step.
// Share the original promises so revisiting the step never issues a second POST.
export type ImageSubmission = {
  project: Promise<{ id: string }>;
  outline?: Promise<unknown>;
};
export type ImageDraft = {
  entry: string;
  title: string; notes: string;
  options?: {
    source: 'idea' | 'outline' | 'descriptions'; pages: number; style: string; detail: string;
    ratio: string; resolution: string; language: string; extraStyle: string; advanced: boolean;
  };
  submission?: ImageSubmission;
};
type Draft = {
  fields?: ApiData; files: File[]; sourceTab: string; locked: boolean;
  chat?: ChatTurn[]; chatOpen?: boolean; image?: ImageDraft;
};
type Feedback = { pending: boolean; error: string; redirect: string };
type CreationSession = { draft: MutableRefObject<Draft>; feedback: Feedback; setFeedback: Dispatch<SetStateAction<Feedback>> };
const Context = createContext<CreationSession | null>(null);

// Memory only: the app keys this provider by account and role. Ordinary page
// navigation keeps the draft, while logout/account changes discard it.
export function CreationDraftProvider({ children }: { children: ReactNode }) {
  const draft = useRef<Draft>({ files: [], sourceTab: 'manual', locked: false });
  const [feedback, setFeedback] = useState<Feedback>({ pending: false, error: '', redirect: '' });
  return <Context.Provider value={{ draft, feedback, setFeedback }}>{children}</Context.Provider>;
}

export function useCreationDraft() {
  const session = useContext(Context);
  if (!session) throw new Error('Creation session is unavailable');
  return session;
}
