"use client";
/** Voice for React components. The browser remembers whether Genie is muted, also after a reload. */
import { useEffect, useState } from "react";
import { browserEngine, Voice, type OnHeard } from "./voice";

const MUTED = "genie-muted";

export function useVoice() {
  const [voice] = useState(() => new Voice(browserEngine(), localStorage.getItem(MUTED) === "yes"));
  const [state, setState] = useState(voice.state);

  useEffect(() => {
    voice.onChange = setState;
    // Another tab or app is in front now. Nobody expects an open microphone or a voice from here.
    const hidden = () => {
      if (document.hidden) voice.stop();
    };
    document.addEventListener("visibilitychange", hidden);
    return () => {
      document.removeEventListener("visibilitychange", hidden);
      voice.stop();
      voice.onChange = null;
    };
  }, [voice]);

  return {
    ...state,
    listen: (onHeard: OnHeard) => voice.listen(onHeard),
    finish: () => voice.finish(),
    stop: () => voice.stop(),
    read(text: string) {
      if (!document.hidden) voice.read(text);
    },
    toggleMute() {
      localStorage.setItem(MUTED, state.muted ? "no" : "yes");
      voice.mute(!state.muted);
    },
  };
}
