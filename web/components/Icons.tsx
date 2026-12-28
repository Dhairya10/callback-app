import React from "react";

export function PhoneIcon({ size = 20, rotated = false }: { size?: number; rotated?: boolean }) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="currentColor"
      aria-hidden="true"
      style={{ flex: "none", transform: rotated ? "rotate(135deg)" : undefined }}
    >
      <path d="M22 16.92v3a2 2 0 0 1-2.18 2 19.79 19.79 0 0 1-8.63-3.07 19.5 19.5 0 0 1-6-6 19.79 19.79 0 0 1-3.07-8.67A2 2 0 0 1 4.11 2h3a2 2 0 0 1 2 1.72 12.84 12.84 0 0 0 .7 2.81 2 2 0 0 1-.45 2.11L8.09 9.91a16 16 0 0 0 6 6l1.27-1.27a2 2 0 0 1 2.11-.45 12.84 12.84 0 0 0 2.81.7A2 2 0 0 1 22 16.92z" />
    </svg>
  );
}

function LineIcon({ d, size, color = "currentColor" }: { d: string; size: number; color?: string }) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="none"
      stroke={color}
      strokeWidth="1.75"
      strokeLinecap="square"
      aria-hidden="true"
      style={{ flex: "none" }}
    >
      <path d={d} />
    </svg>
  );
}

export const BackChevronIcon = () => <LineIcon size={24} d="M15 6l-6 6 6 6" />;
export const RightChevronIcon = ({ color }: { color?: string }) => (
  <LineIcon size={18} color={color} d="M9 6l6 6-6 6" />
);
export const PlusIcon = () => <LineIcon size={22} d="M12 5v14M5 12h14" />;
export const PencilIcon = () => <LineIcon size={20} d="M4 20h4L19 9l-4-4L4 16v4z" />;

export function DotsIcon() {
  return (
    <svg width="20" height="20" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true">
      <circle cx="5" cy="12" r="2" />
      <circle cx="12" cy="12" r="2" />
      <circle cx="19" cy="12" r="2" />
    </svg>
  );
}

export function ThoughtArrowIcon({ color }: { color: string }) {
  return (
    <svg
      width={20}
      height={22}
      viewBox="0 0 20 22"
      fill="none"
      stroke={color}
      strokeWidth="2"
      aria-hidden="true"
      style={{ flex: "none", marginTop: 2 }}
    >
      <path d="M3 0v13h13M11 8l5 5-5 5" />
    </svg>
  );
}
