import { useAnimate, useReducedMotion } from "motion/react";
import { useEffect } from "react";

/** Makes an element pulse once each time `count` goes up. Put the returned ref on the element. */
export function usePulse<T extends HTMLElement>(count: number, size: number) {
  const [ref, animate] = useAnimate<T>();
  const calm = useReducedMotion();
  useEffect(() => {
    if (count > 0 && !calm) animate(ref.current, { scale: [1, size, 1] }, { duration: 0.35 });
  }, [count, size, calm, animate, ref]);
  return ref;
}
