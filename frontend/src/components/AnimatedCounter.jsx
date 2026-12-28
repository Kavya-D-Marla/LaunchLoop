import { useEffect, useState } from "react";
import { animate } from "motion/react";

export default function AnimatedCounter({ value = 0, suffix = "", decimals = 0, duration = 0.7 }) {
  const [displayValue, setDisplayValue] = useState(0);

  useEffect(() => {
    const target = Number(value) || 0;
    const controls = animate(0, target, {
      duration,
      ease: [0.22, 1, 0.36, 1],
      onUpdate: (latest) => setDisplayValue(latest),
    });
    return () => controls.stop();
  }, [value, duration]);

  const formatted =
    decimals > 0 ? displayValue.toFixed(decimals) : Math.round(displayValue).toLocaleString();

  return (
    <span>
      {formatted}
      {suffix}
    </span>
  );
}
