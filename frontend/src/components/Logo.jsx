// src/components/Logo.jsx
// CP Spark mark — gradient "C" monogram with a sparkle accent.
// Renders as inline SVG so it scales crisply at any size and needs no
// external file or build-time asset import.
//
// useId() gives every instance its own stable, unique gradient ID, since
// two <Logo /> instances can live in the DOM at once (e.g. the login
// page's left panel + mobile brand header) and a shared id="..." would
// break the gradient url() reference on the second instance.

import { useId } from "react";

export default function Logo({ size = 36 }) {
  // useId() returns something like ":r0:" — colons are invalid in SVG
  // element IDs, so strip them before use.
  const uid = useId().replace(/:/g, "");
  const gradId = `cpSparkGrad_${uid}`;

  return (
    <svg width={size} height={size} viewBox="0 0 100 100" xmlns="http://www.w3.org/2000/svg">
      <defs>
        <linearGradient id={gradId} x1="10%" y1="10%" x2="90%" y2="90%">
          <stop offset="0%"   stopColor="#2563eb" />
          <stop offset="55%"  stopColor="#6366f1" />
          <stop offset="100%" stopColor="#9333ea" />
        </linearGradient>
      </defs>
      <path
        d="M 76 42 L 76 30 A 8 8 0 0 0 68 22 L 30 22 A 8 8 0 0 0 22 30
           L 22 70 A 8 8 0 0 0 30 78 L 68 78 A 8 8 0 0 0 76 70 L 76 58"
        fill="none"
        stroke={`url(#${gradId})`}
        strokeWidth="11"
        strokeLinecap="round"
      />
      <path
        d="M 88 38 L 91 46 L 99 49 L 91 52 L 88 60 L 85 52 L 77 49 L 85 46 Z"
        fill="#c4b5fd"
      />
    </svg>
  );
}