/**
 * All pictures in the app, drawn in code. The dataset has no photos.
 * Each cuisine has a colour and a pattern. Each dish is a plate seen from above, put on that pattern.
 */
import { useId } from "react";

// ---------- Cuisines ----------

const CUISINES: Record<string, { color: string; line: string; pattern: string }> = {
  // `pattern` is one 24 x 24 tile that repeats.
  "North Indian": { color: "#f3b68f", line: "#dd9264", pattern: "M12 2 22 12 12 22 2 12Z M12 8 16 12 12 16 8 12Z" }, // jaali
  "South Indian": { color: "#b4d3a2", line: "#8db878", pattern: "M12 0C18 6 18 18 12 24C6 18 6 6 12 0Z M0 12C6 6 18 6 24 12C18 18 6 18 0 12Z" }, // kolam
  Chinese: { color: "#f2a7a0", line: "#dd8279", pattern: "M0 18A12 12 0 0 1 24 18 M5 18A7 7 0 0 1 19 18 M9.5 18A2.5 2.5 0 0 1 14.5 18" }, // waves
  Desserts: { color: "#e8b7d2", line: "#d18fb4", pattern: "M12 5V19 M5 12H19 M7 7 17 17 M17 7 7 17" }, // stars
  Biryani: { color: "#f2d183", line: "#d9ab4b", pattern: "M0 24V14Q0 8 12 2Q24 8 24 14V24 M7 24V16Q7 12 12 9Q17 12 17 16V24" }, // arches
  "Street Food": { color: "#c6b9e4", line: "#a493cf", pattern: "M4 0V24 M12 0V24 M16 0V24" }, // awning stripes
  Healthy: { color: "#9ed2c6", line: "#70b3a4", pattern: "M4 20Q4 6 20 4Q20 18 4 20Z M4 20 14 10" }, // leaves
  Seafood: { color: "#a9c9e8", line: "#7ea8d0", pattern: "M0 6Q6 0 12 6T24 6 M0 18Q6 12 12 18T24 18" }, // ripples
  Breakfast: { color: "#d5d98c", line: "#b0b65a", pattern: "M6 6H6.1 M18 18H18.1 M18 3V9 M15 6H21 M6 15V21 M3 18H9" }, // dots and plus signs
};

const cuisineOf = (name: string) => CUISINES[name] ?? CUISINES["North Indian"];

function Backdrop({ cuisine }: { cuisine: string }) {
  const id = useId(); // every SVG needs its own name for its pattern
  const { color, line, pattern } = cuisineOf(cuisine);
  return (
    <>
      <pattern id={id} width="24" height="24" patternUnits="userSpaceOnUse">
        <path d={pattern} fill="none" stroke={line} strokeWidth="1.5" strokeLinecap="round" />
      </pattern>
      <rect x="-200" y="-200" width="600" height="600" fill={color} />
      <rect x="-200" y="-200" width="600" height="600" fill={`url(#${id})`} opacity="0.7" />
    </>
  );
}

// ---------- Dishes ----------

/** What is on the plate. `base` is the gravy or rice, `bits` are the pieces on top. */
type Look = {
  food: "curry" | "rice" | "noodles" | "dosa" | "idli" | "vada" | "bread" | "sweets" | "biryani" | "thali" | "puri" | "salad";
  base: string;
  bits: string;
  shape?: "cube" | "ball" | "leg" | "disc";
};

