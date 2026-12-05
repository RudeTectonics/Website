/**
 * NARRATION — supplied by the owner. Do not write replacement narration (DESIGN_BIBLE §4, §13).
 *
 * When the approved narration arrives:
 *   1. place the audio in app/public/audio/narration/ (MP3 or WAV)
 *   2. add a track below with its caption cues (seconds from track start)
 *   3. the opening sequence plays `opening` automatically when sound is enabled; captions
 *      and the transcript are generated from the cues.
 */
export interface Cue {
  start: number;
  end: number;
  text: string;
}

export interface NarrationTrack {
  id: string;
  src: string;
  cues: Cue[];
}

export const NARRATION: Record<string, NarrationTrack | undefined> = {
  opening: undefined,
};
