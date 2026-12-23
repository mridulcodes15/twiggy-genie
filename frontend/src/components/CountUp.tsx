"use client";
/** A price that counts to its new value instead of jumping. */
import { animate, useReducedMotion } from "motion/react";
import { useEffect, useRef, useState } from "react";
import { rupees } from "@/lib/cartMath";

export function CountUp({ value, from = value }: { value: number; from?: number }) {
  const element = useRef<HTMLSpanElement>(null);
  const shown = useRef(from); // the number on screen right now
  const [first] = useState(() => rupees(from)); // React writes only the first text, the animation does the rest
  const calm = useReducedMotion();

  useEffect(() => {
    const counting = animate(shown.current, value, {
      duration: calm ? 0 : 0.35,
      onUpdate: (now) => {
        shown.current = now;
        if (element.current) element.current.textContent = rupees(now);
      },
    });
    return () => counting.stop();
  }, [value, calm]);

  return <span ref={element} className="numbers">{first}</span>;
}