const LOOKS: Record<string, Look> = {
  "Paneer Tikka Salad": { food: "salad", base: "#8fbf62", bits: "#f2b56b", shape: "cube" },
  "Sprouts Chaat": { food: "salad", base: "#b9cf74", bits: "#8a5a2c", shape: "ball" },
  "Grilled Chicken Bowl": { food: "salad", base: "#8fbf62", bits: "#b5642b", shape: "cube" },
  "Millet Khichdi": { food: "rice", base: "#e8c66a", bits: "#6f8f3a", shape: "ball" },
  "Bhel Puri": { food: "rice", base: "#ecc98a", bits: "#b5401f", shape: "ball" },
  "Crab Masala": { food: "curry", base: "#b8431d", bits: "#e8673a", shape: "leg" },
  "Prawn Curry": { food: "curry", base: "#e08a35", bits: "#f3a58a", shape: "disc" },
  "Fish Fry": { food: "vada", base: "#c97a2c", bits: "#8a4a18" },
  "Pav Bhaji": { food: "curry", base: "#b5381c", bits: "#e7b45f", shape: "cube" },
  "Vada Pav": { food: "vada", base: "#dba14f", bits: "#8a5a24" },
  "Dabeli": { food: "vada", base: "#d08c42", bits: "#7d2f1c" },
  "Chicken Kathi Roll": { food: "dosa", base: "#e0b063", bits: "#9a5a26" },
  "Egg Biryani": { food: "biryani", base: "#f0b64a", bits: "#fff6df", shape: "ball" },
  "Hyderabadi Chicken Biryani": { food: "biryani", base: "#eda73a", bits: "#9b4a1f", shape: "leg" },
  "Mutton Biryani": { food: "biryani", base: "#e59a35", bits: "#6d2f17", shape: "leg" },
  "Paneer Biryani": { food: "biryani", base: "#f3bd55", bits: "#fff3d6", shape: "cube" },
  "Kadai Paneer": { food: "curry", base: "#c8501f", bits: "#fff3d6", shape: "cube" },
  "Paneer Butter Masala": { food: "curry", base: "#ea8a2e", bits: "#fff6df", shape: "cube" },
  "Dal Makhani": { food: "curry", base: "#6b3322", bits: "#93513a", shape: "ball" },
  "Butter Chicken": { food: "curry", base: "#e5752b", bits: "#b5521b", shape: "leg" },
  "Rogan Josh": { food: "curry", base: "#a32c1b", bits: "#6d2417", shape: "leg" },
  "Chettinad Chicken": { food: "curry", base: "#7d3a1c", bits: "#52230f", shape: "leg" },
  "Kung Pao Chicken": { food: "curry", base: "#b5401f", bits: "#e3a05a", shape: "cube" },
  "Chilli Paneer": { food: "curry", base: "#b2331d", bits: "#ffeac0", shape: "cube" },
  "Veg Manchurian": { food: "curry", base: "#7a3a1b", bits: "#a65a2a", shape: "ball" },
  "Jeera Rice": { food: "rice", base: "#fdf6e2", bits: "#8a6a3c" },
  "Plain Rice": { food: "rice", base: "#fffdf5", bits: "#f3ead2" },
  "Roti": { food: "bread", base: "#e6c08a", bits: "#c98f4e" },
  "Lemon Rice": { food: "rice", base: "#f9d548", bits: "#c07a35", shape: "ball" },
  "Rava Upma": { food: "rice", base: "#f3e0ac", bits: "#c98b4a", shape: "ball" },
  "Egg Fried Rice": { food: "rice", base: "#f1d9a0", bits: "#ffc52e", shape: "cube" },
  "Schezwan Fried Rice": { food: "rice", base: "#e9854a", bits: "#a52a1a", shape: "cube" },
  "Veg Hakka Noodles": { food: "noodles", base: "#ecb95c", bits: "#d0552d" },
  "Masala Dosa": { food: "dosa", base: "#e09a3e", bits: "#b96f1f" },
  "Mysore Masala Dosa": { food: "dosa", base: "#d2752e", bits: "#a03a1c" },
  "Idli Sambar": { food: "idli", base: "#fffaf0", bits: "#e8dcc3" },
  "Medu Vada": { food: "vada", base: "#d08a3a", bits: "#a9661f" },
  "Chole Bhature": { food: "bread", base: "#eeb558", bits: "#8a4a22" },
  "Aloo Paratha": { food: "bread", base: "#e2b06a", bits: "#fffaf0" },
  "Veg Dum Biryani": { food: "biryani", base: "#f7e3b0", bits: "#e08a2c" },
  "Veg Thali": { food: "thali", base: "#dfe3e6", bits: "#e2b06a" },
  "Pani Puri": { food: "puri", base: "#dfa04a", bits: "#5c8f3a" },
  "Quinoa Salad": { food: "salad", base: "#7db55a", bits: "#d9402f" },
  "Gulab Jamun": { food: "sweets", base: "#f0c068", bits: "#8a3d1a", shape: "ball" },
  Rasmalai: { food: "sweets", base: "#fbe9b4", bits: "#fffaf0", shape: "disc" },
  "Fruit Custard": { food: "sweets", base: "#f8d97a", bits: "#d5503f", shape: "ball" },
  "Chocolate Brownie": { food: "sweets", base: "#fff6e4", bits: "#5a2f1d", shape: "cube" },
  "Peanut Chikki": { food: "sweets", base: "#fff6e4", bits: "#c9812f", shape: "cube" },
};

