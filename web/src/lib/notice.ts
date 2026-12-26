/** A short message at the bottom of the screen, optionally with one action such as "Undo". */
export type NoticeAction = { label: string; run: () => void };
export type Notify = (message: string, action?: NoticeAction) => void;
