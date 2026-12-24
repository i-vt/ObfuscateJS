interface IconProps {
  name: "play" | "shield" | "sun" | "moon" | "copy" | "download" | "upload" | "trash" | "file" | "sparkle" | "chevron";
  size?: number;
}

const PATHS: Record<IconProps["name"], string> = {
  play: "M7 5.5v13l11-6.5z",
  shield: "M12 3l7 3v5c0 4.5-3 8.5-7 10-4-1.5-7-5.5-7-10V6z",
  sun: "M12 17a5 5 0 100-10 5 5 0 000 10zm0-15v2m0 16v2M4.2 4.2l1.4 1.4m12.8 12.8l1.4 1.4M2 12h2m16 0h2M4.2 19.8l1.4-1.4M18.4 5.6l1.4-1.4",
  moon: "M20 14.5A8 8 0 019.5 4a8 8 0 1010.5 10.5z",
  copy: "M9 9h10v12H9zM5 15H3V3h12v2",
  download: "M12 3v12m0 0l-4.5-4.5M12 15l4.5-4.5M4 19h16",
  upload: "M12 15V3m0 0L7.5 7.5M12 3l4.5 4.5M4 19h16",
  trash: "M4 7h16M9 7V4h6v3m-8 0l1 13h8l1-13",
  file: "M6 3h8l4 4v14H6zM14 3v4h4",
  sparkle: "M12 3l1.8 5.2L19 10l-5.2 1.8L12 17l-1.8-5.2L5 10l5.2-1.8zM18 15l.9 2.1L21 18l-2.1.9L18 21l-.9-2.1L15 18l2.1-.9z",
  chevron: "M8 5l8 7-8 7",
};

export function Icon({ name, size = 16 }: IconProps) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill={name === "play" ? "currentColor" : "none"}
      stroke={name === "play" ? "none" : "currentColor"}
      strokeWidth="1.8"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
      focusable="false"
    >
      <path d={PATHS[name]} />
    </svg>
  );
}