const LEAF = "#3f8f3a";
const STEEL = "#efe9df";
const RIM = "#d5ccbd";

/** Where the pieces go: hand-placed, so they look scattered but never change. */
const SPOTS = [
  [60, 46, 10], [44, 58, -18], [76, 58, 24], [54, 73, 40], [72, 76, -8], [60, 60, 62], [40, 74, 15],
];

function Pieces({ shape, color, count = 7, size = 1 }: { shape: Look["shape"]; color: string; count?: number; size?: number }) {
  return SPOTS.slice(0, count).map(([x, y, turn]) => (
    <g key={`${x}-${y}`} transform={`translate(${x} ${y}) rotate(${turn}) scale(${size})`}>
      {shape === "cube" && <rect x="-7" y="-6" width="14" height="12" rx="3" fill={color} />}
      {shape === "ball" && <circle r="6" fill={color} />}
      {shape === "disc" && <circle r="10" fill={color} stroke="#00000014" />}
      {shape === "leg" && <path d="M-9 -2C-9 -9 4 -9 6 -2L12 0 6 3C3 9 -9 7 -9 -2Z" fill={color} />}
      {/* a little light from the top left */}
      {shape !== "leg" && <path d="M-4 -3Q-2 -5 1 -4" stroke="#ffffff88" strokeWidth="1.8" fill="none" strokeLinecap="round" />}
    </g>
  ));
}

const Herbs = () => (
  <g fill={LEAF}>
    <ellipse cx="52" cy="52" rx="4" ry="2" transform="rotate(30 52 52)" />
    <ellipse cx="68" cy="67" rx="4" ry="2" transform="rotate(-40 68 67)" />
    <ellipse cx="66" cy="50" rx="3.5" ry="1.8" transform="rotate(80 66 50)" />
    <ellipse cx="47" cy="68" rx="3.5" ry="1.8" transform="rotate(-20 47 68)" />
  </g>
);

/** Brown spots from the pan: many, small and uneven, so they never line up as eyes and a mouth. */
const FLECKS = [
  [48, 78, 1.6], [53, 63, 2.2], [57, 88, 1.8], [59, 72, 1.3], [63, 58, 1.5], [64, 81, 2.4], [68, 67, 1.9],
  [72, 90, 1.5], [74, 76, 1.4], [77, 62, 1.7], [80, 83, 2.1], [84, 72, 1.5], [36, 48, 1.8], [44, 38, 1.5], [32, 60, 1.3],
];
const Flecks = ({ color }: { color: string }) =>
  FLECKS.map(([x, y, r]) => <circle key={`${x}-${y}`} cx={x} cy={y} r={r} fill={color} />);

/** Long grains of rice, one per spot, in turning directions. */
const GRAINS = [
  [38, 54], [46, 44], [57, 39], [69, 42], [79, 50], [85, 61], [83, 73], [75, 83], [63, 88], [50, 86], [39, 78],
  [34, 66], [48, 56], [58, 50], [70, 54], [76, 65], [70, 75], [58, 78], [47, 70], [60, 64], [53, 63], [66, 66],
];

/** A small bowl of chutney or chole at the edge of the plate. */
const SideBowl = ({ x, y, r = 11, color }: { x: number; y: number; r?: number; color: string }) => (
  <>
    <circle cx={x} cy={y} r={r} fill={STEEL} stroke={RIM} strokeWidth="1.5" />
    <circle cx={x} cy={y} r={r - 3} fill={color} />
  </>
);

function Food({ look }: { look: Look }) {
  const { food, base, bits, shape } = look;
  switch (food) {
    case "curry":
      return (
        <>
          <circle cx="60" cy="62" r="36" fill={base} />
          <path d="M34 60C42 40 78 40 86 60" stroke="#ffffff26" strokeWidth="5" fill="none" strokeLinecap="round" />
          <Pieces shape={shape} color={bits} />
          <Herbs />
        </>
      );
    case "sweets":
      return (
        <>
          <circle cx="60" cy="62" r="36" fill={base} />
          {/* packed closely: five spread out look like a paw print */}
          {[[50, 48], [68, 46], [60, 63], [79, 61], [43, 66], [70, 80]].map(([x, y], i) => (
            <g key={x} transform={`translate(${x} ${y}) rotate(${i * 9 - 20})`}>
              {shape === "cube" && <rect x="-9" y="-8" width="18" height="16" rx="3" fill={bits} stroke="#00000018" />}
              {shape !== "cube" && <circle r="9.5" fill={bits} stroke="#00000018" />}
              <path d="M-5 -4Q-3 -6.5 1 -6" stroke="#ffffff77" strokeWidth="2" fill="none" strokeLinecap="round" />
            </g>
          ))}
          <g fill="#7fa650">
            <rect x="57" y="44" width="5" height="2" rx="1" transform="rotate(20 57 44)" />
            <rect x="74" y="66" width="5" height="2" rx="1" transform="rotate(-30 74 66)" />
            <rect x="46" y="70" width="5" height="2" rx="1" transform="rotate(60 46 70)" />
          </g>
        </>
      );
    case "rice":
      return (
        <>
          <path d="M28 66C26 44 42 32 60 32S94 44 92 66 78 94 60 94 30 88 28 66Z" fill={base} />
          {/* grains */}
          <path
            d="M42 48l5 2M56 40l4-3M72 46l5 3M84 60l-2 5M38 66l4 3M50 60l5-2M64 56l4 3M76 72l5-2M46 80l5 1M60 84l4-3M68 68l-4 3M54 72l-4 2"
            stroke="#00000022"
            strokeWidth="2.2"
            strokeLinecap="round"
          />
          {shape ? <Pieces shape={shape} color={bits} size={0.55} /> : <Pieces shape="ball" color={bits} size={0.25} />}
          <Herbs />
        </>
      );
    case "noodles": // bundles of loose strands lying across each other
      return (
        <>
          <circle cx="60" cy="62" r="35" fill={base} />
          <g stroke="#c98d2f" strokeWidth="2.2" fill="none" strokeLinecap="round">
            <path d="M29 52c16-10 26 12 44 2s14-8 18-6M27 58c16-10 28 12 46 2s16-7 20-5M26 64c16-10 30 12 48 2s15-6 20-4" />
            <path d="M31 80c10-12 20-4 28 0s18 6 30-6M36 86c10-11 18-4 25 0s14 4 23-3M29 73c6-6 12-6 17-4" />
            <path d="M44 32c14 2 12 10 24 9s12 2 16 4M51 29c12 2 11 8 20 7M36 42c8-4 12 4 20 3" />
          </g>
          <g strokeWidth="4" strokeLinecap="round">
            <path d="M44 74l8 5M79 57l7 4M58 40l8-2" stroke={bits} />
            <path d="M39 62l3 7M68 73l7-3M72 47l5 5" stroke={LEAF} />
          </g>
        </>
      );
    case "dosa": // only one bowl: with one on each side it looks like a percent sign
      return (
        <>
          <SideBowl x={50} y={42} r={16} color="#c94a22" />
          <g fill={LEAF}>
            <ellipse cx="46" cy="39" rx="3.5" ry="1.7" transform="rotate(30 46 39)" />
            <ellipse cx="54" cy="46" rx="3.5" ry="1.7" transform="rotate(-40 54 46)" />
          </g>
          <g transform="rotate(-16 62 74)">
            {/* potato filling peeping out, then the roll itself */}
            <path d="M96 65q9 1 8 9t-9 8Z" fill="#f0c93f" />
            <rect x="19" y="61" width="80" height="25" rx="12" fill={base} />
            <path d="M24 77Q60 86 95 76" stroke={bits} strokeWidth="5" fill="none" opacity="0.45" />
            <path d="M30 67h13M50 66h22M80 68h9M38 73h9M58 73h7M72 74h12" stroke={bits} strokeWidth="2" strokeLinecap="round" opacity="0.7" />
          </g>
        </>
      );
    case "idli": // a stack on the left, one bowl on the right
      return (
        <>
          {[[44, 46], [38, 68], [57, 63], [54, 84]].map(([x, y]) => (
            <g key={y}>
              <circle cx={x} cy={y + 1.5} r="14.5" fill="#ded0b2" />
              <circle cx={x} cy={y} r="14" fill={base} stroke="#dccfb2" strokeWidth="1.2" />
            </g>
          ))}
          <SideBowl x={79} y={58} r={18} color="#d2691e" />
          <g fill={LEAF}>
            <ellipse cx="75" cy="52" rx="3.5" ry="1.8" transform="rotate(30 75 52)" />
            <ellipse cx="86" cy="60" rx="3.5" ry="1.8" transform="rotate(-50 86 60)" />
            <ellipse cx="76" cy="66" rx="3" ry="1.5" transform="rotate(80 76 66)" />
          </g>
        </>
      );
    case "vada":
      return (
        <>
          {[[46, 50], [76, 56], [54, 80]].map(([x, y]) => (
            <g key={x}>
              <circle cx={x} cy={y} r="11" fill="none" stroke={bits} strokeWidth="10" />
              <circle cx={x} cy={y - 1} r="11" fill="none" stroke={base} strokeWidth="8" />
            </g>
          ))}
          <SideBowl x={82} y={85} color="#fdf8ec" />
        </>
      );
    case "biryani":
      return (
        <>
          <ellipse cx="60" cy="63" rx="36" ry="33" fill={base} />
          {GRAINS.map(([x, y], i) => (
            <rect
              key={i} x={x - 5} y={y - 1.4} width="10" height="2.8" rx="1.4" transform={`rotate(${i * 47} ${x} ${y})`}
              fill={i % 3 === 0 ? bits : i % 3 === 1 ? "#fffdf4" : "#f5c14e"}
            />
          ))}
          {/* carrot, beans and a curl of fried onion */}
          <g fill="#e2622a">
            <rect x="42" y="59" width="9" height="7" rx="2" transform="rotate(20 46 62)" />
            <rect x="68" y="46" width="9" height="7" rx="2" transform="rotate(-25 72 49)" />
            <rect x="63" y="80" width="9" height="7" rx="2" transform="rotate(50 67 83)" />
          </g>
          <path d="M52 73l9 3M74 60l3 9M56 45l9-2" stroke={LEAF} strokeWidth="4" strokeLinecap="round" />
          <path d="M50 52q5 5 12 2M66 70q6 1 9 6M41 71q3 5 8 6" stroke="#7a3a1b" strokeWidth="2.2" fill="none" strokeLinecap="round" />
        </>
      );
    case "thali": // a steel plate: roti on the left, rice below, three small bowls on the right
      return (
        <>
          <circle cx="60" cy="62" r="41" fill={base} stroke="#b9c0c6" strokeWidth="2" />
          <SideBowl x={66} y={34} r={12} color="#e0a526" />
          <SideBowl x={87} y={51} r={12} color="#b23a22" />
          <SideBowl x={88} y={77} r={12} color="#5d9440" />
          <ellipse cx="59" cy="84" rx="17" ry="13" fill="#fffdf4" />
          <path d="M52 88l5-1M60 92l4 1M64 80l4 2M68 87l3-1M58 82l3 2" stroke="#ddd3bd" strokeWidth="2" strokeLinecap="round" />
          <circle cx="42" cy="58" r="20" fill={bits} stroke="#c58f48" strokeWidth="1.5" />
          <g fill="#a8692a">
            {[[32, 50, 1.8], [38, 45, 1.3], [46, 47, 2], [52, 55, 1.5], [44, 57, 1.3], [35, 60, 2.1], [29, 58, 1.2], [41, 67, 1.7], [50, 65, 2], [36, 71, 1.4], [47, 73, 1.3]]
              .map(([x, y, r]) => <circle key={`${x}-${y}`} cx={x} cy={y} r={r} />)}
          </g>
        </>
      );
    case "puri": // crisp shells heaped on one side, mint water on the other
      return (
        <>
          {[[37, 48], [57, 37], [35, 71], [54, 58], [50, 81]].map(([x, y], i) => (
            <g key={i} transform={`rotate(${i * 73} ${x} ${y})`}>
              <circle cx={x} cy={y} r="13" fill={base} stroke="#b8762a" strokeWidth="1.2" />
              {/* The broken top is off-centre and heaped with crumbs. Anything in the middle looks like an eye. */}
              <path d={`M${x - 9} ${y - 2}l3-6 6-2 5 3 1 5-4 5-7 1Z`} fill="#8a4e1d" />
              <path
                d={`M${x - 7} ${y - 3}l4 3M${x - 4} ${y - 7}l5 1M${x - 1} ${y - 2}l5-3M${x - 5} ${y + 1}l6 1M${x + 1} ${y - 6}l3 5M${x - 6} ${y - 1}l4-4`}
                stroke="#f7d56b" strokeWidth="2.6" strokeLinecap="round"
              />
            </g>
          ))}
          <SideBowl x={82} y={66} r={19} color={bits} />
          <g fill="#9cc873">
            <ellipse cx="76" cy="60" rx="4" ry="1.9" transform="rotate(25 76 60)" />
            <ellipse cx="88" cy="66" rx="4" ry="1.9" transform="rotate(-40 88 66)" />
            <ellipse cx="78" cy="73" rx="3.5" ry="1.7" transform="rotate(70 78 73)" />
          </g>
        </>
      );
    case "salad":
      return (
        <>
          <circle cx="60" cy="62" r="35" fill={base} />
          {/* torn leaves, light and dark */}
          <path d="M30 56q8-14 20-12-4 14-20 12ZM66 34q16 0 20 14-16 2-20-14ZM74 84q4-14 18-14-2 16-18 14ZM36 74q14-4 18 10-14 4-18-10Z" fill="#4f8f3c" />
          <path d="M48 36q10 4 8 14-12-2-8-14ZM82 56q-10 2-12 12 12 2 12-12ZM54 74q12-2 14 10-12 2-14-10Z" fill="#b4d67c" />
          {/* quinoa */}
          <g fill="#f6ecd0">{GRAINS.map(([x, y]) => <circle key={`${x}-${y}`} cx={x} cy={y} r="1.7" />)}</g>
          {/* cucumber slices fanned out on one side, tomatoes on the other */}
          {[[82, 58], [76, 70], [66, 80]].map(([x, y]) => (
            <g key={x}>
              <circle cx={x} cy={y} r="9.5" fill="#dcedb6" stroke="#3f7d35" strokeWidth="2" />
              <circle cx={x} cy={y} r="4.5" fill="none" stroke="#b3cf88" strokeWidth="2" strokeDasharray="1.5 3" strokeLinecap="round" />
            </g>
          ))}
          {[[46, 46], [56, 41], [40, 57]].map(([x, y]) => (
            <g key={x}>
              <circle cx={x} cy={y} r="6.5" fill={bits} />
              <path d={`M${x - 3} ${y - 3}q2-1.5 4-1`} stroke="#ffffff99" strokeWidth="1.8" fill="none" strokeLinecap="round" />
            </g>
          ))}
        </>
      );
    case "bread":
      return (
        <>
          <circle cx="52" cy="56" r="25" fill={base} />
          <circle cx="66" cy="72" r="24" fill={base} stroke="#00000018" strokeWidth="1.5" />
          <Flecks color="#b9742c" />
          <SideBowl x={84} y={46} r={15} color={bits} />
        </>
      );
  }
}

/** A dish on its cuisine's pattern. It is decoration: the name is always written next to it. */
export function DishArt({ name, cuisine }: { name: string; cuisine: string }) {
  return (
    <svg viewBox="0 0 120 120" preserveAspectRatio="xMidYMid slice" width="100%" height="100%" aria-hidden="true">
      <Backdrop cuisine={cuisine} />
      <ellipse cx="60" cy="69" rx="48" ry="46" fill="#2b142422" />
      <circle cx="60" cy="62" r="46" fill={STEEL} />
      <circle cx="60" cy="62" r="46" fill="none" stroke={RIM} strokeWidth="2" />
      <circle cx="60" cy="62" r="39" fill="#f8f4ec" />
      <Food look={LOOKS[name] ?? LOOKS["Dal Makhani"]} /> {/* a dish that is new in the dataset */}
    </svg>
  );
}
